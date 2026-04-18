"""
test_pathway_xml_parser.py
=========================
路径 XML 解析器的单元测试
"""

import pytest
import os
import sys
import tempfile
import xml.etree.ElementTree as ET

# 添加 src 目录到路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src', 'python'))

from pathway_xml_parser import (
    PathwayParser,
    PathwayDefinition,
    PathwayNode,
    PathwayTransition,
    TransitionType,
    parse_pathway_xml,
    xml_to_petri_net
)


# 测试用 XML 字符串
SAMPLE_XML = """<?xml version="1.0" encoding="UTF-8"?>
<pathway name="急性阑尾炎">
    <activities>
        <activity id="a1" name="入院评估" duration_hours="24">
            <next>a2</next>
            <next>a3</next>
        </activity>
        <activity id="a2" name="检查" duration_hours="48">
            <next>a4</next>
        </activity>
        <activity id="a3" name="诊断" duration_hours="24">
            <next>a4</next>
        </activity>
        <activity id="a4" name="手术" duration_hours="72">
            <next>a5</next>
        </activity>
        <activity id="a5" name="出院" duration_hours="0">
        </activity>
    </activities>
    <transitions>
        <transition from="a1" to="a2" type="normal"/>
        <transition from="a1" to="a3" type="normal"/>
        <transition from="a2" to="a4" type="normal"/>
        <transition from="a3" to="a4" type="normal"/>
        <transition from="a4" to="a5" type="normal"/>
    </transitions>
</pathway>
"""

SAMPLE_XML_2 = """<?xml version="1.0" encoding="UTF-8"?>
<pathway name="腹腔镜胆囊切除术">
    <activities>
        <activity id="lc1" name="入院" duration_hours="4">
            <next>lc2</next>
        </activity>
        <activity id="lc2" name="检查" duration_hours="24">
            <next>lc3</next>
        </activity>
        <activity id="lc3" name="手术" duration_hours="48">
            <next>lc4</next>
        </activity>
        <activity id="lc4" name="ICU观察" duration_hours="24">
            <next>lc5</next>
        </activity>
        <activity id="lc5" name="出院" duration_hours="0">
        </activity>
    </activities>
    <transitions>
        <transition from="lc1" to="lc2" type="normal"/>
        <transition from="lc2" to="lc3" type="normal"/>
        <transition from="lc3" to="lc4" type="normal"/>
        <transition from="lc4" to="lc5" type="normal"/>
    </transitions>
</pathway>
"""


class TestPathwayNode:
    """测试 PathwayNode 类"""

    def test_node_creation(self):
        node = PathwayNode(id="a1", name="入院评估", duration_hours=24)
        assert node.id == "a1"
        assert node.name == "入院评估"
        assert node.duration_hours == 24
        assert node.next_ids == []

    def test_node_with_next(self):
        node = PathwayNode(id="a1", name="入院评估", next_ids=["a2", "a3"])
        assert len(node.next_ids) == 2
        assert "a2" in node.next_ids
        assert "a3" in node.next_ids

    def test_node_hash(self):
        node1 = PathwayNode(id="a1", name="入院评估")
        node2 = PathwayNode(id="a1", name="不同名称")
        assert hash(node1) == hash(node2)

    def test_node_equality(self):
        node1 = PathwayNode(id="a1", name="入院评估")
        node2 = PathwayNode(id="a1", name="不同名称")
        assert node1 == node2


class TestPathwayTransition:
    """测试 PathwayTransition 类"""

    def test_transition_creation(self):
        trans = PathwayTransition(from_node="a1", to_node="a2")
        assert trans.from_node == "a1"
        assert trans.to_node == "a2"
        assert trans.transition_type == TransitionType.NORMAL

    def test_transition_type(self):
        trans = PathwayTransition(
            from_node="a1",
            to_node="a2",
            transition_type=TransitionType.SKIP
        )
        assert trans.transition_type == TransitionType.SKIP

    def test_transition_hash(self):
        trans1 = PathwayTransition(from_node="a1", to_node="a2")
        trans2 = PathwayTransition(from_node="a1", to_node="a2")
        assert hash(trans1) == hash(trans2)


class TestPathwayParser:
    """测试 PathwayParser 类"""

    def test_parse_string(self):
        parser = PathwayParser()
        pathway = parser.parse_string(SAMPLE_XML)

        assert pathway.name == "急性阑尾炎"
        assert len(pathway.nodes) == 5
        assert "a1" in pathway.nodes
        assert "a5" in pathway.nodes

    def test_parse_activities(self):
        parser = PathwayParser()
        pathway = parser.parse_string(SAMPLE_XML)

        node = pathway.nodes["a1"]
        assert node.name == "入院评估"
        assert node.duration_hours == 24
        assert "a2" in node.next_ids
        assert "a3" in node.next_ids

    def test_parse_transitions(self):
        parser = PathwayParser()
        pathway = parser.parse_string(SAMPLE_XML)

        assert len(pathway.transitions) == 5
        trans_ids = [(t.from_node, t.to_node) for t in pathway.transitions]
        assert ("a1", "a2") in trans_ids
        assert ("a1", "a3") in trans_ids

    def test_parse_file(self):
        with tempfile.NamedTemporaryFile(mode='w', suffix='.xml', delete=False) as f:
            f.write(SAMPLE_XML)
            f.flush()
            temp_path = f.name

        try:
            parser = PathwayParser()
            pathway = parser.parse_file(temp_path)

            assert pathway.name == "急性阑尾炎"
            assert len(pathway.nodes) == 5
            assert "急性阑尾炎" in parser.pathways
        finally:
            os.unlink(temp_path)

    def test_get_start_nodes(self):
        parser = PathwayParser()
        pathway = parser.parse_string(SAMPLE_XML)

        start_nodes = pathway.get_start_nodes()
        assert len(start_nodes) == 1
        assert start_nodes[0].id == "a1"

    def test_get_end_nodes(self):
        parser = PathwayParser()
        pathway = parser.parse_string(SAMPLE_XML)

        end_nodes = pathway.get_end_nodes()
        assert len(end_nodes) == 1
        assert end_nodes[0].id == "a5"

    def test_get_node(self):
        parser = PathwayParser()
        pathway = parser.parse_string(SAMPLE_XML)

        node = pathway.get_node("a1")
        assert node is not None
        assert node.name == "入院评估"

        none_node = pathway.get_node("nonexistent")
        assert none_node is None


