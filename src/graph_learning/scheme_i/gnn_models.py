"""
方案I：约束冲突图 + GNN学习
GNN模型定义
"""

import torch
import torch.nn as nn
import torch.nn.functional as F
from typing import Dict, Optional
import logging

try:
    from torch_geometric.nn import GCNConv, GATConv, SAGEConv, GraphConv
    from torch_geometric.data import Data
except ImportError:
    raise ImportError("Please install torch_geometric: pip install torch_geometric")


class ConstraintAwareGNNEncoder(nn.Module):
    """
    约束感知的GNN编码器
    支持多种GNN架构：GCN, GAT, GraphSAGE
    
    输入：
    - x: (num_classes, feature_dim) 节点特征
    - edge_index: (2, num_edges) 边索引
    - edge_attr: (num_edges, 1) 边权重（约束冲突强度）
    
    输出：
    - embeddings: (num_classes, hidden_dim) 学习到的节点表示
    """
    
    def __init__(self, input_dim: int, hidden_dim: int, num_layers: int = 3, 
                 encoder_type: str = 'GCN', num_heads: int = 4, dropout: float = 0.1,
                 use_batch_norm: bool = True, activation: str = 'relu', logger=None):
        """
        Args:
            input_dim: 输入特征维度
            hidden_dim: 隐层维度
            num_layers: GNN层数
            encoder_type: 编码器类型 ('GCN', 'GAT', 'GraphSAGE')
            num_heads: GAT的多头数
            dropout: Dropout比率
            use_batch_norm: 是否使用批归一化
            activation: 激活函数 ('relu', 'elu', 'leaky_relu')
            logger: logging.Logger
        """
        super().__init__()
        
        self.input_dim = input_dim
        self.hidden_dim = hidden_dim
        self.num_layers = num_layers
        self.encoder_type = encoder_type
        self.dropout = dropout
        self.use_batch_norm = use_batch_norm
        self.logger = logger or logging.getLogger(__name__)
        
        # 选择激活函数
        activation_dict = {
            'relu': nn.ReLU(),
            'elu': nn.ELU(),
            'leaky_relu': nn.LeakyReLU(negative_slope=0.1)
        }
        self.activation = activation_dict.get(activation, nn.ReLU())
        
        # 构建GNN层
        self.conv_layers = nn.ModuleList()
        self.batch_norms = nn.ModuleList() if use_batch_norm else None
        
        for layer_idx in range(num_layers):
            in_features = input_dim if layer_idx == 0 else hidden_dim
            out_features = hidden_dim
            
            if encoder_type == 'GCN':
                conv = GCNConv(in_features, out_features, add_self_loops=True)
            elif encoder_type == 'GAT':
                conv = GATConv(in_features, out_features // num_heads, heads=num_heads, 
                              dropout=dropout, add_self_loops=True)
            elif encoder_type == 'GraphSAGE':
                conv = SAGEConv(in_features, out_features)
            else:
                raise ValueError(f"Unknown encoder type: {encoder_type}")
            
            self.conv_layers.append(conv)
            
            if use_batch_norm:
                self.batch_norms.append(nn.BatchNorm1d(out_features))
        
        self.dropout_layer = nn.Dropout(p=dropout)
        
        self.logger.info(f"Initialized {encoder_type} encoder with {num_layers} layers, "
                        f"hidden_dim={hidden_dim}")
    
    def forward(self, x: torch.Tensor, edge_index: torch.Tensor, 
                edge_attr: Optional[torch.Tensor] = None) -> torch.Tensor:
        """
        前向传播
        
        Args:
            x: 节点特征
            edge_index: 边索引
            edge_attr: 边权重（可选）
        
        Returns:
            embeddings: 节点embeddings
        """
        for layer_idx, conv in enumerate(self.conv_layers):
            # 图卷积
            if self.encoder_type == 'GCN':
                x = conv(x, edge_index, edge_weight=edge_attr.squeeze(-1) if edge_attr is not None else None)
            else:
                x = conv(x, edge_index)
            
            # 批归一化
            if self.use_batch_norm:
                x = self.batch_norms[layer_idx](x)
            
            # 激活与dropout
            x = self.activation(x)
            x = self.dropout_layer(x)
        
        return x


