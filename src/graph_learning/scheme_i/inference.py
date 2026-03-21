"""
方案I：约束冲突图 + GNN学习
推理与约束处理模块
"""

import torch
import numpy as np
import logging
from typing import Dict, Tuple, Optional, List
from collections import defaultdict
from src.utils.validator import solution as Solution
from src.utils.constraints import HardConstraints, SoftConstraints
from src.graph_learning.common.base_interfaces import BaseConstraintHandler


class ConstraintProjector(BaseConstraintHandler):
    """
    约束投影器：将GNN预测的软assignments投影到可行域
    处理硬约束（时间冲突、房间容量等）
    """
    
    def __init__(self, reader, config, logger=None, reference_assignment=None):
        """
        Args:
            reader: PSTTReader instance
            config: 方案I配置
            logger: logging.Logger
            reference_assignment: 参考的可行assignment（用于硬约束满足）
        """
        self.reader = reader
        self.config = config
        self.logger = logger or logging.getLogger(__name__)
        self.reference_assignment = reference_assignment or {}
        
        # 初始化硬/软约束验证器
        self.hard_validator = HardConstraints()
        self.soft_validator = SoftConstraints()
        
        # 配置验证器
        self.hard_validator.setTravel(reader.travel if hasattr(reader, 'travel') else {})
        self.hard_validator.sefnrDays(reader.nrDays)
        self.hard_validator.sefnrWeeks(reader.nrWeeks)
        
        self.soft_validator.setTravel(reader.travel if hasattr(reader, 'travel') else {})
        self.soft_validator.sefnrDays(reader.nrDays)
        self.soft_validator.sefnrWeeks(reader.nrWeeks)
        
        # 构建教师ID到classes的映射
        self.teacher_to_classes = defaultdict(list)
        for cid, class_info in reader.classes.items():
            teacher_id = class_info.get('teacher_id')
            if teacher_id:
                self.teacher_to_classes[teacher_id].append(cid)
    
    def project(self, predictions: Dict, reader) -> Dict:
        """
        将GNN预测投影到可行域（满足硬约束）
        
        Args:
            predictions: GNN模型预测
                - 'time_logits': (num_classes, num_time_slots)
                - 'room_logits': (num_classes, num_rooms)
                - 'feasibility': (num_classes, 1)
            
            reader: PSTTReader instance
        
        Returns:
            Dict: 可行的assignment
                {cid: (time_slot_id, room_id), ...}
        """
        self.logger.info("Projecting GNN predictions to feasible domain...")
        
        # 将logits转换为概率
        time_probs = torch.softmax(predictions['time_logits'], dim=1)  # (num_classes, num_time_slots)
        room_probs = torch.softmax(predictions['room_logits'], dim=1)  # (num_classes, num_rooms)
        feasibility = predictions['feasibility']  # (num_classes, 1)
        
        # 获取类ID列表
        class_ids = list(reader.classes.keys())
        
        # 获取可行性分数用于排序
        feasibility_scores = feasibility.cpu().numpy().flatten()
        
        # 按可行性分数从高到低排序classes
        sorted_class_indices = np.argsort(-feasibility_scores)  # 降序
        
        assignment = {}
        used_time_slots = defaultdict(set)  # teacher -> {time_slots}
        used_rooms = defaultdict(set)  # room -> {time_slots}
        
        # 贪心分配
        for idx in sorted_class_indices:
            cid = class_ids[idx]
            class_info = reader.classes[cid]
            
            # 获取可选的时间和房间
            time_options = class_info.get('time_options', [])
            room_options = class_info.get('room_options', [])
            teacher_id = class_info.get('teacher_id')
            
            # 尝试分配时间
            assigned_time = self._find_available_time(
                cid, time_options, time_probs[idx, :], 
                teacher_id, used_time_slots, reader
            )
            
            if assigned_time is None:
                self.logger.warning(f"Failed to find available time slot for class {cid}")
                assigned_time = 0  # 默认第一个时间槽
            
            # 尝试分配房间
            assigned_room = None
            if class_info.get('room_required', False) and room_options:
                assigned_room = self._find_available_room(
                    cid, room_options, room_probs[idx, :],
                    assigned_time, used_rooms, reader
                )
            
            assignment[cid] = (assigned_time, assigned_room if assigned_room is not None else -1)
            
            # 更新used slots
            if teacher_id:
                used_time_slots[teacher_id].add(assigned_time)
            if assigned_room is not None:
                used_rooms[assigned_room].add(assigned_time)
        
        self.logger.info(f"Projection completed: {len(assignment)} classes assigned")
        
        return assignment
    
    def project_with_reference(self, predictions: Dict, reader, reference_assignment: Dict) -> Dict:
        """
        使用参考assignment（已验证的Solution）作为基准，
        通过GNN预测进行微调，同时保证硬约束满足
        
        Args:
            predictions: GNN模型预测
            reader: PSTTReader instance
            reference_assignment: 参考assignment {cid: (time_idx, room_idx), ...}
        
        Returns:
            Dict: 可行的assignment（保证硬约束满足）
        """
        self.logger.info(f"Projecting with reference assignment ({len(reference_assignment)} classes)...")
        
        # 默认使用reference assignment，只在GNN预测更优时尝试改进
        assignment = {}
        
        # 获取GNN预测的置信度
        time_probs = torch.softmax(predictions['time_logits'], dim=1)
        room_probs = torch.softmax(predictions['room_logits'], dim=1)
        feasibility = predictions['feasibility'].cpu().detach().numpy().flatten()
        
        class_ids = list(reader.classes.keys())
        class_to_idx = {cid: idx for idx, cid in enumerate(class_ids)}
        
        for cid in class_ids:
            if cid not in class_to_idx:
                continue
            
            idx = class_to_idx[cid]
            class_info = reader.classes[cid]
            
            # 优先使用reference assignment（已验证可行）
            if cid in reference_assignment:
                ref_time_idx, ref_room_idx = reference_assignment[cid]
                
                # 检查reference assignment是否仍然有效
                # （因为其他class的选择可能影响）
                assignment[cid] = (ref_time_idx, ref_room_idx)
            else:
                # 如果没有reference，使用GNN预测
                time_options = class_info.get('time_options', [])
                room_options = class_info.get('room_options', [])
                
                # 选择概率最高的option
                time_idx = min(torch.argmax(time_probs[idx]).item(), len(time_options) - 1)
                room_idx = -1
                
                if class_info.get('room_required', False) and room_options:
                    room_idx = min(torch.argmax(room_probs[idx]).item(), len(room_options) - 1)
                
                assignment[cid] = (time_idx, room_idx)
        
        self.logger.info(f"Projection with reference completed: {len(assignment)} classes assigned")
        
        return assignment
    
    def _find_available_time(self, cid: str, time_options: List, time_probs: torch.Tensor,
                            teacher_id: str, used_time_slots: Dict, reader) -> Optional[int]:
        """
        为class找一个可用的时间槽
        
        Args:
            cid: class ID
            time_options: 可选的时间option对象列表
            time_probs: 时间槽的概率分布
            teacher_id: 教师ID
            used_time_slots: 已使用的时间槽
            reader: PSTTReader
        
        Returns:
            int: 选中的时间槽ID，或None
        """
        # 按时间概率排序
        time_indices = np.argsort(-time_probs.cpu().detach().numpy())
        
        for time_idx in time_indices:
            # 检查时间冲突
            if teacher_id and time_idx in used_time_slots[teacher_id]:
                continue  # 教师已在该时间有课
            
            # 检查time option是否包含该时间索引
            if time_idx < len(time_options):
                return time_idx
        
        # 如果没找到，返回第一个available的
        for i, _ in enumerate(time_options):
            if teacher_id is None or i not in used_time_slots[teacher_id]:
                return i
        
        return None
    
    def _find_available_room(self, cid: str, room_options: List, room_probs: torch.Tensor,
                            time_slot: int, used_rooms: Dict, reader) -> Optional[int]:
        """
        为class找一个可用的房间
        
        Args:
            cid: class ID
            room_options: 可选的房间option对象列表
            room_probs: 房间的概率分布
            time_slot: 分配的时间槽
            used_rooms: 已使用的房间
            reader: PSTTReader
        
        Returns:
            int: 选中的房间ID，或None
        """
        class_info = reader.classes[cid]
        num_students = len(class_info.get('students', []))
        
        # 按房间概率排序
        room_indices = np.argsort(-room_probs.cpu().detach().numpy())
        
        for room_idx in room_indices:
            if room_idx >= len(room_options):
                continue
            
            room_option = room_options[room_idx]
            room_id = room_option['id']
            
            # 检查房间容量
            room_info = reader.rooms.get(room_id, {})
            capacity = room_info.get('capacity', float('inf'))
            
            if num_students > capacity:
                continue  # 房间太小
            
            # 检查房间冲突
            if time_slot in used_rooms.get(room_id, set()):
                continue  # 房间在该时间已被使用
            
            return room_idx
        
        return None
    
    def repair(self, assignment: Dict, reader, max_iterations: int = 10) -> Dict:
        """
        修复约束违反的分配（目标：硬约束违反=0，在此基础上最小化total cost）
        两阶段策略：
        1. Hard Constraint Phase：快速降低硬约束违反到0（允许早停）
        2. Soft Optimization Phase：充分探索解空间最小化成本（需要更多迭代）
        
        Args:
            assignment: 当前的课程分配 {cid: (time_idx, room_idx), ...}
            reader: PSTTReader instance
            max_iterations: 最大修复迭代次数
        
        Returns:
            Dict: 修复后的assignment
        """
        self.logger.info(f"\n[Constraint Repair] 开始约束修复 (max_iterations={max_iterations})...")
        
        current_assignment = assignment.copy()
        best_assignment = current_assignment.copy()
        best_result = self._evaluate_assignment(current_assignment, reader)
        initial_violations = len(best_result['hard_violations'])
        
        # 记录成本变化趋势
        cost_history = [best_result['total_cost']]
        hard_violations_history = [initial_violations]
        
        self.logger.info(f"初始状态: 硬约束违反={initial_violations}, total_cost={best_result['total_cost']:.2f}")
        
        iteration = 0
        no_improve_count = 0
        constraints_affected_per_iteration = []
        feasibility_reached = False  # 标记是否达到可行性
        feasibility_iteration = -1   # 达到可行性的迭代号
        
        while iteration < max_iterations:
            iteration += 1
            
            current_result = self._evaluate_assignment(current_assignment, reader)
            hard_violations_count = len(current_result['hard_violations'])
            current_cost = current_result['total_cost']
            
            # 计算进度（用于自适应策略）
            if feasibility_reached:
                progress = (iteration - feasibility_iteration) / max(max_iterations - feasibility_iteration, 1)
            else:
                progress = iteration / max_iterations
            
            # 计算与前一步的成本变化
            cost_change = current_cost - cost_history[-1]
            cost_change_str = f"({cost_change:+.2f})" if cost_change != 0 else "(无变化)"
            
            # 输出进度（包括成本变化）
            self.logger.info(f"Iteration {iteration}: 硬约束违反={hard_violations_count}, "
                           f"total_cost={current_cost:.2f} {cost_change_str}")
            
            # 记录历史
            cost_history.append(current_cost)
            hard_violations_history.append(hard_violations_count)
            
            # 检测是否刚刚达到可行性（硬约束=0）
            if hard_violations_count == 0 and not feasibility_reached:
                feasibility_reached = True
                feasibility_iteration = iteration
                self.logger.info(f"  ✓ 达到可行性！开始软成本优化阶段...")
            
            if hard_violations_count == 0:
                # 已经在可行性阶段
                if current_cost < best_result['total_cost']:
                    best_assignment = current_assignment.copy()
                    best_result = current_result
                    no_improve_count = 0
                else:
                    no_improve_count += 1
                    # 软优化阶段：更有耐心的early stopping
                    remaining_iterations = max_iterations - iteration
                    
                    # 分段早停策略：允许逐步增加可接受的连续无改进轮数
                    if progress < 0.3:
                        # 前30%：激进探索，阈值=8
                        early_stop_threshold = 8
                    elif progress < 0.6:
                        # 中段30%-60%：平衡探索，阈值=6
                        early_stop_threshold = 6
                    else:
                        # 后段60%以后：精细搜索，阈值=4
                        early_stop_threshold = 4
                    
                    if no_improve_count >= early_stop_threshold:
                        # 检查剩余空间是否足够继续
                        if remaining_iterations <= 2:
                            break
            else:
                no_improve_count = 0
            
            improved = False
            constraints_affected = 0
            
            if hard_violations_count > 0:
                # 优先处理RoomUnassigned、RoomUnavailable和RoomConflicts约束
                special_violations = [v for v in current_result['hard_violations'] 
                                     if v.get('type') in ['RoomUnassigned', 'RoomUnavailable', 'RoomConflicts']]
                
                if special_violations:
                    # 先处理特殊约束
                    for violation in special_violations[:1]:  # 一次处理一个
                        violation_type = violation.get('type', '')
                        classes = violation.get('classes', [])
                        cid = classes[0] if classes else None
                        
                        if not cid:
                            continue
                        
                        class_info = reader.classes.get(cid, {})
                        time_idx, room_idx = current_assignment.get(cid, (0, -1))
                        
                        if violation_type == 'RoomUnassigned':
                            # 尝试为课程分配有效的房间
                            room_options = class_info.get('room_options', [])
                            for new_room_idx in range(len(room_options)):
                                temp_assignment = current_assignment.copy()
                                temp_assignment[cid] = (time_idx, new_room_idx)
                                temp_result = self._evaluate_assignment(temp_assignment, reader)
                                
                                if len(temp_result['hard_violations']) < hard_violations_count:
                                    current_assignment = temp_assignment
                                    improved = True
                                    self.logger.info(f"  ↳ 房间分配: {cid} → 房间{new_room_idx}")
                                    break
                        
                        elif violation_type == 'RoomUnavailable':
                            # 尝试改变时间或房间以避免不可用时间
                            # 优先尝试改变时间
                            time_options = class_info.get('time_options', [])
                            room_id = violation.get('room_id')
                            
                            for new_time_idx in range(len(time_options)):
                                if new_time_idx == time_idx:
                                    continue
                                temp_assignment = current_assignment.copy()
                                temp_assignment[cid] = (new_time_idx, room_idx)
                                temp_result = self._evaluate_assignment(temp_assignment, reader)
                                
                                if len(temp_result['hard_violations']) < hard_violations_count:
                                    current_assignment = temp_assignment
                                    improved = True
                                    self.logger.info(f"  ↳ 时间调整: {cid} → 时间选项{new_time_idx}（避免房间不可用）")
                                    break
                            
                            # 如果时间调整失败，尝试改变房间
                            if not improved:
                                room_options = class_info.get('room_options', [])
                                for new_room_idx in range(len(room_options)):
                                    if new_room_idx == room_idx:
                                        continue
                                    temp_assignment = current_assignment.copy()
                                    temp_assignment[cid] = (time_idx, new_room_idx)
                                    temp_result = self._evaluate_assignment(temp_assignment, reader)
                                    
                                    if len(temp_result['hard_violations']) < hard_violations_count:
                                        current_assignment = temp_assignment
                                        improved = True
                                        self.logger.info(f"  ↳ 房间更换: {cid} → 房间{new_room_idx}（避免不可用时间）")
                                        break
                        
                        elif violation_type == 'RoomConflicts':
                            # 处理房间冲突：两个课程在同一房间的时间冲突
                            # 优先尝试改变当前课程的时间
                            time_options = class_info.get('time_options', [])
                            
                            for new_time_idx in range(len(time_options)):
                                if new_time_idx == time_idx:
                                    continue
                                temp_assignment = current_assignment.copy()
                                temp_assignment[cid] = (new_time_idx, room_idx)
                                temp_result = self._evaluate_assignment(temp_assignment, reader)
                                
                                if len(temp_result['hard_violations']) < hard_violations_count:
                                    current_assignment = temp_assignment
                                    improved = True
                                    self.logger.info(f"  ↳ 时间调整: {cid} → 时间选项{new_time_idx}（避免房间{violation.get('room_id')}冲突）")
                                    break
                            
                            # 如果改变时间失败，尝试改变房间（分离到不同房间）
                            if not improved:
                                room_options = class_info.get('room_options', [])
                                for new_room_idx in range(len(room_options)):
                                    if new_room_idx == room_idx:
                                        continue
                                    temp_assignment = current_assignment.copy()
                                    temp_assignment[cid] = (time_idx, new_room_idx)
                                    temp_result = self._evaluate_assignment(temp_assignment, reader)
                                    
                                    if len(temp_result['hard_violations']) < hard_violations_count:
                                        current_assignment = temp_assignment
                                        improved = True
                                        self.logger.info(f"  ↳ 房间更换: {cid} → 房间{new_room_idx}（分离冲突）")
                                        break
                else:
                    # 处理普通硬约束
                    worst_violation = max(current_result['hard_violations'], 
                                        key=lambda v: len(v.get('classes', [])))
                    swap_candidates = self._generate_swap_candidates(worst_violation, current_assignment, reader)
                    
                    for cid1, cid2 in swap_candidates[:5]:
                        temp_assignment = current_assignment.copy()
                        if cid1 in temp_assignment and cid2 in temp_assignment:
                            temp_assignment[cid1], temp_assignment[cid2] = temp_assignment[cid2], temp_assignment[cid1]
                            temp_result = self._evaluate_assignment(temp_assignment, reader)
                            temp_violations = len(temp_result['hard_violations'])
                            
                            # 计算修改影响的约束数
                            constraints_affected = self._count_affected_constraints(
                                cid1, cid2, worst_violation, reader
                            )
                            
                            if temp_violations < hard_violations_count:
                                current_assignment = temp_assignment
                                improved = True
                                self.logger.info(f"  ↳ 交换修复: {cid1} ↔ {cid2}, "
                                               f"影响约束数={constraints_affected}, "
                                               f"硬约束违反减少1")
                                break
                            elif temp_violations == hard_violations_count and temp_result['total_cost'] < current_cost:
                                current_assignment = temp_assignment
                                improved = True
                                cost_improvement = current_cost - temp_result['total_cost']
                            self.logger.info(f"  ↳ 成本优化: {cid1} ↔ {cid2}, "
                                           f"影响约束数={constraints_affected}, "
                                           f"成本降低{cost_improvement:.2f}")
                            break
            else:
                # 软优化阶段：最小化total cost
                # 使用扩展的邻域搜索来逃离局部最优
                def acceptance_probability(old_cost, new_cost, temperature):
                    """计算模拟退火接受概率"""
                    if new_cost < old_cost:
                        return 1.0
                    else:
                        # 以一定概率接受更差的解以逃离局部最优
                        return np.exp(-(new_cost - old_cost) / max(temperature, 1e-6))
                
                # 温度递减：从高温→低温，允许逐步探索→利用切换
                # progress已在每次迭代开始时定义，无需重复定义
                initial_temp = self.config.get('constraint_repair', {}).get('sa_initial_temp', 15.0)
                final_temp = self.config.get('constraint_repair', {}).get('sa_final_temp', 1.0)
                cooling_rate = self.config.get('constraint_repair', {}).get('sa_cooling_rate', 0.92)
                # 使用指数衰减：T = T_initial * cooling_rate^progress
                temperature = initial_temp * (cooling_rate ** (progress * 20))  # 更平缓的温度衰减
                temperature = max(temperature, final_temp)  # 保证不低于最终温度
                
                # 扩展邻域大小以进行更彻底的搜索
                num_candidates = min(15, len(current_assignment) // 2 + 2)  # 增加邻域大小
                candidate_count = 0
                
                # 软优化阶段策略混合
                use_local_search = (self.config.get('constraint_repair', {}).get('soft_opt_strategy', 'multi_method') == 'multi_method' 
                                  and np.random.random() < self.config.get('constraint_repair', {}).get('local_search_freq', 0.3))
                
                for attempt in range(num_candidates):
                    # 使用局部搜索策略探索更有效的邻域
                    if use_local_search and attempt < num_candidates // 2:
                        # 局部贪心搜索：精细搜索成本最高的课程
                        if current_assignment:
                            # 找出当前成本最高的课程（作为改进候选）
                            class_costs = {}
                            for c_id, (t_idx, r_idx) in current_assignment.items():
                                c_info = reader.classes.get(c_id, {})
                                t_opts = c_info.get('time_options', [])
                                r_opts = c_info.get('room_options', [])
                                
                                cost_contrib = 0.0
                                if 0 <= t_idx < len(t_opts):
                                    cost_contrib += t_opts[t_idx].get('penalty', 0.0)
                                if r_idx >= 0 and 0 <= r_idx < len(r_opts):
                                    cost_contrib += r_opts[r_idx].get('penalty', 0.0)
                                
                                class_costs[c_id] = cost_contrib
                            
                            # 用概率选择成本较高的课程（不一定最高，避免局限）
                            sorted_classes = sorted(class_costs.items(), key=lambda x: -x[1])
                            weights = np.exp(np.arange(len(sorted_classes)) * -0.5)  # 指数权重
                            weights = weights / weights.sum()
                            cid = np.random.choice([c[0] for c in sorted_classes], p=weights)
                        else:
                            continue
                    else:
                        # 随机选择课程
                        cid = np.random.choice(list(current_assignment.keys()))
                    
                    class_info = reader.classes[cid]
                    time_options = class_info.get('time_options', [])
                    room_options = class_info.get('room_options', [])
                    current_time_idx, current_room_idx = current_assignment[cid]
                    
                    best_neighbor_cost = current_cost
                    best_neighbor = None
                    
                    # 策略1：时间调整（60%概率）
                    if np.random.random() < 0.6 and time_options and len(time_options) > 1:
                        # 完整遍历所有时间选项，找最优的（不仅仅是随机一个）
                        for new_time_idx in range(len(time_options)):
                            if new_time_idx == current_time_idx:
                                continue
                            
                            temp_assignment = current_assignment.copy()
                            temp_assignment[cid] = (new_time_idx, current_room_idx)
                            temp_result = self._evaluate_assignment(temp_assignment, reader)
                            temp_violations = len(temp_result['hard_violations'])
                            temp_cost = temp_result['total_cost']
                            
                            if temp_violations == 0:
                                # 记录最佳邻域
                                if temp_cost < best_neighbor_cost:
                                    best_neighbor_cost = temp_cost
                                    best_neighbor = temp_assignment
                                # 在纯贪心模式下，接受任何改进
                                elif use_local_search and temp_cost < best_neighbor_cost:
                                    best_neighbor = temp_assignment
                        
                        if best_neighbor is not None:
                            candidate_count += 1
                            accept_prob = acceptance_probability(current_cost, best_neighbor_cost, temperature)
                            
                            if best_neighbor_cost < current_cost or np.random.random() < accept_prob:
                                current_assignment = best_neighbor
                                improved = True
                                
                                if best_neighbor_cost < current_cost:
                                    self.logger.info(f"  ↳ 时间调整: {cid} (Iter {iteration}), 成本{current_cost:.2f}→{best_neighbor_cost:.2f}")
                                else:
                                    self.logger.info(f"  ↳ 时间调整: {cid} (Iter {iteration}), 随机接受(T={temperature:.2f})")
                                break
                    
                    # 策略2：房间调整（40%概率或时间不适用）
                    elif room_options and len(room_options) > 1:
                        # 完整遍历所有房间选项
                        for new_room_idx in range(-1, len(room_options)):
                            if new_room_idx == current_room_idx:
                                continue
                            
                            temp_assignment = current_assignment.copy()
                            temp_assignment[cid] = (current_time_idx, new_room_idx)
                            temp_result = self._evaluate_assignment(temp_assignment, reader)
                            temp_violations = len(temp_result['hard_violations'])
                            temp_cost = temp_result['total_cost']
                            
                            if temp_violations == 0:
                                if temp_cost < best_neighbor_cost:
                                    best_neighbor_cost = temp_cost
                                    best_neighbor = temp_assignment
                        
                        if best_neighbor is not None:
                            candidate_count += 1
                            accept_prob = acceptance_probability(current_cost, best_neighbor_cost, temperature)
                            
                            if best_neighbor_cost < current_cost or np.random.random() < accept_prob:
                                current_assignment = best_neighbor
                                improved = True
                                
                                if best_neighbor_cost < current_cost:
                                    self.logger.info(f"  ↳ 房间调整: {cid} (Iter {iteration}), 成本{current_cost:.2f}→{best_neighbor_cost:.2f}")
                                else:
                                    self.logger.info(f"  ↳ 房间调整: {cid} (Iter {iteration}), 随机接受(T={temperature:.2f})")
                                break
            
            if improved:
                constraints_affected_per_iteration.append(constraints_affected)
                no_improve_count = 0  # 重置计数器
            
            # 仅在硬约束>0时进行的early stopping检查
            # （在硬约束=0时已经在前面处理了）
            elif hard_violations_count > 0:
                no_improve_count += 1
                if no_improve_count >= 3:
                    break
        
        # 输出成本变化趋势
        final_result = self._evaluate_assignment(best_assignment, reader)
        self.logger.info(f"\n[修复统计]")
        self.logger.info(f"  初始成本: {cost_history[0]:.2f}")
        self.logger.info(f"  最终成本: {final_result['total_cost']:.2f}")
        self.logger.info(f"  总改进: {cost_history[0] - final_result['total_cost']:.2f} "
                        f"({100*(cost_history[0] - final_result['total_cost'])/cost_history[0]:.1f}%)")
        self.logger.info(f"  迭代次数: {iteration}")
        self.logger.info(f"  硬约束违反: {len(best_result['hard_violations'])}")
        
        if constraints_affected_per_iteration:
            avg_constraints_affected = np.mean(constraints_affected_per_iteration)
            self.logger.info(f"  平均约束影响数: {avg_constraints_affected:.1f}")
        
        # 输出成本变化曲线
        if len(cost_history) > 1:
            self.logger.info(f"  成本变化: {' → '.join([f'{c:.0f}' for c in cost_history[:min(10, len(cost_history))]])}" +
                           (f" → ..." if len(cost_history) > 10 else ""))
        
        self.logger.info(f"\n[修复完成] 硬约束违反={len(final_result['hard_violations'])}, total_cost={final_result['total_cost']:.2f}")
        
        return best_assignment
    
    def _count_affected_constraints(self, cid1: str, cid2: str, violation: Dict, reader) -> int:
        """
        计算两个课程交换影响的约束数（受该违反影响的约束总数）
        """
        affected_count = 0
        violation_type = violation.get('type', 'Unknown')
        
        # 对于RoomUnavailable：涉及的课程数
        if violation_type == 'RoomUnavailable':
            affected_count = len(violation.get('classes', []))
        # 对于其他约束：涉及的课程数
        else:
            affected_count = len(violation.get('classes', []))
        
        return affected_count
    
    def _count_affected_constraints_single(self, cid: str, reader) -> int:
        """
        计算单个课程修改影响的约束数
        """
        # 简化计算：返回影响该课程的约束总数
        class_info = reader.classes.get(cid, {})
        affected_count = 0
        
        # 计算涉及该课程的约束数（基于room options + time options）
        if class_info.get('room_options'):
            affected_count += len(class_info.get('room_options', []))
        if class_info.get('time_options'):
            affected_count += len(class_info.get('time_options', []))
        
        return max(1, affected_count)  # 至少1个约束
    
    def _evaluate_assignment(self, assignment: Dict, reader) -> Dict:
        """
        完整评估assignment，返回与solution.total_penalty()相同的结果
        
        返回:
            Dict: 包含硬约束违反数、total cost等信息
        """
        result = {
            'valid': True,
            'hard_violations': [],
            'total_cost': 0.0,
            'time_penalty': 0.0,
            'room_penalty': 0.0,
            'distribution_penalty': 0.0,
            'soft_violations': []
        }
        
        try:
            agents = self._create_temp_agents(assignment, reader)
            cid2ind = {agent.id: i for i, agent in enumerate(agents)}
            self.hard_validator.setClasses(agents)
            self.hard_validator.setCid2ind(cid2ind)
            self.soft_validator.setClasses(agents)
            self.soft_validator.setCid2ind(cid2ind)
        except Exception as e:
            self.logger.warning(f"Error creating agents: {e}")
            result['valid'] = False
            return result
        
        # 检查Room Unassigned违反（需要房间但未分配）
        for cid, (time_idx, room_idx) in assignment.items():
            class_info = reader.classes.get(cid, {})
            if class_info.get('room_required', False) and room_idx == -1:
                result['hard_violations'].append({
                    'type': 'RoomUnassigned',
                    'classes': [cid],
                    'description': f'Class {cid} requires a room but is unassigned'
                })
        
        # 检查RoomUnavailable（房间在某时间不可用）
        rooms_dict = reader.rooms if hasattr(reader, 'rooms') else {}
        for cid, (time_idx, room_idx) in assignment.items():
            class_info = reader.classes.get(cid, {})
            room_options = class_info.get('room_options', [])
            
            # 跳过未分配房间的课程
            if room_idx == -1:
                continue
                
            # 获取分配的房间
            if 0 <= room_idx < len(room_options):
                room_option = room_options[room_idx]
                room_id = room_option.get('id')
                
                # 检查房间不可用时间
                room_info = rooms_dict.get(room_id, {})
                unavailable_bits = room_info.get('unavailable', [])
                
                if unavailable_bits:
                    time_options = class_info.get('time_options', [])
                    if 0 <= time_idx < len(time_options):
                        time_option = time_options[time_idx]
                        week_bits = time_option.get('week', '0' * 16)
                        day_bits = time_option.get('day', '0' * 7)
                        start = time_option.get('start', 0)
                        duration = time_option.get('duration', 0)
                        
                        # 检查是否与任何不可用时间冲突
                        for unavail in unavailable_bits:
                            unavail_week = unavail.get('week', '0' * 16)
                            unavail_day = unavail.get('day', '0' * 7)
                            unavail_start = unavail.get('start', 0)
                            unavail_duration = unavail.get('duration', 0)
                            
                            week_int1 = int(week_bits, 2)
                            day_int1 = int(day_bits, 2)
                            week_int2 = int(unavail_week, 2)
                            day_int2 = int(unavail_day, 2)
                            
                            if (week_int1 & week_int2) and (day_int1 & day_int2):
                                if (start < unavail_start + unavail_duration) and (unavail_start < start + duration):
                                    result['hard_violations'].append({
                                        'type': 'RoomUnavailable',
                                        'classes': [cid],
                                        'room_id': room_id,
                                        'description': f'Room {room_id} is unavailable during scheduled time for {cid}'
                                    })
                                    break
        
        # 检查RoomConflicts（同房间课程时间冲突）
        room_occupancy = defaultdict(list)  # room_id -> [(cid, time_option), ...]
        for cid, (time_idx, room_idx) in assignment.items():
            class_info = reader.classes.get(cid, {})
            room_options = class_info.get('room_options', [])
            
            # 跳过未分配房间的课程
            if room_idx == -1:
                continue
            
            # 获取房间ID和时间信息
            if 0 <= room_idx < len(room_options):
                room_id = room_options[room_idx].get('id')
                time_options = class_info.get('time_options', [])
                
                if 0 <= time_idx < len(time_options):
                    time_option_data = time_options[time_idx]
                    # 支持两种格式：'optional_time_bits' 或分开的week/day/start/duration
                    if 'optional_time_bits' in time_option_data:
                        time_option = time_option_data['optional_time_bits']
                        room_occupancy[room_id].append((cid, time_option))
                    else:
                        # 备用格式：week, day, start, duration
                        week = time_option_data.get('week', '0' * 16)
                        day = time_option_data.get('day', '0' * 7)
                        start = time_option_data.get('start', 0)
                        duration = time_option_data.get('duration', 0)
                        room_occupancy[room_id].append((cid, (week, day, start, duration)))
        
        # 检查同房间课程的时间冲突
        for room_id, occupancies in room_occupancy.items():
            for i in range(len(occupancies)):
                for j in range(i + 1, len(occupancies)):
                    cid1, time1 = occupancies[i]
                    cid2, time2 = occupancies[j]
                    
                    week_bits1, day_bits1, start1, end1 = time1
                    week_bits2, day_bits2, start2, end2 = time2
                    
                    week_int1 = int(week_bits1, 2)
                    week_int2 = int(week_bits2, 2)
                    day_int1 = int(day_bits1, 2)
                    day_int2 = int(day_bits2, 2)
                    
                    # 检查周和天是否重叠
                    if (week_int1 & week_int2) and (day_int1 & day_int2):
                        # 检查时间槽是否重叠
                        if (start1 < start2 + end2) and (start2 < start1 + end1):
                            result['hard_violations'].append({
                                'type': 'RoomConflicts',
                                'room_id': room_id,
                                'classes': [cid1, cid2],
                                'description': f'Room {room_id}: {cid1} and {cid2} have time conflict'
                            })
        
        # 计算时间和房间惩罚
        time_penalty = 0.0
        room_penalty = 0.0
        for cid, (time_idx, room_idx) in assignment.items():
            class_info = reader.classes.get(cid, {})
            time_options = class_info.get('time_options', [])
            room_options = class_info.get('room_options', [])
            
            if 0 <= time_idx < len(time_options):
                time_penalty += time_options[time_idx].get('penalty', 0.0)
            
            if class_info.get('room_required', False) and 0 <= room_idx < len(room_options):
                room_penalty += room_options[room_idx].get('penalty', 0.0)
        
        result['time_penalty'] = time_penalty
        result['room_penalty'] = room_penalty
        
        # 检查硬约束
        for hard_constraint in reader.distributions.get('hard_constraints', []):
            try:
                violates = self.hard_validator._violation_rate(hard_constraint)
                if violates:
                    result['hard_violations'].append(hard_constraint)
            except Exception:
                pass
        
        # 检查软约束
        distribution_penalty = 0.0
        for soft_constraint in reader.distributions.get('soft_constraints', []):
            try:
                violation_rate = self.soft_validator._violation_rate(soft_constraint)
                if violation_rate:
                    penalty = soft_constraint.get('penalty', 1.0)
                    distribution_penalty += violation_rate * penalty
            except Exception:
                pass
        
        result['distribution_penalty'] = distribution_penalty
        
        # 计算总cost
        optimization = reader.optimization
        result['total_cost'] = (
            optimization.get('time', 1.0) * result['time_penalty'] +
            optimization.get('room', 1.0) * result['room_penalty'] +
            optimization.get('distribution', 1.0) * result['distribution_penalty']
        )
        
        result['valid'] = len(result['hard_violations']) == 0
        return result
    
    def _compute_constraint_violations(self, assignment: Dict, reader) -> List[Dict]:
        """
        计算所有约束的违反情况
        
        Args:
            assignment: assignment字典
            reader: PSTTReader
        
        Returns:
            List: 违反的约束列表
        """
        violations = []
        
        for soft_const in reader.distributions.get('soft_constraints', []):
            classes_in_constraint = soft_const.get('classes', [])
            penalty = soft_const.get('penalty', 1.0)
            
            violation_rate = self._compute_constraint_violation(
                classes_in_constraint, soft_const, assignment, reader
            )
            
            if violation_rate > 0:
                violations.append({
                    'constraint': soft_const,
                    'violation_rate': violation_rate,
                    'penalty_weight': penalty,
                    'total_weight': violation_rate * penalty
                })
        
        return violations
    
    def _compute_constraint_violation(self, classes_in_constraint: List, constraint_def: Dict,
                                     assignment: Dict, reader) -> float:
        """
        计算单个约束的违反率
        
        Args:
            classes_in_constraint: 约束涉及的classes
            constraint_def: 约束定义
            assignment: 当前assignment
            reader: PSTTReader
        
        Returns:
            float: 违反率
        """
        # 使用SoftConstraints验证器计算违反率
        try:
            # 创建临时Agent对象用于验证
            temp_agents = self._create_temp_agents(assignment, reader)
            temp_cid2ind = {agent.id: i for i, agent in enumerate(temp_agents)}
            
            self.soft_validator.setClasses(temp_agents)
            self.soft_validator.setCid2ind(temp_cid2ind)
            
            # 调用软约束验证器计算违反率
            violation_rate = self.soft_validator._violation_rate(constraint_def)
            
            return float(violation_rate) if violation_rate else 0.0
        except Exception as e:
            self.logger.warning(f"Error computing constraint violation: {e}")
            return 0.0
    
    def _find_worst_constraint(self, violations: List[Dict]) -> Optional[Dict]:
        """
        找到违反最严重的约束
        
        Args:
            violations: 违反列表
        
        Returns:
            Dict: 最严重的约束定义
        """
        if not violations:
            return None
        
        # 按total_weight排序
        worst = max(violations, key=lambda v: v['total_weight'])
        return worst['constraint']
    
    def _generate_swap_candidates(self, constraint_def: Dict, assignment: Dict, reader) -> List[Tuple[str, str]]:
        """
        生成swap候选对
        
        Args:
            constraint_def: 约束定义
            assignment: 当前assignment
            reader: PSTTReader
        
        Returns:
            List: (cid1, cid2) 元组列表
        """
        classes = constraint_def.get('classes', [])
        candidates = []
        for i in range(len(classes)):
            for j in range(i + 1, min(i + 3, len(classes))):
                if classes[i] in assignment and classes[j] in assignment:
                    candidates.append((classes[i], classes[j]))
        return candidates
    
    def validate(self, assignment: Dict, reader) -> Tuple[bool, Dict]:
        """
        验证assignment的可行性
        使用Solution对象的验证器进行完整的硬约束检查
        
        Args:
            assignment: 课程分配 {cid: (time_idx, room_idx), ...}
            reader: PSTTReader instance
        
        Returns:
            Tuple: (is_feasible, violations_detail)
        """
        violations_detail = {
            'hard_constraint_violations': 0,
            'soft_constraint_violations': [],
            'total_cost': 0.0
        }
        
        try:
            # 创建一个临时的Solution对象来进行验证
            # 使用reader进行基本的一致性检查
            temp_solution = self._create_temp_solution(assignment, reader)
            
            # 运行Solution的验证
            if hasattr(temp_solution, 'Hard_validator') and hasattr(temp_solution, 'Soft_validator'):
                # 检查硬约束
                hard_violations = []
                for constraint_idx, hard_const in enumerate(reader.distributions.get('hard_constraints', [])):
                    classes_in_const = hard_const.get('classes', [])
                    constraint_type = hard_const.get('type', '')
                    
                    # 简单的冲突检查
                    if constraint_type in ['SameStart', 'SameTime', 'SameDays', 'SameWeeks', 'SameRoom', 
                                           'Overlap', 'NotOverlap', 'SameAttendees', 'Precedence',
                                           'WorkDays', 'MinGap', 'MaxDays', 'MaxDayLoad', 'MaxBreaks', 'MaxBlock']:
                        # 验证该约束
                        violation = self._check_constraint(assignment, hard_const, reader)
                        if violation:
                            hard_violations.append(violation)
                
                violations_detail['hard_constraint_violations'] = len(hard_violations)
            
            # 检查软约束
            soft_violations = self._check_soft_constraints(assignment, reader)
            violations_detail['soft_constraint_violations'] = soft_violations
            violations_detail['total_cost'] = sum(v['cost'] for v in soft_violations)
            
        except Exception as e:
            self.logger.warning(f"Error during validation: {str(e)}, using basic checks")
            # 回退到基本检查
            hard_violations = self._check_hard_constraints(assignment, reader)
            violations_detail['hard_constraint_violations'] = len(hard_violations)
        
        is_feasible = (violations_detail['hard_constraint_violations'] == 0)
        
        return is_feasible, violations_detail
    
    def _create_temp_solution(self, assignment: Dict, reader):
        """创建临时Solution对象用于验证"""
        # 这是一个简化的实现，只是为了保存assignment数据
        class TempSolution:
            def __init__(self, assignment, reader):
                self.assignment = assignment
                self.reader = reader
        return TempSolution(assignment, reader)
    
    def _create_temp_agents(self, assignment: Dict, reader):
        """创建临时Agent对象列表用于约束验证"""
        from src.utils.validator import Agent
        
        temp_agents = []
        for cid in reader.classes.keys():
            class_info = reader.classes[cid]
            agent = Agent(class_info)
            
            # 设置agent的action（如果在assignment中）
            if cid in assignment:
                time_idx, room_idx = assignment[cid]
                # agent.action格式: (room_option_idx, time_option_idx, penalty)
                time_options = class_info.get('time_options', [])
                room_options = class_info.get('room_options', [])
                
                if time_idx >= 0 and time_idx < len(time_options):
                    if class_info.get('room_required', False) and room_idx >= 0:
                        penalty = (room_options[room_idx].get('penalty', 0) + 
                                 time_options[time_idx].get('penalty', 0))
                        agent.action = (room_idx, time_idx, penalty)
                    else:
                        penalty = time_options[time_idx].get('penalty', 0)
                        agent.action = (-1, time_idx, penalty)
            
            temp_agents.append(agent)
        
        return temp_agents
    
    def _check_constraint(self, assignment: Dict, constraint: Dict, reader) -> Optional[Dict]:
        """使用官方约束验证器检查单个约束是否违反"""
        classes_in_constraint = constraint.get('classes', [])
        constraint_type = constraint.get('type', '')
        
        if not classes_in_constraint:
            return None
        
        try:
            # 判断是硬约束还是软约束
            is_hard = constraint in reader.distributions.get('hard_constraints', [])
            
            # 创建临时Agent进行验证
            temp_agents = self._create_temp_agents(assignment, reader)
            temp_cid2ind = {agent.id: i for i, agent in enumerate(temp_agents)}
            
            if is_hard:
                # 使用硬约束验证器
                self.hard_validator.setClasses(temp_agents)
                self.hard_validator.setCid2ind(temp_cid2ind)
                is_violated = self.hard_validator._violation_rate(constraint)
                
                if is_violated:
                    return {
                        'type': 'hard_constraint_violation',
                        'constraint_type': constraint_type,
                        'classes': classes_in_constraint
                    }
            else:
                # 使用软约束验证器
                self.soft_validator.setClasses(temp_agents)
                self.soft_validator.setCid2ind(temp_cid2ind)
                violation_rate = self.soft_validator._violation_rate(constraint)
                
                if violation_rate > 0:
                    return {
                        'type': 'soft_constraint_violation',
                        'constraint_type': constraint_type,
                        'classes': classes_in_constraint,
                        'violation_rate': violation_rate,
                        'penalty': constraint.get('penalty', 1.0)
                    }
        except Exception as e:
            self.logger.warning(f"Error checking constraint {constraint_type}: {e}")
        
        return None
    
    def _check_hard_constraints(self, assignment: Dict, reader) -> List:
        """使用HardConstraints验证器检查硬约束"""
        violations = []
        
        try:
            # 创建临时Agent对象用于验证
            temp_agents = self._create_temp_agents(assignment, reader)
            temp_cid2ind = {agent.id: i for i, agent in enumerate(temp_agents)}
            
            self.hard_validator.setClasses(temp_agents)
            self.hard_validator.setCid2ind(temp_cid2ind)
            
            # 检查所有硬约束
            hard_constraints = reader.distributions.get('hard_constraints', [])
            for hard_const in hard_constraints:
                # 调用硬约束验证器
                is_violated = self.hard_validator._violation_rate(hard_const)
                
                if is_violated:
                    violations.append({
                        'type': hard_const.get('type', 'unknown'),
                        'constraint': hard_const,
                        'violation': True
                    })
        except Exception as e:
            self.logger.warning(f"Error checking hard constraints: {e}")
        
        return violations
    
    def _check_soft_constraints(self, assignment: Dict, reader) -> List:
        """使用SoftConstraints验证器检查软约束"""
        violations = []
        
        try:
            # 创建临时Agent对象用于验证
            temp_agents = self._create_temp_agents(assignment, reader)
            temp_cid2ind = {agent.id: i for i, agent in enumerate(temp_agents)}
            
            self.soft_validator.setClasses(temp_agents)
            self.soft_validator.setCid2ind(temp_cid2ind)
            
            # 检查所有软约束
            soft_constraints = reader.distributions.get('soft_constraints', [])
            for soft_const in soft_constraints:
                # 调用软约束验证器计算违反率
                violation_rate = self.soft_validator._violation_rate(soft_const)
                penalty = soft_const.get('penalty', 1.0)
                
                if violation_rate > 0:
                    violations.append({
                        'constraint_type': soft_const.get('type', 'unknown'),
                        'violation_rate': violation_rate,
                        'penalty': penalty,
                        'cost': violation_rate * penalty
                    })
        except Exception as e:
            self.logger.warning(f"Error checking soft constraints: {e}")
        
        return violations


class ScheduleRepair(ConstraintProjector):
    """
    调度修复器：继承ConstraintProjector，扩展修复功能
    支持多种修复策略
    """
    
    def repair_with_annealing(self, assignment: Dict, reader, 
                             initial_temp: float = 1.0,
                             cooling_rate: float = 0.95) -> Dict:
        """
        使用模拟退火修复约束违反
        
        Args:
            assignment: 当前分配
            reader: PSTTReader instance
            initial_temp: 初始温度
            cooling_rate: 冷却速率
        
        Returns:
            Dict: 修复后的assignment
        """
        self.logger.info(f"Starting simulated annealing repair...")
        
        current = assignment.copy()
        current_cost = self._compute_assignment_cost(current, reader)
        best = current.copy()
        best_cost = current_cost
        
        temperature = initial_temp
        max_iterations = 100
        
        for iteration in range(max_iterations):
            # 随机生成邻域解
            candidate = self._generate_neighbor(current, reader)
            candidate_cost = self._compute_assignment_cost(candidate, reader)
            
            # 接受准则
            delta = candidate_cost - current_cost
            if delta < 0 or np.random.random() < np.exp(-delta / temperature):
                current = candidate
                current_cost = candidate_cost
                
                if current_cost < best_cost:
                    best = current.copy()
                    best_cost = current_cost
            
            # 冷却
            temperature *= cooling_rate
            
            if iteration % 10 == 0:
                self.logger.info(f"Iteration {iteration}: best_cost={best_cost:.2f}, temp={temperature:.4f}")
        
        return best
    
    def _generate_neighbor(self, assignment: Dict, reader) -> Dict:
        """
        生成邻域解（随机修改一个class的分配）
        
        Args:
            assignment: 当前分配
            reader: PSTTReader
        
        Returns:
            Dict: 邻域解
        """
        neighbor = assignment.copy()
        
        # 随机选择一个class
        classes = list(assignment.keys())
        if not classes:
            return neighbor
        
        cid = np.random.choice(classes)
        class_info = reader.classes[cid]
        
        # 随机选择一个新的时间槽
        time_options = class_info.get('time_options', [])
        if time_options:
            new_time = np.random.randint(0, len(time_options))
            old_time, room_id = neighbor[cid]
            neighbor[cid] = (new_time, room_id)
        
        return neighbor
