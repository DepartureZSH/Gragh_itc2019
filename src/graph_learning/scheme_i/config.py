"""
方案I：约束冲突图 + GNN学习
配置文件
"""

def get_default_config():
    """获取方案I的默认配置"""
    return {
        'scheme_name': 'constraint_conflict_graph_gnn',
        'scheme_id': 'I',
        
        # 图构建参数
        'graph_building': {
            # 违反度聚合方法: 'sum', 'mean', 'weighted_mean'
            'aggregation_method': 'sum',
            
            # 保留最强的k条边（稀疏化）
            'top_k_edges': 1000,
            
            # 边权重变换: 'linear', 'sqrt', 'log', 'exponential'
            'edge_weight_transform': 'sqrt',
            
            # 是否包含孤立节点
            'include_isolated_nodes': True,
            
            # 权重标准化: 'none', 'minmax', 'zscore'
            'weight_normalization': 'minmax',
        },
        
        # 节点特征参数
        'node_features': {
            # 特征维度
            'feature_dim': 6,
            
            # 包含的特征类型
            'feature_types': [
                'time_flexibility',      # 可选时间槽数量
                'room_required',         # 是否需要房间
                'num_students',          # 学生人数
                'room_flexibility',      # 房间选择灵活性
                'dept_id',               # 部门ID（one-hot）
                'class_level'            # 课程级别
            ],
            
            # 特征归一化: 'none', 'zscore', 'minmax'
            'normalization': 'zscore',
        },
        
        # GNN模型参数
        'gnn_model': {
            # 编码器类型: 'GCN', 'GAT', 'GraphSAGE'
            'encoder_type': 'GCN',
            
            # 隐层维度
            'hidden_dim': 64,
            
            # GNN层数
            'num_layers': 3,
            
            # GAT特有：多头数
            'num_heads': 4,
            
            # Dropout比率
            'dropout': 0.1,
            
            # 激活函数: 'relu', 'elu', 'leaky_relu'
            'activation': 'relu',
            
            # 批归一化
            'use_batch_norm': True,
        },
        
        # 决策头参数
        'prediction_head': {
            # 时间槽预测维度
            'num_time_slots': None,  # 由reader动态确定
            
            # 房间数量
            'num_rooms': None,        # 由reader动态确定
            
            # 是否预测可行性分数
            'predict_feasibility': True,
        },
        
        # 训练参数
        'training': {
            # 随机种子
            'seed': 42,
            
            # 批大小
            'batch_size': 32,
            
            # 学习率
            'learning_rate': 0.001,
            
            # 优化器: 'adam', 'sgd', 'adamw'
            'optimizer': 'adam',
            
            # 学习率衰减
            'lr_scheduler': {
                'enabled': True,
                'type': 'cosine',  # 'cosine', 'exponential', 'step'
                'warmup_epochs': 5,
            },
            
            # 总训练轮数
            'num_epochs': 100,
            
            # 早停耐心度（轮数）
            'early_stopping_patience': 10,
            
            # 验证频率（每N个epoch）
            'validation_freq': 5,
            
            # 损失函数权重
            'loss_weights': {
                'time': 1.0,
                'room': 1.0,
                'feasibility': 0.5,
                'constraint_violation': 2.0,
            },
            
            # 梯度裁剪
            'gradient_clip': 1.0,
            
            # 数据增强
            'data_augmentation': {
                'enabled': False,
                'noise_ratio': 0.1,
                'edge_drop_ratio': 0.1,
            }
        },
        
        # 约束投影参数
        'constraint_projection': {
            # 投影方法: 'greedy', 'min_cost_flow', 'assignment'
            'method': 'greedy',
            
            # 排序策略: 'feasibility', 'flexibility', 'random'
            'sorting_strategy': 'feasibility',
        },
        
        # 软约束修复参数
        'constraint_repair': {
            # 修复迭代次数
            'max_iterations': 10,
            
            # 修复方法: 'local_search', 'simulated_annealing'
            'method': 'local_search',
            
            # 局部搜索邻域大小
            'neighborhood_size': 5,
            
            # 模拟退火温度衰减
            'sa_cooling_rate': 0.95,
        },
        
        # 前处理参数
        'preprocessing': {
            # 是否合并duplicate solutions
            'merge_duplicates': True,
            
            # solution过滤：只使用质量前k%的solutions
            'top_k_percent': 50,
            
            # 硬约束检测严格度
            'hard_constraint_check': True,
        },
        
        # 评估参数
        'evaluation': {
            # 评估频率
            'eval_freq': 10,
            
            # 保留最优模型的指标
            'best_model_metric': 'soft_constraint_cost',
            
            # 是否计算test集的详细指标
            'detailed_metrics': True,
        },
        
        # 设备与并行
        'device': {
            # 设备: 'cpu', 'cuda'
            'type': 'cpu',
            
            # GPU ID (如果使用cuda)
            'gpu_id': 0,
            
            # 多GPU并行
            'multi_gpu': False,
        },
        
        # 数据存储
        'io': {
            # 模型检查点目录
            'checkpoint_dir': 'results/scheme_i/checkpoints',
            
            # 日志目录
            'log_dir': 'results/scheme_i/logs',
            
            # 是否保存图数据
            'save_graph_data': True,
            
            # 是否保存训练曲线
            'save_training_curves': True,
        },
        
        # 调试与可视化
        'debug': {
            # 是否启用调试模式
            'enabled': False,
            
            # 打印详细日志
            'verbose': True,
            
            # 可视化约束图
            'visualize_graph': False,
            
            # 保存attention权重
            'save_attention_weights': False,
        }
    }