class ConstraintWeightedMessagePassing(nn.Module):
    """
    约束加权的消息传递层
    根据边的约束冲突强度自适应调整消息传递
    """
    
    def __init__(self, hidden_dim: int, dropout: float = 0.1):
        """
        Args:
            hidden_dim: 隐层维度
            dropout: Dropout比率
        """
        super().__init__()
        
        # 学习约束权重的MLP
        self.weight_mlp = nn.Sequential(
            nn.Linear(1, 8),
            nn.ReLU(),
            nn.Linear(8, 1),
            nn.Sigmoid()
        )
        
        self.dropout = nn.Dropout(p=dropout)
    
    def forward(self, edge_index: torch.Tensor, edge_attr: torch.Tensor) -> torch.Tensor:
        """
        计算自适应的边权重
        
        Args:
            edge_index: 边索引
            edge_attr: 原始边属性（约束冲突强度）
        
        Returns:
            adaptive_weights: 自适应的边权重
        """
        adaptive_weights = self.weight_mlp(edge_attr)
        adaptive_weights = self.dropout(adaptive_weights)
        return adaptive_weights


class AssignmentPredictionHead(nn.Module):
    """
    从节点embeddings预测课程分配
    包括：时间槽、房间、可行性分数
    """
    
    def __init__(self, hidden_dim: int, num_time_slots: int, num_rooms: int,
                 dropout: float = 0.1):
        """
        Args:
            hidden_dim: 输入embeddings维度
            num_time_slots: 时间槽数量
            num_rooms: 房间数量
            dropout: Dropout比率
        """
        super().__init__()
        
        # 时间槽预测头
        self.time_head = nn.Sequential(
            nn.Linear(hidden_dim, hidden_dim // 2),
            nn.ReLU(),
            nn.Dropout(p=dropout),
            nn.Linear(hidden_dim // 2, num_time_slots)
        )
        
        # 房间预测头
        self.room_head = nn.Sequential(
            nn.Linear(hidden_dim, hidden_dim // 2),
            nn.ReLU(),
            nn.Dropout(p=dropout),
            nn.Linear(hidden_dim // 2, num_rooms)
        )
        
        # 可行性分数预测头
        self.feasibility_head = nn.Sequential(
            nn.Linear(hidden_dim, hidden_dim // 2),
            nn.ReLU(),
            nn.Dropout(p=dropout),
            nn.Linear(hidden_dim // 2, 1),
            nn.Sigmoid()  # 输出[0,1]范围的概率
        )
    
    def forward(self, embeddings: torch.Tensor) -> Dict[str, torch.Tensor]:
        """
        前向传播
        
        Args:
            embeddings: 节点embeddings
        
        Returns:
            Dict: {
                'time_logits': (num_nodes, num_time_slots),
                'room_logits': (num_nodes, num_rooms),
                'feasibility': (num_nodes, 1)
            }
        """
        return {
            'time_logits': self.time_head(embeddings),
            'room_logits': self.room_head(embeddings),
            'feasibility': self.feasibility_head(embeddings)
        }


class ConstraintConflictGNN(nn.Module):
    """
    完整的约束感知GNN模型
    端到端训练，从图数据到课程分配预测
    """
    
    def __init__(self, config: Dict, num_time_slots: int, num_rooms: int, logger=None):
        """
        Args:
            config: 模型配置字典（来自scheme_i/config.py）
            num_time_slots: 时间槽总数
            num_rooms: 房间总数
            logger: logging.Logger
        """
        super().__init__()
        
        self.config = config
        self.num_time_slots = num_time_slots
        self.num_rooms = num_rooms
        self.logger = logger or logging.getLogger(__name__)
        
        # 提取配置
        gnn_cfg = config['gnn_model']
        head_cfg = config['prediction_head']
        node_feat_cfg = config['node_features']
        
        input_dim = node_feat_cfg['feature_dim']
        hidden_dim = gnn_cfg['hidden_dim']
        
        # GNN编码器
        self.encoder = ConstraintAwareGNNEncoder(
            input_dim=input_dim,
            hidden_dim=hidden_dim,
            num_layers=gnn_cfg['num_layers'],
            encoder_type=gnn_cfg['encoder_type'],
            num_heads=gnn_cfg['num_heads'],
            dropout=gnn_cfg['dropout'],
            use_batch_norm=gnn_cfg['use_batch_norm'],
            activation=gnn_cfg['activation'],
            logger=logger
        )
        
        # 可选：约束加权消息传递
        self.constraint_weighting = ConstraintWeightedMessagePassing(
            hidden_dim=hidden_dim,
            dropout=gnn_cfg['dropout']
        )
        
        # 决策头
        self.prediction_head = AssignmentPredictionHead(
            hidden_dim=hidden_dim,
            num_time_slots=num_time_slots,
            num_rooms=num_rooms,
            dropout=gnn_cfg['dropout']
        )
        
        self.logger.info(f"ConstraintConflictGNN initialized: "
                        f"encoder={gnn_cfg['encoder_type']}, "
                        f"hidden_dim={hidden_dim}, "
                        f"num_time_slots={num_time_slots}, "
                        f"num_rooms={num_rooms}")
    
    def forward(self, graph_data: Data) -> Dict[str, torch.Tensor]:
        """
        前向传播
        
        Args:
            graph_data: PyTorch Geometric Data对象
        
        Returns:
            Dict: 预测结果
        """
        # GNN编码
        embeddings = self.encoder(
            x=graph_data.x,
            edge_index=graph_data.edge_index,
            edge_attr=graph_data.edge_attr
        )
        
        # 预测
        predictions = self.prediction_head(embeddings)
        
        # 添加embeddings到输出（便于调试）
        predictions['embeddings'] = embeddings
        
        return predictions
    
    def get_embeddings(self, graph_data: Data) -> torch.Tensor:
        """
        获取节点embeddings
        
        Args:
            graph_data: PyTorch Geometric Data对象
        
        Returns:
            embeddings: (num_nodes, hidden_dim)
        """
        with torch.no_grad():
            embeddings = self.encoder(
                x=graph_data.x,
                edge_index=graph_data.edge_index,
                edge_attr=graph_data.edge_attr
            )
        return embeddings
    
    def get_model_size(self) -> int:
        """
        获取模型参数数量
        
        Returns:
            int: 参数总数
        """
        total_params = sum(p.numel() for p in self.parameters())
        return total_params


class MultiObjectiveLoss(nn.Module):
    """
    多目标损失函数
    综合考虑时间分配、房间分配、可行性、约束违反等目标
    """
    
    def __init__(self, loss_weights: Dict[str, float], logger=None):
        """
        Args:
            loss_weights: 各个损失项的权重
                - 'time': 时间预测损失权重
                - 'room': 房间预测损失权重
                - 'feasibility': 可行性预测损失权重
                - 'constraint_violation': 约束违反损失权重
            logger: logging.Logger
        """
        super().__init__()
        
        self.loss_weights = loss_weights
        self.logger = logger or logging.getLogger(__name__)
        
        # 各个损失函数
        self.ce_loss = nn.CrossEntropyLoss(reduction='mean')  # 分类损失
        self.bce_loss = nn.BCELoss(reduction='mean')  # 二分类损失
        self.mse_loss = nn.MSELoss(reduction='mean')  # 回归损失
    
    def forward(self, predictions: Dict[str, torch.Tensor], 
                ground_truth: Dict[str, torch.Tensor],
                constraint_violation_scores: Optional[torch.Tensor] = None) -> Dict[str, torch.Tensor]:
        """
        计算多目标损失
        
        Args:
            predictions: GNN模型的预测
                - 'time_logits': (num_classes, num_time_slots)
                - 'room_logits': (num_classes, num_rooms)
                - 'feasibility': (num_classes, 1)
            
            ground_truth: 真值标签
                - 'time_labels': (num_classes,)
                - 'room_labels': (num_classes,)（可选）
                - 'feasibility_labels': (num_classes, 1)（可选）
            
            constraint_violation_scores: 约束违反分数，(num_classes,)
        
        Returns:
            Dict: 各个损失项及总损失
        """
        losses = {}
        
        # 时间槽预测损失
        if 'time_labels' in ground_truth:
            time_loss = self.ce_loss(
                predictions['time_logits'],
                ground_truth['time_labels']
            )
            losses['time_loss'] = time_loss
        else:
            losses['time_loss'] = torch.tensor(0.0, device=predictions['time_logits'].device)
        
        # 房间预测损失
        if 'room_labels' in ground_truth:
            room_loss = self.ce_loss(
                predictions['room_logits'],
                ground_truth['room_labels']
            )
            losses['room_loss'] = room_loss
        else:
            losses['room_loss'] = torch.tensor(0.0, device=predictions['room_logits'].device)
        
        # 可行性预测损失
        if 'feasibility_labels' in ground_truth:
            feasibility_loss = self.bce_loss(
                predictions['feasibility'],
                ground_truth['feasibility_labels']
            )
            losses['feasibility_loss'] = feasibility_loss
        else:
            losses['feasibility_loss'] = torch.tensor(0.0, device=predictions['feasibility'].device)
        
        # 约束违反损失（如果提供）
        if constraint_violation_scores is not None:
            violation_loss = torch.mean(constraint_violation_scores)
            losses['violation_loss'] = violation_loss
        else:
            losses['violation_loss'] = torch.tensor(0.0, device=predictions['time_logits'].device)
        
        # 加权总损失
        total_loss = (
            self.loss_weights.get('time', 1.0) * losses['time_loss'] +
            self.loss_weights.get('room', 1.0) * losses['room_loss'] +
            self.loss_weights.get('feasibility', 0.5) * losses['feasibility_loss'] +
            self.loss_weights.get('constraint_violation', 2.0) * losses['violation_loss']
        )
        
        losses['total_loss'] = total_loss
        
        return losses
