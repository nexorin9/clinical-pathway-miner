"""
event_log_simulator.py
=====================
HIS 医嘱事件日志模拟器 - 生成模拟 HIS 医嘱事件日志（XES格式）。

支持两种日志：
1. 正常遵从日志（含正常变体）
2. 偏差注入日志（含跳过活动、重排序、插入额外活动等系统性偏差）

每个活动记录包含 case_id、activity、timestamp、department、resource 字段。

XES (eXtensible Event Stream) 格式是过程挖掘的标准事件日志格式。
"""

import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from typing import List, Dict, Tuple, Optional, Set
import random
import uuid
import os
import sys

# 导入路径解析器
from pathway_xml_parser import PathwayParser, PathwayDefinition, PathwayNode


class EventLogSimulator:
    """
    HIS 医嘱事件日志模拟器

    用法示例:
        simulator = EventLogSimulator()
        # 正常日志
        simulator.generate_normal_log(
            pathway_xml_path="data/pathway_definitions/acute_appendicitis.xml",
            num_cases=100,
            output_path="data/simulated_logs/normal_log.xes"
        )
        # 偏差日志
        simulator.generate_deviated_log(
            pathway_xml_path="data/pathway_definitions/acute_appendicitis.xml",
            num_cases=100,
            output_path="data/simulated_logs/deviated_log.xes"
        )
    """

    # 默认科室列表
    DEPARTMENTS = ["内科", "外科", "儿科", "妇产科", "急诊科", "ICU", "骨科", "神经科"]

    # 默认资源列表
    RESOURCES = [
        "医生-张",
        "医生-李",
        "医生-王",
        "医生-刘",
        "护士-陈",
        "护士-杨",
        "护士-赵",
        "护士-黄",
        "药师-周",
        "技师-吴"
    ]

    # 偏差类型枚举
    class DeviationType:
        SKIP = "skip"
        REORDER = "reorder"
        INSERT_EXTRA = "insert_extra"
        DELAY = "delay"

    def __init__(self, random_seed: Optional[int] = None):
        """
        初始化事件日志模拟器

        Args:
            random_seed: 随机种子，用于复现结果
        """
        self.random_seed = random_seed
        if random_seed is not None:
            random.seed(random_seed)
        self._parser = PathwayParser()

    def generate_normal_log(
        self,
        pathway_xml_path: str,
        num_cases: int = 100,
        output_path: Optional[str] = None,
        departments: Optional[List[str]] = None,
        start_time: Optional[datetime] = None
    ) -> str:
        """
        生成正常遵从事件日志

        Args:
            pathway_xml_path: 标准路径XML文件路径
            num_cases: 生成的案例数量
            output_path: 输出XES文件路径（可选）
            departments: 使用的部门列表（可选）
            start_time: 日志开始时间（可选，默认当前时间向前随机）

        Returns:
            XES格式字符串
        """
        pathway = self._parser.parse_file(pathway_xml_path)
        departments = departments or self.DEPARTMENTS

        if start_time is None:
            start_time = datetime.now() - timedelta(days=30)

        cases = []
        for i in range(num_cases):
            case_id = f"case_{i+1:06d}"
            events = self._generate_normal_events(
                pathway, case_id, departments, start_time, i
            )
            cases.append({
                "case_id": case_id,
                "events": events
            })

        xes_content = self._cases_to_xes(cases)

        if output_path:
            self._write_xes_file(xes_content, output_path)

        return xes_content

    def generate_deviated_log(
        self,
        pathway_xml_path: str,
        num_cases: int = 100,
        output_path: Optional[str] = None,
        departments: Optional[List[str]] = None,
        deviation_config: Optional[Dict] = None,
        start_time: Optional[datetime] = None
    ) -> str:
        """
        生成含系统性偏差的事件日志

        支持的偏差类型:
        - skip_activity: 跳过某个活动（默认10%案例）
        - reorder: 重排序相邻活动（默认5%案例）
        - insert_extra_activity: 插入额外活动（默认5%案例）
        - delay: 延迟活动执行（默认10%案例）

        Args:
            pathway_xml_path: 标准路径XML文件路径
            num_cases: 生成的案例数量
            output_path: 输出XES文件路径（可选）
            departments: 使用的部门列表（可选）
            deviation_config: 偏差配置字典
                - skip_rate: 跳过活动比例 (0.0-1.0)
                - reorder_rate: 重排序比例 (0.0-1.0)
                - insert_extra_rate: 插入额外活动比例 (0.0-1.0)
                - delay_rate: 延迟比例 (0.0-1.0)
            start_time: 日志开始时间（可选）

        Returns:
            XES格式字符串
        """
        default_config = {
            'skip_rate': 0.6,
            'reorder_rate': 0.3,
            'insert_extra_rate': 0.3,
            'delay_rate': 0.5,
            'case_skip_rate': 0.3,  # 30% of cases get SKIP deviation type
            'case_reorder_rate': 0.2,  # 20% get REORDER
            'case_insert_rate': 0.2,  # 20% get INSERT_EXTRA
            'case_delay_rate': 0.3,  # 30% get DELAY
            'node_skip_rate': 0.7,  # When SKIP selected, 70% of nodes are skipped
            'department_overrides': {}
        }
        deviation_config = {**default_config, **(deviation_config or {})}

        pathway = self._parser.parse_file(pathway_xml_path)
        departments = departments or self.DEPARTMENTS

        if start_time is None:
            start_time = datetime.now() - timedelta(days=30)

        cases = []
        for i in range(num_cases):
            case_id = f"case_{i+1:06d}"
            events = self._generate_deviated_events(
                pathway, case_id, departments, deviation_config, start_time, i
            )
            cases.append({
                "case_id": case_id,
                "events": events
            })

        xes_content = self._cases_to_xes(cases)

        if output_path:
            self._write_xes_file(xes_content, output_path)

        return xes_content

    def _generate_normal_events(
        self,
        pathway: PathwayDefinition,
        case_id: str,
        departments: List[str],
        start_time: datetime,
        case_index: int
    ) -> List[Dict]:
        """生成单个案例的正常事件序列"""
        events = []
        node_sequence = pathway.get_topological_order()

        # 随机偏移开始时间
        current_time = start_time + timedelta(
            days=case_index // 10,
            hours=random.randint(0, 23),
            minutes=random.randint(0, 59)
        )

        for node in node_sequence:
            # 正常情况下，每个活动的持续时间有一定随机性
            duration_hours = node.duration_hours * random.uniform(0.8, 1.2)
            event_time = current_time + timedelta(hours=duration_hours)

            event = {
                "concept:name": node.name,
                "time:timestamp": event_time.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "+08:00",
                "department": self._get_department_for_case(departments, case_index, node),
                "resource": random.choice(self.RESOURCES),
                "case_id": case_id
            }
            events.append(event)
            current_time = event_time

        return events

    def _generate_deviated_events(
        self,
        pathway: PathwayDefinition,
        case_id: str,
        departments: List[str],
        deviation_config: Dict,
        start_time: datetime,
        case_index: int
    ) -> List[Dict]:
        """生成含偏差的事件序列"""
        node_sequence = pathway.get_topological_order()
        nodes_list = list(node_sequence)

        # 随机决定本案例要注入的偏差类型
        case_deviations = self._decide_case_deviations(deviation_config)

        # 随机偏移开始时间
        current_time = start_time + timedelta(
            days=case_index // 10,
            hours=random.randint(0, 23),
            minutes=random.randint(0, 59)
        )

        events = []
        processed_nodes = set()

        for i, node in enumerate(nodes_list):
            if node.id in processed_nodes:
                continue

            # 检查是否跳过此活动
            if self.DeviationType.SKIP in case_deviations:
                if random.random() < deviation_config.get('node_skip_rate', 0.7):
                    processed_nodes.add(node.id)
                    continue

            # 检查是否延迟
            delay_multiplier = 1.0
            if self.DeviationType.DELAY in case_deviations:
                if random.random() < deviation_config.get('delay_rate', 0.1):
                    delay_multiplier = random.uniform(2.0, 4.0)

            duration_hours = node.duration_hours * delay_multiplier * random.uniform(0.8, 1.2)
            event_time = current_time + timedelta(hours=duration_hours)

            event = {
                "concept:name": node.name,
                "time:timestamp": event_time.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "+08:00",
                "department": self._get_department_for_case(departments, case_index, node),
                "resource": random.choice(self.RESOURCES),
                "case_id": case_id
            }
            events.append(event)
            processed_nodes.add(node.id)

            # 检查是否插入额外活动
            if self.DeviationType.INSERT_EXTRA in case_deviations:
                if random.random() < deviation_config.get('insert_extra_rate', 0.05):
                    extra_event = {
                        "concept:name": f"额外检查-{node.name}",
                        "time:timestamp": event_time.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "+08:00",
                        "department": event["department"],
                        "resource": random.choice(self.RESOURCES),
                        "case_id": case_id
                    }
                    events.append(extra_event)

            # 检查是否重排序（与下一个活动交换）
            if self.DeviationType.REORDER in case_deviations and i + 1 < len(nodes_list):
                if random.random() < deviation_config.get('reorder_rate', 0.05):
                    next_node = nodes_list[i + 1]
                    if next_node.id not in processed_nodes:
                        processed_nodes.add(next_node.id)
                        next_duration = next_node.duration_hours * random.uniform(0.8, 1.2)
                        next_event_time = event_time + timedelta(hours=next_duration)

                        next_event = {
                            "concept:name": next_node.name,
                            "time:timestamp": next_event_time.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "+08:00",
                            "department": self._get_department_for_case(departments, case_index, next_node),
                            "resource": random.choice(self.RESOURCES),
                            "case_id": case_id
                        }
                        events.append(next_event)
                        current_time = next_event_time
                        continue

            current_time = event_time

        # 按时间排序事件
        events.sort(key=lambda e: e["time:timestamp"])

        return events

    def _decide_case_deviations(self, deviation_config: Dict) -> Set[str]:
        """决定本案例要注入的偏差类型集合"""
        deviations = set()

        # Use case_*_rate to decide if deviation type is selected for this case
        if random.random() < deviation_config.get('case_skip_rate', 0.3):
            deviations.add(self.DeviationType.SKIP)
        if random.random() < deviation_config.get('case_reorder_rate', 0.2):
            deviations.add(self.DeviationType.REORDER)
        if random.random() < deviation_config.get('case_insert_rate', 0.2):
            deviations.add(self.DeviationType.INSERT_EXTRA)
        if random.random() < deviation_config.get('case_delay_rate', 0.3):
            deviations.add(self.DeviationType.DELAY)

        return deviations

    def _get_department_for_case(
        self,
        departments: List[str],
        case_index: int,
        node: PathwayNode
    ) -> str:
        """获取案例中活动对应的科室"""
        # 如果节点有指定科室，优先使用
        if node.department:
            return node.department

        # 否则轮询分配科室（实现科室维度的数据分布）
        return departments[case_index % len(departments)]

    def _cases_to_xes(self, cases: List[Dict]) -> str:
        """将案例列表转换为XES格式字符串"""
        xes_lines = [
            '<?xml version="1.0" encoding="UTF-8"?>',
            '<log xes.version="1.0">',
            '  <extension name="Concept" prefix="concept" uri="http://www.example.org/concept"/>',
            '  <extension name="Time" prefix="time" uri="http://www.example.org/time"/>',
            '  <extension name="Organizational" prefix="org" uri="http://www.example.org/organizational"/>',
            ''
        ]

        for case in cases:
            # XES trace 开始
            xes_lines.append('  <trace>')
            xes_lines.append(f'    <string key="concept:name" value="{case["case_id"]}"/>')

            for event in case["events"]:
                xes_lines.append('    <event>')
                xes_lines.append(f'      <string key="concept:name" value="{self._escape_xml(event["concept:name"])}"/>')
                xes_lines.append(f'      <timestamp key="time:timestamp" value="{event["time:timestamp"]}"/>')
                xes_lines.append(f'      <string key="department" value="{self._escape_xml(event["department"])}"/>')
                xes_lines.append(f'      <string key="resource" value="{self._escape_xml(event["resource"])}"/>')
                xes_lines.append('    </event>')

            xes_lines.append('  </trace>')
            xes_lines.append('')

        xes_lines.append('</log>')

        return '\n'.join(xes_lines)

    def _escape_xml(self, text: str) -> str:
        """转义XML特殊字符"""
        return (
            text.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;")
            .replace("'", "&apos;")
        )

    def _write_xes_file(self, xes_content: str, output_path: str) -> None:
        """写入XES文件"""
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(xes_content)

    def inject_deviation(
        self,
        events: List[Dict],
        deviation_type: str,
        config: Optional[Dict] = None
    ) -> List[Dict]:
        """
        对已有事件列表注入特定偏差

        Args:
            events: 原始事件列表
            deviation_type: 偏差类型 (skip/reorder/insert_extra)
            config: 偏差配置

        Returns:
            注入偏差后的事件列表
        """
        if deviation_type == self.DeviationType.SKIP:
            return self._inject_skip(events, config)
        elif deviation_type == self.DeviationType.REORDER:
            return self._inject_reorder(events, config)
        elif deviation_type == self.DeviationType.INSERT_EXTRA:
            return self._inject_extra(events, config)
        else:
            return events

    def _inject_skip(self, events: List[Dict], config: Optional[Dict]) -> List[Dict]:
        """注入跳过偏差"""
        skip_rate = config.get('skip_rate', 0.1) if config else 0.1
        result = []
        for event in events:
            if random.random() < skip_rate:
                continue
            result.append(event)
        return result

    def _inject_reorder(self, events: List[Dict], config: Optional[Dict]) -> List[Dict]:
        """注入重排序偏差"""
        reorder_rate = config.get('reorder_rate', 0.05) if config else 0.05
        result = list(events)
        for i in range(len(result) - 1):
            if random.random() < reorder_rate:
                result[i], result[i + 1] = result[i + 1], result[i]
        return result

    def _inject_extra(self, events: List[Dict], config: Optional[Dict]) -> List[Dict]:
        """注入额外活动偏差"""
        insert_rate = config.get('insert_extra_rate', 0.05) if config else 0.05
        result = []
        for event in events:
            result.append(event)
            if random.random() < insert_rate:
                extra_event = event.copy()
                extra_event["concept:name"] = f"额外检查-{event['concept:name']}"
                result.append(extra_event)
        return result


