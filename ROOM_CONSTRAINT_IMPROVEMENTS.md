## 🔧 房间约束检测改进总结

### 问题定义

#### Phase 6初始问题
训练日志显示未检测的约束违反：
```
WARN: Clazz 374 need a room.              ← RoomUnassigned
ERROR: Unable to assign 513 to R19        ← RoomUnavailable (房间时间冲突)
ERROR: Unable to assign 558 to R22
```

#### Phase 6扩展问题
即使RoomUnassigned和RoomUnavailable被检测和修复，仍缺少对**RoomConflicts**（同房间课程时间冲突）的显式检测：
```
示例：Room R5在时间T3安排了课程C123
     如果同时也在R5的T3安排C456 → RoomConflicts！
     但原有约束列表中没有明确定义这个冲突
```

### 解决方案

#### ✅ 改进1: 扩展约束评估 - RoomUnassigned & RoomUnavailable (线537-585)
在 `_evaluate_assignment()` 中添加：

1. **RoomUnassigned 硬约束检测**
   ```python
   if class_info.get('room_required', False) and room_idx == -1:
       result['hard_violations'].append({'type': 'RoomUnassigned', ...})
   ```

2. **RoomUnavailable 硬约束检测**
   ```python
   # 检查房间unavailable时间与课程时间冲突
   for unavail in room_info.get('unavailable', []):
       if (week_overlap) and (day_overlap) and (time_overlap):
           result['hard_violations'].append({'type': 'RoomUnavailable', ...})
   ```

#### ✅ 改进2: 优化修复策略 (线351-410)
在修复循环中优先处理房间约束：

```python
if hard_violations_count > 0:
    special_violations = [v for v in current_result['hard_violations']
                         if v.get('type') in ['RoomUnassigned', 'RoomUnavailable']]
    
    if special_violations:
        # RoomUnassigned: 分配房间

In `_evaluate_assignment()` 中添加：

1. **RoomUnassigned 硬约束检测** (线137-564)
   ```python
   if class_info.get('room_required', False) and room_idx == -1:
       result['hard_violations'].append({'type': 'RoomUnassigned', ...})
   ```

2. **RoomUnavailable 硬约束检测** (线566-685)
   ```python
   # 检查房间unavailable时间与课程时间冲突
   for unavail in room_info.get('unavailable', []):
       if (week_overlap) and (day_overlap) and (time_overlap):
           result['hard_violations'].append({'type': 'RoomUnavailable', ...})
   ```

3. **RoomConflicts 硬约束检测** (线687-741) - 新增
   ```python
   # 同房间的课程时间冲突检测
   room_occupancy = defaultdict(list)  # room_id -> [(cid, time), ...]
   for room_id, occupancies in room_occupancy.items():
       for i, (cid1, time1) in enumerate(occupancies):
           for cid2, time2 in occupancies[i+1:]:
               if week_overlap and day_overlap and time_slot_overlap:
                   result['hard_violations'].append({
                       'type': 'RoomConflicts',
                       'room_id': room_id,
                       'classes': [cid1, cid2]
                   })
   ```

#### ✅ 改进2: 优化修复策略 (线354-465)
在修复循环中优先处理房间约束，包括三类房间相关的硬约束：

```python
if hard_violations_count > 0:
    # 优先处理特殊的房间约束
    special_violations = [v for v in current_result['hard_violations']
                         if v.get('type') in ['RoomUnassigned', 'RoomUnavailable', 'RoomConflicts']]
    
    if special_violations:
        # 1. RoomUnassigned: 分配房间
        if violation_type == 'RoomUnassigned':
            for new_room_idx in range(len(room_options)):
                if is_valid: ↳ 房间分配: C → 房间X; break
        
        # 2. RoomUnavailable: 改时间 > 改房间
        elif violation_type == 'RoomUnavailable':
            # 优先试改时间
            for new_time_idx: if is_valid: ↳ 时间调整; break
            # 再试改房间
            if not improved:
                for new_room_idx: if is_valid: ↳ 房间更换; break
        
        # 3. RoomConflicts: 改时间 > 改房间（新增）
        elif violation_type == 'RoomConflicts':
            # 优先分离时间
            for new_time_idx: if is_valid: ↳ 时间调整: C → 时间选项; break
            # 再试分到不同房间
            if not improved:
                for new_room_idx: if is_valid: ↳ 房间更换: C → 房间（分离冲突）; break
    else:
        # 处理其他普通约束（交换策略）
```

### 改进对比

| 项 | Phase 5前 | Phase 6(A) | Phase 6(B) |
|----|---------|-----------|-----------| 
| RoomUnassigned检测 | ❌ | ✅ | ✅ |
| RoomUnavailable检测 | ❌ | ✅ | ✅ |
| RoomConflicts检测 | ❌ | ❌ | ✅ |
| 修复策略多样性 | 仅交换 | +时间调整+房间分配 | +房间冲突分离 |
| 优先级处理 | 无 | 有3优先级 | 有4优先级 |

### 文件修改统计
- `src/graph_learning/scheme_i/inference.py` (约191行新增/修改)
  - _evaluate_assignment: +53行（RoomConflicts检测）
  - repair特殊约束列表: +40行（RoomConflicts修复）
- `ROOM_CONFLICTS_DETECTION.md` (新建，详细实现文档)

### 验证步骤
```bash
python main.py
# 观察日志显示：
#   [Constraint Repair] 开始约束修复...
#   初始状态: 硬约束违反=3, total_cost=14200
#   
#   [第1次] 硬约束=3 → 2 (改进)
#     ↳ 房间分配: C374 → 房间X              ← RoomUnassigned处理
#   [第2次] 硬约束=2 → 1 (改进)
#     ↳ 时间调整: C513 → 时间选项Y (避免房间不可用)  ← RoomUnavailable处理
#   [第3次] 硬约束=1 → 0 (改进，达到可行性)
#     ↳ 时间调整: C558 → 时间选项Z (避免房间R22冲突)  ← RoomConflicts处理
#   
#   [修复完成] 硬约束违反=0, total_cost=14215.50
```

### 预期效果
- ✅ RoomUnassigned、RoomUnavailable 和 RoomConflicts 约束被完全捕获
- ✅ 修复器主动处理三类房间相关约束
- ✅ 最终解中消除房间相关约束违反
- ✅ 解的可行性（feasibility）接近100%
- ✅ Total cost在约束满足的前提下最小化

### 关键实现细节

#### RoomConflicts检测中的位运算优化
```python
week_int1 = int(week_bits1, 2)  # 二进制周向量转十进制
week_int2 = int(week_bits2, 2)
if (week_int1 & week_int2) and (day_int1 & day_int2):
    # 一次位运算检查8个周和7个天的重叠
    # 等价于O(56)次的布尔比较，效率提升
```

#### 修复顺序的优先级设计
1. RoomUnassigned（必须分配，无选择）
2. RoomUnavailable（调整时间比更换房间代价小）
3. RoomConflicts（同上，调整时间优于分离到新房间）
4. 其他约束（使用通用的交换策略）

这样的优先级确保了修复的高效性和成本控制。

