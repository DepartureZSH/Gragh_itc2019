"""
方案I：约束冲突图 + GNN学习
约束冲突图构建器
"""

import networkx as nx
import numpy as np
import torch
from typing import Dict, Tuple
import logging
from torch_geometric.data import Data
from src.graph_learning.common.base_interfaces import BaseGraphBuilder


class ConstraintConflictGraphBuilder(BaseGraphBuilder):
    """
    从Solution的约束冲突先验知识中构建加权图
    """
    
    def __init__(self, reader, config, logger=None):
        """
        Args:
            reader: PSTTReader instance
            config: 方案I的配置字典
            logger: logging.Logger instance
        """
        self.reader = reader
        self.config = config
        self.logger = logger or logging.getLogger(__name__)
        
        # 图结构
        self.graph = None
        self.node_features = None
        self.edge_weights = None
        self.node_to_idx = None
        self.metadata = {}
    
    def build(self, prior_knowledge: Dict) -> Data:
        """
        从先验知识构建约束冲突图
        
        Args:
            prior_knowledge: 从SolutionAnalyzer提取的先验知识
        
        Returns:
            torch_geometric.data.Data: 图数据对象
        """
        self.logger.info("Building constraint conflict graph...")
        
        # 构建networkx图
        self._build_networkx_graph(prior_knowledge)
        
        # 提取节点特征
        self._extract_node_features()
        
        # 转换为PyTorch Geometric格式
        pyg_data = self._to_pytorch_geometric()
        
        self.logger.info(f"Graph built: {pyg_data.num_nodes} nodes, {pyg_data.num_edges} edges")
        
        return pyg_data
    
    def _build_networkx_graph(self, prior_knowledge: Dict):
        """
        构建networkx图
        
        Args:
            prior_knowledge: 先验知识字典
        """
        self.graph = nx.Graph()
        
        # 添加所有class作为节点
        for cid in self.reader.classes.keys():
            self.graph.add_node(cid)
        
        # 添加约束冲突边
        violation_matrix = prior_knowledge.get('violation_matrix', {})
        
        if not violation_matrix:
            self.logger.warning("Empty violation matrix, graph has only isolated nodes")
            self.metadata['has_edges'] = False
            return
        
        # 应用边权重变换
        weights = []
        for (cid1, cid2), weight in violation_matrix.items():
            weights.append(weight)
        
        if weights:
            max_weight = max(weights)
            min_weight = min(weights)
        else:
            max_weight = min_weight = 0
        
        # 添加边
        for (cid1, cid2), raw_weight in violation_matrix.items():
            # 权重标准化
            if max_weight > 0:
                normalized_weight = (raw_weight - min_weight) / (max_weight - min_weight)
            else:
                normalized_weight = 0
            
            # 应用变换
            transformed_weight = self._transform_weight(normalized_weight)
            
            self.graph.add_edge(cid1, cid2, weight=transformed_weight)
        
        # 可选：稀疏化 - 只保留top-k边
        config_top_k = self.config['graph_building'].get('top_k_edges', 1000)
        if len(self.graph.edges()) > config_top_k:
            self._sparsify_graph(config_top_k)
        
        self.logger.info(f"Graph edges: {len(self.graph.edges())}, density: {nx.density(self.graph):.4f}")
        self.metadata['has_edges'] = True
    
    def _transform_weight(self, weight: float) -> float:
        """
        应用权重变换
        
        Args:
            weight: 归一化的权重 [0, 1]
        
        Returns:
            float: 变换后的权重
        """
        transform_type = self.config['graph_building'].get('edge_weight_transform', 'sqrt')
        
        if transform_type == 'linear':
            return weight
        elif transform_type == 'sqrt':
            return np.sqrt(weight)
        elif transform_type == 'log':
            return np.log(weight + 1e-8)
        elif transform_type == 'exponential':
            return np.exp(weight) - 1
        else:
            return weight
    
    def _sparsify_graph(self, top_k: int):
        """
        保留权重最大的top-k条边，删除其他边
        
        Args:
            top_k: 保留的边数
        """
        edges_with_weights = [
            (u, v, data['weight']) 
            for u, v, data in self.graph.edges(data=True)
        ]
        
        # 按权重排序
        edges_with_weights.sort(key=lambda x: x[2], reverse=True)
        
        # 删除排名之外的边
        edges_to_remove = edges_with_weights[top_k:]
        for u, v, _ in edges_to_remove:
            self.graph.remove_edge(u, v)
        
        self.logger.info(f"Sparsified graph to {top_k} edges")
    
    def _extract_node_features(self):
        """
        为每个class提取特征向量
        """
        self.logger.info("Extracting node features...")
        
        features_dict = {}
        
        for cid, class_info in self.reader.classes.items():
            features = {
                'time_flexibility': len(class_info.get('time_options', [])),
                'room_required': 1.0 if class_info.get('room_required', False) else 0.0,
                'num_students': len(class_info.get('students', [])),
                'room_flexibility': len(class_info.get('room_options', [])) if class_info.get('room_required', False) else 0.0,
                'dept_id': self._encode_dept(class_info.get('dept_id', 0)),
                'class_level': self._encode_level(class_info.get('level', 0))
            }
            features_dict[cid] = features
        
        # 归一化
        self._normalize_features(features_dict)
        
        self.node_features = features_dict
    
    def _encode_dept(self, dept_id) -> float:
        """编码部门ID"""
        # 这里可以使用更复杂的编码，暂时使用简单hash
        return float(hash(str(dept_id)) % 100 / 100)
    
    def _encode_level(self, level) -> float:
        """编码课程级别"""
        level_map = {'1': 0.2, '2': 0.4, '3': 0.6, '4': 0.8}
        return level_map.get(str(level), 0.5)
    
    def _normalize_features(self, features_dict: Dict):
        """
        Z-score标准化特征
        
        Args:
            features_dict: 原始特征字典
        """
        # 计算统计量
        feature_names = list(features_dict[list(features_dict.keys())[0]].keys())
        
        for fname in feature_names:
            values = [f[fname] for f in features_dict.values()]
            
            if len(values) > 1 and max(values) > min(values):
                mean = np.mean(values)
                std = np.std(values)
                
                if std > 0:
                    # Z-score标准化
                    for cid in features_dict:
                        features_dict[cid][fname] = (features_dict[cid][fname] - mean) / std
    
    def _to_pytorch_geometric(self) -> Data:
        """
        转换为PyTorch Geometric Data对象
        
        Returns:
            torch_geometric.data.Data
        """
        # 创建节点到索引的映射
        node_list = sorted(list(self.graph.nodes()))
        self.node_to_idx = {node: idx for idx, node in enumerate(node_list)}
        
        # 提取节点特征
        feature_list = []
        for cid in node_list:
            feat = self.node_features[cid]
            # 按顺序拼接特征
            feature_vec = [
                feat['time_flexibility'],
                feat['room_required'],
                feat['num_students'],
                feat['room_flexibility'],
                feat['dept_id'],
                feat['class_level']
            ]
            feature_list.append(feature_vec)
        
        x = torch.tensor(feature_list, dtype=torch.float32)
        
        # 提取边和权重
        edge_list = []
        edge_weights = []
        for u, v, data in self.graph.edges(data=True):
            u_idx = self.node_to_idx[u]
            v_idx = self.node_to_idx[v]
            
            edge_list.append([u_idx, v_idx])
            edge_weights.append(data['weight'])
        
        if edge_list:
            edge_index = torch.tensor(edge_list, dtype=torch.long).t().contiguous()
            edge_attr = torch.tensor(edge_weights, dtype=torch.float32).unsqueeze(1)
        else:
            # 无边的情况
            edge_index = torch.zeros((2, 0), dtype=torch.long)
            edge_attr = torch.zeros((0, 1), dtype=torch.float32)
        
        # 保存边权重供later使用
        self.edge_weights = edge_weights
        
        # 创建Data对象
        data = Data(
            x=x,
            edge_index=edge_index,
            edge_attr=edge_attr,
            num_nodes=len(node_list)
        )
        
        # 添加元数据
        data.class_ids = node_list
        data.node_to_idx = self.node_to_idx
        
        return data
    
    def get_node_features(self) -> torch.Tensor:
        """获取节点特征张量"""
        if self.node_features is None:
            raise ValueError("Graph not built yet, call build() first")
        
        # 转换为张量
        feature_list = []
        for cid in sorted(self.node_features.keys()):
            feat = self.node_features[cid]
            feature_vec = [
                feat['time_flexibility'],
                feat['room_required'],
                feat['num_students'],
                feat['room_flexibility'],
                feat['dept_id'],
                feat['class_level']
            ]
            feature_list.append(feature_vec)
        
        return torch.tensor(feature_list, dtype=torch.float32)
    
    def get_edge_weights(self) -> torch.Tensor:
        """获取边权重张量"""
        if self.edge_weights is None:
            raise ValueError("Graph not built yet, call build() first")
        
        return torch.tensor(self.edge_weights, dtype=torch.float32)
    
    def get_metadata(self) -> Dict:
        """获取图的元数据"""
        if self.graph is None:
            return {}
        
        return {
            'num_nodes': len(self.graph.nodes()),
            'num_edges': len(self.graph.edges()),
            'density': nx.density(self.graph),
            'num_connected_components': nx.number_connected_components(self.graph),
            'average_degree': 2 * len(self.graph.edges()) / max(1, len(self.graph.nodes())),
            **self.metadata
        }
