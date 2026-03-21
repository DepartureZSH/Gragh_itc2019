# 参数配置指南 - Scheme I 训练

**目标**: 所有超参数在 `config.yaml` 中管理，通过 `python main.py` 运行训练

**版本**: 2.0（参数驱动）  
**日期**: March 20, 2026

---

## 快速开始

### 1. 修改配置（config.yaml）

编辑 `config.yaml` 中的参数进行自定义配置：

```yaml
# 基本设置
seed: 42
device:
  type: cpu              # 改为 'cuda' 使用GPU

# 数据配置
data:
  instance: yach-fal17   # 更改为其他instance名称
  folder: /path/to/data

# 训练参数
training:
  num_epochs: 100
  learning_rate: 0.001
  batch_size: 32
```

### 2. 启动训练

```bash
python main.py
```

就这样！所有参数都从 `config.yaml` 读取。

---

## 配置文件详解

### 全局配置

```yaml
device:
  type: cpu              # 'cpu' 或 'cuda'
  gpu_id: 0             # 使用的GPU ID（cuda模式）

seed: 42                # 随机种子，确保可重复性
```

### 数据配置

```yaml
data:
  isthrough: false       # false=单个instance, true=批处理所有instances
  instance: yach-fal17   # instance名称（不需要.xml扩展名）
  folder: /path/to/data  # 数据目录的上级目录
                         # 期望的目录结构:
                         # - data/instances/yach-fal17.xml
                         # - data/solutions/yach-fal17/
```

### 解决方案元数据

```yaml
solution:
  technique: GRAGH              # 技术名称
  author: ZSH                   # 作者名字
  institution: UNNC             # 所属机构
  country: China                # 国家
  include_students: false       # 导出XML时是否包含学生ID
  output: /path/to/results      # 结果输出目录
  scheme: I                      # 使用的方案（目前仅支持'I'）
```

### 图构建参数

```yaml
graph_building:
  aggregation_method: sum              # 如何聚合约束违反度
                                       # 'sum': 求和
                                       # 'mean': 求平均
                                       # 'weighted_mean': 加权平均
  
  top_k_edges: 1000                    # 保留最强的k条边（图稀疏化）
  
  edge_weight_transform: sqrt          # 边权重变换
                                       # 'linear': x
                                       # 'sqrt': √x
                                       # 'log': log(x)
                                       # 'exponential': e^x
  
  include_isolated_nodes: true         # 是否包含没有边的孤立节点
  
  weight_normalization: minmax         # 权重标准化方式
                                       # 'none': 不标准化
                                       # 'minmax': [0, 1] 范围
                                       # 'zscore': 标准正态分布
```

### 节点特征参数

```yaml
node_features:
  feature_dim: 6                    # 每个节点的特征维度
  
  normalization: zscore             # 特征标准化
                                    # 'none': 不标准化
                                    # 'zscore': Z分数标准化
                                    # 'minmax': 最小-最大标准化
  
  feature_types:                    # 包含的特征类型
    - time_flexibility              # 可选时间槽数量
    - room_required                 # 是否需要房间
    - num_students                  # 学生人数
    - room_flexibility              # 房间选择灵活性
    - dept_id                       # 部门ID
    - class_level                   # 课程级别
```

### GNN模型参数

```yaml
gnn_model:
  encoder_type: GCN                 # 编码器类型
                                    # 'GCN': Graph Convolutional Network
                                    # 'GAT': Graph Attention Network
                                    # 'GraphSAGE': GraphSAGE
  
  hidden_dim: 64                    # 隐层维度（通常32-256）
  
  num_layers: 3                     # GNN层数（通常2-4层）
  
  num_heads: 4                      # 多头attention（仅GAT使用）
  
  dropout: 0.1                      # Dropout比率（0.0-0.5）
  
  activation: relu                  # 激活函数
                                    # 'relu': ReLU
                                    # 'elu': ELU
                                    # 'leaky_relu': Leaky ReLU
  
  use_batch_norm: true              # 是否使用批归一化
```

### 训练参数

