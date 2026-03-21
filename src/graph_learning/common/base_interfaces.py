"""
基础接口和抽象类定义
供所有三个方案实现
"""
from abc import ABC, abstractmethod
from typing import Dict, Tuple, List
import torch
from torch_geometric.data import Data


class BaseGraphBuilder(ABC):
    """
    图构建的基础接口
    所有方案都应继承此类
    """
    
    @abstractmethod
    def build(self, reader, solutions_path: str) -> Data:
        """
        构建PyTorch Geometric的Data对象
        
        Args:
            reader: PSTTReader instance
            solutions_path: 包含solution XML文件的目录
        
        Returns:
            torch_geometric.data.Data: 图数据
        """
        pass
    
    @abstractmethod
    def get_node_features(self) -> torch.Tensor:
        """
        获取节点特征矩阵
        
        Returns:
            torch.Tensor: shape (num_nodes, feature_dim)
        """
        pass
    
    @abstractmethod
    def get_edge_weights(self) -> torch.Tensor:
        """
        获取边权重张量
        
        Returns:
            torch.Tensor: shape (num_edges,)
        """
        pass
    
    @abstractmethod
    def get_metadata(self) -> Dict:
        """
        获取图的元数据（统计信息、配置等）
        
        Returns:
            Dict: {
                'num_nodes': int,
                'num_edges': int,
                'edge_density': float,
                'statistics': {...}
            }
        """
        pass


class BaseGNNModel(torch.nn.Module, ABC):
    """
    GNN模型的基础接口
    """
    
    @abstractmethod
    def forward(self, graph_data: Data) -> Dict[str, torch.Tensor]:
        """
        前向传播
        
        Args:
            graph_data: 图数据
        
        Returns:
            Dict: 预测结果
                - 'time_logits': (num_nodes, num_time_slots)
                - 'room_logits': (num_nodes, num_rooms)
                - 'feasibility': (num_nodes, 1)
        """
        pass
    
    @abstractmethod
    def get_embeddings(self, graph_data: Data) -> torch.Tensor:
        """
        获取节点embeddings
        
        Args:
            graph_data: 图数据
        
        Returns:
            torch.Tensor: shape (num_nodes, hidden_dim)
        """
        pass


class BaseConstraintHandler(ABC):
    """
    约束处理的基础接口
    """
    
    @abstractmethod
    def project(self, predictions: Dict, reader) -> Dict:
        """
        将预测结果投影到可行域
        处理硬约束
        
        Args:
            predictions: GNN模型的预测结果
            reader: PSTTReader instance
        
        Returns:
            Dict: 可行的assignment
                {'class_id': (time_slot, room_id), ...}
        """
        pass
    
    @abstractmethod
    def repair(self, assignment: Dict, reader, max_iterations: int = 10) -> Dict:
        """
        修复软约束违反
        
        Args:
            assignment: 当前的课程分配
            reader: PSTTReader instance
            max_iterations: 最大修复迭代次数
        
        Returns:
            Dict: 修复后的assignment
        """
        pass
    
    @abstractmethod
    def validate(self, assignment: Dict, reader) -> Tuple[bool, Dict]:
        """
        验证assignment的可行性
        
        Args:
            assignment: 课程分配
            reader: PSTTReader instance
        
        Returns:
            Tuple: (is_feasible, violations_detail)
        """
        pass


class BaseSchemeConfig(ABC):
    """
    方案配置的基础类
    """
    
    @abstractmethod
    def get_config(self) -> Dict:
        """
        获取方案的配置字典
        
        Returns:
            Dict: 完整的配置参数
        """
        pass


class SolutionAnalyzer(ABC):
    """
    Solutions分析器的基础接口
    负责从已有solutions中提取先验知识
    """
    
    @abstractmethod
    def load_solutions(self, solutions_path: str) -> List:
        """
        加载所有solution文件
        
        Args:
            solutions_path: solution目录
        
        Returns:
            List: solution对象列表
        """
        pass
    
    @abstractmethod
    def compute_statistics(self, solutions: List) -> Dict:
        """
        计算solutions的统计信息
        
        Args:
            solutions: solution对象列表
        
        Returns:
            Dict: 统计信息
        """
        pass
    
    @abstractmethod
    def extract_prior_knowledge(self, solutions: List) -> Dict:
        """
        从solutions中提取先验知识
        
        Args:
            solutions: solution对象列表
        
        Returns:
            Dict: 先验知识（约束冲突矩阵、频率统计等）
        """
        pass
