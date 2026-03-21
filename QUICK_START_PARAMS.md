# Scheme I GNN 训练系统 - 快速使用指南

## 🚀 快速开始（3步）

### 1️⃣ 修改配置

编辑 `config.yaml`:

```yaml
data:
  instance: yach-fal17           # 改为你的instance名称
  folder: /path/to/your/data

training:
  num_epochs: 100                # 改为你想要的轮数
  learning_rate: 0.001

device:
  type: cpu                       # 改为 'cuda' 使用GPU
```

### 2️⃣ 启动训练

```bash
python main.py
```

### 3️⃣ 查看结果

```bash
# 训练日志
cat results/scheme_i_yach-fal17/training.log

# 最终解决方案
cat results/scheme_i_yach-fal17/solution_yach-fal17.xml

# 训练曲线
cat results/scheme_i/logs/training_curves.json
```

---

## 📁 目录结构

```
Gragh_itc2019/
├── config.yaml                      # ⭐ 主配置文件（修改这个！）
├── main.py                          # ⭐ 入口脚本（运行: python main.py）
├── src/
│   ├── graph_learning/
│   │   └── scheme_i/
│   │       ├── train.py             # 核心训练逻辑
│   │       ├── inference.py         # 推理与约束修复
│   │       ├── config.py            # 默认配置（勿动）
│   │       ├── solution_analyzer.py
│   │       └── ...
│   └── utils/
│       ├── dataReader.py
│       ├── validator.py
│       └── ...
├── data/
│   ├── instances/                   # XML实例文件
│   └── solutions/                   # 参考解决方案
├── results/                         # 训练输出目录
│   └── scheme_i_*/
│       ├── training.log             # 日志
│       ├── best_model.pt            # 模型
│       ├── solution_*.xml           # 最终方案
│       └── config.json              # 保存的配置
└── docs/                            # 文档
    └── ...
```

---

## ⚙️ 主要参数

| 参数 | 位置 | 说明 | 默认值 |
|------|------|------|--------|
| 数据集 | `data.instance` | 要训练的实例 | `yach-fal17` |
| 轮数 | `training.num_epochs` | 训练轮数 | `100` |
| 学习率 | `training.learning_rate` | 学习率 | `0.001` |
| 批大小 | `training.batch_size` | 批大小 | `32` |
| 模型 | `gnn_model.encoder_type` | GCN/GAT | `GCN` |
| 隐层 | `gnn_model.hidden_dim` | 隐层维度 | `64` |
| 设备 | `device.type` | CPU/GPU | `cpu` |

详细参数请参考 [PARAMETER_CONFIG_GUIDE.md](PARAMETER_CONFIG_GUIDE.md)

---

## 📊 常见配置场景

### 快速测试
```bash
# config.yaml
training:
  num_epochs: 10
  hidden_dim: 32
```

### 完整训练
```bash
# config.yaml
training:
  num_epochs: 200
  hidden_dim: 128
  learning_rate: 0.0005
```

### GPU加速
```bash
# config.yaml
device:
  type: cuda
training:
  batch_size: 128
```

---

## 🔍 监控训练

### 实时日志
```bash
tail -f results/scheme_i_yach-fal17/training.log
```

### 训练统计
```bash
# 看到类似的输出：
Epoch 100: val_loss=0.017149 (best)
Feasibility: True
Hard constraint violations: 0
Total cost: 314
```

---

## 📈 输出说明

