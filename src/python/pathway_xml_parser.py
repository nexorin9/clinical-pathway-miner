"""
pathway_xml_parser.py
=====================
XML 格式的标准临床路径定义解析器。

支持解析 <pathway> 格式的 XML 文件，构建活动节点和转移边，
并转换为 Petri 网结构（places, transitions, arcs 元组）。

XML 格式示例:
<pathway name="急性阑尾炎">
    <activities>
        <activity id="a1" name="入院评估" duration_hours="24">
            <next>a2</next>
        </activity>
        <activity id="a2" name="检查" duration_hours="48">
            <next>a3</next>
        </activity>
    </activities>
    <transitions>
        <transition from="a1" to="a2" type="normal"/>
    </transitions>
</pathway>
"""

import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import List, Dict, Tuple, Optional, Set
from enum import Enum


class TransitionType(Enum):
    """转移边类型"""
    NORMAL = "normal"
    SKIP = "skip"  # 跳过活动
    LOOP = "loop"  # 循环
    REORDER = "reorder"  # 重排序


@dataclass
class PathwayNode:
    """临床路径活动节点"""
    id: str
    name: str
    duration_hours: int = 24
    next_ids: List[str] = field(default_factory=list)
    department: Optional[str] = None

    def __hash__(self):
        return hash(self.id)

    def __eq__(self, other):
        if not isinstance(other, PathwayNode):
            return False
        return self.id == other.id


@dataclass
class PathwayTransition:
    """临床路径转移边"""
    from_node: str
    to_node: str
    transition_type: TransitionType = TransitionType.NORMAL

    def __hash__(self):
        return hash((self.from_node, self.to_node))

    def __eq__(self, other):
        if not isinstance(other, PathwayTransition):
            return False
        return self.from_node == other.from_node and self.to_node == other.to_node


@dataclass
class PathwayDefinition:
    """完整临床路径定义"""
    name: str
    nodes: Dict[str, PathwayNode] = field(default_factory=dict)
    transitions: List[PathwayTransition] = field(default_factory=list)
    departments: Set[str] = field(default_factory=set)

    def get_node(self, node_id: str) -> Optional[PathwayNode]:
        """根据 ID 获取节点"""
        return self.nodes.get(node_id)

    def get_start_nodes(self) -> List[PathwayNode]:
        """获取起始节点（没有入边的节点）"""
        target_ids = {t.to_node for t in self.transitions}
        return [n for n in self.nodes.values() if n.id not in target_ids]

    def get_end_nodes(self) -> List[PathwayNode]:
        """获取结束节点（没有出边的节点）"""
        source_ids = {t.from_node for t in self.transitions}
        return [n for n in self.nodes.values() if n.id not in source_ids]

    def get_topological_order(self) -> List[PathwayNode]:
        """获取拓扑排序后的节点列表"""
        in_degree = {nid: 0 for nid in self.nodes}
        adj_list: Dict[str, List[str]] = {nid: [] for nid in self.nodes}

        for t in self.transitions:
            adj_list[t.from_node].append(t.to_node)
            in_degree[t.to_node] += 1

        # Kahn's algorithm
        queue = [nid for nid, deg in in_degree.items() if deg == 0]
        result = []

        while queue:
            current = queue.pop(0)
            result.append(self.nodes[current])
            for neighbor in adj_list[current]:
                in_degree[neighbor] -= 1
                if in_degree[neighbor] == 0:
                    queue.append(neighbor)

        return result