```yaml
training:
  batch_size: 32                    # 批大小（调整内存和训练速度的权衡）
  
  learning_rate: 0.001              # 学习率
                                    # 典型范围：0.0001-0.01
                                    # Adam默认：0.001
  
  optimizer: adam                   # 优化器
                                    # 'adam': Adam优化器
                                    # 'sgd': 随机梯度下降
                                    # 'adamw': AdamW（带权重衰减）
  
  lr_scheduler:
    enabled: true                   # 是否启用学习率衰减
    type: cosine                    # 类型
                                    # 'cosine': 余弦退火
                                    # 'exponential': 指数衰减
                                    # 'step': 阶梯式衰减
    warmup_epochs: 5                # warmup轮数（初期逐步增加LR）
  
  num_epochs: 100                   # 总训练轮数
  
  early_stopping_patience: 10       # 早停耐心度
                                    # 验证集loss不改进10个epoch后停止
  
  validation_freq: 5                # 验证频率（每5个epoch验证一次）
  
  gradient_clip: 1.0                # 梯度裁剪值
                                    # 防止梯度爆炸
  
  loss_weights:                     # 各损失项的权重
    time: 1.0
    room: 1.0
    feasibility: 0.5
    constraint_violation: 2.0
  
  data_augmentation:
    enabled: false                  # 是否启用数据增强
    noise_ratio: 0.1                # 噪声比例
    edge_drop_ratio: 0.1            # 边丢弃比例
```

### 约束投影参数

```yaml
constraint_projection:
  method: greedy                    # 投影方法
                                    # 'greedy': 贪心算法
                                    # 'min_cost_flow': 最小成本流
                                    # 'assignment': 匹配问题
  
  sorting_strategy: feasibility     # 排序策略
                                    # 'feasibility': 按可行性排序
                                    # 'flexibility': 按灵活性排序
                                    # 'random': 随机排序
```

### 约束修复参数

```yaml
constraint_repair:
  max_iterations: 10                # 修复最大迭代次数
  
  method: local_search              # 修复方法
                                    # 'local_search': 局部搜索
                                    # 'simulated_annealing': 模拟退火
  
  neighborhood_size: 5              # 局部搜索邻域大小
                                    # 每次尝试多少个候选交换
  
  sa_cooling_rate: 0.95             # 模拟退火冷却率
                                    # 温度的每次乘法因子
```

### 前处理参数

```yaml
preprocessing:
  merge_duplicates: true            # 是否合并重复的solutions
  
  top_k_percent: 50                 # 只使用质量前k%的solutions
                                    # 50 = 使用最好的50%
  
  hard_constraint_check: true       # 是否严格检查硬约束
```

### 评估参数

```yaml
evaluation:
  eval_freq: 10                     # 评估频率（每10个epoch）
  
  best_model_metric: soft_constraint_cost   # 保存最优模型的指标
  
  detailed_metrics: true            # 是否计算详细的测试指标
```

### 数据存储

```yaml
io:
  checkpoint_dir: results/scheme_i/checkpoints   # 模型检查点目录
  log_dir: results/scheme_i/logs                 # 日志目录
  save_graph_data: true             # 是否保存图数据
  save_training_curves: true        # 是否保存训练曲线
```

### 调试与可视化

```yaml
debug:
  enabled: false                    # 是否启用调试模式
  verbose: true                     # 打印详细日志
  visualize_graph: false            # 是否可视化约束图
  save_attention_weights: false     # 是否保存attention权重
```

### 数据分割

```yaml
data_split:
  train_ratio: 0.7                  # 训练集比例
  val_ratio: 0.15                   # 验证集比例
  # test_ratio: 自动计算为 1.0 - train_ratio - val_ratio
```

---

## 常见配置场景

### 1. 快速测试（少轮数）

```yaml
training:
  num_epochs: 10
  num_layers: 2
  hidden_dim: 32
  batch_size: 64
```

### 2. 生产级训练（质量优先）

```yaml
training:
  num_epochs: 200
  num_layers: 4
  hidden_dim: 128
  learning_rate: 0.0005
  early_stopping_patience: 20
```

### 3. 使用GPU加速

```yaml
device:
  type: cuda
  gpu_id: 0

training:
  batch_size: 128
  num_epochs: 150
```

### 4. 使用GAT模型

```yaml
gnn_model:
  encoder_type: GAT
  num_heads: 8
  hidden_dim: 64
  dropout: 0.2
```

### 5. 不同instance

```yaml
data:
  instance: mary-spr17        # 改为其他instance
  # 或
  instance: agh-ggis-spr17
  # 或
  instance: muni-fi-spr17
```

