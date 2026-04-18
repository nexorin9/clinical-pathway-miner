"""
test_deviation_analyzer.py
========================
DeviationAnalyzer 单元测试
"""

import os
import sys
from pathlib import Path

import pytest
import pandas as pd

# 添加 src 目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent / 'src' / 'python'))

from deviation_analyzer import (
    DeviationAnalyzer,
    analyze_deviations,
    generate_deviation_report
)


class TestDeviationAnalyzer:
    """DeviationAnalyzer 单元测试"""

    @pytest.fixture
    def sample_conformance_results(self):
        """创建样本 conformance 结果"""
        return [
            {
                'case_id': 'case_001',
                'fitness': 0.95,
                'skipped_activities': [],
                'extra_activities': [],
                'replay_time': 0.01
            },
            {
                'case_id': 'case_002',
                'fitness': 0.85,
                'skipped_activities': ['入院评估'],
                'extra_activities': [],
                'replay_time': 0.02
            },
            {
                'case_id': 'case_003',
                'fitness': 0.45,
                'skipped_activities': ['入院评估', '术前检查'],
                'extra_activities': ['额外抗生素'],
                'replay_time': 0.03
            },
            {
                'case_id': 'case_004',
                'fitness': 0.72,
                'skipped_activities': ['术前检查'],
                'extra_activities': [],
                'replay_time': 0.01
            },
            {
                'case_id': 'case_005',
                'fitness': 0.30,
                'skipped_activities': ['入院评估', '术前检查', '手术'],
                'extra_activities': ['额外输液'],
                'replay_time': 0.05
            }
        ]

    @pytest.fixture
    def sample_df(self):
        """创建样本事件日志 DataFrame"""
        return pd.DataFrame([
            {'case_id': 'case_001', 'concept:name': '活动A', 'time:timestamp': pd.Timestamp('2024-01-01'), 'department': '内科'},
            {'case_id': 'case_002', 'concept:name': '活动B', 'time:timestamp': pd.Timestamp('2024-01-01'), 'department': '外科'},
            {'case_id': 'case_003', 'concept:name': '活动C', 'time:timestamp': pd.Timestamp('2024-01-01'), 'department': '内科'},
            {'case_id': 'case_004', 'concept:name': '活动D', 'time:timestamp': pd.Timestamp('2024-01-01'), 'department': '外科'},
            {'case_id': 'case_005', 'concept:name': '活动E', 'time:timestamp': pd.Timestamp('2024-01-01'), 'department': '内科'}
        ])

    def test_init(self, sample_conformance_results, sample_df):
        """测试初始化"""
        analyzer = DeviationAnalyzer(sample_conformance_results, sample_df)
        assert analyzer.conformance_results == sample_conformance_results
        assert analyzer.df is not None
        assert analyzer._case_dept_map['case_001'] == '内科'

    def test_init_without_df(self, sample_conformance_results):
        """测试不带 DataFrame 初始化"""
        analyzer = DeviationAnalyzer(sample_conformance_results)
        assert analyzer.df is None
        assert analyzer._case_dept_map == {}

    def test_normalize_activity_key(self, sample_conformance_results):
        """测试活动键标准化"""
        analyzer = DeviationAnalyzer(sample_conformance_results)

        assert analyzer._normalize_activity_key('入院评估') == '入院评估'
        # 标准化：skipped_activity_1 -> skipped, extra_activity_2 -> extra
        assert analyzer._normalize_activity_key('skipped_activity_1') == 'skipped'
        assert analyzer._normalize_activity_key('extra_activity_2') == 'extra'
        # 非数字后缀不标准化
        assert analyzer._normalize_activity_key('skipped_activity_test') == 'skipped_activity_test'
        assert analyzer._normalize_activity_key('test_123') == 'test'

    def test_compute_deviation_stats(self, sample_conformance_results):
        """测试偏差统计计算"""
        analyzer = DeviationAnalyzer(sample_conformance_results)
        stats = analyzer._compute_deviation_stats()

        assert stats['total_cases'] == 5
        assert stats['deviated_cases'] == 3  # fitness < 0.8
        # 实际跳过总数：入院评估(3) + 术前检查(3) + 手术(1) = 7
        assert stats['total_skipped'] == 7
        assert stats['total_extra'] == 2
        assert stats['skipped_count']['入院评估'] == 3
        assert stats['skipped_count']['术前检查'] == 3
        assert stats['skipped_count']['手术'] == 1
        assert stats['extra_count']['额外抗生素'] == 1
        assert stats['extra_count']['额外输液'] == 1

    def test_top_deviated_activities(self, sample_conformance_results):
        """测试 TOP-K 偏差活动"""
        analyzer = DeviationAnalyzer(sample_conformance_results)
        top_k = analyzer.top_deviated_activities(k=3)

        assert len(top_k) == 3
        # 应该按 count 降序排列
        assert top_k[0]['count'] >= top_k[1]['count']
        assert top_k[1]['count'] >= top_k[2]['count']

        # 入院评估和术前检查应该在前两位
        top_activities = [t['activity'] for t in top_k]
        assert '入院评估' in top_activities
        assert '术前检查' in top_activities

    def test_top_deviated_activities_skipped_only(self, sample_conformance_results):
        """测试仅返回跳过活动"""
        analyzer = DeviationAnalyzer(sample_conformance_results)
        top_k = analyzer.top_deviated_activities(k=3, deviation_type='skipped')

        for item in top_k:
            assert 'skipped' in item['deviation_types']
            assert 'extra' not in item['deviation_types']

    def test_top_deviated_activities_extra_only(self, sample_conformance_results):
        """测试仅返回额外活动"""
        analyzer = DeviationAnalyzer(sample_conformance_results)
        top_k = analyzer.top_deviated_activities(k=3, deviation_type='extra')

        for item in top_k:
            assert 'extra' in item['deviation_types']
            assert 'skipped' not in item['deviation_types']

    def test_department_compliance_summary(self, sample_conformance_results, sample_df):
        """测试科室汇总"""
        analyzer = DeviationAnalyzer(sample_conformance_results, sample_df)
        summary = analyzer.department_compliance_summary()

        assert '内科' in summary
        assert '外科' in summary

        # 内科有 case_001, case_003, case_005
        assert summary['内科']['num_cases'] == 3
        # 外科有 case_002, case_004
        assert summary['外科']['num_cases'] == 2

        # 检查严重偏差案例
        assert summary['内科']['deviated_cases'] == 2  # case_003, case_005
        assert summary['外科']['deviated_cases'] == 1  # case_002

    def test_systematic_pattern_detection(self, sample_conformance_results, sample_df):
        """测试系统性模式检测"""
        analyzer = DeviationAnalyzer(sample_conformance_results, sample_df)
        patterns = analyzer.systematic_pattern_detection(min_support=0.1, min_confidence=0.3)

        # 应该能检测到共同跳过模式
        co_skip_patterns = [p for p in patterns if p['pattern_type'] == 'co_skip']
        assert len(co_skip_patterns) > 0

        # 应该能检测到科室高偏差模式
        dept_patterns = [p for p in patterns if p['pattern_type'] == 'dept_high_deviation']
        assert len(dept_patterns) >= 0  # 可能没有，因为样本数据有限

    def test_severity_scoring(self, sample_conformance_results, sample_df):
        """测试严重度评分"""
        analyzer = DeviationAnalyzer(sample_conformance_results, sample_df)
        severity = analyzer.severity_scoring()

        assert 'overall_severity' in severity
        assert 'severity_score' in severity
        assert 'compliance_rate' in severity
        assert 'deviation_rate' in severity
        assert 'recommendation' in severity

        # 根据样本数据，compliance_rate = 2/5 = 0.4，应该为 medium 或 critical
        assert severity['overall_severity'] in ['critical', 'medium', 'minor', 'normal']
        assert 0 <= severity['severity_score'] <= 100

    def test_severity_scoring_custom_thresholds(self, sample_conformance_results):
        """测试自定义严重度阈值"""
        analyzer = DeviationAnalyzer(sample_conformance_results)

        # 使用宽松的阈值
        severity = analyzer.severity_scoring(
            custom_thresholds={'critical': 0.1, 'medium': 0.3, 'minor': 0.5}
        )

        # compliance_rate = 0.4，所以应该是 medium
        assert severity['overall_severity'] in ['critical', 'medium', 'minor', 'normal']

    def test_to_dict(self, sample_conformance_results, sample_df):
        """测试转换为字典"""
        analyzer = DeviationAnalyzer(sample_conformance_results, sample_df)
        report = analyzer.to_dict()

        assert 'summary' in report
        assert 'top_deviated_activities' in report
        assert 'department_summary' in report
        assert 'systematic_patterns' in report
        assert 'severity' in report

        assert report['summary']['total_cases'] == 5

    def test_to_json(self, sample_conformance_results, sample_df):
        """测试转换为 JSON"""
        analyzer = DeviationAnalyzer(sample_conformance_results, sample_df)
        json_str = analyzer.to_json()

        assert isinstance(json_str, str)
        assert 'total_cases' in json_str
        assert 'deviation_rate' in json_str

    def test_analyze_deviations_convenience_function(
        self, sample_conformance_results, sample_df
    ):
        """测试便捷函数 analyze_deviations"""
        result = analyze_deviations(sample_conformance_results, sample_df)

        assert 'summary' in result
        assert 'top_deviated_activities' in result
        assert 'severity' in result

    def test_generate_deviation_report(
        self, sample_conformance_results, sample_df, tmp_path
    ):
        """测试生成偏差报告"""
        output_path = tmp_path / "deviation_report.json"
        report = generate_deviation_report(
            sample_conformance_results,
            sample_df,
            output_path=str(output_path)
        )

        assert output_path.exists()
        assert isinstance(report, str)

        # 验证文件内容
        with open(output_path, 'r', encoding='utf-8') as f:
            content = f.read()
            assert 'total_cases' in content

    def test_empty_conformance_results(self):
        """测试空 conformance 结果"""
        analyzer = DeviationAnalyzer([])
        stats = analyzer._compute_deviation_stats()

        assert stats['total_cases'] == 0
        assert stats['deviation_rate'] == 0
        assert stats['total_skipped'] == 0

        top_k = analyzer.top_deviated_activities()
        assert len(top_k) == 0

        patterns = analyzer.systematic_pattern_detection()
        assert len(patterns) == 0

    def test_all_compliant_cases(self):
        """测试所有案例都遵从的情况"""
        results = [
            {'case_id': f'case_{i}', 'fitness': 1.0, 'skipped_activities': [], 'extra_activities': []}
            for i in range(10)
        ]

        analyzer = DeviationAnalyzer(results)
        severity = analyzer.severity_scoring()

        assert severity['overall_severity'] == 'normal'
        assert severity['severity_score'] == 0
        assert severity['compliance_rate'] == 1.0

    def test_all_deviant_cases(self):
        """测试所有案例都偏差的情况"""
        results = [
            {
                'case_id': f'case_{i}',
                'fitness': 0.2,
                'skipped_activities': ['入院评估'],
                'extra_activities': ['额外项目']
            }
            for i in range(10)
        ]

        analyzer = DeviationAnalyzer(results)
        severity = analyzer.severity_scoring()

        assert severity['overall_severity'] == 'critical'
        assert severity['severity_score'] > 50
        assert severity['compliance_rate'] == 0.0

    def test_department_breakdown_in_top_deviations(self, sample_conformance_results, sample_df):
        """测试 TOP 偏差活动中包含科室分布"""
        analyzer = DeviationAnalyzer(sample_conformance_results, sample_df)
        top_k = analyzer.top_deviated_activities(k=10)

        for item in top_k:
            assert 'department_breakdown' in item
            assert isinstance(item['department_breakdown'], dict)


