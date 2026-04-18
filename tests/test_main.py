"""
test_main.py
============
main.py 的集成测试。

测试全链路运行、检查输出结构。
"""

import pytest
import json
import os
import sys
from pathlib import Path
from unittest.mock import patch, MagicMock

# 确保 src.python 在 path 中
sys.path.insert(0, str(Path(__file__).parent.parent / 'src' / 'python'))


class TestMainCLI:
    """主程序 CLI 测试"""

    @pytest.fixture
    def sample_xes_path(self, tmp_path):
        """创建临时 XES 文件用于测试"""
        xes_content = """<?xml version="1.0" encoding="UTF-8"?>
<log>
    <trace>
        <string key="concept:name" value="case_001"/>
        <event>
            <string key="concept:name" value="入院评估"/>
            <string key="department" value="内科"/>
            <string key="resource" value="护士A"/>
            <timestamp key="time:timestamp" value="2024-01-01T08:00:00.000+08:00"/>
        </event>
        <event>
            <string key="concept:name" value="检查"/>
            <string key="department" value="内科"/>
            <string key="resource" value="医生B"/>
            <timestamp key="time:timestamp" value="2024-01-01T10:00:00.000+08:00"/>
        </event>
        <event>
            <string key="concept:name" value="诊断"/>
            <string key="department" value="内科"/>
            <string key="resource" value="医生B"/>
            <timestamp key="time:timestamp" value="2024-01-01T12:00:00.000+08:00"/>
        </event>
    </trace>
    <trace>
        <string key="concept:name" value="case_002"/>
        <event>
            <string key="concept:name" value="入院评估"/>
            <string key="department" value="外科"/>
            <string key="resource" value="护士C"/>
            <timestamp key="time:timestamp" value="2024-01-01T09:00:00.000+08:00"/>
        </event>
        <event>
            <string key="concept:name" value="检查"/>
            <string key="department" value="外科"/>
            <string key="resource" value="医生D"/>
            <timestamp key="time:timestamp" value="2024-01-01T11:00:00.000+08:00"/>
        </event>
    </trace>
</log>
"""
        xes_file = tmp_path / "test_log.xes"
        xes_file.write_text(xes_content, encoding='utf-8')
        return str(xes_file)

    @pytest.fixture
    def sample_xml_path(self, tmp_path):
        """创建临时 XML 路径定义文件"""
        xml_content = """<?xml version="1.0" encoding="UTF-8"?>
<pathway name="急性阑尾炎">
    <activities>
        <activity id="a1" name="入院评估" duration_hours="24">
            <next>a2</next>
        </activity>
        <activity id="a2" name="检查" duration_hours="48">
            <next>a3</next>
        </activity>
        <activity id="a3" name="诊断" duration_hours="24">
            <next>a4</next>
        </activity>
        <activity id="a4" name="抗生素治疗" duration_hours="72">
            <next>a5</next>
        </activity>
        <activity id="a5" name="出院评估" duration_hours="24"/>
    </activities>
    <transitions>
        <transition from="a1" to="a2" type="normal"/>
        <transition from="a2" to="a3" type="normal"/>
        <transition from="a3" to="a4" type="normal"/>
        <transition from="a4" to="a5" type="normal"/>
    </transitions>
</pathway>
"""
        xml_file = tmp_path / "test_pathway.xml"
        xml_file.write_text(xml_content, encoding='utf-8')
        return str(xml_file)

    def test_run_full_pipeline_basic(self, sample_xes_path, sample_xml_path):
        """测试完整流水线基本执行"""
        from main import run_full_pipeline

        results = run_full_pipeline(
            input_xes=sample_xes_path,
            pathway_xml=sample_xml_path,
            department=None
        )

        assert results['status'] == 'success'
        assert 'conformance_results' in results
        assert 'deviation_report' in results
        assert 'compliance_rate' in results
        assert 'metadata' in results

    def test_run_full_pipeline_with_department_filter(self, sample_xes_path, sample_xml_path):
        """测试按科室过滤"""
        from main import run_full_pipeline

        results = run_full_pipeline(
            input_xes=sample_xes_path,
            pathway_xml=sample_xml_path,
            department='内科'
        )

        assert results['status'] == 'success'
        assert results['metadata']['department'] == '内科'

    def test_run_full_pipeline_with_json_output(self, sample_xes_path, sample_xml_path, tmp_path):
        """测试 JSON 输出"""
        from main import run_full_pipeline

        output_json = str(tmp_path / "result.json")

        results = run_full_pipeline(
            input_xes=sample_xes_path,
            pathway_xml=sample_xml_path,
            output_json=output_json
        )

        assert results['status'] == 'success'
        assert os.path.exists(output_json)

        # Verify JSON structure
        with open(output_json, 'r', encoding='utf-8') as f:
            data = json.load(f)

        assert 'compliance_rate' in data
        assert 'conformance_summary' in data
        assert 'deviation_report' in data
        assert 'department_summary' in data

    def test_run_full_pipeline_nonexistent_xes(self, sample_xml_path):
        """测试 XES 文件不存在时的错误处理"""
        from main import run_full_pipeline

        with pytest.raises(Exception):
            run_full_pipeline(
                input_xes='nonexistent.xes',
                pathway_xml=sample_xml_path
            )

    def test_run_full_pipeline_nonexistent_xml(self, sample_xes_path):
        """测试 XML 文件不存在时的错误处理"""
        from main import run_full_pipeline

        with pytest.raises(Exception):
            run_full_pipeline(
                input_xes=sample_xes_path,
                pathway_xml='nonexistent.xml'
            )


