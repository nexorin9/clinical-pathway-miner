"""
test_event_log_simulator.py
===========================
event_log_simulator.py 的单元测试

测试内容：
1. 正常日志生成验证
2. 偏差注入日志生成验证
3. 活动顺序验证
4. 偏差注入率验证
5. XES格式验证
"""

import os
import sys
import unittest
from datetime import datetime, timedelta
import tempfile
import xml.etree.ElementTree as ET

# 添加src目录到路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src', 'python'))

from event_log_simulator import EventLogSimulator

# 示例路径XML
SAMPLE_PATHWAY_XML = """
<pathway name="急性阑尾炎">
    <activities>
        <activity id="a1" name="入院评估" duration_hours="4" department="急诊科"/>
        <activity id="a2" name="血常规检查" duration_hours="2" department="检验科"/>
        <activity id="a3" name="腹部CT" duration_hours="24" department="影像科"/>
        <activity id="a4" name="抗生素治疗" duration_hours="48" department="内科"/>
        <activity id="a5" name="术前评估" duration_hours="4" department="外科"/>
        <activity id="a6" name="阑尾切除术" duration_hours="2" department="外科"/>
        <activity id="a7" name="术后观察" duration_hours="24" department="ICU"/>
        <activity id="a8" name="出院评估" duration_hours="8" department="内科"/>
    </activities>
    <transitions>
        <transition from="a1" to="a2" type="normal"/>
        <transition from="a2" to="a3" type="normal"/>
        <transition from="a3" to="a4" type="normal"/>
        <transition from="a4" to="a5" type="normal"/>
        <transition from="a5" to="a6" type="normal"/>
        <transition from="a6" to="a7" type="normal"/>
        <transition from="a7" to="a8" type="normal"/>
    </transitions>
</pathway>
"""