class TestTopologicalOrder:
    """测试拓扑排序"""

    def test_linear_path(self):
        parser = PathwayParser()
        pathway = parser.parse_string(SAMPLE_XML)

        order = pathway.get_topological_order()
        order_ids = [n.id for n in order]

        # a1 应该在 a2, a3 前面
        assert order_ids.index("a1") < order_ids.index("a2")
        assert order_ids.index("a1") < order_ids.index("a3")
        # a2, a3 应该在 a4 前面
        assert order_ids.index("a2") < order_ids.index("a4")
        assert order_ids.index("a3") < order_ids.index("a4")
        # a4 应该在 a5 前面
        assert order_ids.index("a4") < order_ids.index("a5")


class TestToPetriNet:
    """测试 Petri 网转换"""

    def test_to_petri_net_structure(self):
        parser = PathwayParser()
        pathway = parser.parse_string(SAMPLE_XML)

        places, transitions, arcs = parser.to_petri_net(pathway)

        # 检查places数量: 5个活动 + 起始 + 结束 = 7
        assert len(places) == 7

        # 检查transitions: 5条边 + 2条开始 + 1条结束 = 8
        assert len(transitions) >= 5

        # 检查arcs: 每条转移边产生2条弧 (place->trans, trans->place)
        # 加上起始和结束弧
        assert len(arcs) >= 10

    def test_to_petri_net_places(self):
        parser = PathwayParser()
        pathway = parser.parse_string(SAMPLE_XML)

        places, _, _ = parser.to_petri_net(pathway)

        # 应该有 p_a1, p_a2, ..., p_a5
        assert "p_a1" in places
        assert "p_a2" in places
        assert "p_a5" in places
        # 应该有特殊起始终态
        assert any("start" in p for p in places)
        assert any("end" in p for p in places)

    def test_to_petri_net_arcs(self):
        parser = PathwayParser()
        pathway = parser.parse_string(SAMPLE_XML)

        _, _, arcs = parser.to_petri_net(pathway)

        # 检查 a1 -> a2 的弧
        # 应该有 p_a1 -> t_a1_a2 和 t_a1_a2 -> p_a2
        arc_set = set(arcs)
        assert ("p_a1", "t_a1_a2") in arc_set
        assert ("t_a1_a2", "p_a2") in arc_set


class TestParsePathwayXml:
    """测试便捷函数"""

    def test_parse_pathway_xml_with_file(self):
        with tempfile.NamedTemporaryFile(mode='w', suffix='.xml', delete=False) as f:
            f.write(SAMPLE_XML_2)
            f.flush()
            temp_path = f.name

        try:
            pathway = parse_pathway_xml(temp_path)
            assert pathway.name == "腹腔镜胆囊切除术"
            assert len(pathway.nodes) == 5
        finally:
            os.unlink(temp_path)

    def test_xml_to_petri_net(self):
        parser = PathwayParser()
        pathway = parser.parse_string(SAMPLE_XML)

        places, transitions, arcs = xml_to_petri_net(pathway)

        assert len(places) == 7
        assert len(transitions) >= 5
        assert len(arcs) >= 10


class TestEdgeCases:
    """边界情况测试"""

    def test_empty_pathway(self):
        xml = """<?xml version="1.0" encoding="UTF-8"?>
        <pathway name="空路径">
            <activities>
            </activities>
            <transitions>
            </transitions>
        </pathway>
        """
        parser = PathwayParser()
        pathway = parser.parse_string(xml)

        assert pathway.name == "空路径"
        assert len(pathway.nodes) == 0
        assert len(pathway.transitions) == 0

    def test_single_activity(self):
        xml = """<?xml version="1.0" encoding="UTF-8"?>
        <pathway name="单活动">
            <activities>
                <activity id="s1" name="唯一活动" duration_hours="24">
                </activity>
            </activities>
            <transitions>
            </transitions>
        </pathway>
        """
        parser = PathwayParser()
        pathway = parser.parse_string(xml)

        assert len(pathway.nodes) == 1
        assert pathway.get_start_nodes()[0].id == "s1"
        assert pathway.get_end_nodes()[0].id == "s1"

    def test_transition_types(self):
        xml = """<?xml version="1.0" encoding="UTF-8"?>
        <pathway name="测试转移类型">
            <activities>
                <activity id="t1" name="活动1" duration_hours="24">
                    <next>t2</next>
                </activity>
                <activity id="t2" name="活动2" duration_hours="24">
                </activity>
            </activities>
            <transitions>
                <transition from="t1" to="t2" type="skip"/>
            </transitions>
        </pathway>
        """
        parser = PathwayParser()
        pathway = parser.parse_string(xml)

        trans = pathway.transitions[0]
        assert trans.transition_type == TransitionType.SKIP


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
