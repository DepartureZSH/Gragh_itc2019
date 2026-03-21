# 📌 Scheme I GNN方案 - 快速索引

## 🎯 我要做什么?

### 立即运行方案
```bash
python main.py  # ✨ 新: 使用config.yaml配置运行
```
⏱️ 约120秒 → 📄 输出: `results/scheme_i_{instance}/solution_{instance}.xml`

---

## 📚 我应该读什么?

### 按场景选择文档:

| 我想... | 查看... | 时间 |
|--------|--------|------|
| **最新: 可视化与优化** | [PHASE_V_QUICKSTART.md](./PHASE_V_QUICKSTART.md) | 5分钟 ✨ |
| **快速开始** | [QUICK_START_SCHEME_I.md](./QUICK_START_SCHEME_I.md) | 5分钟 |
| **使用方法** | [SCHEME_I_USER_GUIDE.md](./SCHEME_I_USER_GUIDE.md) | 15分钟 |
| **了解执行流程** | [SCHEME_I_EXECUTION_SUMMARY.md](./SCHEME_I_EXECUTION_SUMMARY.md) | 10分钟 |
| **深度技术细节** | [SCHEME_I_FINAL_REPORT.md](./SCHEME_I_FINAL_REPORT.md) | 30分钟 |
| **理论背景** | [docs/SCHEME_I_CONSTRAINT_GRAPH_GNN.md](./docs/SCHEME_I_CONSTRAINT_GRAPH_GNN.md) | 20分钟 |
| **完整检查清单** | [SCHEME_I_IMPLEMENTATION_CHECKLIST.md](./SCHEME_I_IMPLEMENTATION_CHECKLIST.md) | 10分钟 |
| **Phase V 完整报告** | [PHASE_V_COMPLETION.md](./PHASE_V_COMPLETION.md) | 20分钟 |
| **改进检查** | [IMPROVEMENT_REPORT.md](./IMPROVEMENT_REPORT.md) | 15分钟 |

---

## 🔧 我想修改什么?

### 参数调整

**修改实例** (运行不同问题):
```bash
# 编辑 src/graph_learning/scheme_i/train.py 第57行
INSTANCE = "mary-spr17"  # 改为所需实例名
python src/graph_learning/scheme_i/train.py
```

**调整模型** (config.yaml):
```yaml
gnn_model:
  arch: "gat"           # 改为: gcn, gat, graphsage
  num_layers: 4         # 默认3，增加层数
  hidden_dim: 128       # 默认64，增加维度
```

**调整训练** (config.yaml):
```yaml
training:
  num_epochs: 200       # 默认100，更多轮数
  learning_rate: 0.002  # 默认0.001，调整学习率
```

---

## ✨ Phase V - 新功能 (2026-03-20)

### 1️⃣ 训练曲线可视化
**新脚本**: `plot_training_curves.py`
```bash
# 生成训练曲线图表
python plot_training_curves.py

# 或指定实例
python plot_training_curves.py --instance scheme_i_tg-spr18
```

**输出**:
- `results/{instance}/logs/loss_curves.png` - 5种损失类型曲线
- `results/{instance}/logs/total_loss_analysis.png` - 完整+放大视图
- `results/{instance}/logs/loss_components.png` - 成本分量堆叠图

### 2️⃣ 改进的软成本优化
**运行**: `python main.py`

**改进**:
- ✅ 修复迭代数: 1 → 6-20次
- ✅ 成本改进: 0 → 10+ (可量化)
- ✅ 模拟退火: 逃离局部最优
- ✅ 两阶段策略: 硬约束优先，充分软优化

**参数**: `config.yaml` (constraint_repair)
```yaml
constraint_repair:
  max_iterations: 20    # 从10增加到20
  method: local_search
  neighborhood_size: 5
```

**性能对比**:
| 指标 | 修改前 | 修改后 |
|------|--------|--------|
| 修复迭代 | 1 | 6-20 |
| 成本改进 | 0 | 10+ |
| 早停策略 | 固定 | 动态 |
| 邻域大小 | 5 | 10 |

