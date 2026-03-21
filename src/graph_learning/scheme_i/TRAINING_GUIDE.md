# 方案I：约束冲突图 + GNN学习 - 训练指南

## 🚀 快速开始

### 步骤1：安装依赖

```bash
# 在conda MARL环境中安装以下包
conda activate MARL

# 安装PyTorch（如果未安装）
pip install torch

# 安装PyTorch Geometric
pip install torch_geometric

# 安装其他依赖
pip install networkx numpy scipy
```

### 步骤2：运行训练脚本

```bash
cd /home/scxsz1/FYP/Gragh_itc2019

# 运行方案I训练（默认使用 yach-fal17 实例）
python src/graph_learning/scheme_i/train.py
```

### 步骤3：查看结果

训练完成后，结果将保存在：
```
results/scheme_i_yach-fal17/
├── training.log          # 详细的训练日志
├── best_model.pt         # 训练好的模型参数
├── config.json           # 使用的配置
├── prior_knowledge.json  # 从solutions中提取的先验知识
└── checkpoints/          # 模型检查点
    └── model_epoch_*.pt  # 每个epoch的模型快照
```

---

## 📋 训练流程详解

### 完整的8步训练流程

1. **数据加载**
   - 读取XML格式的problem instance
   - 提取classes、rooms、times、days等信息

2. **Solutions分析**
   - 批量加载已求解的MIP solutions
   - 计算约束违反的统计信息
   - 提取约束冲突矩阵

3. **约束冲突图构建**
   - 创建加权图：节点=classes，边权=约束冲突强度
   - 提取节点特征（时间灵活性、房间要求等）
   - 转换为PyTorch Geometric格式

4. **数据准备**
   - 将graph分为train/val/test三部分（70%/15%/15%）
   - 从solutions中提取ground truth标签

5. **模型构建**
   - 创建GNN编码器（支持GCN/GAT/GraphSAGE）
   - 创建预测头（时间、房间、可行性）

6. **模型训练**
   - 监督学习：使用solution中的标签
   - 多目标损失：时间预测 + 房间预测 + 可行性 + 约束违反
   - 早停策略：验证损失不再下降时停止

7. **评估**
   - 计算测试集的准确率
   - 评估可行性分数

8. **推理与约束处理**
   - 对新instance进行推理
   - 硬约束投影：确保无冲突
   - 软约束修复：迭代改进

---

## ⚙️ 配置调整

### 修改训练参数

编辑 `src/graph_learning/scheme_i/train.py` 中的配置部分：

```python
# 修改instance
INSTANCE = "mary-spr17"  # 改为其他instance

# 修改输出目录
RESULTS_FOLDER = "/your/custom/path"
```

### 修改GNN模型配置

编辑 `src/graph_learning/scheme_i/config.py`：

```python
config = get_default_config()

# 修改GNN架构
config['gnn_model']['encoder_type'] = 'GAT'  # 改为GAT
config['gnn_model']['num_layers'] = 4        # 增加层数
config['gnn_model']['hidden_dim'] = 128      # 增加隐层维度

# 修改训练超参数
config['training']['num_epochs'] = 50
config['training']['learning_rate'] = 0.001
config['training']['batch_size'] = 32
config['training']['loss_weights']['constraint_violation'] = 2.0

# 在train.py中使用
best_model = trainer.train(model, graph_data)
```

---

## 📊 预期输出

### 训练日志示例

