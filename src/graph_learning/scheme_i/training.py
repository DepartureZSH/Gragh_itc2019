"""
方案I：约束冲突图 + GNN学习
训练循环模块
"""

import os
import torch
import torch.nn as nn
import torch.optim as optim
from torch.optim.lr_scheduler import CosineAnnealingLR, StepLR, ExponentialLR
from torch_geometric.data import Data
import logging
import numpy as np
from typing import Dict, Tuple, Optional, List
from collections import defaultdict
import json
from pathlib import Path

from src.graph_learning.scheme_i.gnn_models import ConstraintConflictGNN, MultiObjectiveLoss


class SchemeITrainer:
    """
    方案I的训练器类
    管理模型训练、验证、评估的完整流程
    """
    
    def __init__(self, config: Dict, reader, logger=None):
        """
        Args:
            config: 方案I配置字典
            reader: PSTTReader instance
            logger: logging.Logger
        """
        self.config = config
        self.reader = reader
        self.logger = logger or logging.getLogger(__name__)
        
        # 设备设置
        device_cfg = config['device']
        if device_cfg['type'] == 'cuda' and torch.cuda.is_available():
            self.device = torch.device(f"cuda:{device_cfg['gpu_id']}")
            self.logger.info(f"Using GPU: {device_cfg['gpu_id']}")
        else:
            self.device = torch.device('cpu')
            self.logger.info("Using CPU")
        
        # 创建输出目录
        self._create_output_dirs()
        
        # 初始化训练状态
        self.train_history = defaultdict(list)
        self.val_history = defaultdict(list)
        self.best_val_loss = float('inf')
        self.patience_counter = 0
        self.current_epoch = 0
        
        self.logger.info("SchemeITrainer initialized")
    
    def _create_output_dirs(self):
        """创建输出目录"""
        io_cfg = self.config['io']
        for dir_path in [io_cfg['checkpoint_dir'], io_cfg['log_dir']]:
            os.makedirs(dir_path, exist_ok=True)
    
    def build_model(self, num_time_slots: Optional[int] = None, 
                   num_rooms: Optional[int] = None) -> ConstraintConflictGNN:
        """
        构建GNN模型
        
        说明：
        - num_time_slots 现在表示时间选项的平均数量（而非nrDays*slotsPerDay）
        - 这是因为每个class有自己的time_options列表
        - 我们用平均值作为模型输出维度
        
        Args:
            num_time_slots: 时间选项数量（如果为None，计算平均）
            num_rooms: 房间选项数量（如果为None，计算平均）
        
        Returns:
            ConstraintConflictGNN: 构建的模型
        """
        # 推断时间选项和房间选项数量
        if num_time_slots is None:
            # 计算每个class的time_options平均数量
            time_option_counts = [len(self.reader.classes[cid]['time_options']) 
                                 for cid in self.reader.classes.keys()]
            num_time_slots = int(np.mean(time_option_counts)) if time_option_counts else 10
            self.logger.info(f"Computed avg time_options: {num_time_slots} "
                           f"(min={min(time_option_counts)}, max={max(time_option_counts)})")
        
        if num_rooms is None:
            # 计算每个class的room_options平均数量
            room_option_counts = [len(self.reader.classes[cid]['room_options']) 
                                 for cid in self.reader.classes.keys()]
            num_rooms = int(np.mean(room_option_counts)) if room_option_counts else 5
            self.logger.info(f"Computed avg room_options: {num_rooms} "
                           f"(min={min(room_option_counts)}, max={max(room_option_counts)})")
        
        # 更新配置
        self.config['prediction_head']['num_time_slots'] = num_time_slots
        self.config['prediction_head']['num_rooms'] = num_rooms
        
        # 构建模型
        model = ConstraintConflictGNN(
            config=self.config,
            num_time_slots=num_time_slots,
            num_rooms=num_rooms,
            logger=self.logger
        )
        
        model = model.to(self.device)
        
        total_params = model.get_model_size()
        self.logger.info(f"Model created with {total_params:,} parameters")
        
        return model
    
    def prepare_data(self, graph_data: Data, solutions_list: List = None,
                    train_ratio: float = 0.7, val_ratio: float = 0.15) -> Tuple[Data, Data, Data]:
        """
        准备训练数据
        
        Args:
            graph_data: 约束冲突图数据
            solutions_list: solution对象列表（用于提取ground truth）
            train_ratio: 训练集比例
            val_ratio: 验证集比例
        
        Returns:
            (train_data, val_data, test_data)
        """
        self.logger.info("Preparing training data...")
        
        # 对节点进行train/val/test划分
        num_nodes = graph_data.num_nodes
        indices = np.arange(num_nodes)
        np.random.seed(self.config['training']['seed'])
        np.random.shuffle(indices)
        
        train_size = int(num_nodes * train_ratio)
        val_size = int(num_nodes * val_ratio)
        
        train_idx = indices[:train_size]
        val_idx = indices[train_size:train_size + val_size]
        test_idx = indices[train_size + val_size:]
        
        # 为节点添加train/val/test掩码
        train_mask = torch.zeros(num_nodes, dtype=torch.bool)
        val_mask = torch.zeros(num_nodes, dtype=torch.bool)
        test_mask = torch.zeros(num_nodes, dtype=torch.bool)
        
        train_mask[train_idx] = True
        val_mask[val_idx] = True
        test_mask[test_idx] = True
        
        graph_data.train_mask = train_mask
        graph_data.val_mask = val_mask
        graph_data.test_mask = test_mask
        
        # 如果有solutions，提取ground truth labels
        if solutions_list is not None:
            self._extract_ground_truth(graph_data, solutions_list)
        
        self.logger.info(f"Data split: train={len(train_idx)}, val={len(val_idx)}, test={len(test_idx)}")
        
        # 返回相同的data对象和掩码（PyTorch Geometric训练通常这样做）
        return graph_data
    
    def _extract_ground_truth(self, graph_data: Data, solutions_list: List):
        """
        从solutions中提取ground truth labels
        
        关键理解：
        - 时间由(weeks_bits, days_bits, start, length)组成，而不是单个全局槽号
        - 每个class有自己的time_options列表和room_options列表
        - 标签应该是该class在对应option列表中的选项索引
        
        Args:
            graph_data: 图数据
            solutions_list: solution列表（每个元素可能是dict或Solution对象）
        """
        # 获取类ID到索引的映射
        class_ids = graph_data.class_ids if hasattr(graph_data, 'class_ids') else list(self.reader.classes.keys())
        class_to_idx = {cid: idx for idx, cid in enumerate(class_ids)}
        
        num_nodes = graph_data.num_nodes
        
        # 初始化标签
        # 时间选项标签：存储该class选择的time_option索引
        # 由于不同class有不同数量的选项，我们存储一个通用的表示
        time_option_labels = torch.zeros(num_nodes, dtype=torch.long)  # 选择的option索引
        room_option_labels = torch.zeros(num_nodes, dtype=torch.long)  # 选择的room索引
        feasibility_labels = torch.ones(num_nodes, dtype=torch.float32)  # 可行性分数
        
        # 计算平均option数量（用于模型输出维度）
        time_option_counts = []
        room_option_counts = []
        for cid in self.reader.classes.keys():
            time_option_counts.append(len(self.reader.classes[cid]['time_options']))
            room_option_counts.append(len(self.reader.classes[cid]['room_options']))
        
        avg_time_options = int(np.mean(time_option_counts)) if time_option_counts else 1
        avg_room_options = int(np.mean(room_option_counts)) if room_option_counts else 1
        
        self.logger.info(f"Time options: min={min(time_option_counts)}, max={max(time_option_counts)}, avg={avg_time_options}")
        self.logger.info(f"Room options: min={min(room_option_counts)}, max={max(room_option_counts)}, avg={avg_room_options}")
        
        # 从第一个solution提取标签
        if solutions_list:
            # 处理数据格式：可能是dict或直接是solution对象
            sol_item = solutions_list[0]
            if isinstance(sol_item, dict):
                solu = sol_item.get('solution', sol_item)
            else:
                solu = sol_item
            
            # 遍历agents（classes）
            for agent in solu.agents:
                cid = agent.id
                if cid not in class_to_idx:
                    continue
                
                node_idx = class_to_idx[cid]
                
                # 提取时间和房间分配
                if agent.action:
                    # action format: (room_option_idx, time_option_idx, penalty)
                    room_opt_idx, time_opt_idx, penalty = agent.action
                    
                    # 时间分配标签：保存选择的option索引
                    if 0 <= time_opt_idx < len(agent.time_options):
                        time_option_labels[node_idx] = time_opt_idx
                    
                    # 房间分配标签：保存选择的room索引（如果需要房间）
                    if agent.room_required and 0 <= room_opt_idx < len(agent.room_options):
                        room_option_labels[node_idx] = room_opt_idx
                    
                    # 可行性标签：这里简化为1.0（assignment完成）或0.0（无分配）
                    feasibility_labels[node_idx] = 1.0
                else:
                    feasibility_labels[node_idx] = 0.0  # 未分配
        
        # 存储标签到graph_data
        graph_data.time_option_labels = time_option_labels.to(self.device)
        graph_data.room_option_labels = room_option_labels.to(self.device)
        graph_data.feasibility_labels = feasibility_labels.view(-1, 1).to(self.device)
        
        # 存储统计信息
        graph_data.avg_time_options = avg_time_options
        graph_data.avg_room_options = avg_room_options
        
        # 更新配置中的prediction head维度
        self.config['prediction_head']['num_time_slots'] = avg_time_options
        self.config['prediction_head']['num_rooms'] = avg_room_options
        
        self.logger.info(f"Ground truth labels extracted: time_labels shape={graph_data.time_option_labels.shape}, "
                        f"room_labels shape={graph_data.room_option_labels.shape}")
    
    def train(self, model: ConstraintConflictGNN, graph_data: Data,
             learning_rate: Optional[float] = None, 
             num_epochs: Optional[int] = None) -> ConstraintConflictGNN:
        """
        训练GNN模型
        
        Args:
            model: GNN模型
            graph_data: 训练数据
            learning_rate: 学习率（如果为None从config读取）
            num_epochs: 训练轮数（如果为None从config读取）
        
        Returns:
            best_model: 最优模型
        """
        # 从config读取默认参数
        if learning_rate is None:
            learning_rate = self.config['training']['learning_rate']
        if num_epochs is None:
            num_epochs = self.config['training']['num_epochs']
        
        self.logger.info(f"Starting training for {num_epochs} epochs, lr={learning_rate}")
        
        # 优化器
        optimizer = optim.Adam(model.parameters(), lr=learning_rate, weight_decay=1e-5)
        
        # 学习率调度器
        lr_scheduler_cfg = self.config['training']['lr_scheduler']
        if lr_scheduler_cfg['enabled']:
            if lr_scheduler_cfg['type'] == 'cosine':
                scheduler = CosineAnnealingLR(optimizer, T_max=num_epochs)
            elif lr_scheduler_cfg['type'] == 'step':
                scheduler = StepLR(optimizer, step_size=10, gamma=0.1)
            elif lr_scheduler_cfg['type'] == 'exponential':
                scheduler = ExponentialLR(optimizer, gamma=0.9)
            else:
                scheduler = None
        else:
            scheduler = None
        
        # 损失函数
        loss_weights = self.config['training']['loss_weights']
        criterion = MultiObjectiveLoss(loss_weights, logger=self.logger)
        
        # 将图数据移到设备
        graph_data = graph_data.to(self.device)
        
        # 训练循环
        best_model = None
        best_val_loss = float('inf')
        patience_counter = 0
        early_stopping_patience = self.config['training']['early_stopping_patience']
        
        for epoch in range(num_epochs):
            self.current_epoch = epoch
            
            # 训练阶段
            model.train()
            optimizer.zero_grad()
            
            predictions = model(graph_data)
            
            # 准备ground truth
            ground_truth = {}
            if hasattr(graph_data, 'time_labels'):
                ground_truth['time_labels'] = graph_data.time_labels[graph_data.train_mask]
            if hasattr(graph_data, 'room_labels'):
                ground_truth['room_labels'] = graph_data.room_labels[graph_data.train_mask]
            if hasattr(graph_data, 'feasibility_labels'):
                ground_truth['feasibility_labels'] = graph_data.feasibility_labels[graph_data.train_mask]
            
            # 对预测结果进行掩码
            masked_predictions = {
                'time_logits': predictions['time_logits'][graph_data.train_mask],
                'room_logits': predictions['room_logits'][graph_data.train_mask],
                'feasibility': predictions['feasibility'][graph_data.train_mask]
            }
            
            # 计算损失
            losses = criterion(masked_predictions, ground_truth)
            train_loss = losses['total_loss']
            
            # 反向传播
            train_loss.backward()
            
            # 梯度裁剪
            if self.config['training']['gradient_clip'] > 0:
                torch.nn.utils.clip_grad_norm_(model.parameters(), 
                                              self.config['training']['gradient_clip'])
            
            optimizer.step()
            
            if scheduler is not None:
                scheduler.step()
            
            # 记录训练损失
            for loss_name, loss_val in losses.items():
                self.train_history[loss_name].append(loss_val.item())
            
            # 验证阶段
            if (epoch + 1) % self.config['training']['validation_freq'] == 0:
                model.eval()
                with torch.no_grad():
                    predictions = model(graph_data)
                    
                    # 验证集预测
                    masked_predictions = {
                        'time_logits': predictions['time_logits'][graph_data.val_mask],
                        'room_logits': predictions['room_logits'][graph_data.val_mask],
                        'feasibility': predictions['feasibility'][graph_data.val_mask]
                    }
                    
                    # 验证集ground truth
                    val_ground_truth = {}
                    if hasattr(graph_data, 'time_labels'):
                        val_ground_truth['time_labels'] = graph_data.time_labels[graph_data.val_mask]
                    if hasattr(graph_data, 'room_labels'):
                        val_ground_truth['room_labels'] = graph_data.room_labels[graph_data.val_mask]
                    if hasattr(graph_data, 'feasibility_labels'):
                        val_ground_truth['feasibility_labels'] = graph_data.feasibility_labels[graph_data.val_mask]
                    
                    val_losses = criterion(masked_predictions, val_ground_truth)
                    val_loss = val_losses['total_loss']
                
                # 记录验证损失
                for loss_name, loss_val in val_losses.items():
                    self.val_history[loss_name].append(loss_val.item())
                
                # 早停
                if val_loss < best_val_loss:
                    best_val_loss = val_loss
                    patience_counter = 0
                    best_model = self._save_checkpoint(model, epoch, val_loss)
                    self.logger.info(f"Epoch {epoch+1}: val_loss={val_loss:.6f} (best)")
                else:
                    patience_counter += 1
                    if patience_counter >= early_stopping_patience:
                        self.logger.info(f"Early stopped at epoch {epoch+1}")
                        break
                    if epoch % 10 == 0:
                        self.logger.info(f"Epoch {epoch+1}: val_loss={val_loss:.6f}, "
                                       f"patience={patience_counter}/{early_stopping_patience}")
            else:
                if epoch % 10 == 0:
                    self.logger.info(f"Epoch {epoch+1}: train_loss={train_loss:.6f}")
        
        # 加载最优模型
        if best_model is not None:
            model = best_model
        
        self._save_training_curves()
        
        self.logger.info("Training completed")
        
        return model
    
    def _save_checkpoint(self, model: ConstraintConflictGNN, epoch: int, 
                        val_loss: float) -> ConstraintConflictGNN:
        """
        保存模型检查点
        
        Args:
            model: 模型
            epoch: 当前epoch
            val_loss: 验证损失
        
        Returns:
            model: 复制的模型
        """
        checkpoint_dir = self.config['io']['checkpoint_dir']
        checkpoint_path = os.path.join(checkpoint_dir, f'model_epoch_{epoch}_loss_{val_loss:.6f}.pt')
        
        torch.save(model.state_dict(), checkpoint_path)
        
        # 只保留最新的3个检查点
        existing_checkpoints = sorted([f for f in os.listdir(checkpoint_dir) if f.endswith('.pt')])
        if len(existing_checkpoints) > 3:
            for old_checkpoint in existing_checkpoints[:-3]:
                os.remove(os.path.join(checkpoint_dir, old_checkpoint))
        
        return model
    
    def _save_training_curves(self):
        """保存训练曲线数据"""
        if not self.config['io'].get('save_training_curves', True):
            return
        
        curve_data = {
            'train_history': dict(self.train_history),
            'val_history': dict(self.val_history)
        }
        
        # 将tensor转换为float
        for history in [curve_data['train_history'], curve_data['val_history']]:
            for key, values in history.items():
                history[key] = [float(v) for v in values]
        
        log_dir = self.config['io']['log_dir']
        curve_path = os.path.join(log_dir, 'training_curves.json')
        
        with open(curve_path, 'w') as f:
            json.dump(curve_data, f, indent=2)
        
        self.logger.info(f"Training curves saved to {curve_path}")
    
    def evaluate(self, model: ConstraintConflictGNN, graph_data: Data) -> Dict:
        """
        在测试集上评估模型
        
        Args:
            model: 模型
            graph_data: 测试数据
        
        Returns:
            Dict: 评估指标
        """
        model.eval()
        graph_data = graph_data.to(self.device)
        
        with torch.no_grad():
            predictions = model(graph_data)
        
        metrics = {}
        
        # 时间预测准确率
        if hasattr(graph_data, 'time_labels'):
            time_pred = predictions['time_logits'][graph_data.test_mask].argmax(dim=1)
            time_acc = (time_pred == graph_data.time_labels[graph_data.test_mask]).float().mean()
            metrics['time_accuracy'] = time_acc.item()
        
        # 房间预测准确率
        if hasattr(graph_data, 'room_labels'):
            room_pred = predictions['room_logits'][graph_data.test_mask].argmax(dim=1)
            room_acc = (room_pred == graph_data.room_labels[graph_data.test_mask]).float().mean()
            metrics['room_accuracy'] = room_acc.item()
        
        # 可行性预测
        feasibility_pred = predictions['feasibility'][graph_data.test_mask]
        metrics['avg_feasibility_score'] = feasibility_pred.mean().item()
        
        self.logger.info(f"Test metrics: {metrics}")
        
        return metrics
