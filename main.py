from src.utils.dataReader import PSTTReader
from src.utils.validator import solus_validate, solu_validate
import os
import yaml
import logging
import pathlib
import sys
import torch
import numpy as np
from typing import Dict, Any

folder = pathlib.Path(__file__).parent.resolve()

def load_cfg(path: str) -> Dict[str, Any]:
    """加载YAML配置文件"""
    with open(path, "r") as f:
        return yaml.safe_load(f)

def setup_logger(logger_name, log_file, level=logging.INFO):
    """设置logger"""
    l = logging.getLogger(logger_name)
    formatter = logging.Formatter('%(asctime)s : %(message)s')
    fileHandler = logging.FileHandler(log_file, mode='w')
    fileHandler.setFormatter(formatter)
    streamHandler = logging.StreamHandler()
    streamHandler.setFormatter(formatter)

    l.setLevel(level)
    l.addHandler(fileHandler)
    l.addHandler(streamHandler)
    return l

def startup(data_folder, output_folder, instance, matrix=False):
    """初始化reader和logger"""
    pname = instance
    # 设置log的格式
    os.makedirs(f"{output_folder}/{pname}", exist_ok=True)
    logger = setup_logger(pname, f"{output_folder}/{pname}/{pname}.log")
    xml_path = f"{data_folder}/instances"
    file = f"{xml_path}/{pname}.xml"
    reader = PSTTReader(file, matrix)
    solu_path = f"{data_folder}/solutions/{pname}/"
    valid_solu = solus_validate(pname, xml_path, solu_path)
    logger.info(f"valid_solutions: {len(valid_solu)}")
    return reader, logger


