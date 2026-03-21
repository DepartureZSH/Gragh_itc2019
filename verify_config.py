#!/usr/bin/env python3
"""
参数化配置系统验证脚本
验证 config.yaml 和 main.py 的正确性
"""

import os
import sys
import yaml
import json
from pathlib import Path

def check_config_yaml():
    """检查 config.yaml 是否有效"""
    print("\n" + "="*60)
    print("1. 检查 config.yaml 格式")
    print("="*60)
    
    config_path = Path(__file__).parent / 'config.yaml'
    
    if not config_path.exists():
        print("❌ config.yaml 不存在！")
        return False
    
    print(f"✅ 文件存在: {config_path}")
    
    try:
        with open(config_path) as f:
            config = yaml.safe_load(f)
        print("✅ YAML 格式有效")
    except Exception as e:
        print(f"❌ YAML 解析错误: {e}")
        return False
    
    return True, config

def check_config_keys(config):
    """检查配置的必需键"""
    print("\n" + "="*60)
    print("2. 检查必需的配置键")
    print("="*60)
    
    required_keys = {
        'data': ['instance', 'folder'],
        'solution': ['output', 'scheme'],
        'training': ['num_epochs', 'learning_rate'],
        'gnn_model': ['encoder_type', 'hidden_dim'],
        'device': ['type'],
    }
    
    for section, keys in required_keys.items():
        if section not in config:
            print(f"❌ 缺少section: {section}")
            return False
        
        for key in keys:
            if key not in config[section]:
                print(f"❌ 缺少参数: {section}.{key}")
                return False
        
        print(f"✅ {section} - 所有必需参数存在")
    
    return True

def check_data_paths(config):
    """检查数据路径是否存在"""
    print("\n" + "="*60)
    print("3. 检查数据路径")
    print("="*60)
    
    data_folder = config['data']['folder']
    instance = config['data']['instance']
    
    # 检查实例文件
    instance_file = os.path.join(data_folder, 'instances', f'{instance}.xml')
    if os.path.exists(instance_file):
        print(f"✅ Instance文件存在: {instance_file}")
    else:
        print(f"⚠️  Instance文件不存在: {instance_file}")
        return False
    
    # 检查解决方案目录
    solutions_dir = os.path.join(data_folder, 'solutions', instance)
    if os.path.isdir(solutions_dir):
        num_solutions = len([f for f in os.listdir(solutions_dir) if f.endswith('.xml')])
        print(f"✅ Solutions目录存在: {solutions_dir} ({num_solutions} 个解决方案)")
    else:
        print(f"⚠️  Solutions目录不存在: {solutions_dir}")
        return False
    
    return True

def check_output_paths(config):
    """检查输出路径是否可写"""
    print("\n" + "="*60)
    print("4. 检查输出路径")
    print("="*60)
    
    output_folder = config['solution']['output']
    
    # 创建输出目录
    try:
        os.makedirs(output_folder, exist_ok=True)
        print(f"✅ 输出目录可用: {output_folder}")
        return True
    except Exception as e:
        print(f"❌ 输出目录创建失败: {e}")
        return False

def check_main_py():
    """检查 main.py 是否有效"""
    print("\n" + "="*60)
    print("5. 检查 main.py 完整性")
    print("="*60)
    
    main_path = Path(__file__).parent / 'main.py'
    
    if not main_path.exists():
        print("❌ main.py 不存在！")
        return False
    
    print(f"✅ main.py 存在")
    
    # 检查关键函数
    with open(main_path) as f:
        content = f.read()
    
    required_functions = [
        'train_scheme_i_with_config',
        'load_cfg',
        'setup_logger',
        'main'
    ]
    
    for func_name in required_functions:
        if f'def {func_name}' in content:
            print(f"✅ 函数存在: {func_name}()")
        else:
            print(f"❌ 函数缺失: {func_name}()")
            return False
    
    return True

def check_parameter_count(config):
    """统计参数总数"""
    print("\n" + "="*60)
    print("6. 参数统计")
    print("="*60)
    
    sections = {
        'device': 2,
        'seed': 1,
        'data': 2,
        'solution': 7,
        'graph_building': 5,
        'node_features': 3,
        'gnn_model': 7,
        'training': 15,
        'constraint_projection': 2,
        'constraint_repair': 4,
        'preprocessing': 3,
        'evaluation': 3,
        'io': 4,
        'debug': 4,
        'data_split': 2,
    }
    
    total = 0
    for section in sections:
        if section in config:
            count = len(config[section]) if isinstance(config[section], dict) else 1
            print(f"  {section}: {count:2d} 参数")
            total += count
        else:
            print(f"  ⚠️  {section}: 缺失")
    
    print(f"\n✅ 总参数数: {total}+")
    return True

def show_current_config(config):
    """显示当前配置的关键参数"""
    print("\n" + "="*60)
    print("7. 当前配置摘要")
    print("="*60)
    
    print(f"  Instance: {config['data']['instance']}")
    print(f"  Epochs: {config['training']['num_epochs']}")
    print(f"  Learning Rate: {config['training']['learning_rate']}")
    print(f"  Batch Size: {config['training']['batch_size']}")
    print(f"  Encoder: {config['gnn_model']['encoder_type']}")
    print(f"  Hidden Dim: {config['gnn_model']['hidden_dim']}")
    print(f"  Device: {config['device']['type']}")
    print(f"  Seed: {config['seed']}")
    
    return True

def main():
    """运行所有检查"""
    print("\n" + "="*60)
    print("参数化配置系统 - 验证检查表")
    print("="*60)
    
    all_passed = True
    
    # 检查1: config.yaml 格式
    result = check_config_yaml()
    if isinstance(result, tuple):
        _, config = result
    else:
        all_passed = False
        config = None
    
    if not all_passed:
        return
    
    # 检查2: 必需键
    if not check_config_keys(config):
        all_passed = False
    
    # 检查3: 数据路径
    if not check_data_paths(config):
        all_passed = False
    
    # 检查4: 输出路径
    if not check_output_paths(config):
        all_passed = False
    
    # 检查5: main.py
    if not check_main_py():
        all_passed = False
    
    # 检查6: 参数统计
    check_parameter_count(config)
    
    # 检查7: 当前配置
    show_current_config(config)
    
    # 最终结果
    print("\n" + "="*60)
    if all_passed:
        print("✅ 所有检查通过！")
        print("\n可以开始训练:")
        print("  python main.py")
    else:
        print("❌ 某些检查失败！")
        print("请修复问题后重试。")
    print("="*60 + "\n")
    
    return 0 if all_passed else 1

if __name__ == '__main__':
    sys.exit(main())
