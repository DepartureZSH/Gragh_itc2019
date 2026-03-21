# 方案 I：约束冲突图 + GNN学习

## 📋 概述

### 核心思想
从MIP求解过的solutions中提取**约束冲突的先验知识**，构建加权的**约束冲突图**，将其作为GNN的输入信号，让模型学习约束之间的相互影响关系。

### 主要优势
1. **直接利用约束信息** - 约束冲突权重反映实际问题复杂度
2. **可解释性强** - GNN的注意力权重可追踪到具体约束
3. **高效的先验编码** - 避免冗余的特征工程
4. **易于集成** - 与现有的约束验证工具无缝衔接

---

## 🎯 详细设计

### 1. 数据流与处理管道

```
Solutions (XML files)
    ↓
[Step 1: Solution批量加载和解析]
    ├─ 读取所有.xml solutions
    ├─ 提取每个solution的assignment
    └─ 验证约束违反情况
    ↓
[Step 2: 约束冲突矩阵计算]
    ├─ 对每个soft constraint计算violation rate
    ├─ 按class pairs聚合约束冲突
    └─ 生成violation_matrix: (cid1, cid2) -> total_weight
    ↓
[Step 3: 约束冲突图构建]
    ├─ 节点：所有classes
    ├─ 边权重：violation_matrix值
    └─ 节点特征：class属性向量
    ↓
[Step 4: 图张量化]
    ├─ 转换为PyTorch Geometric Data对象
    ├─ 特征归一化
    └─ 边权重归一化
    ↓
[Step 5: GNN模型学习]
    ├─ GCN/GAT编码器
    ├─ 约束感知的消息传递
    └─ 预测节点分配决策
```

### 2. 核心数据结构

#### 2.1 约束冲突图 (Constraint Conflict Graph)

```python
class ConstraintConflictGraph:
    """
    属性：
    - G: networkx.Graph() 
      - nodes: class ids
      - edges: (cid1, cid2, weight=violation_degree)
    
    - node_features: Dict[cid] -> torch.Tensor
      - [time_flexibility, room_required, num_students, room_flexibility]
    
    - edge_weights: Dict[(cid1, cid2)] -> float
      - 约束总违反程度
    
    - constraint_metadata: Dict[cid] -> {
        'tight_constraints': List[constraint_name],
        'avg_violation': float,
        'conflict_neighbors': int
      }
    """
```

#### 2.2 约束冲突矩阵 (Violation Matrix)

```
violation_matrix[i, j] = Σ (violation_rate * penalty) 
                         for all constraints involving (class_i, class_j)

特性：
- 对称矩阵
- 权重范围：[0.0, constraint_max_penalty]
- 稀疏性：大多数class对无直接约束
- 动态性：随solutions增加而更新
```

#### 2.3 节点特征向量

```python
node_features[cid] = {
    'time_flexibility': len(time_options) / max_time_options,
    'room_required': 1.0 or 0.0,
    'num_students': (num_students - min) / (max - min),  # 归一化
    'room_flexibility': len(room_options) / max_room_options if room_required else 0.0,
    'dept_id': one_hot_encoded,
    'level': class_level_encoded
}
```

---

### 3. 约束冲突的定义与计算

#### 3.1 约束分类

**Hard Constraints（硬约束）**
- 必须完全满足，不应该出现在violation matrix中
- 但我们可以跟踪：哪些约束最容易被违反

**Soft Constraints（软约束）**
- 允许部分违反，计算权重
- 主要关注对象

#### 3.2 违反度计算公式

对每个soft constraint $c$：

$$\text{violation\_rate}(c) = \frac{\text{violations}(c)}{\text{total\_weight}(c)}$$

对于关联多个classes的约束，分配到每个class对：

$$\text{weight}_{(i,j)} = \text{violation\_rate}(c) \times \text{penalty}(c) \times \text{involvement\_factor}(i,j,c)$$

其中：
- $\text{involvement\_factor}(i,j,c)$ ：class i、j在约束c中的关联程度
  - 时间约束：均匀分配 $= 1/\binom{n}{2}$
  - 房间约束：仅相关classes赋予权重

#### 3.3 权重聚合策略

```python
# 策略1：直接求和（默认）
weight[(i,j)] = Σ violation_i_j_across_all_constraints

# 策略2：加权平均（考虑约束重要性）
weight[(i,j)] = Σ (violation * relative_penalty) / constraint_count

# 策略3：指数衰减（新solutions权重更高）
weight[(i,j)] = Σ (violation * decay^(age)) 

# 用户可在config.yaml中选择
```

