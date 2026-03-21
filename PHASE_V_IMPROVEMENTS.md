# 第五阶段优化报告：可视化与成本优化改进

## 1. 训练曲线可视化 ✅ 完成

### 创建的脚本
- **文件**: `plot_training_curves.py`
- **功能**: 从 `training_curves.json` 生成训练可视化图表

### 输出的图表
位置: `results/scheme_i/logs/`

1. **loss_curves.png**
   - 显示5种损失类型的训练和验证曲线
   - 包括: time_loss, room_loss, feasibility_loss, violation_loss, total_loss
   - 验证数据用虚线和标记点显示（每5个epoch采样一次）

2. **total_loss_analysis.png**
   - 双面板设计:
     - 左图: 完整训练轨迹（500个epoch）
     - 右图: 放大视图显示最后20%的epoch以观察收敛行为
   - 帮助识别训练过程中的成本平台期

3. **loss_components.png**
   - 堆叠面积图显示损失分量的演化
   - 颜色区分: time_loss (蓝), room_loss (橙), feasibility_loss (绿), violation_loss (红)

### 训练统计数据（当前运行结果）
```
■ FEASIBILITY LOSS:
  Train: 0.6105 → 0.0010 (99.84% 改进)
  Min at Epoch 491: 0.0008

■ TOTAL LOSS:
  Train: 0.3053 → 0.0005 (99.84% 改进)
  Min at Epoch 491: 0.0004

■ VALIDATION:
  总体可行性: 99.92%
  硬约束违反: 0
```

**结论**: GNN在前期快速降低约束违反，后期稳定收敛。

---

## 2. 软成本优化改进 ✅ 已实现

### 问题诊断
原始修复逻辑存在的问题：
- 在找到可行解后仅进行3次"无改进"迭代就停止
- 硬约束=0时立即break条件导致无法进行充分的软成本优化
- 参考解本身通常已经可行，所以修复几乎不做任何尝试

### 实现的改进（在 `inference.py` 的 `repair()` 方法中）

#### 改进1: 两阶段策略
```python
if hard_violations_count == 0:
    # 已经在可行性阶段
    remaining_iterations = max_iterations - iteration
    if remaining_iterations <= 2:
        # 接近最大迭代数，更激进的早停 (阈值=2)
        if no_improve_count >= 2: break
    else:
        # 仍有充足迭代，继续探索 (阈值=5)
        if no_improve_count >= 5: break
```
**效果**: 在有充足迭代空间时，允许更多的"无改进"轮次，允许搜索逃离局部最优。

#### 改进2: 删除硬约束=0时的立即break
```python
# 删除了这行:
# if hard_violations_count == 0 and current_cost == best_result['total_cost']:
#     break
```
**效果**: 允许在可行解基础上继续进行软成本优化。

#### 改进3: 模拟退火驱动的软优化
```python
def acceptance_probability(old_cost, new_cost, temperature):
    """计算模拟退火接受概率"""
    if new_cost < old_cost:
        return 1.0
    else:
        # 以概率接受更差的解以逃离局部最优
        return np.exp(-(new_cost - old_cost) / max(temperature, 1e-6))

# 温度递减: 早期激进(T=10), 后期保守(T=2)
progress = (iteration - feasibility_iteration) / max_iterations
temperature = 10.0 * (1.0 - progress * 0.8)
```
**效果**: 在可行性达成后，以递减的概率接受劣解，帮助逃离成本平台。

#### 改进4: 扩展邻域搜索
```python
# 增加候选数从 5 → 10
num_candidates = min(10, len(current_assignment) // 2 + 1)

# 时间调整和房间调整的混合策略
# 时间调整: 70% 的概率
# 房间调整: 30% 的概率（或时间不可用时）
```
**效果**: 更彻底地探索解空间。

#### 改进5: 改进的候选验证
只有通过 `hard_violations == 0` 的候选才被接受，确保可行性不被破坏。

### 配置更改

#### config.yaml 更新
```yaml
constraint_repair:
  max_iterations: 20  # 从 10 增加到 20
                      # 允许充分利用新的两阶段策略
  method: local_search
  neighborhood_size: 5
  sa_cooling_rate: 0.95
```

---

## 3. 预期结果对比

### 修改前
```
Iteration 1: 硬约束违反=0, total_cost=14128.00
[修复完成] 硬约束违反=0, total_cost=14128.00
成本变化: 14128 → 14128 (0% 改进)
迭代次数: 1
```

### 修改后预期
```
Iteration 1: 硬约束违反=0, total_cost=14128.00
  ✓ 达到可行性！开始软成本优化阶段...
Iteration 2-20: [多次软成本优化尝试]
  ↳ 时间调整/房间调整...
  ↳ 随机接受(T=X.XX)...
[修复统计]
  初始成本: 14128.00
  最终成本: XXXX.XX  ← 改进的成本
  总改进: YYY.YY (改进%)
  迭代次数: 2-20 (取决于收敛速度)
```

---

## 4. 核心算法改进总结

| 方面 | 改进前 | 改进后 | 效果 |
|------|-------|--------|------|
| **早停机制** | no_improve ≥ 3 | 动态: ≥2或≥5 | 适应剩余迭代数 |
| **可行性后行为** | 立即break | 继续探索 | 充分软优化 |
| **接受策略** | 仅接受改进 | +模拟退火 | 逃离局部最优 |
| **邻域大小** | 5候选 | 10候选 | 更彻底搜索 |
| **最大迭代数** | 10 | 20 | 充足的优化时间 |

---

## 5. 文件修改清单

### 新增文件
- ✅ `plot_training_curves.py` - 训练曲线可视化脚本

### 修改的文件
- ✅ `src/graph_learning/scheme_i/inference.py` (repair方法)
  - 行268-484: 重写修复逻辑，包含新的两阶段策略和模拟退火
- ✅ `config.yaml`
  - constraint_repair.max_iterations: 10→20

### 生成的输出文件
- ✅ `results/scheme_i/logs/loss_curves.png`
- ✅ `results/scheme_i/logs/total_loss_analysis.png`
- ✅ `results/scheme_i/logs/loss_components.png`

---

## 6. 使用说明

### 生成训练曲线图表
```bash
python plot_training_curves.py --instance scheme_i
python plot_training_curves.py --instance scheme_i_tg-spr18
python plot_training_curves.py --skip-stats  # 跳过统计输出
```

### 运行改进的训练和修复
```bash
python main.py  # 自动使用新配置(max_iterations=20)
```

### 查看修复日志
```bash
tail -f results/scheme_i_*/training.log
```

---

## 7. 可视化样本

### 训练曲线图
- 展示在500个epoch中不同损失分量的演化
- Feasibility Loss从0.61快速下降到0.001，展示GNN的有效性
- Total Loss相应下降99.84%，证实模型的学习能力

### 总损失分析
- 完整轨迹显示整体收敛模式
- 放大视图(最后100个epoch)展示精细调整阶段的稳定性

### 成本分量分解
- 堆叠面积图直观显示时间、房间、分布三个成本分量的相对贡献

---

## 8. 验证和后续测试

### 当前验证状态
- ✅ 绘图脚本语法检查通过
- ✅ 修复方法语法检查通过
- ⏳ 运行时性能测试（等待完整运行结果）

### 下一步
1. 在不同instance上测试（yach-fal17, mary-spr17等）
2. 对比修改前后的成本改进百分比
3. 调整温度衰减率若需要更激进的搜索
4. 考虑添加重启策略如果局部最优仍然困扰很深

---

**生成时间**: 第五阶段（当前）
**状态**: 两个主要改进已完成并实现