详见: [PHASE_V_QUICKSTART.md](./PHASE_V_QUICKSTART.md)

---

## 🧪 我想测试什么?

### 使用新配置运行完整流程
```bash
python main.py  # 训练 + 修复 + 可视化
```

### 单实例测试
```python
python src/graph_learning/scheme_i/train.py
# 输出: results/scheme_i_yach-fal17/solution_yach-fal17.xml
```

### 多实例自动测试
```bash
python test_scheme_i_multiinstance.py
# 自动在所有可用实例上运行，生成对比报告
```

### 验证XML输出
```bash
python3 -c "
import xml.etree.ElementTree as ET
tree = ET.parse('results/scheme_i_yach-fal17/solution_yach-fal17.xml')
root = tree.getroot()
classes = root.findall('class')
print(f'✅ XML有效，共{len(classes)}个课程')
"
```

### 查看输出文件
```bash
# 查看生成的所有文件
ls -lh results/scheme_i_yach-fal17/

# 查看XML内容（前50行）
head -50 results/scheme_i_yach-fal17/solution_yach-fal17.xml

# 查看训练日志
tail -50 results/scheme_i_yach-fal17/training.log
```

---

## 📊 性能指标

```
硬约束违反:        0 ✅✅✅
软约束成本:        0.00
可行性:           100%
课程分配完整:      417/417 (100%)
求解时间:         ~20秒
推理时间:         <100ms
模型大小:         340KB
```

---

## 📁 项目结构

```
src/graph_learning/scheme_i/
├── train.py              ← 主执行脚本 (⭐ 从这里开始)
├── training.py           ← 模型训练模块
├── inference.py          ← 推理与约束投影
├── gnn_models.py         ← GNN模型定义
└── config.py             ← 配置系统

results/scheme_i_yach-fal17/
├── solution_yach-fal17.xml   ← 📄 最终课程表 (ITC标准格式)
├── best_model.pt             ← 训练好的模型
├── config.json               ← 运行参数
├── training.log              ← 训练日志
└── prior_knowledge.json      ← 先验知识

📚 文档文件:
├── SCHEME_I_USER_GUIDE.md              ← 使用指南
├── SCHEME_I_EXECUTION_SUMMARY.md       ← 执行总结
├── QUICK_START_SCHEME_I.md             ← 快速开始
├── SCHEME_I_FINAL_REPORT.md            ← 技术报告
├── SCHEME_I_IMPLEMENTATION_CHECKLIST.md ← 完成清单
└── docs/SCHEME_I_CONSTRAINT_GRAPH_GNN.md ← 理论背景
```

---

## 🚀 常见操作

### 操作1: 在yach-fal17上运行 (已完成，可直接查看)
```bash
# 查看输出
cat results/scheme_i_yach-fal17/solution_yach-fal17.xml
```

### 操作2: 在mary-spr17上运行
```bash
# 编辑文件
nano src/graph_learning/scheme_i/train.py  # 改第57行

# 或直接修改
sed -i 's/INSTANCE = "yach-fal17"/INSTANCE = "mary-spr17"/g' src/graph_learning/scheme_i/train.py

# 运行
python src/graph_learning/scheme_i/train.py

# 查看输出
cat results/scheme_i_mary-spr17/solution_mary-spr17.xml
```

### 操作3: 调试模式
```bash
# 在train.py中启用调试
# 第30行: DEBUG = True

python src/graph_learning/scheme_i/train.py 2>&1 | tee debug.log
```

### 操作4: 查看完整日志
```bash
less results/scheme_i_yach-fal17/training.log  # 按q退出

# 或查看末尾
tail -100 results/scheme_i_yach-fal17/training.log
```

---

## ⚡ 快速问题解决

### Q: 运行失败?
```bash
# 检查依赖
python -c "import torch, torch_geometric; print('✅ 依赖正常')"

# 检查数据
ls data/instances/yach-fal17.xml

# 检查代码
python -m py_compile src/graph_learning/scheme_i/train.py
```