---

### 4. GNN模型架构

#### 4.1 基础GNN编码器

```python
class ConstraintAwareGNNEncoder(nn.Module):
    """
    输入：
    - x: (num_classes, feature_dim) 节点特征
    - edge_index: (2, num_edges) 图的边索引
    - edge_attr: (num_edges, 1) 边权重（约束冲突强度）
    
    输出：
    - embeddings: (num_classes, hidden_dim) 学习到的节点表示
    """
    
    def __init__(self, input_dim, hidden_dim, num_layers=3):
        self.conv_layers = nn.ModuleList([
            GCNConv(input_dim if i==0 else hidden_dim, hidden_dim)
            for i in range(num_layers)
        ])
        self.activation = nn.ReLU()
        self.dropout = nn.Dropout(p=0.1)
    
    def forward(self, x, edge_index, edge_weight):
        # 逐层图卷积
        for i, conv in enumerate(self.conv_layers):
            x = conv(x, edge_index, edge_weight)
            x = self.activation(x)
            x = self.dropout(x)
        return x
```

#### 4.2 约束感知的消息传递

```python
class ConstraintWeightedMessagePassing(MessagePassing):
    """
    修改：根据约束冲突强度调整消息权重
    
    标准GCN: m_i = Σ_j W * h_j / sqrt(deg_i * deg_j)
    改进版: m_i = Σ_j (W * w_ij) * h_j / sqrt(deg_i * deg_j)
    
    其中 w_ij 是(i,j)之间的约束冲突权重
    """
    
    def __init__(self, hidden_dim):
        super().__init__(aggr='add')
        self.weight_mlp = nn.Sequential(
            nn.Linear(1, 8),
            nn.ReLU(),
            nn.Linear(8, 1),
            nn.Sigmoid()
        )
    
    def forward(self, x, edge_index, edge_attr):
        # edge_attr是约束冲突权重，动态调整消息强度
        adaptive_weights = self.weight_mlp(edge_attr)
        # 应用到消息传递中
        return self.propagate(edge_index, x=x, edge_weight=adaptive_weights)
```

#### 4.3 决策头（Prediction Head）

```python
class AssignmentPredictionHead(nn.Module):
    """
    从节点embeddings预测：
    1. Time Slot Logits: (num_classes, num_time_slots)
    2. Room Logits (如果需要): (num_classes, num_rooms)
    3. Constraint Feasibility Score: (num_classes, 1)
    """
    
    def __init__(self, hidden_dim, num_time_slots, num_rooms):
        self.time_head = nn.Linear(hidden_dim, num_time_slots)
        self.room_head = nn.Linear(hidden_dim, num_rooms)
        self.feasibility_head = nn.Linear(hidden_dim, 1)
    
    def forward(self, embeddings):
        time_logits = self.time_head(embeddings)
        room_logits = self.room_head(embeddings)
        feasibility = self.feasibility_head(embeddings)
        
        return {
            'time_logits': time_logits,
            'room_logits': room_logits,
            'feasibility': feasibility
        }
```

#### 4.4 完整模型

```python
class ConstraintConflictGNN(nn.Module):
    """端到端的约束感知GNN模型"""
    
    def __init__(self, config):
        self.encoder = ConstraintAwareGNNEncoder(
            input_dim=config['node_feature_dim'],
            hidden_dim=config['hidden_dim'],
            num_layers=config['num_gnn_layers']
        )
        self.head = AssignmentPredictionHead(
            hidden_dim=config['hidden_dim'],
            num_time_slots=config['num_time_slots'],
            num_rooms=config['num_rooms']
        )
    
    def forward(self, graph_data):
        """
        输入：PyTorch Geometric Data对象
        - x: 节点特征
        - edge_index: 边索引
        - edge_attr: 边权重（约束冲突）
        """
        embeddings = self.encoder(graph_data.x, graph_data.edge_index, graph_data.edge_attr)
        predictions = self.head(embeddings)
        return predictions
```

---

### 5. 训练流程

#### 5.1 数据准备阶段

```
1. 加载所有solutions
2. 计算violation matrix (全局统计)
3. 构建约束冲突图
4. 划分train/val/test instance
   - 某些instance的solutions作为图学习的训练数据
   - 其他instance用于evaluation
```