class PathwayParser:
    """
    XML 路径定义解析器

    用法示例:
        parser = PathwayParser()
        pathway = parser.parse_file("pathway.xml")
        places, transitions, arcs = pathway.to_petri_net()
    """

    def __init__(self):
        self.pathways: Dict[str, PathwayDefinition] = {}

    def parse_string(self, xml_content: str) -> PathwayDefinition:
        """
        解析 XML 字符串内容

        Args:
            xml_content: XML 格式的路径定义字符串

        Returns:
            PathwayDefinition 对象
        """
        root = ET.fromstring(xml_content)
        return self._parse_root(root)

    def parse_file(self, file_path: str) -> PathwayDefinition:
        """
        解析 XML 文件

        Args:
            file_path: XML 文件路径

        Returns:
            PathwayDefinition 对象
        """
        tree = ET.parse(file_path)
        root = tree.getroot()
        pathway_def = self._parse_root(root)
        self.pathways[pathway_def.name] = pathway_def
        return pathway_def

    def _parse_root(self, root: ET.Element) -> PathwayDefinition:
        """解析 XML 根元素"""
        name = root.get("name", "unnamed_pathway")

        nodes: Dict[str, PathwayNode] = {}
        transitions: List[PathwayTransition] = []
        departments: Set[str] = set()

        # 解析活动节点
        activities_elem = root.find("activities")
        if activities_elem is not None:
            for activity_elem in activities_elem.findall("activity"):
                node = self._parse_activity(activity_elem)
                nodes[node.id] = node
                if node.department:
                    departments.add(node.department)

        # 解析转移边
        transitions_elem = root.find("transitions")
        if transitions_elem is not None:
            for trans_elem in transitions_elem.findall("transition"):
                trans = self._parse_transition(trans_elem)
                transitions.append(trans)

        return PathwayDefinition(
            name=name,
            nodes=nodes,
            transitions=transitions,
            departments=departments
        )

    def _parse_activity(self, elem: ET.Element) -> PathwayNode:
        """解析活动节点"""
        activity_id = elem.get("id", "")
        name = elem.get("name", "")
        duration = int(elem.get("duration_hours", "24"))
        department = elem.get("department")

        # 解析 <next> 子元素
        next_ids = []
        for next_elem in elem.findall("next"):
            next_ids.append(next_elem.text.strip())

        return PathwayNode(
            id=activity_id,
            name=name,
            duration_hours=duration,
            next_ids=next_ids,
            department=department
        )

    def _parse_transition(self, elem: ET.Element) -> PathwayTransition:
        """解析转移边"""
        from_node = elem.get("from", "")
        to_node = elem.get("to", "")
        type_str = elem.get("type", "normal")

        try:
            trans_type = TransitionType(type_str)
        except ValueError:
            trans_type = TransitionType.NORMAL

        return PathwayTransition(
            from_node=from_node,
            to_node=to_node,
            transition_type=trans_type
        )

    def to_petri_net(self, pathway: PathwayDefinition) -> Tuple[List[str], List[str], List[Tuple[str, str]]]:
        """
        将路径定义转换为 Petri 网结构

        Args:
            pathway: PathwayDefinition 对象

        Returns:
            (places, transitions, arcs) 元组
            - places: 库所列表（字符串 ID）
            - transitions: 转移列表（字符串 ID），每个活动一个转移，转移ID格式: t_{node_id}
            - arcs: 有向边列表，每条边为 (from, to) 元组
        """
        places = []
        transitions = []
        arcs = []

        # 为每个活动创建库所（place）
        for node_id, node in pathway.nodes.items():
            place_id = f"p_{node_id}"
            places.append(place_id)

        # 创建特殊的起始和结束库所
        start_place = f"p_start_{pathway.name}"
        end_place = f"p_end_{pathway.name}"
        places.append(start_place)
        places.append(end_place)

        # 为每个活动创建转移（transition），转移ID格式: t_{node_id}
        # 每个转移对应一个活动，转移的label将是活动的名称
        for node_id in pathway.nodes:
            trans_id = f"t_{node_id}"
            transitions.append(trans_id)

        # 创建起始弧：使用 silent START transition 移动 token 到第一个活动
        # p_start -> t_start (silent) -> p_{first_node_id}
        start_nodes = pathway.get_start_nodes()
        start_trans_id = "t_start"
        transitions.append(start_trans_id)
        for start_node in start_nodes:
            arcs.append((start_place, start_trans_id))  # p_start -> t_start
            arcs.append((start_trans_id, f"p_{start_node.id}"))  # t_start -> p_a1

        # 创建活动弧：p_{node_id} -> t_{node_id} 和 t_{node_id} -> p_{next_node_id}
        for trans in pathway.transitions:
            from_node_id = trans.from_node
            to_node_id = trans.to_node
            arcs.append((f"p_{from_node_id}", f"t_{from_node_id}"))
            arcs.append((f"t_{from_node_id}", f"p_{to_node_id}"))

        # 创建结束弧：p_{last_node_id} -> t_{last_node_id} 和 t_{last_node_id} -> end_place
        end_nodes = pathway.get_end_nodes()
        for end_node in end_nodes:
            arcs.append((f"p_{end_node.id}", f"t_{end_node.id}"))
            arcs.append((f"t_{end_node.id}", end_place))

        return places, transitions, arcs

    def get_pathway(self, name: str) -> Optional[PathwayDefinition]:
        """根据名称获取已解析的路径定义"""
        return self.pathways.get(name)

    @classmethod
    def from_yaml_config(cls, config_path: str) -> Dict[str, PathwayDefinition]:
        """
        从 YAML 配置文件加载多院区路径定义

        Args:
            config_path: YAML 配置文件路径

        Returns:
            Dict[str, PathwayDefinition]，key 为 hospital_id，value 为 PathwayDefinition 对象
        """
        import yaml

        with open(config_path, 'r', encoding='utf-8') as f:
            config = yaml.safe_load(f)

        hospitals = config.get('hospitals', {})
        pathway_templates = config.get('pathway_templates', {})

        # 优先使用 hospitals 配置，其次使用 pathway_templates
        results: Dict[str, PathwayDefinition] = {}

        # 处理 hospitals 配置
        for hospital_id, hospital_config in hospitals.items():
            xml_path = hospital_config.get('pathway_xml')
            if xml_path:
                parser = cls()
                try:
                    pathway = parser.parse_file(xml_path)
                    results[hospital_id] = pathway
                except FileNotFoundError:
                    raise FileNotFoundError(f"路径XML文件不存在: {xml_path} (hospital: {hospital_id})")

        # 处理 pathway_templates 配置（如果没有 hospitals 配置）
        if not results and pathway_templates:
            for template_id, template_config in pathway_templates.items():
                xml_path = template_config.get('xml_path')
                if xml_path:
                    parser = cls()
                    try:
                        pathway = parser.parse_file(xml_path)
                        results[template_id] = pathway
                    except FileNotFoundError:
                        raise FileNotFoundError(f"路径XML文件不存在: {xml_path} (template: {template_id})")

        return results


# 便捷函数
def parse_pathway_xml(file_path: str) -> PathwayDefinition:
    """解析路径 XML 文件的便捷函数"""
    parser = PathwayParser()
    return parser.parse_file(file_path)


def xml_to_petri_net(pathway: PathwayDefinition) -> Tuple[List[str], List[str], List[Tuple[str, str]]]:
    """将路径定义转换为 Petri 网的便捷函数"""
    parser = PathwayParser()
    return parser.to_petri_net(pathway)