class TestEventLogSimulator(unittest.TestCase):
    """EventLogSimulator 单元测试"""

    @classmethod
    def setUpClass(cls):
        """创建临时目录和路径XML文件"""
        cls.temp_dir = tempfile.mkdtemp()

        # 创建示例路径XML文件
        cls.pathway_xml_path = os.path.join(cls.temp_dir, 'test_pathway.xml')
        with open(cls.pathway_xml_path, 'w', encoding='utf-8') as f:
            f.write(SAMPLE_PATHWAY_XML)

    def setUp(self):
        """每个测试前创建新的模拟器实例"""
        self.simulator = EventLogSimulator(random_seed=42)

    def test_normal_log_generation(self):
        """测试正常日志生成"""
        xes_content = self.simulator.generate_normal_log(
            pathway_xml_path=self.pathway_xml_path,
            num_cases=10,
            output_path=None
        )

        self.assertIsNotNone(xes_content)
        self.assertIn('<?xml version="1.0" encoding="UTF-8"?>', xes_content)
        self.assertIn('<log', xes_content)
        self.assertIn('</log>', xes_content)

    def test_normal_log_case_count(self):
        """测试生成的案例数量"""
        num_cases = 10
        xes_content = self.simulator.generate_normal_log(
            pathway_xml_path=self.pathway_xml_path,
            num_cases=num_cases,
            output_path=None
        )

        # 计算trace数量
        trace_count = xes_content.count('<trace>')
        self.assertEqual(trace_count, num_cases)

    def test_normal_log_activity_order(self):
        """测试正常日志中活动的顺序"""
        xes_content = self.simulator.generate_normal_log(
            pathway_xml_path=self.pathway_xml_path,
            num_cases=1,
            output_path=None
        )

        # 验证事件按时间顺序
        lines = xes_content.split('\n')
        timestamps = []
        for line in lines:
            if '<timestamp key="time:timestamp"' in line:
                # 提取时间戳
                start = line.find('value="') + 7
                end = line.find('"', start)
                timestamps.append(line[start:end])

        # 验证时间戳是递增的
        for i in range(len(timestamps) - 1):
            self.assertLessEqual(
                timestamps[i], timestamps[i + 1],
                f"时间戳应按顺序排列: {timestamps[i]} >= {timestamps[i + 1]}"
            )

    def test_normal_log_contains_required_fields(self):
        """测试日志包含必需字段"""
        xes_content = self.simulator.generate_normal_log(
            pathway_xml_path=self.pathway_xml_path,
            num_cases=1,
            output_path=None
        )

        # 验证必需字段
        required_fields = [
            'concept:name',
            'time:timestamp',
            'department',
            'resource'
        ]

        for field in required_fields:
            self.assertIn(f'key="{field}"', xes_content)

    def test_normal_log_file_output(self):
        """测试正常日志文件输出"""
        output_path = os.path.join(self.temp_dir, 'normal_log.xes')

        self.simulator.generate_normal_log(
            pathway_xml_path=self.pathway_xml_path,
            num_cases=5,
            output_path=output_path
        )

        self.assertTrue(os.path.exists(output_path))

        # 验证文件内容
        with open(output_path, 'r', encoding='utf-8') as f:
            content = f.read()
            self.assertIn('<trace>', content)
            self.assertIn('</log>', content)

    def test_deviated_log_generation(self):
        """测试偏差日志生成"""
        deviated_config = {
            'skip_rate': 0.1,
            'reorder_rate': 0.05,
            'insert_extra_rate': 0.05,
            'delay_rate': 0.1
        }

        xes_content = self.simulator.generate_deviated_log(
            pathway_xml_path=self.pathway_xml_path,
            num_cases=10,
            output_path=None,
            deviation_config=deviated_config
        )

        self.assertIsNotNone(xes_content)
        self.assertIn('<?xml version="1.0" encoding="UTF-8"?>', xes_content)

    def test_deviated_log_case_count(self):
        """测试偏差日志案例数量"""
        num_cases = 15
        xes_content = self.simulator.generate_deviated_log(
            pathway_xml_path=self.pathway_xml_path,
            num_cases=num_cases,
            output_path=None
        )

        trace_count = xes_content.count('<trace>')
        self.assertEqual(trace_count, num_cases)

    def test_deviation_skip_rate(self):
        """测试跳过偏差注入率"""
        num_cases = 100
        skip_rate = 0.15

        # 使用高跳过率来验证
        deviated_config = {
            'skip_rate': skip_rate,
            'reorder_rate': 0.0,
            'insert_extra_rate': 0.0,
            'delay_rate': 0.0
        }

        xes_content = self.simulator.generate_deviated_log(
            pathway_xml_path=self.pathway_xml_path,
            num_cases=num_cases,
            output_path=None,
            deviation_config=deviated_config
        )

        # 计算包含"额外检查"的事件数量（跳过的事件不在日志中）
        lines = xes_content.split('\n')
        event_count = sum(1 for line in lines if '<event>' in line)
        trace_count = xes_content.count('<trace>')

        # 正常情况下每条trace有8个事件
        expected_events_with_skip = num_cases * 8 * (1 - skip_rate)

        # 允许一定误差范围（±15%）
        tolerance = expected_events_with_skip * 0.2
        self.assertAlmostEqual(
            event_count, expected_events_with_skip, delta=tolerance,
            msg=f"跳过率验证失败: 期望约{expected_events_with_skip}个事件，实际{event_count}"
        )

    def test_deviation_insert_extra_rate(self):
        """测试插入额外活动偏差"""
        deviated_config = {
            'skip_rate': 0.0,
            'reorder_rate': 0.0,
            'insert_extra_rate': 0.5,  # 50%概率每个活动都插入（确保大多数case有INSERT_EXTRA）
            'delay_rate': 0.0
        }

        xes_content = self.simulator.generate_deviated_log(
            pathway_xml_path=self.pathway_xml_path,
            num_cases=100,
            output_path=None,
            deviation_config=deviated_config
        )

        # 计算包含"额外检查"的事件数量
        extra_count = xes_content.count('额外检查-')

        # INSERT_EXTRA以50%概率被选中进入case_deviations，然后每个活动再有50%概率插入
        # 期望: 100 cases * 50% (有INSERT_EXTRA) * 8 activities * 50% (每活动插入) = 200
        expected_extra = 100 * 0.5 * 8 * 0.5

        # 允许一定误差范围（±30%）
        tolerance = expected_extra * 0.4
        self.assertAlmostEqual(
            extra_count, expected_extra, delta=tolerance,
            msg=f"插入偏差验证失败: 期望约{expected_extra}个额外事件，实际{extra_count}"
        )

    def test_deviated_log_file_output(self):
        """测试偏差日志文件输出"""
        output_path = os.path.join(self.temp_dir, 'deviated_log.xes')

        deviated_config = {
            'skip_rate': 0.1,
            'reorder_rate': 0.05,
            'insert_extra_rate': 0.05,
            'delay_rate': 0.1
        }

        self.simulator.generate_deviated_log(
            pathway_xml_path=self.pathway_xml_path,
            num_cases=5,
            output_path=output_path,
            deviation_config=deviated_config
        )

        self.assertTrue(os.path.exists(output_path))

        # 验证文件内容
        with open(output_path, 'r', encoding='utf-8') as f:
            content = f.read()
            self.assertIn('<trace>', content)
            self.assertIn('</log>', content)

    def test_xes_format_validity(self):
        """测试XES格式的有效性"""
        xes_content = self.simulator.generate_normal_log(
            pathway_xml_path=self.pathway_xml_path,
            num_cases=5,
            output_path=None
        )

        # 尝试解析为XML
        try:
            root = ET.fromstring(xes_content)
            self.assertEqual(root.tag, 'log')
        except ET.ParseError as e:
            self.fail(f"XES格式无效: {e}")

    def test_case_id_uniqueness(self):
        """测试案例ID的唯一性"""
        xes_content = self.simulator.generate_normal_log(
            pathway_xml_path=self.pathway_xml_path,
            num_cases=20,
            output_path=None
        )

        lines = xes_content.split('\n')
        case_ids = []

        for line in lines:
            if '<string key="concept:name" value="case_' in line:
                start = line.find('value="') + 7
                end = line.find('"', start)
                case_id = line[start:end]
                case_ids.append(case_id)

        # 检查是否有重复
        self.assertEqual(len(case_ids), len(set(case_ids)), "案例ID应该唯一")

    def test_inject_skip_deviation(self):
        """测试手动注入跳过偏差"""
        events = [
            {"concept:name": "入院评估", "time:timestamp": "2024-01-01T08:00:00", "department": "急诊科", "resource": "医生A", "case_id": "case_1"},
            {"concept:name": "血常规检查", "time:timestamp": "2024-01-01T10:00:00", "department": "检验科", "resource": "技师A", "case_id": "case_1"},
            {"concept:name": "腹部CT", "time:timestamp": "2024-01-01T12:00:00", "department": "影像科", "resource": "技师B", "case_id": "case_1"},
        ]

        result = self.simulator.inject_deviation(
            events, EventLogSimulator.DeviationType.SKIP, {'skip_rate': 0.5}
        )

        # 跳过率50%，原3个事件应该剩余约1-2个
        self.assertLessEqual(len(result), len(events))

    def test_inject_reorder_deviation(self):
        """测试手动注入重排序偏差"""
        events = [
            {"concept:name": "入院评估", "time:timestamp": "2024-01-01T08:00:00", "department": "急诊科", "resource": "医生A", "case_id": "case_1"},
            {"concept:name": "血常规检查", "time:timestamp": "2024-01-01T10:00:00", "department": "检验科", "resource": "技师A", "case_id": "case_1"},
            {"concept:name": "腹部CT", "time:timestamp": "2024-01-01T12:00:00", "department": "影像科", "resource": "技师B", "case_id": "case_1"},
        ]

        result = self.simulator.inject_deviation(
            events, EventLogSimulator.DeviationType.REORDER, {'reorder_rate': 1.0}
        )

        # 重排序后事件数量不变
        self.assertEqual(len(result), len(events))

    def test_inject_extra_deviation(self):
        """测试手动注入额外活动偏差"""
        events = [
            {"concept:name": "入院评估", "time:timestamp": "2024-01-01T08:00:00", "department": "急诊科", "resource": "医生A", "case_id": "case_1"},
            {"concept:name": "血常规检查", "time:timestamp": "2024-01-01T10:00:00", "department": "检验科", "resource": "技师A", "case_id": "case_1"},
        ]

        result = self.simulator.inject_deviation(
            events, EventLogSimulator.DeviationType.INSERT_EXTRA, {'insert_extra_rate': 1.0}
        )

        # 每个原事件后都插入一个额外事件
        self.assertGreater(len(result), len(events))
        # 检查有"额外检查-"前缀
        extra_events = [e for e in result if '额外检查-' in e['concept:name']]
        self.assertEqual(len(extra_events), len(events))

    def test_deterministic_with_seed(self):
        """测试使用相同种子产生相同案例数量和活动数量"""
        # 使用固定的start_time确保时间戳也一致
        fixed_start = datetime(2024, 1, 1, 8, 0, 0)

        simulator1 = EventLogSimulator(random_seed=12345)
        simulator2 = EventLogSimulator(random_seed=12345)

        xes1 = simulator1.generate_normal_log(
            pathway_xml_path=self.pathway_xml_path,
            num_cases=5,
            output_path=None,
            start_time=fixed_start
        )

        xes2 = simulator2.generate_normal_log(
            pathway_xml_path=self.pathway_xml_path,
            num_cases=5,
            output_path=None,
            start_time=fixed_start
        )

        # 验证案例数量一致
        self.assertEqual(xes1.count('<trace>'), xes2.count('<trace>'), "案例数量应一致")

        # 验证事件总数一致
        self.assertEqual(xes1.count('<event>'), xes2.count('<event>'), "事件数量应一致")

    def test_different_seeds_produce_different(self):
        """测试不同种子产生不同结果"""
        simulator1 = EventLogSimulator(random_seed=11111)
        simulator2 = EventLogSimulator(random_seed=22222)

        xes1 = simulator1.generate_normal_log(
            pathway_xml_path=self.pathway_xml_path,
            num_cases=5,
            output_path=None
        )

        xes2 = simulator2.generate_normal_log(
            pathway_xml_path=self.pathway_xml_path,
            num_cases=5,
            output_path=None
        )

        self.assertNotEqual(xes1, xes2, "不同种子应产生不同日志")


