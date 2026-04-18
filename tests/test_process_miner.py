"""
test_process_miner.py
======================
pm4py 过程发现引擎的单元测试。

测试内容：
1. 过程树发现（Inductive Miner, Heuristic Miner）
2. Petri 网发现
3. 模型持久化（pickle + DOT）
4. Fitness 评估
"""

import os
import sys
import tempfile
from pathlib import Path

import pytest
import pandas as pd
from datetime import datetime, timedelta


# 添加 src 目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent / 'src' / 'python'))

from process_miner import (
    ProcessMiner,
    discover_process_tree,
    discover_petri_net,
    ALGORITHM_INDUCTIVE,
    ALGORITHM_HEURISTIC
)


class TestProcessMiner:
    """ProcessMiner 类的单元测试"""

    @pytest.fixture
    def sample_event_log_df(self):
        """生成样本事件日志 DataFrame"""
        # 创建简单的线性流程日志：A -> B -> C -> D
        data = []
        case_ids = ['case_1', 'case_2', 'case_3', 'case_4', 'case_5']

        base_time = datetime(2024, 1, 1, 9, 0, 0)

        for case_id in case_ids:
            # 每个案例遵循相同的流程：A -> B -> C -> D
            activities = ['入院评估', '检查', '诊断', '治疗']
            for i, activity in enumerate(activities):
                data.append({
                    'case_id': case_id,
                    'concept:name': activity,
                    'time:timestamp': base_time + timedelta(hours=i * 2),
                    'department': '内科',
                    'resource': '医生A'
                })

            # 部分案例有额外活动（变体）
            if case_id in ['case_4', 'case_5']:
                # 添加重复检查
                data.append({
                    'case_id': case_id,
                    'concept:name': '检查',
                    'time:timestamp': base_time + timedelta(hours=3),
                    'department': '内科',
                    'resource': '医生A'
                })

        df = pd.DataFrame(data)
        return df

    @pytest.fixture
    def parallel_event_log_df(self):
        """生成带并行分支的事件日志"""
        # 创建并行流程：A -> {B, C} -> D
        data = []
        case_ids = ['case_parallel_1', 'case_parallel_2']

        base_time = datetime(2024, 1, 1, 9, 0, 0)

        for case_id in case_ids:
            # 起始活动
            data.append({
                'case_id': case_id,
                'concept:name': 'A',
                'time:timestamp': base_time,
                'department': '内科',
                'resource': '医生A'
            })

            # B 和 C 并行执行
            data.append({
                'case_id': case_id,
                'concept:name': 'B',
                'time:timestamp': base_time + timedelta(hours=1),
                'department': '内科',
                'resource': '医生B'
            })
            data.append({
                'case_id': case_id,
                'concept:name': 'C',
                'time:timestamp': base_time + timedelta(hours=1),
                'department': '内科',
                'resource': '医生C'
            })

            # 汇合到 D
            data.append({
                'case_id': case_id,
                'concept:name': 'D',
                'time:timestamp': base_time + timedelta(hours=2),
                'department': '内科',
                'resource': '医生A'
            })

        df = pd.DataFrame(data)
        return df

    def test_discover_tree_inductive(self, sample_event_log_df):
        """测试：Inductive Miner 发现过程树"""
        miner = ProcessMiner()
        tree = miner.discover_tree(sample_event_log_df, algorithm=ALGORITHM_INDUCTIVE)

        # 验证树结构存在
        assert tree is not None
        assert hasattr(tree, 'root')
        assert hasattr(tree, 'operator') or len(tree.children) >= 0

        # 验证模型类型被正确记录
        assert miner._last_model_type == 'tree'

    def test_discover_tree_heuristic(self, sample_event_log_df):
        """测试：Heuristic Miner 发现过程树"""
        miner = ProcessMiner()
        tree = miner.discover_tree(sample_event_log_df, algorithm=ALGORITHM_HEURISTIC)

        # 验证树结构存在
        assert tree is not None

    def test_discover_petri_net_inductive(self, sample_event_log_df):
        """测试：Inductive Miner 发现 Petri 网"""
        miner = ProcessMiner()
        petri_net, im, fm = miner.discover_petri_net(
            sample_event_log_df,
            algorithm=ALGORITHM_INDUCTIVE
        )

        # 验证 Petri 网结构
        assert petri_net is not None
        assert len(petri_net.places) > 0
        assert len(petri_net.transitions) > 0
        assert len(petri_net.arcs) >= 0

        # 验证标识
        assert im is not None
        assert fm is not None

        # 验证模型类型
        assert miner._last_model_type == 'petri_net'

    def test_discover_petri_net_heuristic(self, sample_event_log_df):
        """测试：Heuristic Miner 发现 Petri 网"""
        miner = ProcessMiner()
        petri_net, im, fm = miner.discover_petri_net(
            sample_event_log_df,
            algorithm=ALGORITHM_HEURISTIC
        )

        assert petri_net is not None
        assert len(petri_net.places) > 0

    def test_discover_dfg(self, sample_event_log_df):
        """测试：发现直接-follows 图"""
        miner = ProcessMiner()
        dfg, start_activities, end_activities = miner.discover_dfg(sample_event_log_df)

        assert dfg is not None
        assert len(start_activities) > 0
        assert len(end_activities) > 0
        assert '入院评估' in start_activities or 'A' in start_activities

    def test_save_and_load_model_pickle(self, sample_event_log_df):
        """测试：模型 pickle 持久化"""
        miner = ProcessMiner()

        # 发现 Petri 网模型
        petri_net, im, fm = miner.discover_petri_net(sample_event_log_df)

        # 创建临时文件
        with tempfile.NamedTemporaryFile(suffix='.pkl', delete=False) as f:
            temp_path = f.name

        try:
            # 保存模型
            miner.save_model((petri_net, im, fm), temp_path, model_type='petri_net')
            assert os.path.exists(temp_path)

            # 加载模型
            loaded_model = miner.load_model(temp_path)
            assert loaded_model is not None

            loaded_petri, loaded_im, loaded_fm = loaded_model
            assert len(loaded_petri.places) == len(petri_net.places)
            assert len(loaded_petri.transitions) == len(petri_net.transitions)

        finally:
            if os.path.exists(temp_path):
                os.unlink(temp_path)

    def test_save_petri_net_as_dot(self, sample_event_log_df):
        """测试：Petri 网 DOT 文件导出"""
        miner = ProcessMiner()

        # 发现 Petri 网
        petri_net, im, fm = miner.discover_petri_net(sample_event_log_df)

        # 创建临时文件
        with tempfile.NamedTemporaryFile(suffix='.dot', delete=False) as f:
            temp_path = f.name

        try:
            # 保存为 DOT
            miner.save_petri_net_as_dot(petri_net, im, fm, temp_path)
            assert os.path.exists(temp_path)

            # 验证 DOT 文件内容
            with open(temp_path, 'r', encoding='utf-8') as f:
                dot_content = f.read()
            assert 'digraph' in dot_content or 'graph' in dot_content

        finally:
            if os.path.exists(temp_path):
                os.unlink(temp_path)

    def test_save_process_tree_as_dot(self, sample_event_log_df):
        """测试：过程树 DOT 文件导出"""
        miner = ProcessMiner()

        # 发现过程树
        tree = miner.discover_tree(sample_event_log_df)

        # 创建临时文件
        with tempfile.NamedTemporaryFile(suffix='.dot', delete=False) as f:
            temp_path = f.name

        try:
            # 保存为 DOT
            miner.save_process_tree_as_dot(tree, temp_path)
            assert os.path.exists(temp_path)

        finally:
            if os.path.exists(temp_path):
                os.unlink(temp_path)

    def test_evaluate_fitness(self, sample_event_log_df):
        """测试：Petri 网 fitness 评估"""
        miner = ProcessMiner()

        # 发现 Petri 网
        petri_net, im, fm = miner.discover_petri_net(sample_event_log_df)

        # 评估 fitness
        fitness_result = miner.evaluate_fitness(
            sample_event_log_df, petri_net, im, fm
        )

        assert 'average_trace_fitness' in fitness_result
        assert 'total_cases' in fitness_result
        assert fitness_result['total_cases'] == 5  # 5 个案例
        # 对于正常日志，fitness 应该接近 1.0
        assert fitness_result['average_trace_fitness'] > 0.8

    def test_evaluate_fitness_with_variants(self, sample_event_log_df):
        """测试：带变体的日志 fitness 评估"""
        miner = ProcessMiner()

        # 发现 Petri 网
        petri_net, im, fm = miner.discover_petri_net(sample_event_log_df)

        # 评估 fitness（部分案例有变体，fitness 应该略低）
        fitness_result = miner.evaluate_fitness(
            sample_event_log_df, petri_net, im, fm
        )

        # 有变体的日志，fitness 可能略低于 1.0
        assert 0.5 <= fitness_result['average_trace_fitness'] <= 1.0

    def test_evaluate_precision(self, sample_event_log_df):
        """测试：Petri 网精确度评估"""
        miner = ProcessMiner()

        # 发现 Petri 网
        petri_net, im, fm = miner.discover_petri_net(sample_event_log_df)

        # 评估精确度
        precision = miner.evaluate_precision(
            sample_event_log_df, petri_net, im, fm
        )

        assert 0 <= precision <= 1

    def test_evaluate_simplicity(self, sample_event_log_df):
        """测试：Petri 网简洁度评估"""
        miner = ProcessMiner()

        # 发现 Petri 网
        petri_net, im, fm = miner.discover_petri_net(sample_event_log_df)

        # 评估简洁度
        simplicity = miner.evaluate_simplicity(petri_net)

        assert 'num_places' in simplicity
        assert 'num_transitions' in simplicity
        assert 'num_arcs' in simplicity
        assert simplicity['num_places'] > 0

    def test_get_model_info(self, sample_event_log_df):
        """测试：获取模型信息"""
        miner = ProcessMiner()

        # 测试过程树信息
        tree = miner.discover_tree(sample_event_log_df)
        tree_info = miner.get_model_info(tree, model_type='tree')

        assert 'model_type' in tree_info
        assert tree_info['model_type'] == 'tree'
        assert 'tree_depth' in tree_info
        assert 'tree_size' in tree_info

        # 测试 Petri 网信息
        petri_net, im, fm = miner.discover_petri_net(sample_event_log_df)
        petri_info = miner.get_model_info((petri_net, im, fm), model_type='petri_net')

        assert petri_info['model_type'] == 'petri_net'
        assert 'num_places' in petri_info
        assert 'num_transitions' in petri_info

    def test_empty_dataframe_error(self):
        """测试：空 DataFrame 抛出异常"""
        miner = ProcessMiner()
        empty_df = pd.DataFrame()

        with pytest.raises(ValueError) as exc_info:
            miner.discover_tree(empty_df)
        assert "不能为空" in str(exc_info.value)

        with pytest.raises(ValueError) as exc_info:
            miner.discover_petri_net(empty_df)
        assert "不能为空" in str(exc_info.value)

    def test_missing_column_error(self):
        """测试：缺少必需列抛出异常"""
        miner = ProcessMiner()

        # 缺少 concept:name 列
        df_missing_activity = pd.DataFrame({
            'case_id': ['case_1'],
            'timestamp': [datetime(2024, 1, 1)]
        })

        with pytest.raises(ValueError) as exc_info:
            miner.discover_tree(df_missing_activity)
        assert "concept:name" in str(exc_info.value)

    def test_get_petri_net_as_dict(self, sample_event_log_df):
        """测试：Petri 网转字典格式"""
        miner = ProcessMiner()

        petri_net, im, fm = miner.discover_petri_net(sample_event_log_df)
        petri_dict = miner.get_petri_net_as_dict(petri_net, im, fm)

        assert 'places' in petri_dict
        assert 'transitions' in petri_dict
        assert 'arcs' in petri_dict
        assert len(petri_dict['places']) == len(petri_net.places)

    def test_get_process_tree_as_dict(self, sample_event_log_df):
        """测试：过程树转字典格式"""
        miner = ProcessMiner()

        tree = miner.discover_tree(sample_event_log_df)
        tree_dict = miner.get_process_tree_as_dict(tree)

        # 验证字典结构
        assert isinstance(tree_dict, dict)

    def test_convenience_functions(self, sample_event_log_df):
        """测试：便捷函数"""
        # 测试 discover_process_tree
        tree = discover_process_tree(sample_event_log_df)
        assert tree is not None

        # 测试 discover_petri_net
        petri_net, im, fm = discover_petri_net(sample_event_log_df)
        assert petri_net is not None
        assert im is not None
        assert fm is not None

    def test_parallel_log_discovery(self, parallel_event_log_df):
        """测试：并行流程发现"""
        miner = ProcessMiner()

        # 发现 Petri 网
        petri_net, im, fm = miner.discover_petri_net(parallel_event_log_df)

        assert petri_net is not None
        assert len(petri_net.places) >= 3  # 至少起始、中间、结束 places
        assert len(petri_net.transitions) >= 4  # A, B, C, D

    def test_output_directory_creation(self, sample_event_log_df):
        """测试：输出目录自动创建"""
        miner = ProcessMiner()

        petri_net, im, fm = miner.discover_petri_net(sample_event_log_df)

        # 使用嵌套路径
        nested_path = tempfile.gettempdir() + '/test_subdir/nested/model.pkl'

        # 应该自动创建目录
        miner.save_model((petri_net, im, fm), nested_path, model_type='petri_net')

        assert os.path.exists(nested_path)

        # 清理
        os.unlink(nested_path)
        # 尝试清理目录
        try:
            os.rmdir(os.path.dirname(nested_path))
            os.rmdir(os.path.dirname(os.path.dirname(nested_path)))
        except OSError:
            pass  # 目录非空或其他错误，忽略


if __name__ == '__main__':
    pytest.main([__file__, '-v', '--tb=short'])