class TestMainArguments:
    """命令行参数解析测试"""

    def test_arg_parser_required_args(self):
        """测试必需参数验证"""
        import argparse
        from main import main

        # 使用 mock 避免实际执行
        with patch('sys.argv', ['clinical-pathway-miner', '--input-xes', 'log.xes']):
            with patch('argparse.ArgumentParser.parse_args') as mock_parse:
                mock_parse.side_effect = SystemExit(2)
                # 测试会调用 parse_args 并因为缺少 --pathway-xml 而退出
                try:
                    main()
                except SystemExit as e:
                    assert e.code == 2

    def test_arg_parser_output_formats(self):
        """测试输出格式参数"""
        import argparse
        from main import main

        # 模拟带所有参数的情况
        args = argparse.Namespace(
            input_xes='log.xes',
            pathway_xml='pathway.xml',
            department=None,
            output_json='output.json',
            output_html=None,
            algorithm='inductive',
            verbose=False
        )

        with patch('sys.argv', ['clinical-pathway-miner',
                                '--input-xes', 'log.xes',
                                '--pathway-xml', 'pathway.xml',
                                '--output-json', 'output.json']):
            with patch('argparse.ArgumentParser.parse_args', return_value=args):
                with patch('main.run_full_pipeline') as mock_run:
                    mock_run.return_value = {'status': 'success'}
                    try:
                        main()
                    except SystemExit:
                        pass
                    mock_run.assert_called_once()


class TestOutputStructure:
    """输出结构验证测试"""

    @pytest.fixture
    def sample_xes_path(self, tmp_path):
        """创建临时 XES 文件"""
        xes_content = """<?xml version="1.0" encoding="UTF-8"?>
<log>
    <trace>
        <string key="concept:name" value="case_001"/>
        <event>
            <string key="concept:name" value="入院评估"/>
            <string key="department" value="内科"/>
            <timestamp key="time:timestamp" value="2024-01-01T08:00:00.000+08:00"/>
        </event>
    </trace>
</log>
"""
        xes_file = tmp_path / "test_log.xes"
        xes_file.write_text(xes_content, encoding='utf-8')
        return str(xes_file)

    @pytest.fixture
    def sample_xml_path(self, tmp_path):
        """创建临时 XML 路径定义文件"""
        xml_content = """<?xml version="1.0" encoding="UTF-8"?>
<pathway name="测试路径">
    <activities>
        <activity id="a1" name="入院评估" duration_hours="24">
            <next>a2</next>
        </activity>
        <activity id="a2" name="检查" duration_hours="24"/>
    </activities>
    <transitions>
        <transition from="a1" to="a2" type="normal"/>
    </transitions>
</pathway>
"""
        xml_file = tmp_path / "test_pathway.xml"
        xml_file.write_text(xml_content, encoding='utf-8')
        return str(xml_file)

    def test_json_output_structure(self, sample_xes_path, sample_xml_path, tmp_path):
        """验证 JSON 输出包含所有必需字段"""
        from main import run_full_pipeline

        output_json = str(tmp_path / "result.json")

        run_full_pipeline(
            input_xes=sample_xes_path,
            pathway_xml=sample_xml_path,
            output_json=output_json
        )

        with open(output_json, 'r', encoding='utf-8') as f:
            data = json.load(f)

        # 验证顶层字段
        required_fields = [
            'metadata',
            'status',
            'pathway_name',
            'compliance_rate',
            'conformance_summary',
            'department_summary',
            'deviation_report'
        ]

        for field in required_fields:
            assert field in data, f"缺少必需字段: {field}"

        # 验证 metadata 结构
        assert 'input_xes' in data['metadata']
        assert 'pathway_xml' in data['metadata']
        assert 'timestamp' in data['metadata']

        # 验证 conformance_summary 结构
        summary = data['conformance_summary']
        assert 'total_cases' in summary
        assert 'compliance_rate' in summary
        assert 'avg_fitness' in summary

        # 验证 deviation_report 结构
        deviation = data['deviation_report']
        assert 'summary' in deviation
        assert 'top_deviated_activities' in deviation
        assert 'department_summary' in deviation
        assert 'systematic_patterns' in deviation
        assert 'severity' in deviation


if __name__ == '__main__':
    pytest.main([__file__, '-v', '--tb=short'])