### 日志文件
```
results/scheme_i_yach-fal17/training.log

[Step 1] 加载数据...
Instance loaded: 417 classes, 33 rooms, 7 days
[Step 2] 分析已求解的solutions...
Successfully loaded 98 solutions
[Step 3] 构建约束冲突图...
Graph: 417 nodes, 248 edges
[Step 4] 准备训练数据...
Train: 291 | Val: 62 | Test: 64
[Step 5] 构建GNN模型...
Model created with 83,067 parameters
[Step 6] 开始训练...
Epoch   5: val_loss=0.339154 (best)
Epoch 100: val_loss=0.017149 (best)
Training completed
[Step 7] 评估模型...
avg_feasibility_score: 0.9624
[Step 8] 推理与约束处理...
Selecting best solution from multiple candidates...
Top 5 solutions cost: [314.00, 314.00, 314.00, 314.00, 314.00]
[Constraint Repair] 开始约束修复...
初始状态: 硬约束违反=0, total_cost=314.00
...
[修复完成] 硬约束违反=0, total_cost=314.00
[Step 9] 保存结果...
Feasibility: True
Hard constraint violations: 0
Total cost: 314
```

### 训练曲线
```
results/scheme_i/logs/training_curves.json
{
  "train_loss": [0.341, 0.234, ..., 0.017],
  "val_loss": [0.339, 0.306, ..., 0.017],
  "epochs": [1, 2, ..., 100]
}
```

### 最终方案
```
results/scheme_i_yach-fal17/solution_yach-fal17.xml
<?xml version="1.0" encoding="UTF-8"?>
<solution ...>
  <schedule ...>
    <class id="c1" day="1" period="10" room="r1"/>
    ...
  </schedule>
</solution>
```

---

## 🔄 工作流程

```
config.yaml 
    ↓
python main.py (启动)
    ↓
main.py 读取 config.yaml
    ↓
train_scheme_i_with_config(config) 执行
    ↓
[Step 1-4] 数据加载与预处理
    ↓
[Step 5-6] 模型构建与训练
    ↓
[Step 7-8] 评估与推理
    ↓
[Step 9] 保存结果到 results/ 目录
```

---

## ❓ 常见问题

**Q: 如何改变instance？**  
A: 修改 `config.yaml` 中的 `data.instance` 字段，例如：
```yaml
data:
  instance: mary-spr17    # 或其他instance名称
```

**Q: 如何使用GPU？**  
A: 修改 `config.yaml`:
```yaml
device:
  type: cuda
  gpu_id: 0
```

**Q: 训练需要多长时间？**  
A: 取决于硬件和参数
- CPU, 100 epochs: ~5分钟
- GPU, 100 epochs: ~1分钟

**Q: 如何加快训练？**  
A: 修改以下参数
```yaml
training:
  batch_size: 128         # 增加批大小
  num_epochs: 50          # 减少轮数
gnn_model:
  num_layers: 2           # 减少层数
  hidden_dim: 32          # 减少隐层
```

**Q: 内存不足怎么办？**  
A: 降低批大小和模型大小
```yaml
training:
  batch_size: 16
gnn_model:
  hidden_dim: 32
```

---

## 🎯 性能目标

理想的训练结果：

```
✅ 可行性 (Feasibility): >= 95%
✅ 硬约束违反: 0
✅ 总成本: 最小化
✅ 训练损失: 收敛到 <= 0.02
```

---

## 📚 详细文档

- [完整参数配置指南](PARAMETER_CONFIG_GUIDE.md) - 所有参数详解
- [Phase IV 优化报告](PHASE_IV_OPTIMIZATION.md) - 最新优化
- [Scheme I 用户指南](SCHEME_I_USER_GUIDE.md) - 详细使用说明
- [README.md](README.md) - 项目总览

---

## ✨ 特点

✅ **参数化配置** - 所有超参数在 config.yaml 中  
✅ **易于使用** - 单条命令启动: `python main.py`  
✅ **完整日志** - 详细的训练和验证日志  
✅ **自动保存** - 模型、配置和结果自动保存  
✅ **可重复性** - 相同配置产生相同结果  
✅ **灵活扩展** - 易于添加新参数或修改配置

---

## 版本历史

| 版本 | 日期 | 说明 |
|------|------|------|
| 2.0 | 2026-03-20 | 完整参数化 ✅ |
| 1.2 | 2026-03-20 | Phase IV 优化 |
| 1.0 | 之前 | 初始实现 |

---

**开始训练**: `python main.py`  
**问题反馈**: 检查 `results/scheme_i_*/training.log`

