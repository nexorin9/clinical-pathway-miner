"""
test_report_generator.py
========================
HTML 报告生成器单元测试。

测试内容：
1. 模板渲染非空
2. 热力图图像生成验证
3. 柱状图图像生成验证
4. 饼图图像生成验证
5. 完整报告生成
"""

import os
import sys
import tempfile
import base64
from pathlib import Path

import pytest

# 添加 src 目录到 path
sys.path.insert(0, str(Path(__file__).parent.parent / 'src' / 'python'))

from report_generator import HTMLReporter


class MockResults:
    """模拟分析结果数据"""

    @staticmethod
    def get_sample_results():
        return {
            'metadata': {
                'input_xes': 'test.xes',
                'pathway_xml': 'test.xml',
                'timestamp': '2024-01-01T00:00:00'
            },
            'status': 'success',
            'pathway_name': '急性阑尾炎临床路径',
            'total_cases': 100,
            'conformance_results': [
                {'case_id': 'case_1', 'fitness': 0.95, 'skipped_activities': [], 'extra_activities': []},
                {'case_id': 'case_2', 'fitness': 0.85, 'skipped_activities': ['检查'], 'extra_activities': []},
                {'case_id': 'case_3', 'fitness': 0.72, 'skipped_activities': ['抗生素'], 'extra_activities': ['额外检查']},
            ],
            'conformance_summary': {
                'total_cases': 100,
                'compliance_rate': 0.75,
                'avg_fitness': 0.84
            },
            'department_summary': {
                '外科': {
                    'num_cases': 45,
                    'avg_fitness': 0.88,
                    'min_fitness': 0.65,
                    'max_fitness': 1.0,
                    'compliance_rate': 0.82,
                    'total_skipped': 5,
                    'total_extra': 2
                },
                '内科': {
                    'num_cases': 35,
                    'avg_fitness': 0.78,
                    'min_fitness': 0.55,
                    'max_fitness': 0.95,
                    'compliance_rate': 0.68,
                    'total_skipped': 8,
                    'total_extra': 3
                },
                'ICU': {
                    'num_cases': 20,
                    'avg_fitness': 0.91,
                    'min_fitness': 0.80,
                    'max_fitness': 1.0,
                    'compliance_rate': 0.90,
                    'total_skipped': 1,
                    'total_extra': 0
                }
            },
            'compliance_rate': 0.75,
            'deviation_report': {
                'summary': {
                    'total_cases': 100,
                    'deviated_cases': 25,
                    'deviation_rate': 0.25,
                    'total_skipped': 14,
                    'total_extra': 5
                },
                'top_deviated_activities': [
                    {'activity': '术前检查', 'count': 12, 'deviation_types': ['skipped'], 'department_breakdown': {'外科': 8, '内科': 4}},
                    {'activity': '抗生素', 'count': 8, 'deviation_types': ['skipped'], 'department_breakdown': {'内科': 5, '外科': 3}},
                    {'activity': '生命体征监测', 'count': 5, 'deviation_types': ['extra'], 'department_breakdown': {'外科': 3, '内科': 2}},
                    {'activity': '出院评估', 'count': 4, 'deviation_types': ['skipped'], 'department_breakdown': {'内科': 3}},
                    {'activity': '影像学检查', 'count': 3, 'deviation_types': ['extra'], 'department_breakdown': {'外科': 2, 'ICU': 1}},
                ],
                'department_summary': {
                    '外科': {
                        'num_cases': 45,
                        'deviated_cases': 8,
                        'deviation_rate': 0.178,
                        'avg_fitness': 0.88,
                        'top_skipped': [{'activity': '术前检查', 'count': 8}],
                        'top_extra': [{'activity': '生命体征监测', 'count': 3}]
                    },
                    '内科': {
                        'num_cases': 35,
                        'deviated_cases': 12,
                        'deviation_rate': 0.343,
                        'avg_fitness': 0.78,
                        'top_skipped': [{'activity': '抗生素', 'count': 5}],
                        'top_extra': [{'activity': '额外检查', 'count': 2}]
                    },
                    'ICU': {
                        'num_cases': 20,
                        'deviated_cases': 2,
                        'deviation_rate': 0.10,
                        'avg_fitness': 0.91,
                        'top_skipped': [],
                        'top_extra': []
                    }
                },
                'systematic_patterns': [
                    {
                        'pattern_type': 'dept_high_deviation',
                        'antecedent': '科室:内科',
                        'consequent': '高偏差率',
                        'support': 0.35,
                        'confidence': 0.343,
                        'description': '科室"内科"的偏差率为34.3%，高于整体平均水平25.0%'
                    }
                ],
                'severity': {
                    'overall_severity': 'medium',
                    'severity_score': 45.5,
                    'compliance_rate': 0.75,
                    'deviation_rate': 0.25,
                    'avg_fitness': 0.84,
                    'total_cases': 100,
                    'deviated_cases': 25,
                    'critical_departments': [],
                    'recommendation': '📋 偏差情况中等，建议持续监控并逐步改进\n重点关注活动：术前检查, 抗生素'
                }
            },
            'petri_net_info': {
                'num_places': 8,
                'num_transitions': 7,
                'num_arcs': 12,
                'fitness': 0.85
            }
        }