```
2026-03-18 10:30:45 - scheme_i - INFO - ================================================================================
2026-03-18 10:30:45 - scheme_i - INFO - 方案I：约束冲突图 + GNN学习 - 训练启动
2026-03-18 10:30:45 - scheme_i - INFO - ================================================================================

[Step 1] 加载数据...
2026-03-18 10:30:46 - scheme_i - INFO - Instance loaded: 100 classes, 20 rooms, 5 days, 10 times

[Step 2] 分析已求解的solutions...
2026-03-18 10:30:47 - scheme_i - INFO - Loading 23 solutions from /data/solutions/yach-fal17
2026-03-18 10:30:50 - scheme_i - INFO - Successfully loaded 23 solutions
2026-03-18 10:30:50 - scheme_i - INFO - Cost statistics: mean=456.34, std=23.45, min=412.10, max=489.20
2026-03-18 10:30:50 - scheme_i - INFO - Constraint conflict pairs: 245
2026-03-18 10:30:50 - scheme_i - INFO - Average conflict strength: 0.0234

[Step 3] 构建约束冲突图...
2026-03-18 10:30:51 - scheme_i - INFO - Building constraint conflict graph...
2026-03-18 10:30:51 - scheme_i - INFO - Graph: 100 nodes, 245 edges, density=0.0496

[Step 5] 构建GNN模型...
2026-03-18 10:30:52 - scheme_i - INFO - Initialized GCN encoder with 3 layers, hidden_dim=64
2026-03-18 10:30:52 - scheme_i - INFO - ConstraintConflictGNN initialized: encoder=GCN, hidden_dim=64, num_time_slots=50, num_rooms=20
2026-03-18 10:30:52 - scheme_i - INFO - Model created with 20,164 parameters

[Step 6] 开始训练...
2026-03-18 10:30:52 - scheme_i - INFO - Starting training for 100 epochs, lr=0.001
2026-03-18 10:31:02 - scheme_i - INFO - Epoch 10: train_loss=0.856342
2026-03-18 10:31:47 - scheme_i - INFO - Epoch 50: val_loss=0.234564 (best)
...
2026-03-18 10:35:30 - scheme_i - INFO - Early stopped at epoch 87

[Step 7] 评估模型...
2026-03-18 10:35:31 - scheme_i - INFO - time_accuracy: 0.7234
2026-03-18 10:35:31 - scheme_i - INFO - room_accuracy: 0.6891
2026-03-18 10:35:31 - scheme_i - INFO - avg_feasibility_score: 0.8654

[Step 8] 推理与约束处理...
2026-03-18 10:35:32 - scheme_i - INFO - Projecting GNN predictions to feasible domain...
2026-03-18 10:35:32 - scheme_i - INFO - Projection completed: 100 classes assigned
2026-03-18 10:35:32 - scheme_i - INFO - Starting constraint repair (max_iterations=5)...
2026-03-18 10:35:32 - scheme_i - INFO - Repair completed with cost=45.34

================================================================================
训练完成！
================================================================================
```

---

## 🔍 调试技巧

### 常见问题

#### 问题1：找不到PyTorch Geometric

```bash
# 解决方案：
pip install torch_geometric torch_scatter torch_sparse torch_cluster
```

#### 问题2：内存不足

```python
# 在train.py中减小数据：
trainer.prepare_data(
    graph_data, 
    solutions[:5],  # 只使用前5个solutions
    train_ratio=0.7
)
```

#### 问题3：训练很慢

```python
# 减少GNN层数或隐维度
config['gnn_model']['num_layers'] = 2
config['gnn_model']['hidden_dim'] = 32
```

### 启用调试模式

编辑 `src/graph_learning/scheme_i/config.py`：

```python
config['debug']['enabled'] = True
config['debug']['verbose'] = True
config['debug']['visualize_graph'] = True
```

---

## 📈 进阶使用

### 使用不同的GNN架构

```python
# 在train.py中
config['gnn_model']['encoder_type'] = 'GAT'
config['gnn_model']['num_heads'] = 8
```

支持的架构：
- `'GCN'`: Graph Convolutional Network
- `'GAT'`: Graph Attention Network
- `'GraphSAGE'`: GraphSAGE

### 使用强化学习微调

```python
# 在训练之后添加RL微调（待实现）
# 使用REINFORCE或PPO直接优化调度质量
```

### 生成最终调度

```python
from src.utils.Solution_writter import solution_writer

# 使用assignment生成XML格式的解
writer = solution_writer(reader, assignment)
writer.write_solution('schedule.xml')
```

---

## 📚 更多资源

- 详细设计文档：[docs/SCHEME_I_CONSTRAINT_GRAPH_GNN.md](../../../docs/SCHEME_I_CONSTRAINT_GRAPH_GNN.md)
- 接口文档：[src/graph_learning/common/base_interfaces.py](../common/base_interfaces.py)
- 使用示例：[src/graph_learning/scheme_i/example_usage.py](./example_usage.py)

---

## 💡 下一步

1. **实验不同的超参数**
   - 尝试不同的GNN架构和hidden dimension
   - 调整损失函数权重

2. **集成其他方案**
   - 方案II：时间-房间二部图学习
   - 方案III：强化学习预热

3. **性能优化**
   - 实现模型蒸馏
   - 添加knowledge distillation

4. **部署**
   - 保存trained model
   - 创建inference endpoint
   - 集成到scheduling系统

---

## ❓ 常见问题

**Q: GNN训练需要多长时间？**
A: 取决于instance大小。小instance(100类左右)通常5-10分钟，大instance可能需要30分钟以上。

**Q: 可以使用GPU加速吗？**
A: 可以！编辑config.py中的device配置：
```python
config['device']['type'] = 'cuda'
config['device']['gpu_id'] = 0
```

**Q: 如何加载已保存的模型继续训练？**
A: 
```python
model.load_state_dict(torch.load('results/scheme_i_yach-fal17/best_model.pt'))
trainer.train(model, graph_data, num_epochs=50)
```

**Q: 需要多少个solutions来获得好的先验知识？**
A: 最少5-10个，推荐20个以上。更多solutions可以提供更丰富的约束模式信息。
