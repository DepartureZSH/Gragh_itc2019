#!/usr/bin/env python3
"""
方案I在多实例上的快速测试脚本
用法: python test_scheme_i_multiinstance.py
"""

import os
import sys
import subprocess
from pathlib import Path

# 可用的测试实例列表
AVAILABLE_INSTANCES = [
    "yach-fal17",      # 已完成
    "mary-spr17",      # 417课程
    "agh-ggis-spr17",  # 另一个实例
    "tg-fal17",        # 另一个实例
]

def run_instance(instance_name: str) -> bool:
    """
    在单个实例上运行方案I
    
    Args:
        instance_name: 实例名称
        
    Returns:
        成功与否
    """
    print(f"\n{'='*60}")
    print(f"正在测试实例: {instance_name}")
    print(f"{'='*60}")
    
    # 读取原train.py
    train_py_path = "src/graph_learning/scheme_i/train.py"
    with open(train_py_path, 'r') as f:
        content = f.read()
    
    # 临时修改INSTANCE变量
    original_instance_line = 'INSTANCE = "yach-fal17"'
    new_instance_line = f'INSTANCE = "{instance_name}"'
    
    if original_instance_line not in content:
        print(f"错误: 找不到实例定义行。请检查文件第57行附近")
        return False
    
    modified_content = content.replace(original_instance_line, new_instance_line)
    
    # 创建临时脚本
    temp_script = f"temp_train_{instance_name}.py"
    with open(temp_script, 'w') as f:
        f.write(modified_content)
    
    try:
        # 执行
        print(f"执行: python {temp_script}")
        result = subprocess.run(
            [sys.executable, temp_script],
            capture_output=True,
            text=True,
            timeout=300
        )
        
        if result.returncode == 0:
            print(f"✅ {instance_name} 成功")
            # 提取关键信息
            if "Hard constraint violations: 0" in result.stdout:
                print(f"   硬约束违反: 0 ✅")
            if "solution_" in result.stdout:
                print(f"   方案已导出")
            return True
        else:
            print(f"❌ {instance_name} 失败")
            print("标准输出:", result.stdout[-500:] if result.stdout else "无")
            print("标准错误:", result.stderr[-500:] if result.stderr else "无")
            return False
            
    except subprocess.TimeoutExpired:
        print(f"❌ {instance_name} 超时（>300秒）")
        return False
    except Exception as e:
        print(f"❌ {instance_name} 异常: {e}")
        return False
    finally:
        # 清理临时脚本
        if os.path.exists(temp_script):
            os.remove(temp_script)

def check_instance_exists(instance_name: str) -> bool:
    """检查实例数据文件是否存在"""
    xml_path = f"data/instances/{instance_name}.xml"
    return os.path.exists(xml_path)

def main():
    """主函数"""
    print("方案I多实例快速测试")
    print("=" * 60)
    
    # 检查可用实例
    available = []
    unavailable = []
    
    print("\n检查实例文件...")
    for inst in AVAILABLE_INSTANCES:
        if check_instance_exists(inst):
            available.append(inst)
            print(f"  ✅ {inst}")
        else:
            unavailable.append(inst)
            print(f"  ❌ {inst} (文件不存在)")
    
    if not available:
        print("\n错误: 没有可用的实例文件")
        return
    
    # 运行测试
    print(f"\n即将测试 {len(available)} 个实例...")
    results = {}
    
    for instance_name in available:
        success = run_instance(instance_name)
        results[instance_name] = success
    
    # 生成报告
    print(f"\n{'='*60}")
    print("测试报告")
    print(f"{'='*60}")
    
    success_count = sum(1 for v in results.values() if v)
    total_count = len(results)
    
    for instance_name, success in results.items():
        status = "✅ 成功" if success else "❌ 失败"
        print(f"{instance_name:20s} {status}")
    
    print(f"\n总计: {success_count}/{total_count} 成功")
    
    if success_count == total_count:
        print("\n🎉 所有测试通过！方案I可用于多实例场景")
    else:
        print(f"\n⚠️  {total_count - success_count} 个测试失败，请检查日志")

if __name__ == "__main__":
    main()