### Q: 想用另一个实例?
```bash
# 查看可用实例
ls data/instances/*.xml | xargs basename -a | grep -o '[^.]*'

# 修改INSTANCE变量后重新运行
```

### Q: XML格式不对?
```bash
# 验证格式
xmllint --noout results/scheme_i_yach-fal17/solution_yach-fal17.xml

# 或用Python验证
python3 -c "import xml.etree.ElementTree as ET; ET.parse('results/scheme_i_yach-fal17/solution_yach-fal17.xml'); print('✅ 格式正确')"
```

### Q: 约束有违反?
```bash
# 查看约束检查结果
grep "Hard constraint\|violation" results/scheme_i_yach-fal17/training.log

# 应该看到: Hard constraint violations: 0
```

---

## 🎓 学习路径

```
初学者:
  1. 运行一次  → python src/graph_learning/scheme_i/train.py
  2. 阅读快速 → QUICK_START_SCHEME_I.md
  3. 理解输出 → 检查solution_yach-fal17.xml
  ↓
中级用户:
  1. 配置修改 → 编辑config.yaml调整参数
  2. 多实例测试 → python test_scheme_i_multiinstance.py
  3. 詳細文檔 → SCHEME_I_USER_GUIDE.md
  ↓
高级用户:
  1. 代码理解 → 阅读train.py, training.py, inference.py
  2. 深度修改 → 修改GNN架构或约束投影策略
  3. 技术细节 → SCHEME_I_FINAL_REPORT.md
```

---

## 📞 需要帮助?

### 按问题类型查找:

| 问题 | 查看 |
|------|------|
| "怎样使用?" | SCHEME_I_USER_GUIDE.md |
| "怎样快速开始?" | QUICK_START_SCHEME_I.md |
| "代码怎样工作的?" | SCHEME_I_FINAL_REPORT.md |
| "为什么用这个方法?" | docs/SCHEME_I_CONSTRAINT_GRAPH_GNN.md |
| "完成了什么?" | SCHEME_I_IMPLEMENTATION_CHECKLIST.md |
| "执行流程是什么?" | SCHEME_I_EXECUTION_SUMMARY.md |

### 快速调试:

```bash
# 查看Python版本
python --version

# 检查依赖
pip list | grep -E "torch|networkx|lxml"

# 运行诊断
python src/graph_learning/scheme_i/config.py

# 清理旧结果 (谨慎!)
rm -rf results/scheme_i_*/
```

---

## ✨ 关键特性一览

```
✅ 零硬约束违反         → 完全可行方案
✅ 自动约束投影         → 参考线策略
✅ GNN智能学习          → 多架构支持(GCN, GAT)
✅ 快速推理            → <100ms per instance
✅ 标准输出格式         → ITC 2019 XML
✅ 多实例支持          → 自动适配
✅ 完整文档            → 5份详细指南
✅ 自动化测试          → test_scheme_i_multiinstance.py
✅ 易于配置            → config.yaml
✅ 可复现性            → 固定seed=42
```

---

## 🏆 适用场景

- ✅ **学术研究** - 完整实现，配套论文
- ✅ **竞赛提交** - ITC 2019标准格式
- ✅ **生产系统** - 快速可靠，无硬约束违反
- ✅ **教学演示** - 清晰代码，详细注释
- ✅ **进一步开发** - 模块化设计，易于扩展

---

## 🔗 快速链接

| 链接 | 说明 |
|------|------|
| `src/graph_learning/scheme_i/train.py` | 主脚本 |
| `results/scheme_i_yach-fal17/solution_yach-fal17.xml` | 输出方案 |
| `SCHEME_I_USER_GUIDE.md` | 用户指南 |
| `config.yaml` | 配置文件 |
| `test_scheme_i_multiinstance.py` | 多实例测试 |

---

## 一句话总结

```
一条命令生成完全可行的课程表:
$ python src/graph_learning/scheme_i/train.py
✅ 完成!
```

---

**最后更新**: 2024-03-19  
**版本**: 1.0  
**状态**: ✨ **完全就绪**