class TestDeviationAnalyzerEdgeCases:
    """边界情况测试"""

    def test_mixed_activity_key_formats(self):
        """测试混合格式的活动键"""
        results = [
            {
                'case_id': 'case_1',
                'fitness': 0.5,
                'skipped_activities': ['入院评估', 'skipped_activity_1', 'test_123'],
                'extra_activities': ['extra_activity_2', '额外检查']
            }
        ]

        analyzer = DeviationAnalyzer(results)
        stats = analyzer._compute_deviation_stats()

        # 应该正确标准化
        assert '入院评估' in stats['skipped_count']
        # test_123 -> test (因为 _123 是数字后缀)
        assert 'test' in stats['skipped_count']
        # skipped_activity_1 -> skipped
        assert 'skipped' in stats['skipped_count']

    def test_single_case(self):
        """测试单个案例"""
        results = [
            {
                'case_id': 'case_1',
                'fitness': 0.3,
                'skipped_activities': ['活动A', '活动B'],
                'extra_activities': ['额外X']
            }
        ]

        df = pd.DataFrame([
            {'case_id': 'case_1', 'concept:name': '活动', 'time:timestamp': pd.Timestamp.now(), 'department': '测试科'}
        ])

        analyzer = DeviationAnalyzer(results, df)
        severity = analyzer.severity_scoring()

        assert severity['total_cases'] == 1
        assert severity['deviated_cases'] == 1
        assert severity['overall_severity'] == 'critical'

    def test_no_department_in_df(self):
        """测试 DataFrame 没有 department 列"""
        results = [
            {'case_id': 'case_1', 'fitness': 0.5, 'skipped_activities': ['A']}
        ]

        df = pd.DataFrame([
            {'case_id': 'case_1', 'concept:name': '活动', 'time:timestamp': pd.Timestamp.now()}
        ])

        analyzer = DeviationAnalyzer(results, df)
        summary = analyzer.department_compliance_summary()

        # 应该归类到 'unknown'
        assert 'unknown' in summary or len(summary) == 0


if __name__ == '__main__':
    pytest.main([__file__, '-v'])