def train_scheme_i_with_config(config: Dict[str, Any]):
    """
    方案I：约束冲突图 + GNN学习的训练函数（参数从config.yaml读取）
    
    Args:
        config: 从config.yaml加载的完整配置字典
    """
    try:
        from src.graph_learning.scheme_i.config import get_default_config
        from src.graph_learning.scheme_i.solution_analyzer import ConstraintViolationAnalyzer
        from src.graph_learning.scheme_i.graph_builder import ConstraintConflictGraphBuilder
        from src.graph_learning.scheme_i.training import SchemeITrainer
        from src.graph_learning.scheme_i.inference import ConstraintProjector, ScheduleRepair
        from src.utils.Solution_writter import export_solution_xml
        from src.utils.validator import solution as Solution
    except ImportError as e:
        print(f"缺少必要的依赖: {e}")
        print("请运行: pip install torch torch_geometric networkx")
        return
    
    # ==========  提取配置参数 ==========
    # 数据配置
    data_folder = config['data']['folder']
    instance = config['data']['instance']
    
    # 解决方案配置
    output_folder = config['solution']['output']
    technique = config['solution']['technique']
    author = config['solution']['author']
    institution = config['solution']['institution']
    country = config['solution']['country']
    include_students = config['solution']['include_students']
    
    # 设备配置
    device_type = config['device']['type'] if isinstance(config['device'], dict) else config['device']
    
    # 种子
    seed = config['seed']
    
    # 数据分割比例
    train_ratio = config.get('data_split', {}).get('train_ratio', 0.7)
    val_ratio = config.get('data_split', {}).get('val_ratio', 0.15)
    
    # 约束修复配置
    max_repair_iterations = config.get('constraint_repair', {}).get('max_iterations', 10)
    
    # ==========  设置种子 ==========
    np.random.seed(seed)
    torch.manual_seed(seed)
    
    # ==========  创建输出目录 ==========
    results_dir = os.path.join(output_folder, f"scheme_i_{instance}")
    os.makedirs(results_dir, exist_ok=True)
    
    # ==========  初始化logger ==========
    logger = setup_logger(
        f'scheme_i_{instance}',
        os.path.join(results_dir, 'training.log')
    )
    
    logger.info("="*80)
    logger.info("方案I：约束冲突图 + GNN学习 - 训练启动")
    logger.info("="*80)
    logger.info(f"配置文件: {folder}/config.yaml")
    
    # ========== Step 1: 加载数据 ==========
    logger.info("\n[Step 1] 加载数据...")
    
    xml_path = f"{data_folder}/instances/{instance}.xml"
    solutions_path = f"{data_folder}/solutions/{instance}/"
    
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
    analyzer.export_prior_knowledge(os.path.join(results_dir, 'prior_knowledge.json'))
    
    # ========== Step 3: 构建约束冲突图 ==========
    logger.info("\n[Step 3] 构建约束冲突图...")
    
    # 将config.yaml的参数转换为内部config格式
    internal_config = get_default_config()
    
    # 覆盖默认配置中对应的参数
    if 'graph_building' in config:
        internal_config['graph_building'].update(config['graph_building'])
    if 'node_features' in config:
        internal_config['node_features'].update(config['node_features'])
    if 'gnn_model' in config:
        internal_config['gnn_model'].update(config['gnn_model'])
    if 'training' in config:
        # 合并训练参数，保留已有的loss_weights结构
        for key in config['training']:
            if key == 'loss_weights':
                internal_config['training']['loss_weights'].update(config['training']['loss_weights'])
            elif key == 'lr_scheduler' and isinstance(config['training']['lr_scheduler'], dict):
                internal_config['training']['lr_scheduler'].update(config['training']['lr_scheduler'])
            elif key == 'data_augmentation' and isinstance(config['training']['data_augmentation'], dict):
                internal_config['training']['data_augmentation'].update(config['training']['data_augmentation'])
            else:
                internal_config['training'][key] = config['training'][key]
    if 'constraint_projection' in config:
        internal_config['constraint_projection'].update(config['constraint_projection'])
    if 'constraint_repair' in config:
        internal_config['constraint_repair'].update(config['constraint_repair'])
    if 'preprocessing' in config:
        internal_config['preprocessing'].update(config['preprocessing'])
    if 'evaluation' in config:
        internal_config['evaluation'].update(config['evaluation'])
    if 'device' in config and isinstance(config['device'], dict):
        internal_config['device'].update(config['device'])
    if 'io' in config:
        internal_config['io'].update(config['io'])
    if 'debug' in config:
        internal_config['debug'].update(config['debug'])
    
    builder = ConstraintConflictGraphBuilder(reader, internal_config, logger)
    graph_data = builder.build(prior_knowledge)
    
    metadata = builder.get_metadata()
    logger.info(f"Graph: {metadata['num_nodes']} nodes, {metadata['num_edges']} edges, "
               f"density={metadata['density']:.6f}")
    
    # ========== Step 4: 准备数据 ==========
    logger.info("\n[Step 4] 准备训练数据...")
    
    trainer = SchemeITrainer(internal_config, reader, logger)
    graph_data = trainer.prepare_data(
        graph_data, 
        solutions,
        train_ratio=train_ratio,
        val_ratio=val_ratio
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
    logger.info(f"配置: epochs={internal_config['training']['num_epochs']}, "
               f"lr={internal_config['training']['learning_rate']}, "
               f"encoder={internal_config['gnn_model']['encoder_type']}")
    
    best_model = trainer.train(
        model, 
        graph_data,
        learning_rate=internal_config['training']['learning_rate'],
        num_epochs=internal_config['training']['num_epochs']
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
    logger.info("Selecting best solution from multiple candidates...")
    
    solution_costs = []
    for idx, sol_data in enumerate(solutions):
        cost = sol_data['solution'].total_penalty()['Total_cost']
        solution_costs.append((idx, cost))
    
    sorted_solutions = sorted(solution_costs, key=lambda x: x[1])
    top_k = min(5, len(solutions))
    
    logger.info(f"Top {top_k} solutions cost: {[f'{s[1]:.2f}' for s in sorted_solutions[:top_k]]}")
    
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
    projector = ConstraintProjector(reader, internal_config, logger, reference_assignment=reference_assignment)
    assignment = projector.project_with_reference(predictions, reader, reference_assignment)
    
    logger.info(f"Assignment optimized: {len(assignment)} classes")
    
    # 约束修复
    repair = ScheduleRepair(reader, internal_config, logger)
    repaired_assignment = repair.repair(assignment, reader, max_iterations=max_repair_iterations)
    
    # ========== Step 9: 保存结果 ==========
    logger.info("\n[Step 9] 保存结果...")
    
    # 保存模型
    model_path = os.path.join(results_dir, 'best_model.pt')
    torch.save(best_model.state_dict(), model_path)
    logger.info(f"Model saved to {model_path}")
    
    # 保存配置
    import json
    config_path = os.path.join(results_dir, 'config.json')
    config_to_save = {
        'graph_building': internal_config['graph_building'],
        'gnn_model': internal_config['gnn_model'],
        'training': {k: v for k, v in internal_config['training'].items() if not isinstance(v, dict) or k != 'loss_weights'},
        'num_time_slots': num_time_slots,
        'num_rooms': num_rooms
    }
    with open(config_path, 'w') as f:
        json.dump(config_to_save, f, indent=2)
    logger.info(f"Config saved to {config_path}")
    
    # 保存方案为XML
    logger.info("\n[Saving Solution] 转换并导出方案...")
    
    assignments_for_xml = {}
    for cid, (time_idx, room_idx) in repaired_assignment.items():
        class_info = reader.classes.get(cid, {})
        
        time_options = class_info.get('time_options', [])
        if time_idx < len(time_options):
            time_option = time_options[time_idx]
        else:
            time_option = time_options[0] if time_options else None
        
        room_required = class_info.get('room_required', False)
        room_id = None
        if room_required and room_idx >= 0:
            room_options = class_info.get('room_options', [])
            if room_idx < len(room_options):
                room_id = room_options[room_idx]['id']
        
        student_ids = class_info.get('students', [])
        assignments_for_xml[cid] = (time_option, room_required, room_id, student_ids)
    
    solution_xml_path = os.path.join(results_dir, f'solution_{instance}.xml')
    export_solution_xml(
        assignments=assignments_for_xml,
        out_path=solution_xml_path,
        name=f"{instance}",
        runtime_sec=None,
        cores=1,
        technique=technique,
        author=author,
        institution=institution,
        country=country,
        include_students=include_students
    )
    logger.info(f"Solution saved to {solution_xml_path}")

    Solution_obj = Solution(reader, solution_xml_path)
    result = Solution_obj.total_penalty()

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
    logger.info(f"输出目录: {results_dir}")
    logger.info(f"日志文件: {os.path.join(results_dir, 'training.log')}")
    logger.info(f"模型文件: {model_path}")
    logger.info(f"方案文件: {solution_xml_path}")
    logger.info(f"配置文件: {config_path}")


def train_scheme_i(data_folder, output_folder, instance, logger):
    """
    方案I：约束冲突图 + GNN学习的训练函数（旧版本，向后兼容）
    
    Args:
        data_folder: 数据文件夹路径
        output_folder: 输出文件夹路径
        instance: instance名称
        logger: logging.Logger对象
    """
    logger.info("="*80)
    logger.info("启动方案I：约束冲突图 + GNN学习")
    logger.info("="*80)
    
    try:
        from src.graph_learning.scheme_i.config import get_default_config
        from src.graph_learning.scheme_i.solution_analyzer import ConstraintViolationAnalyzer
        from src.graph_learning.scheme_i.graph_builder import ConstraintConflictGraphBuilder
        from src.graph_learning.scheme_i.training import SchemeITrainer
        from src.graph_learning.scheme_i.inference import ConstraintProjector, ScheduleRepair
    except ImportError as e:
        logger.error(f"缺少必要的依赖: {e}")
        logger.error("请运行: pip install torch torch_geometric networkx")
        return
    
    # 设置种子
    seed = 42
    np.random.seed(seed)
    torch.manual_seed(seed)
    
    xml_path = f"{data_folder}/instances/{instance}.xml"
    solutions_path = f"{data_folder}/solutions/{instance}/"
    results_dir = os.path.join(output_folder, f"scheme_i_{instance}")
    os.makedirs(results_dir, exist_ok=True)
    
    # Step 1: 加载数据
    logger.info("\n[Step 1] 加载数据...")
    reader = PSTTReader(xml_path)
    logger.info(f"Instance loaded: {len(reader.classes)} classes, "
               f"{len(reader.rooms)} rooms, "
               f"{len(reader.days)} days, "
               f"{len(reader.times)} times"
               )
    
    # Step 2: 分析solutions
    logger.info("\n[Step 2] 分析已求解的solutions...")
    analyzer = ConstraintViolationAnalyzer(reader, logger)
    solutions = analyzer.load_solutions(solutions_path)
    
    if not solutions:
        logger.error("未找到solutions，无法继续")
        return
    
    statistics = analyzer.compute_statistics(solutions)
    logger.info(f"成本统计: mean={statistics['cost_stats']['mean']:.2f}, "
               f"std={statistics['cost_stats']['std']:.2f}")
    
    prior_knowledge = analyzer.extract_prior_knowledge(solutions)
    logger.info(f"约束冲突对: {len(prior_knowledge['violation_matrix'])}")
    
    # Step 3: 构建约束冲突图
    logger.info("\n[Step 3] 构建约束冲突图...")
    config = get_default_config()
    builder = ConstraintConflictGraphBuilder(reader, config, logger)
    graph_data = builder.build(prior_knowledge)
    
    metadata = builder.get_metadata()
    logger.info(f"图构建完成: {metadata['num_nodes']} 节点, {metadata['num_edges']} 边")
    
    # Step 4: 准备数据
    logger.info("\n[Step 4] 准备训练数据...")
    trainer = SchemeITrainer(config, reader, logger)
    graph_data = trainer.prepare_data(graph_data, solutions)
    
    # Step 5: 构建模型
    logger.info("\n[Step 5] 构建GNN模型...")
    num_time_slots = len(reader.days) * len(reader.times)
    num_rooms = len(reader.rooms)
    model = trainer.build_model(num_time_slots, num_rooms)
    
    # Step 6: 训练模型
    logger.info("\n[Step 6] 开始训练...")
    best_model = trainer.train(model, graph_data)
    
    # Step 7: 评估
    logger.info("\n[Step 7] 评估模型...")
    metrics = trainer.evaluate(best_model, graph_data)
    
    # Step 8: 推理与约束处理
    logger.info("\n[Step 8] 推理与约束处理...")
    best_model.eval()
    graph_data_eval = graph_data.to(trainer.device)
    
    with torch.no_grad():
        predictions = best_model(graph_data_eval)
    
    projector = ConstraintProjector(reader, config, logger)
    assignment = projector.project(predictions, reader)
    
    repair = ScheduleRepair(reader, config, logger)
    repaired_assignment = repair.repair(assignment, reader, max_iterations=5)
    
    is_feasible, violations = repair.validate(repaired_assignment, reader)
    logger.info(f"可行性: {is_feasible}")
    logger.info(f"硬约束违反数: {violations['hard_constraint_violations']}")
    logger.info(f"总软约束成本: {violations['total_cost']:.2f}")
    
    # Step 9: 保存结果
    logger.info("\n[Step 9] 保存结果...")
    model_path = os.path.join(results_dir, 'best_model.pt')
    torch.save(best_model.state_dict(), model_path)
    logger.info(f"模型已保存: {model_path}")
    
    # 保存配置
    import json
    config_path = os.path.join(results_dir, 'config.json')
    config_to_save = {
        'encoder_type': config['gnn_model']['encoder_type'],
        'hidden_dim': config['gnn_model']['hidden_dim'],
        'num_layers': config['gnn_model']['num_layers'],
        'num_time_slots': num_time_slots,
        'num_rooms': num_rooms
    }
    with open(config_path, 'w') as f:
        json.dump(config_to_save, f, indent=2)
    
    logger.info("\n" + "="*80)
    logger.info("方案I训练完成！")
    logger.info("="*80)
    logger.info(f"输出目录: {results_dir}")
    logger.info(f"模型文件: {model_path}")

def main():
    """主函数：从config.yaml读取参数并执行训练"""
    # 加载配置文件
    config_path = os.path.join(folder, 'config.yaml')
    if not os.path.exists(config_path):
        print(f"Error: 找不到配置文件: {config_path}")
        sys.exit(1)
    
    config = load_cfg(config_path)
    
    # 检查是否指定了scheme
    scheme = config['solution'].get('scheme', 'I').upper()
    
    if scheme == 'I':
        # 使用新的参数驱动函数
        train_scheme_i_with_config(config)
    else:
        print(f"Unknown scheme: {scheme}")
        print("Supported schemes: I (Constraint Conflict Graph + GNN Learning)")
        sys.exit(1)

if __name__ == "__main__":
    main()