#### 5.2 目标函数设计

```python
Loss = λ₁ × L_time + λ₂ × L_room + λ₃ × L_feasibility + λ₄ × L_constraint_violation

其中：
- L_time: CrossEntropy loss on time slot prediction
- L_room: CrossEntropy loss on room prediction  
- L_feasibility: BCE loss on constraint satisfaction
- L_constraint_violation: Custom loss on soft constraint penalties
```

#### 5.3 训练策略

```python
# 阶段1：监督学习 (1-2 epochs)
# - 用solution中的ground truth labels监督
# - 快速收敛，学习到基本的约束模式

# 阶段2：强化学习微调 (3-5 epochs)
# - 策略梯度方法，直接优化调度方案质量
# - 突破监督学习的天花板

# 阶段3：自适应优化 (可选)
# - 在新instance上快速适应
# - Few-shot learning策略
```

---

### 6. 约束投影与可行性保证

#### 6.1 硬约束投影

```python
class ConstraintProjection:
    """
    将GNN预测的soft assignments投影到可行域
    """
    
    def project_hard_constraints(self, time_predictions, room_predictions):
        """
        1. 时间冲突检测：同一教师、教室不能同时教多个课程
        2. 房间容量检测：分配房间学生数不能超过容量
        3. 修复策略：冲突class进行greedy重新分配
        """
        
        assignment = {}
        used_times = set()
        used_rooms = set()
        
        # 按可行性分数排序classes
        class_order = sort_by_feasibility(time_predictions)
        
        for cid in class_order:
            # 尝试分配time slot
            best_time = find_available_time(
                cid, time_predictions, used_times
            )
            
            # 尝试分配room
            best_room = find_available_room(
                cid, room_predictions, used_rooms
            )
            
            assignment[cid] = (best_time, best_room)
        
        return assignment
```

#### 6.2 软约束修复

```python
class SoftConstraintRepair:
    """
    修复软约束违反的分配
    """
    
    def repair(self, assignment, constraint_matrix, num_iterations=10):
        """
        迭代修复：
        1. 检测软约束违反
        2. 识别冲突的class对
        3. 局部重新分配其中一个
        4. 重复直到收敛或达到iteration上限
        """
        
        current_cost = self.compute_cost(assignment, constraint_matrix)
        
        for iteration in range(num_iterations):
            # 找到违反最严重的constraint
            worst_constraint = find_worst_constraint(
                assignment, constraint_matrix
            )
            
            if worst_constraint is None:
                break  # 已修复所有soft约束
            
            # 尝试局部2-opt交换
            best_assignment = assignment
            best_cost = current_cost
            
            for swap in generate_local_swaps(assignment, worst_constraint):
                new_cost = self.compute_cost(swap, constraint_matrix)
                if new_cost < best_cost:
                    best_cost = new_cost
                    best_assignment = swap
            
            if best_cost >= current_cost:
                break  # 无法改进
            
            assignment = best_assignment
            current_cost = best_cost
        
        return assignment
```

---

### 7. 评估指标

#### 7.1 内部评估（学习过程）

```python
metrics = {
    'time_prediction_accuracy': accuracy(pred_time, gt_time),
    'room_prediction_accuracy': accuracy(pred_room, gt_room),
    'feasibility_auc': roc_auc_score(feasible_labels, feasibility_scores),
    'graph_reconstruction_error': MSE(reconstructed_edges, original_edges)
}
```

#### 7.2 外部评估（调度质量）

```python
metrics = {
    'hard_constraint_violations': count(violations),
    'soft_constraint_cost': compute_penalty(),
    'solution_quality': cost / optimal_cost_from_MIP,
    'computational_time': wall_clock_time,
    'compared_to_mip': (cost_gnn - cost_mip) / cost_mip * 100  # %
}
```

---

### 8. 实现细节与注意事项

#### 8.1 高效的图构建

```python
# 使用稀疏矩阵表示
violation_matrix = scipy.sparse.csr_matrix(violation_data)

# 只保留top-k最强的边
top_k = min(len(edges), max(5 * num_nodes, 1000))
important_edges = get_top_k_edges(violation_matrix, top_k)

# 有向边还是无向边？
# → 建议无向（约束冲突通常是对称的）
```

#### 8.2 特征归一化

```python
# Z-score归一化（推荐）
features = (features - features.mean()) / features.std()

# MinMax归一化（对于概率性特征）
time_flexibility = (time_options - min) / (max - min)
```