class TestHTMLReporter:
    """HTMLReporter 单元测试"""

    @pytest.fixture
    def reporter(self):
        """创建 HTMLReporter 实例"""
        return HTMLReporter()

    @pytest.fixture
    def sample_results(self):
        """获取示例分析结果"""
        return MockResults.get_sample_results()

    def test_heatmap_generation(self, reporter, sample_results):
        """测试热力图生成"""
        department_summary = sample_results['department_summary']
        heatmap_base64 = reporter.render_heatmap(department_summary)

        assert heatmap_base64 is not None
        assert isinstance(heatmap_base64, str)
        assert len(heatmap_base64) > 0

        # 验证是有效的 base64
        try:
            decoded = base64.b64decode(heatmap_base64)
            assert len(decoded) > 0
        except Exception as e:
            pytest.fail(f"Invalid base64 encoding: {e}")

    def test_bar_chart_generation(self, reporter, sample_results):
        """测试柱状图生成"""
        top_deviations = sample_results['deviation_report']['top_deviated_activities']
        bar_chart_base64 = reporter.render_bar_chart(top_deviations)

        assert bar_chart_base64 is not None
        assert isinstance(bar_chart_base64, str)
        assert len(bar_chart_base64) > 0

        # 验证是有效的 base64
        try:
            decoded = base64.b64decode(bar_chart_base64)
            assert len(decoded) > 0
        except Exception as e:
            pytest.fail(f"Invalid base64 encoding: {e}")

    def test_pie_chart_generation(self, reporter, sample_results):
        """测试饼图生成"""
        deviated_cases = sample_results['deviation_report']['summary']['deviated_cases']
        total_cases = sample_results['deviation_report']['summary']['total_cases']
        pie_chart_base64 = reporter.render_pie_chart(deviated_cases, total_cases)

        assert pie_chart_base64 is not None
        assert isinstance(pie_chart_base64, str)
        assert len(pie_chart_base64) > 0

        # 验证是有效的 base64
        try:
            decoded = base64.b64decode(pie_chart_base64)
            assert len(decoded) > 0
        except Exception as e:
            pytest.fail(f"Invalid base64 encoding: {e}")

    def test_pie_chart_zero_cases(self, reporter):
        """测试零案例时的饼图生成"""
        pie_chart_base64 = reporter.render_pie_chart(0, 0)
        assert pie_chart_base64 is None

    def test_heatmap_empty_data(self, reporter):
        """测试空数据热力图生成"""
        heatmap_base64 = reporter.render_heatmap({})
        assert heatmap_base64 is None

    def test_bar_chart_empty_data(self, reporter):
        """测试空数据柱状图生成"""
        bar_chart_base64 = reporter.render_bar_chart([])
        assert bar_chart_base64 is None

    def test_full_report_generation(self, reporter, sample_results):
        """测试完整报告生成"""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, 'test_report.html')

            reporter.render_full_report(sample_results, output_path)

            # 验证文件存在
            assert os.path.exists(output_path), f"Report file not created: {output_path}"

            # 验证文件非空
            file_size = os.path.getsize(output_path)
            assert file_size > 1000, f"Report file too small: {file_size} bytes"

            # 验证 HTML 内容
            with open(output_path, 'r', encoding='utf-8') as f:
                content = f.read()

            # 检查关键内容
            assert '临床路径变体挖掘' in content
            assert '急性阑尾炎临床路径' in content
            assert '100' in content  # 总案例数
            assert '75.0%' in content or '75.1%' in content  # 遵从率
            assert 'deviation-list' in content or '偏差活动详情' in content
            assert 'heatmap' in content.lower() or '热力图' in content

    def test_report_with_minimal_data(self, reporter):
        """测试最小数据报告生成"""
        minimal_results = {
            'status': 'success',
            'pathway_name': '测试路径',
            'deviation_report': {
                'severity': {
                    'total_cases': 0,
                    'deviated_cases': 0,
                    'compliance_rate': 0,
                    'deviation_rate': 0,
                    'overall_severity': 'unknown',
                    'severity_score': 0,
                    'avg_fitness': 0,
                    'critical_departments': [],
                    'recommendation': ''
                }
            },
            'department_summary': {},
            'petri_net_info': {}
        }

        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, 'minimal_report.html')

            reporter.render_full_report(minimal_results, output_path)

            assert os.path.exists(output_path)

            with open(output_path, 'r', encoding='utf-8') as f:
                content = f.read()

            assert '测试路径' in content


class TestReportGenerationEdgeCases:
    """报告生成的边界情况测试"""

    @pytest.fixture
    def reporter(self):
        return HTMLReporter()

    def test_missing_deviation_report(self, reporter):
        """测试缺少 deviation_report 的情况"""
        results = {
            'status': 'success',
            'pathway_name': '测试',
            'deviation_report': None,
            'department_summary': {},
            'petri_net_info': {}
        }

        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, 'report.html')
            # 不应抛出异常
            reporter.render_full_report(results, output_path)
            assert os.path.exists(output_path)

    def test_missing_department_summary(self, reporter):
        """测试缺少 department_summary 的情况"""
        results = {
            'status': 'success',
            'pathway_name': '测试',
            'deviation_report': {
                'severity': {
                    'total_cases': 10,
                    'deviated_cases': 2,
                    'compliance_rate': 0.8,
                    'deviation_rate': 0.2,
                    'overall_severity': 'minor',
                    'severity_score': 20,
                    'avg_fitness': 0.85,
                    'critical_departments': [],
                    'recommendation': '继续监控'
                }
            },
            'department_summary': None,
            'petri_net_info': {}
        }

        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, 'report.html')
            reporter.render_full_report(results, output_path)
            assert os.path.exists(output_path)


if __name__ == '__main__':
    pytest.main([__file__, '-v', '--tb=short'])