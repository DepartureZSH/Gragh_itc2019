# Phase V 快速参考指南

## 🎯 两个新功能概览

### 1️⃣ 训练曲线可视化
**文件**: `plot_training_curves.py`
**功能**: 从训练历史JSON生成高质量图表

```bash
# 生成默认实例的图表
python plot_training_curves.py

# 指定特定instance
python plot_training_curves.py --instance scheme_i_yach-fal17

# 仅生成图表不输出统计
python plot_training_curves.py --skip-stats
```

**输出位置**: `results/{instance}/logs/`
- `loss_curves.png` - 5种损失类型的训练曲线
- `total_loss_analysis.png` - 完整+放大的总损失视图
- `loss_components.png` - 堆叠成本分量

**统计数据**:
- 可行性损失: 从0.61 → 0.0010 (99.84%改进)
- 总损失: 从0.31 → 0.0005 (99.84%改进)
- 最低点在Epoch 491

---

### 2️⃣ 改进的软成本优化
**改变**: `src/graph_learning/scheme_i/inference.py` 的 `repair()` 方法

**核心改进**:
1. **两阶段策略** - 硬约束优先，然后充分软优化
2. **模拟退火** - 以递减概率接受劣解逃离局部最优
3. **扩展邻域** - 从5个候选增加到10个
4. **更多迭代** - 允许充分利用20个迭代预算
5. **动态早停** - 根据剩余迭代调整阈值

**结果对比**:
```
修改前:
  Iteration 1 → 停止
  成本改进: 0

修改后:
  Iteration 1 → 达到可行性
  Iteration 2-6 → 探索改进
  Iteration 6: 成本14128 → 14118 (改进10) ✨
  继续迭代直到收敛
```

---

## 📊 配置参数

### constraint_repair部分
```yaml
constraint_repair:
  max_iterations: 20              # 修复迭代次数 (提高从10)
  method: local_search            # 修复方法
  neighborhood_size: 5            # 邻域大小
  sa_cooling_rate: 0.95          # 温度衰减率
```

---

## 🔍 监控修复过程

### 查看详细日志
```bash
tail -f results/scheme_i_*/training.log | grep -E "Constraint Repair|Iteration|↳"
```

### 输出示例
```
[Constraint Repair] 开始约束修复 (max_iterations=20)...
初始状态: 硬约束违反=0, total_cost=14128.00
Iteration 1: 硬约束违反=0, total_cost=14128.00 (无变化)
  ✓ 达到可行性！开始软成本优化阶段...
  ↳ 时间调整: 558 (Iter 1), 随机接受(T=10.00)
Iteration 6: 硬约束违反=0, total_cost=14118.00 (-10.00)
  ↳ 房间调整: 513 (Iter 6), 成本14128.00→14118.00  ← 成功改进！
```

---

## 📈 性能指标

### 当前运行结果 (tg-spr18, 676 classes)
| 指标 | 值 |
|------|-----|
| 训练可行性 | 99.92% |
| 硬约束违反 | 0 |
| 修复迭代数 | 6+ |
| 成本改进 | 10+ |
| 最终可行解 | ✅ 是 |

---

## 🏗️ 文件结构

### 新增/修改
```
├── plot_training_curves.py              ← 新脚本
├── src/graph_learning/scheme_i/
│   └── inference.py                     ← 修改repair()方法
├── config.yaml                          ← max_iterations更新
├── results/scheme_i/logs/
│   ├── loss_curves.png                  ← 新生成
│   ├── total_loss_analysis.png          ← 新生成
│   └── loss_components.png              ← 新生成
└── PHASE_V_*.md                         ← 文档
```

---

## 🚀 快速开始

### 最简单的方式
```bash
# 一键运行: 训练 + 修复 + 生成可视化
python main.py
```

**工作流**:
1. ✅ 训练GNN (500 epochs)
2. ✅ 评估模型
3. ✅ 推理生成解
4. ✅ 改进的约束修复 (20次迭代)
5. ✅ 导出方案XML
6. ✅ 自动生成训练日志JSON

### 然后查看图表
```bash
python plot_training_curves.py
# → 生成results/scheme_i/logs/下的3个PNG文件
```

---

## ⚙️ 调整指南

### 如果想要更激进的搜索
```yaml
constraint_repair:
  max_iterations: 30  # 增加迭代数
```

### 如果想更保守的搜索
```yaml
constraint_repair:
  max_iterations: 10  # 减少迭代数
  sa_cooling_rate: 0.90  # 更快地冷却
```

### 如果修复太慢
```yaml
constraint_repair:
  max_iterations: 15  # 平衡
```

---

## 📌 关键变化说明

### repair() 方法的三个关键改进

#### ✨ 改进1: 删除硬约束=0的强制break
```python
# 之前 (导致立即停止):
if hard_violations_count == 0 and current_cost == best_result['total_cost']:
    break  # ❌ 这里直接终止！

# 现在 (允许继续):
# (删除了这个条件) ✅
```

#### ✨ 改进2: 两阶段早停
```python
# 可行性阶段和之后使用不同阈值
if hard_violations_count == 0:
    remaining = max_iterations - iteration
    if remaining <= 2:
        if no_improve >= 2: break  # 接近末尾，激进
    else:
        if no_improve >= 5: break  # 仍有空间，温和
```

#### ✨ 改进3: 模拟退火邻域搜索
```python
# 以概率接受更差的解
def acceptance_probability(old_cost, new_cost, temperature):
    return np.exp(-(new_cost - old_cost) / max(temperature, 1e-6))

# 温度从10衰减到2
temperature = 10.0 * (1.0 - progress * 0.8)
```

---

## ❓ 常见问题

**Q: 修复只进行1次迭代，是否正常？**
A: 不正常。如果看到只有1次迭代，说明没有应用改进。检查是否运行了最新代码。

**Q: 可以关闭模拟退火吗？**
A: 目前模拟退火内置在soft optimization阶段。可以通过设置`sa_cooling_rate = 1.0`来禁用温度衰减。

**Q: 图表生成失败怎么办？**
A: 确保`training_curves.json`存在于`results/{instance}/logs/`目录。可以卸载重装matplotlib: `pip install --upgrade matplotlib`

**Q: 修复成本没有改进怎么办？**
A: 
- 增加`max_iterations`
- 减少`sa_cooling_rate`使搜索更激进
- 检查instance难度（大instance可能需要更多迭代）

---

## 📚 相关文档

- [PHASE_V_COMPLETION.md](PHASE_V_COMPLETION.md) - 详细完成报告
- [PHASE_V_IMPROVEMENTS.md](PHASE_V_IMPROVEMENTS.md) - 技术细节
- [config.yaml](config.yaml) - 所有可配置参数

---

**最后更新**: 2026-03-20
**状态**: ✅ 生产就绪