---

## 工作流程

### 参数流向

```
config.yaml
    ↓
main.py (读取并解析)
    ↓
train_scheme_i_with_config() (使用参数)
    ↓
get_default_config() (获取默认值)
    ↓
用config.yaml值覆盖默认值
    ↓
所有模块（trainer, builder, repair等）使用最终配置
```

### 关键修改点

1. **main.py** - 入口点
   - 读取 `config.yaml`
   - 调用 `train_scheme_i_with_config(config)`

2. **config.yaml** - 配置源
   - 包含所有可配置的超参数
   - 支持注释和分段组织

3. **新函数 `train_scheme_i_with_config()`**
   - 接受完整的配置字典
   - 提取所需参数
   - 合并with默认值
   - 执行训练流程

---

## 提示与最佳实践

### 1. 修改参数前备份

```bash
cp config.yaml config.yaml.backup
```

### 2. 使用有意义的instance名称

```yaml
data:
  instance: yach-fal17    # 清晰的实例标识
```

### 3. 监控日志

训练完成后查看结果：

```bash
# 查看日志
less results/scheme_i_yach-fal17/training.log

# 查看损失曲线
cat results/scheme_i/logs/training_curves.json
```

### 4. 调整学习率

如果损失不收敛：

```yaml
training:
  learning_rate: 0.0001   # 降低学习率
  num_epochs: 200         # 增加轮数
```

### 5. 处理参数冲突

某些参数组合可能不兼容：

```yaml
# ❌ 不推荐：GAT和单头注意力
gnn_model:
  encoder_type: GAT
  num_heads: 1

# ✅ 推荐：GAT和多头注意力
gnn_model:
  encoder_type: GAT
  num_heads: 4

# ✅ GCN不需要num_heads
gnn_model:
  encoder_type: GCN
  num_heads: 4  # 会被忽略，不影响
```

---

## 故障排除

### 问题1：参数读取失败

**症状**: YAML解析错误

**解决**:
- 检查缩进（YAML对缩进严格）
- 确保布尔值用 `true`/`false` 而不是 `True`/`False`
- 检查路径中是否有特殊字符

### 问题2：内存不足

**症状**: CUDA out of memory 或 OOM

**解决**:
```yaml
training:
  batch_size: 16          # 降低批量大小
  hidden_dim: 32          # 降低隐层维度
  num_layers: 2           # 减少层数
```

### 问题3：训练缓慢

**症状**: 每个epoch耗时长

**解决**:
```yaml
training:
  batch_size: 128         # 增加批量大小
  
gnn_model:
  num_layers: 2           # 减少层数
  hidden_dim: 32          # 降低维度
```

---

## 输出文件

训练完成后生成的文件：

```
results/scheme_i_yach-fal17/
├── training.log                    # 训练日志
├── best_model.pt                   # 训练好的模型
├── config.json                     # 保存的配置副本
├── prior_knowledge.json            # 先验知识矩阵
└── solution_yach-fal17.xml         # 最终方案（XML格式）

results/scheme_i/
├── checkpoints/                    # 模型检查点
└── logs/
    └── training_curves.json        # 训练损失曲线
```

---

## 常见问题(FAQ)

**Q: 能否在训练中修改参数？**  
A: 不能。参数在启动时读取。修改后需要重新启动训练。

**Q: 为什么有两个train函数？**  
A: `train_scheme_i_with_config()` 是新的参数驱动函数，`train_scheme_i()` 是旧版本（向后兼容）。

**Q: 如何使用多个instance？**  
A: 设置 `data.isthrough: true` 并在 `data.folder` 中放置多个instance文件。

**Q: GPU配置在单GPU和多GPU时有什么不同？**  
A: 目前不支持多GPU。如需支持，需要修改 `SchemeITrainer` 类。

---

## 总结

- ✅ **所有超参数** 都在 `config.yaml` 中
- ✅ **简单启动** 只需 `python main.py`
- ✅ **易于修改** 编辑YAML文件即可
- ✅ **可重复性** 配置与代码分离
- ✅ **版本管理** 可以保存多个配置文件

---

**版本历史**：
- v2.0 (2026-03-20): 完整参数化配置 ✅
- v1.0 (之前): 硬编码参数