#### 8.3 边权重处理

```python
# 原始权重：violation degree
raw_weight = violation_matrix[i, j]

# 归一化的权重（[0,1]范围）
normalized_weight = raw_weight / max_weight

# 可选：应用非线性变换增强重要边
# 凸函数：强化强约束
adaptive_weight = normalized_weight ** 1.5
```

---

### 9. 配置文件扩展

```yaml
# scheme_I:
#   graph_building:
#     aggregation_method: 'sum'  # 'sum', 'mean', 'weighted_mean'
#     top_k_edges: 1000           # 保留最强的k条边
#     edge_weight_transform: 'sqrt'  # 'linear', 'sqrt', 'log'
#     include_all_classes: true   # 孤立节点是否保留
#   
#   gnn_model:
#     encoder_type: 'GCN'         # 'GCN', 'GAT', 'GraphSAGE'
#     num_layers: 3
#     hidden_dim: 64
#     num_heads: 4                # 仅用于GAT
#     dropout: 0.1
#   
#   training:
#     batch_size: 32
#     learning_rate: 0.001
#     num_epochs: 100
#     early_stopping_patience: 10
#     loss_weights:
#       time: 1.0
#       room: 1.0
#       feasibility: 0.5
#       constraint_violation: 2.0
#   
#   constraint_projection:
#     method: 'greedy'            # 'greedy', 'min_cost_flow'
#     repair_iterations: 10
#     repair_method: 'local_search'  # 'local_search', 'annealing'
```

---

## 🔗 接口设计

### 9.1 核心接口（供其他方案调用）

```python
# 1. 图构建接口
class IGraphBuilder(ABC):
    @abstractmethod
    def build(self, reader, solutions_path) -> BaseGraph:
        """构建图结构"""
        pass
    
    @abstractmethod
    def get_node_features(self) -> Dict:
        """获取节点特征"""
        pass
    
    @abstractmethod
    def get_edge_weights(self) -> Dict:
        """获取边权重"""
        pass

# 2. GNN模型接口
class IGNNModel(ABC):
    @abstractmethod
    def forward(self, graph_data) -> Dict:
        """前向传播，返回预测"""
        pass
    
    @abstractmethod
    def get_embeddings(self, graph_data) -> torch.Tensor:
        """获取节点embeddings"""
        pass

# 3. 约束处理接口
class IConstraintHandler(ABC):
    @abstractmethod
    def project(self, predictions) -> Dict:
        """投影到可行域"""
        pass
    
    @abstractmethod
    def repair(self, assignment) -> Dict:
        """修复约束违反"""
        pass
```

### 9.2 模块化结构

```
src/
├── graph_learning/
│   ├── __init__.py
│   ├── scheme_i/                 # ← 方案I专属
│   │   ├── __init__.py
│   │   ├── graph_builder.py      # 约束冲突图构建
│   │   ├── gnn_models.py         # GNN模型定义
│   │   ├── training.py           # 训练循环
│   │   ├── inference.py          # 推理与投影
│   │   └── config.py             # 方案I配置
│   │
│   ├── scheme_ii/                # ← 预留给方案II
│   │   └── ...
│   │
│   ├── scheme_iii/               # ← 预留给方案III
│   │   └── ...
│   │
│   ├── common/                   # ← 通用接口与工具
│   │   ├── __init__.py
│   │   ├── base_interfaces.py    # 基类和ABC
│   │   ├── utils.py              # 通用工具函数
│   │   └── metrics.py            # 评估指标
│   │
│   └── pipeline.py               # ← 总合成器，选择和运行方案
│
└── utils/
    └── ... (现有的)
```

---

## ✅ 方案I 检查清单

- [ ] 详细设计文档（已完成）
- [ ] 接口设计（已完成）
- [ ] 代码框架搭建（等待实施）
- [ ] Solution批量加载工具
- [ ] Violation matrix计算
- [ ] 约束冲突图构建
- [ ] GNN模型实现
- [ ] 训练与推理脚本
- [ ] 约束投影与修复
- [ ] 配置新增
- [ ] 集成到main.py

---

## 📚 参考资源

- Graph Convolutional Networks (Kipf & Welling, 2016)
- Graph Attention Networks (Veličković et al., 2017)
- Constraint Handling in Combinatorial Optimization with GNNs
- PyTorch Geometric 官方文档