def generate_sample_data():
    """生成示例临床路径和事件日志（用于测试）"""
    simulator = EventLogSimulator(random_seed=42)

    # 定义示例路径XML
    sample_pathway_xml = """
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

    # 保存示例路径XML
    pathway_dir = os.path.join(os.path.dirname(__file__), '..', '..', 'data', 'pathway_definitions')
    os.makedirs(pathway_dir, exist_ok=True)

    pathway_file = os.path.join(pathway_dir, 'acute_appendicitis.xml')
    with open(pathway_file, 'w', encoding='utf-8') as f:
        f.write(sample_pathway_xml)

    # 生成正常日志
    normal_log_path = os.path.join(os.path.dirname(__file__), '..', '..', 'data', 'simulated_logs', 'normal_log.xes')
    os.makedirs(os.path.dirname(normal_log_path), exist_ok=True)

    simulator.generate_normal_log(
        pathway_xml_path=pathway_file,
        num_cases=100,
        output_path=normal_log_path
    )

    # 生成偏差日志
    deviated_log_path = os.path.join(os.path.dirname(__file__), '..', '..', 'data', 'simulated_logs', 'deviated_log.xes')

    deviated_config = {
        'skip_rate': 0.1,
        'reorder_rate': 0.05,
        'insert_extra_rate': 0.05,
        'delay_rate': 0.1
    }

    simulator.generate_deviated_log(
        pathway_xml_path=pathway_file,
        num_cases=100,
        output_path=deviated_log_path,
        deviation_config=deviated_config
    )

    print(f"示例数据生成完成:")
    print(f"  - 路径定义: {pathway_file}")
    print(f"  - 正常日志: {normal_log_path}")
    print(f"  - 偏差日志: {deviated_log_path}")


if __name__ == "__main__":
    generate_sample_data()