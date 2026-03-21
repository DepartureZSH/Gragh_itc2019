"""
方案I：约束冲突图 + GNN学习
Solution分析器 - 从已有solutions中提取先验知识
"""

import os
import numpy as np
from typing import List, Dict
from collections import defaultdict
import logging
from src.utils.validator import solution as Solution
from src.graph_learning.common.base_interfaces import SolutionAnalyzer


class ConstraintViolationAnalyzer(SolutionAnalyzer):
    """
    分析solutions中的约束违反情况
    构建约束冲突矩阵用于图构建
    """
    
    def __init__(self, reader, logger=None):
        """
        Args:
            reader: PSTTReader instance
            logger: logging.Logger instance
        """
        self.reader = reader
        self.logger = logger or logging.getLogger(__name__)
        self.solutions = []
        self.violation_statistics = {}
        self.prior_knowledge = {}
    
    def load_solutions(self, solutions_path: str) -> List:
        """
        加载目录中的所有solution文件
        
        Args:
            solutions_path: solution文件目录
        
        Returns:
            List: 加载的solution对象
        """
        if not os.path.isdir(solutions_path):
            self.logger.warning(f"Solution path not found: {solutions_path}")
            return []
        
        solutions = []
        solution_files = [f for f in os.listdir(solutions_path) if f.endswith('.xml')]
        
        self.logger.info(f"Loading {len(solution_files)} solutions from {solutions_path}")
        
        for idx, filename in enumerate(sorted(solution_files)):
            try:
                solu_path = os.path.join(solutions_path, filename)
                solu = Solution(self.reader, solu_path)
                solutions.append({
                    'filename': filename,
                    'solution': solu,
                    'path': solu_path
                })
                
                if (idx + 1) % 10 == 0:
                    self.logger.info(f"Loaded {idx + 1}/{len(solution_files)} solutions")
            
            except Exception as e:
                self.logger.error(f"Failed to load {filename}: {str(e)}")
                continue
        
        self.solutions = solutions
        self.logger.info(f"Successfully loaded {len(solutions)} solutions")
        return solutions
    
    def compute_statistics(self, solutions: List = None) -> Dict:
        """
        计算solutions的统计信息
        
        Args:
            solutions: solution列表（如果为None，使用已加载的）
        
        Returns:
            Dict: 统计信息
        """
        if solutions is None:
            solutions = self.solutions
        
        if not solutions:
            self.logger.warning("No solutions to analyze")
            return {}
        
        statistics = {
            'total_solutions': len(solutions),
            'cost_distribution': [],
            'constraint_type_violations': defaultdict(list),
            'soft_constraint_stats': {}
        }
        
        self.logger.info("Computing statistics...")
        
        for sol_data in solutions:
            try:
                solu = sol_data['solution']
                # 获取总成本
                total_cost = solu.total_penalty()['Total_cost']
                statistics['cost_distribution'].append(total_cost)
                
                # 对每个soft constraint计算违反情况
                for soft_const in self.reader.distributions['soft_constraints']:
                    const_type = soft_const['type']
                    
                    # 计算该约束的违反率
                    violation = self._compute_constraint_violation(solu, soft_const)
                    statistics['constraint_type_violations'][const_type].append({
                        'violation_ratio': violation,
                        'penalty': soft_const['penalty']
                    })
            
            except Exception as e:
                self.logger.warning(f"Error analyzing solution: {str(e)}")
                continue
        
        # 聚合统计
        for const_type, violations in statistics['constraint_type_violations'].items():
            violation_ratios = [v['violation_ratio'] for v in violations]
            statistics['soft_constraint_stats'][const_type] = {
                'avg_violation_ratio': float(np.mean(violation_ratios)),
                'std_violation_ratio': float(np.std(violation_ratios)),
                'min_violation_ratio': float(np.min(violation_ratios)),
                'max_violation_ratio': float(np.max(violation_ratios)),
                'affected_solutions': sum(1 for v in violation_ratios if v > 0)
            }
        
        # 成本分布统计
        if statistics['cost_distribution']:
            statistics['cost_stats'] = {
                'mean': float(np.mean(statistics['cost_distribution'])),
                'std': float(np.std(statistics['cost_distribution'])),
                'min': float(np.min(statistics['cost_distribution'])),
                'max': float(np.max(statistics['cost_distribution'])),
                'median': float(np.median(statistics['cost_distribution']))
            }
        
        self.violation_statistics = statistics
        return statistics
    
    def extract_prior_knowledge(self, solutions: List = None) -> Dict:
        """
        从solutions中提取先验知识
        主要是约束冲突矩阵
        
        Args:
            solutions: solution列表（如果为None，使用已加载的）
        
        Returns:
            Dict: 先验知识
                - violation_matrix: class pairs间的约束冲突权重
                - class_constraint_association: 每个class关联的约束
                - hard_constraint_feasibility: hard constraint的可行性率
        """
        if solutions is None:
            solutions = self.solutions
        
        if not solutions:
            self.logger.warning("No solutions to extract prior from")
            return {}
        
        self.logger.info("Extracting prior knowledge from solutions...")
        
        # 初始化约束冲突矩阵
        num_classes = len(self.reader.classes)
        violation_matrix = {}
        
        # 每个class关联的约束及其违反情况
        class_constraint_association = defaultdict(lambda: defaultdict(float))
        
        # 遍历所有solutions
        for sol_idx, sol_data in enumerate(solutions):
            try:
                solu = sol_data['solution']
                
                # 对每个soft constraint
                for soft_const in self.reader.distributions['soft_constraints']:
                    const_type = soft_const['type']
                    classes_in_constraint = soft_const['classes']
                    
                    # 计算违反度
                    violation_rate = self._compute_constraint_violation(solu, soft_const)
                    
                    if violation_rate > 0:
                        # 将违反度分配给所有class对
                        weighted_violation = violation_rate * soft_const['penalty']
                        
                        # 更新class pair的冲突权重
                        for i, cid1 in enumerate(classes_in_constraint):
                            for cid2 in classes_in_constraint[i+1:]:
                                pair_key = (min(cid1, cid2), max(cid1, cid2))
                                
                                # 权重分配：均匀分配到所有pairs
                                weight_per_pair = weighted_violation / max(1, len(classes_in_constraint) * (len(classes_in_constraint) - 1) / 2)
                                
                                violation_matrix[pair_key] = \
                                    violation_matrix.get(pair_key, 0) + weight_per_pair
                                
                                # 更新class与约束的关联
                                class_constraint_association[cid1][const_type] += weight_per_pair
                                class_constraint_association[cid2][const_type] += weight_per_pair
            
            except Exception as e:
                self.logger.warning(f"Error extracting prior from solution {sol_idx}: {str(e)}")
                continue
        
        # 平均化权重（考虑solutions数量）
        num_solutions = len(solutions)
        for key in violation_matrix:
            violation_matrix[key] /= num_solutions
        
        self.prior_knowledge = {
            'violation_matrix': violation_matrix,
            'class_constraint_association': dict(class_constraint_association),
            'num_solutions_used': num_solutions,
            'total_class_pairs_with_conflicts': len(violation_matrix),
            'avg_conflict_strength': float(np.mean(list(violation_matrix.values()))) if violation_matrix else 0.0
        }
        
        self.logger.info(f"Extracted prior knowledge: {len(violation_matrix)} class pairs with constraints")
        
        return self.prior_knowledge
    
    def _compute_constraint_violation(self, solution, soft_constraint) -> float:
        """
        计算单个soft constraint在给定solution中的违反率
        
        Args:
            solution: Solution对象
            soft_constraint: soft constraint定义
        
        Returns:
            float: 违反率 [0, 1]
        """
        try:
            # 使用solution内置的验证器
            violation = solution.Soft_validator._violation_rate(soft_constraint)
            return float(violation)
        except:
            return 0.0
    
    def get_tight_constraints(self, threshold: float = 0.5) -> Dict:
        """
        识别紧约束（在多数solutions中被违反很多）
        
        Args:
            threshold: 违反率阈值
        
        Returns:
            Dict: 紧约束列表
        """
        if not self.violation_statistics:
            return {}
        
        tight_constraints = {}
        for const_type, stats in self.violation_statistics['soft_constraint_stats'].items():
            if stats['avg_violation_ratio'] >= threshold:
                tight_constraints[const_type] = stats
        
        return tight_constraints
    
    def export_prior_knowledge(self, export_path: str):
        """
        导出先验知识为JSON格式
        
        Args:
            export_path: 导出文件路径
        """
        import json
        import copy
        
        if not self.prior_knowledge:
            self.logger.warning("No prior knowledge to export")
            return
        
        # 深拷贝以避免修改原始数据
        export_data = {
            'prior_knowledge': copy.deepcopy(self.prior_knowledge),
            'statistics': self.violation_statistics
        }
        
        # 将violation_matrix转换为JSON可序列化格式
        violation_matrix_list = []
        for (cid1, cid2), weight in self.prior_knowledge['violation_matrix'].items():
            violation_matrix_list.append({
                'class_pair': [str(cid1), str(cid2)],
                'weight': float(weight)
            })
        
        export_data['prior_knowledge']['violation_matrix'] = violation_matrix_list
        
        with open(export_path, 'w') as f:
            json.dump(export_data, f, indent=2)
        
        self.logger.info(f"Prior knowledge exported to {export_path}")
