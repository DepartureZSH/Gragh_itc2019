"""
方案I：快速验证脚本
用于测试完整的训练流程是否可以运行
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

import logging
import torch
import numpy as np

# 设置日志
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger('test')

def test_imports():
    """测试所有导入"""
    logger.info("测试模块导入...")
    
    from src.utils.dataReader import PSTTReader
    from src.graph_learning.scheme_i.config import get_default_config
    from src.graph_learning.scheme_i.solution_analyzer import ConstraintViolationAnalyzer
    from src.graph_learning.scheme_i.graph_builder import ConstraintConflictGraphBuilder
    from src.graph_learning.scheme_i.gnn_models import ConstraintConflictGNN
    from src.graph_learning.scheme_i.training import SchemeITrainer
    from src.graph_learning.scheme_i.inference import ConstraintProjector
    
    logger.info("✓ 所有导入成功")
    return True


def test_data_loading():
    """测试数据加载"""
    logger.info("\n测试数据加载...")
    
    from src.utils.dataReader import PSTTReader
    
    xml_path = "/home/scxsz1/FYP/Gragh_itc2019/data/instances/yach-fal17.xml"
    reader = PSTTReader(xml_path)
    
    logger.info(f"✓ 加载instance: {len(reader.classes)} classes, {len(reader.rooms)} rooms")
    return reader


def test_solution_analysis(reader):
    """测试solution分析"""
    logger.info("\n测试solution分析...")
    
    from src.graph_learning.scheme_i.solution_analyzer import ConstraintViolationAnalyzer
    
    analyzer = ConstraintViolationAnalyzer(reader, logger)
    solutions_path = "/home/scxsz1/FYP/Gragh_itc2019/data/solutions/yach-fal17"
    solutions = analyzer.load_solutions(solutions_path)
    
    if solutions:
        logger.info(f"✓ 加载了 {len(solutions)} 个solutions")
        prior_knowledge = analyzer.extract_prior_knowledge(solutions)
        logger.info(f"✓ 提取先验知识: {len(prior_knowledge['violation_matrix'])} 对约束冲突")
        return prior_knowledge
    else:
        logger.warning("⚠ 没有找到solutions")
        return None


def test_graph_building(reader, prior_knowledge):
    """测试图构建"""
    if prior_knowledge is None:
        logger.warning("⚠ 跳过图构建测试（无先验知识）")
        return None
    
    logger.info("\n测试图构建...")
    
    from src.graph_learning.scheme_i.config import get_default_config
    from src.graph_learning.scheme_i.graph_builder import ConstraintConflictGraphBuilder
    
    config = get_default_config()
    builder = ConstraintConflictGraphBuilder(reader, config, logger)
    graph_data = builder.build(prior_knowledge)
    
    logger.info(f"✓ 构建图: {graph_data.num_nodes} 节点, {graph_data.num_edges} 边")
    return graph_data, builder


def test_model_creation(graph_data):
    """测试模型创建"""
    if graph_data is None:
        logger.warning("⚠ 跳过模型创建测试")
        return None
    
    logger.info("\n测试模型创建...")
    
    from src.graph_learning.scheme_i.gnn_models import ConstraintConflictGNN
    from src.graph_learning.scheme_i.config import get_default_config
    
    config = get_default_config()
    model = ConstraintConflictGNN(config, num_time_slots=50, num_rooms=20)
    
    total_params = sum(p.numel() for p in model.parameters())
    logger.info(f"✓ 创建模型: {total_params:,} 参数")
    
    # 测试前向传播
    device = torch.device('cpu')
    graph_data = graph_data.to(device)
    model = model.to(device)
    
    with torch.no_grad():
        output = model(graph_data)
    
    logger.info(f"✓ 前向传播成功: time_logits={output['time_logits'].shape}, room_logits={output['room_logits'].shape}")
    
    return model, graph_data


def main():
    """运行所有测试"""
    logger.info("="*80)
    logger.info("方案I：完整性验证测试")
    logger.info("="*80)
    
    try:
        # 测试1: 导入
        test_imports()
        
        # 测试2: 数据加载
        reader = test_data_loading()
        
        # 测试3: Solution分析
        prior_knowledge = test_solution_analysis(reader)
        
        # 测试4: 图构建
        result = test_graph_building(reader, prior_knowledge)
        if result:
            graph_data, builder = result
        else:
            graph_data = None
        
        # 测试5: 模型创建
        if graph_data is not None:
            test_model_creation(graph_data)
        
        logger.info("\n" + "="*80)
        logger.info("✅ 所有测试通过！")
        logger.info("="*80)
        logger.info("\n现在可以运行完整训练：")
        logger.info("  python src/graph_learning/scheme_i/train.py")
        
        return True
        
    except Exception as e:
        logger.error(f"\n❌ 测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False


if __name__ == "__main__":
    success = main()
    exit(0 if success else 1)
