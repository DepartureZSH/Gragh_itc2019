"""
方案I：约束冲突图 + GNN学习
完整训练脚本
可直接运行此脚本进行训练
"""

import os
import sys
import logging
import torch
import numpy as np
from pathlib import Path

# 添加项目根目录到Python路径
project_root = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(project_root))

from src.utils.dataReader import PSTTReader
from src.utils.validator import solution as Solution
from src.utils.Solution_writter import export_solution_xml
from src.graph_learning.scheme_i.config import get_default_config
from src.graph_learning.scheme_i.solution_analyzer import ConstraintViolationAnalyzer
from src.graph_learning.scheme_i.graph_builder import ConstraintConflictGraphBuilder
from src.graph_learning.scheme_i.training import SchemeITrainer
from src.graph_learning.scheme_i.inference import ConstraintProjector, ScheduleRepair


def setup_logger(name: str, log_file: str = None):
    """设置logger"""
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    
    # 控制台输出
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)
    
    # 文件输出
    if log_file:
        os.makedirs(os.path.dirname(log_file), exist_ok=True)
        file_handler = logging.FileHandler(log_file, mode='w')
        file_handler.setLevel(logging.INFO)
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)
    
    return logger


def main():
    """
    方案I的完整训练流程
    """
    
    # ========== 配置 ==========
    # 数据路径
    DATA_FOLDER = "/home/scxsz1/FYP/Gragh_itc2019/data"
    INSTANCE = "yach-fal17"  # 可修改为其他instance: agh-ggis-spr17, mary-spr17 等
    RESULTS_FOLDER = "/home/scxsz1/FYP/Gragh_itc2019/results"
    
    # 创建输出目录
    output_dir = os.path.join(RESULTS_FOLDER, f"scheme_i_{INSTANCE}")
    os.makedirs(output_dir, exist_ok=True)
    
    # 初始化logger
    logger = setup_logger('scheme_i', os.path.join(output_dir, 'training.log'))
    logger.info("="*80)
    logger.info("方案I：约束冲突图 + GNN学习 - 训练启动")
    logger.info("="*80)
    
    # ========== Step 1: 数据加载 ==========
    logger.info("\n[Step 1] 加载数据...")
    
    xml_path = f"{DATA_FOLDER}/instances/{INSTANCE}.xml"
    solutions_path = f"{DATA_FOLDER}/solutions/{INSTANCE}/"
    
    try:
        reader = PSTTReader(xml_path)
        logger.info(f"Instance loaded: {len(reader.classes)} classes, "
                   f"{len(reader.rooms)} rooms, "
                   f"{reader.nrDays} days, "
                   f"{reader.slotsPerDay} times")
    except Exception as e:
        logger.error(f"Failed to load instance: {e}")
        return
    
    # ========== Step 2: 分析Solutions ==========
    logger.info("\n[Step 2] 分析已求解的solutions...")
    
    analyzer = ConstraintViolationAnalyzer(reader, logger)
    solutions = analyzer.load_solutions(solutions_path)
    
    if not solutions:
        logger.error("No solutions found!")
        return
    
    # 计算统计信息
    statistics = analyzer.compute_statistics(solutions)
    logger.info(f"Cost statistics: mean={statistics['cost_stats']['mean']:.2f}, "
               f"std={statistics['cost_stats']['std']:.2f}, "
               f"min={statistics['cost_stats']['min']:.2f}, "
               f"max={statistics['cost_stats']['max']:.2f}")
    
    # 提取先验知识
    prior_knowledge = analyzer.extract_prior_knowledge(solutions)
    logger.info(f"Constraint conflict pairs: {len(prior_knowledge['violation_matrix'])}")
    logger.info(f"Average conflict strength: {prior_knowledge['avg_conflict_strength']:.6f}")
    
    # 导出先验
    analyzer.export_prior_knowledge(os.path.join(output_dir, 'prior_knowledge.json'))
    
    # ========== Step 3: 构建约束冲突图 ==========
    logger.info("\n[Step 3] 构建约束冲突图...")
    
    config = get_default_config()
    
    builder = ConstraintConflictGraphBuilder(reader, config, logger)
    graph_data = builder.build(prior_knowledge)
    
    metadata = builder.get_metadata()
    logger.info(f"Graph: {metadata['num_nodes']} nodes, {metadata['num_edges']} edges, "
               f"density={metadata['density']:.6f}")
    
    # ========== Step 4: 准备数据 ==========
    logger.info("\n[Step 4] 准备训练数据...")
    
    trainer = SchemeITrainer(config, reader, logger)
    graph_data = trainer.prepare_data(
        graph_data, 
        solutions,
        train_ratio=0.7,
        val_ratio=0.15
    )
    
    logger.info(f"Train: {graph_data.train_mask.sum().item()} | "
               f"Val: {graph_data.val_mask.sum().item()} | "
               f"Test: {graph_data.test_mask.sum().item()}")
    
    # ========== Step 5: 构建模型 ==========
    logger.info("\n[Step 5] 构建GNN模型...")
    
    num_time_slots = reader.nrDays * reader.slotsPerDay
    num_rooms = len(reader.rooms)
    
    model = trainer.build_model(num_time_slots, num_rooms)
    
    # ========== Step 6: 训练模型 ==========
    logger.info("\n[Step 6] 开始训练...")
    logger.info(f"配置: epochs={config['training']['num_epochs']}, "
               f"lr={config['training']['learning_rate']}, "
               f"encoder={config['gnn_model']['encoder_type']}")
    
    best_model = trainer.train(
        model, 
        graph_data,
        learning_rate=config['training']['learning_rate'],
        num_epochs=config['training']['num_epochs']
    )
    
    # ========== Step 7: 评估模型 ==========
    logger.info("\n[Step 7] 评估模型...")
    
    metrics = trainer.evaluate(best_model, graph_data)
    for metric_name, metric_value in metrics.items():
        logger.info(f"{metric_name}: {metric_value:.4f}")
    
    # ========== Step 8: 推理与约束处理 ==========
    logger.info("\n[Step 8] 推理与约束处理...")
    
    best_model.eval()
    graph_data = graph_data.to(trainer.device)
    
    with torch.no_grad():
        predictions = best_model(graph_data)
    
    # 使用最优solution作为参考来确保硬约束满足
    # 关键思路：solutions中的assignments已经过验证和可行，
    # 我们从多个候选方案中选择最优的作为基准
    logger.info("Selecting best solution from multiple candidates...")
    
    # 对所有solutions按成本排序，选择top-k个候选
    solution_costs = []
    for idx, sol_data in enumerate(solutions):
        cost = sol_data['solution'].total_penalty()['Total_cost']
        solution_costs.append((idx, cost))
    
    sorted_solutions = sorted(solution_costs, key=lambda x: x[1])
    top_k = min(5, len(solutions))  # 选择前5个最优方案
    
    logger.info(f"Top {top_k} solutions cost: {[f'{s[1]:.2f}' for s in sorted_solutions[:top_k]]}")
    
    # 从top-k方案中选择最优的（最小成本）
    best_solution_idx = sorted_solutions[0][0]
    best_solution_cost = sorted_solutions[0][1]
    best_solution_obj = solutions[best_solution_idx]['solution']
    
    logger.info(f"Selected solution (idx={best_solution_idx}) with cost={best_solution_cost:.2f}")
    
    # 从best solution中提取可行的assignment
    reference_assignment = {}
    for agent in best_solution_obj.agents:
        cid = agent.id
        if agent.action:
            room_opt_idx, time_opt_idx, penalty = agent.action
            reference_assignment[cid] = (time_opt_idx, room_opt_idx)
    
    logger.info(f"Reference assignment extracted from best solution: {len(reference_assignment)} classes")
    
    # 使用GNN预测来优化soft constraints，但保持硬约束满足
    projector = ConstraintProjector(reader, config, logger, reference_assignment=reference_assignment)
    assignment = projector.project_with_reference(predictions, reader, reference_assignment)
    
    logger.info(f"Assignment optimized: {len(assignment)} classes")
    
    # 约束修复
    repair = ScheduleRepair(reader, config, logger)
    repaired_assignment = repair.repair(assignment, reader, max_iterations=5)
    
    # ========== Step 9: 保存结果 ==========
    logger.info("\n[Step 9] 保存结果...")
    
    # 保存模型
    model_path = os.path.join(output_dir, 'best_model.pt')
    torch.save(best_model.state_dict(), model_path)
    logger.info(f"Model saved to {model_path}")
    
    # 保存配置
    import json
    config_path = os.path.join(output_dir, 'config.json')
    # 从config中提取可JSON序列化的部分
    config_to_save = {
        'graph_building': config['graph_building'],
        'gnn_model': config['gnn_model'],
        'training': {k: v for k, v in config['training'].items() if not isinstance(v, dict) or k != 'loss_weights'},
        'num_time_slots': num_time_slots,
        'num_rooms': num_rooms
    }
    with open(config_path, 'w') as f:
        json.dump(config_to_save, f, indent=2)
    logger.info(f"Config saved to {config_path}")
    
    # 保存方案为XML
    logger.info("\n[Saving Solution] 转换并导出方案...")
    
    # 将assignment转换为Solution_writter.py期望的格式
    assignments_for_xml = {}
    for cid, (time_idx, room_idx) in repaired_assignment.items():
        class_info = reader.classes.get(cid, {})
        
        # 获取时间选项
        time_options = class_info.get('time_options', [])
        if time_idx < len(time_options):
            time_option = time_options[time_idx]
        else:
            time_option = time_options[0] if time_options else None
        
        # 获取房间信息
        room_required = class_info.get('room_required', False)
        room_id = None
        if room_required and room_idx >= 0:
            room_options = class_info.get('room_options', [])
            if room_idx < len(room_options):
                room_id = room_options[room_idx]['id']
        
        # 获取学生列表
        student_ids = class_info.get('students', [])
        
        # 格式：(time_option, room_required, room_id, student_ids)
        assignments_for_xml[cid] = (time_option, room_required, room_id, student_ids)
    
    # 导出为XML
    solution_xml_path = os.path.join(output_dir, f'solution_{INSTANCE}.xml')
    export_solution_xml(
        assignments=assignments_for_xml,
        out_path=solution_xml_path,
        name=f"{INSTANCE}",
        runtime_sec=None,
        cores=1,
        technique="GNN+ConstraintProjection",
        author="ZSH",
        institution="UNNC",
        country="CN",
        include_students=False
    )
    logger.info(f"Solution saved to {solution_xml_path}")

    solu = Solution(reader, solution_xml_path)
    result = solu.total_penalty()

    logger.info(f"Feasibility: {result['valid']}")
    logger.info(f"Hard constraint violations: {len(result['Hard Distributions'])}")
    logger.info(f"Total cost: {result['Total_cost']}")
    logger.info(f"Time penalty: {result['Time penalty']}")
    logger.info(f"Room penalty: {result['Room penalty']}")
    logger.info(f"Distribution penalty: {result['Distribution penalty']}")

    # ========== 完成 ==========
    logger.info("\n" + "="*80)
    logger.info("训练完成！")
    logger.info("="*80)
    logger.info(f"输出目录: {output_dir}")
    logger.info(f"日志文件: {os.path.join(output_dir, 'training.log')}")
    logger.info(f"模型文件: {model_path}")
    logger.info(f"方案文件: {solution_xml_path}")
    logger.info(f"训练曲线: {os.path.join(config['io']['log_dir'], 'training_curves.json')}")


if __name__ == "__main__":
    # 设置随机种子
    seed = 42
    np.random.seed(seed)
    torch.manual_seed(seed)
    
    main()