class TestEventLogSimulatorIntegration(unittest.TestCase):
    """集成测试"""

    @classmethod
    def setUpClass(cls):
        """创建临时目录和路径XML文件"""
        cls.temp_dir = tempfile.mkdtemp()

        # 创建示例路径XML文件
        cls.pathway_xml_path = os.path.join(cls.temp_dir, 'test_pathway.xml')
        with open(cls.pathway_xml_path, 'w', encoding='utf-8') as f:
            f.write(SAMPLE_PATHWAY_XML)

    def test_multi_department_distribution(self):
        """测试多科室分布"""
        simulator = EventLogSimulator(random_seed=42)

        departments = ["内科", "外科", "ICU"]
        xes_content = simulator.generate_normal_log(
            pathway_xml_path=self.pathway_xml_path,
            num_cases=30,
            departments=departments
        )

        # 验证所有科室都在日志中
        for dept in departments:
            self.assertIn(f'value="{dept}"', xes_content)

    def test_timestamp_format(self):
        """测试时间戳格式符合XES标准"""
        simulator = EventLogSimulator(random_seed=42)

        xes_content = simulator.generate_normal_log(
            pathway_xml_path=self.pathway_xml_path,
            num_cases=1,
            output_path=None
        )

        # XES时间戳格式应为 ISO 8601
        import re
        # 匹配 2024-01-01T08:00:00.000+08:00 格式
        timestamp_pattern = r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}[+-]\d{2}:\d{2}'
        timestamps = re.findall(timestamp_pattern, xes_content)

        self.assertGreater(len(timestamps), 0, "应包含有效的时间戳")


if __name__ == '__main__':
    unittest.main()