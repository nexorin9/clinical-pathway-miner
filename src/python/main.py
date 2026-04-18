"""
main.py
=======
临床路径变体挖掘与遵从度量化系统 - Python CLI 主程序。

功能：
1. 命令行入口，支持 --input-xes、--pathway-xml、--department、--output-json、--output-html 等参数
2. 调用全链路：pathway_xml_parser → event_log_converter → process_miner → conformance_checker → deviation_analyzer
3. 输出 CLI 彩色报告到 stdout，JSON 报告到指定路径

用法示例:
    python -m src.python.main --input-xes data/log.xes --pathway-xml data/pathway.xml --output-json output.json
    python -m src.python.main --input-xes data/log.xes --pathway-xml data/pathway.xml --output-html output.html
"""

import argparse
import json
import sys
import os
import importlib
from pathlib import Path
from datetime import datetime
import xml.etree.ElementTree as ET
from typing import Tuple, List, Set, Dict
import logging

# Load environment variables from .env file BEFORE importing other modules
from dotenv import load_dotenv
load_dotenv()

# Setup logging early
from src.python.logging_config import setup_logging
from src.python.i18n import set_locale, get_text, get_locale

# ANSI color codes for terminal output
class Colors:
    RESET = '\033[0m'
    BOLD = '\033[1m'
    RED = '\033[91m'
    GREEN = '\033[92m'
    YELLOW = '\033[93m'
    BLUE = '\033[94m'
    MAGENTA = '\033[95m'
    CYAN = '\033[96m'
    WHITE = '\033[97m'
    BG_RED = '\033[41m'
    BG_GREEN = '\033[42m'
    BG_YELLOW = '\033[43m'


def colored(text: str, color: str) -> str:
    """Wrap text with ANSI color codes."""
    return f"{color}{text}{Colors.RESET}"


def get_compliance_color(rate: float) -> str:
    """Return color based on compliance rate."""
    if rate >= 0.8:
        return Colors.GREEN
    elif rate >= 0.6:
        return Colors.YELLOW
    else:
        return Colors.RED


def get_severity_color(severity: str) -> str:
    """Return color based on severity level."""
    if severity == 'critical':
        return Colors.RED
    elif severity == 'medium':
        return Colors.YELLOW
    elif severity == 'minor':
        return Colors.CYAN
    else:
        return Colors.GREEN


def print_banner():
    """Print CLI banner."""
    banner_text = get_text('banner_title', 'Clinical Pathway Miner')
    banner = f"""
{Colors.CYAN}{Colors.BOLD}
╔══════════════════════════════════════════════════════════════╗
║       {banner_text:^56}  ║
╚══════════════════════════════════════════════════════════════╝
{Colors.RESET}"""
    print(banner)


def print_stage(stage_name: str, message: str = ""):
    """Print a stage header."""
    sep = "─" * 60
    translated_stage = get_text(stage_name, stage_name)
    print(f"\n{Colors.BLUE}{Colors.BOLD}▶ {translated_stage}{Colors.RESET}")
    if message:
        translated_msg = get_text(message, message)
        print(f"  {Colors.WHITE}{translated_msg}{Colors.RESET}")


def print_success(message: str):
    """Print success message."""
    print(f"  {colored('✓', Colors.GREEN)} {message}")


def print_warning(message: str):
    """Print warning message."""
    print(f"  {colored('⚠', Colors.YELLOW)} {message}")


def print_error(message: str):
    """Print error message."""
    print(f"  {colored('✗', Colors.RED)} {message}")


def print_info(message: str):
    """Print info message."""
    print(f"  {colored('ℹ', Colors.CYAN)} {message}")


class ValidationError(Exception):
    """Custom validation error for clear error messages."""
    pass


def validate_xes_input(file_path: str, strict: bool = False) -> Tuple[bool, str]:
    """
    验证 XES 文件格式和内容

    Args:
        file_path: XES 文件路径
        strict: 严格模式（错误时直接退出）

    Returns:
        (is_valid, error_message) 元组
    """
    errors: List[str] = []

    # Check file exists
    if not os.path.exists(file_path):
        return False, f"XES 文件不存在: {file_path}"

    # Check if it's a valid XML file first
    try:
        tree = ET.parse(file_path)
        root = tree.getroot()
    except ET.ParseError as e:
        return False, f"XES 文件不是有效的 XML 格式: {e}"

    # Check root element - should be <log> for XES
    if root.tag.lower() != 'log':
        errors.append(f"XES 文件根元素应为 <log>，实际为 <{root.tag}>")

    # Check for traces
    traces = root.findall('.//trace')
    if not traces:
        errors.append("XES 文件不包含任何 <trace> 元素")

    # Check for events with required fields
    required_event_fields = ['concept:name']  # activity name
    sample_events_checked = 0

    for trace in traces[:10]:  # Check first 10 traces only for performance
        events = trace.findall('.//event')
        # Empty traces are valid (case with no events recorded)
        if not events:
            continue

        for event in events[:5]:  # Check first 5 events per trace
            sample_events_checked += 1
            # Check for concept:name (activity)
            activity_elem = event.find('.//string[@key="concept:name"]')
            if activity_elem is None:
                errors.append(f"事件缺少必需字段: concept:name (activity)")

            # Check for timestamp
            ts_elem = event.find('.//timestamp[@key="time:timestamp"]')
            if ts_elem is None:
                ts_elem = event.find('.//date[@key="time:timestamp"]')
            if ts_elem is None:
                errors.append(f"事件缺少必需字段: time:timestamp")

    if sample_events_checked == 0 and traces:
        errors.append("无法从事件中提取必需字段")

    # Return results
    if errors:
        error_msg = "; ".join(errors[:5])  # Limit to first 5 errors
        if strict:
            return False, error_msg
        return False, error_msg

    return True, ""


def validate_pathway_xml(file_path: str, strict: bool = False) -> Tuple[bool, str]:
    """
    验证 XML 路径定义文件格式和逻辑

    Args:
        file_path: XML 路径定义文件路径
        strict: 严格模式（错误时直接退出）

    Returns:
        (is_valid, error_message) 元组
    """
    errors: List[str] = []

    # Check file exists
    if not os.path.exists(file_path):
        return False, f"XML 路径定义文件不存在: {file_path}"

    # Check if it's a valid XML file
    try:
        tree = ET.parse(file_path)
        root = tree.getroot()
    except ET.ParseError as e:
        return False, f"XML 文件不是有效的 XML 格式: {e}"

    # Check root element - should be <pathway>
    if root.tag.lower() != 'pathway':
        errors.append(f"XML 根元素应为 <pathway>，实际为 <{root.tag}>")

    # Check for activities
    activities_elem = root.find('activities')
    if activities_elem is None:
        errors.append("XML 不包含 <activities> 元素")
    else:
        activities = activities_elem.findall('activity')
        if not activities:
            errors.append("XML 不包含任何 <activity> 元素")

        # Check for activity IDs
        activity_ids: Set[str] = set()
        for activity in activities:
            activity_id = activity.get('id', '')
            activity_name = activity.get('name', '')
            if not activity_id:
                errors.append(f"activity 缺少 id 属性 (name={activity_name})")
            if not activity_name:
                errors.append(f"activity 缺少 name 属性 (id={activity_id})")
            if activity_id:
                activity_ids.add(activity_id)

        # Check transitions reference valid activity IDs
        transitions_elem = root.find('transitions')
        if transitions_elem is not None:
            for trans in transitions_elem.findall('transition'):
                from_id = trans.get('from', '')
                to_id = trans.get('to', '')
                if from_id and from_id not in activity_ids:
                    errors.append(f"transition 引用了不存在的 activity id: {from_id}")
                if to_id and to_id not in activity_ids:
                    errors.append(f"transition 引用了不存在的 activity id: {to_id}")

        # Check for circular references using DFS
        if activity_ids:
            # Build adjacency list
            adj: Dict[str, List[str]] = {aid: [] for aid in activity_ids}
            if transitions_elem is not None:
                for trans in transitions_elem.findall('transition'):
                    from_id = trans.get('from', '')
                    to_id = trans.get('to', '')
                    if from_id and to_id:
                        adj[from_id].append(to_id)

            # DFS for cycle detection
            def has_cycle(node: str, visited: Set[str], rec_stack: Set[str], path: List[str]) -> bool:
                visited.add(node)
                rec_stack.add(node)
                path.append(node)

                for neighbor in adj.get(node, []):
                    if neighbor not in visited:
                        if has_cycle(neighbor, visited, rec_stack, path):
                            return True
                    elif neighbor in rec_stack:
                        # Found cycle
                        cycle_start = path.index(neighbor)
                        cycle_path = path[cycle_start:] + [neighbor]
                        errors.append(f"发现循环引用: {' -> '.join(cycle_path)}")
                        return True

                path.pop()
                rec_stack.remove(node)
                return False

            visited: Set[str] = set()
            for node_id in activity_ids:
                if node_id not in visited:
                    if has_cycle(node_id, visited, set(), []):
                        break  # Found a cycle, don't need to continue

    # Return results
    if errors:
        error_msg = "; ".join(errors[:5])  # Limit to first 5 errors
        return False, error_msg

    return True, ""


def check_input_file_type_mismatch(input_xes: str, pathway_xml: str) -> Tuple[bool, str]:
    """
    检查输入文件类型是否与参数匹配（防止 XES 文件传给 --pathway-xml 等错误）

    Args:
        input_xes: XES 文件路径
        pathway_xml: XML 路径定义文件路径

    Returns:
        (is_valid, error_message) 元组
    """
    errors: List[str] = []

    # Check XES file is actually XES (has <log> root or .xes extension)
    if os.path.exists(input_xes):
        try:
            tree = ET.parse(input_xes)
            root = tree.getroot()
            # XES should have <log> as root
            if root.tag.lower() == 'pathway':
                errors.append(f"XES 文件内容是 XML pathway 格式（根元素为 <pathway>），请检查 --input-xes 参数是否正确")
        except ET.ParseError:
            errors.append(f"XES 文件不是有效的 XML: {input_xes}")

    # Check XML file is actually XML pathway (has <pathway> root)
    if os.path.exists(pathway_xml):
        try:
            tree = ET.parse(pathway_xml)
            root = tree.getroot()
            # Pathway XML should have <pathway> as root
            if root.tag.lower() == 'log':
                errors.append(f"XML 文件内容是 XES 格式（根元素为 <log>），请检查 --pathway-xml 参数是否正确")
        except ET.ParseError:
            pass  # Already handled by validate_pathway_xml

    if errors:
        return False, "; ".join(errors)
    return True, ""


def run_full_pipeline(
    input_xes: str,
    pathway_xml: str,
    department: str = None,
    output_json: str = None,
    output_html: str = None,
    algorithm: str = 'inductive',
    verbose: bool = False,
    config_path: str = None,
    hospital_id: str = None,
    max_workers: int = 1
) -> dict:
    """
    运行完整的临床路径分析流水线

    Args:
        input_xes: XES 事件日志文件路径
        pathway_xml: XML 路径定义文件路径
        department: 可选，限定分析的科室
        output_json: 可选，JSON 报告输出路径
        output_html: 可选，HTML 报告输出路径
        algorithm: 过程发现算法 ('inductive' 或 'heuristic')
        verbose: 是否输出详细信息
        config_path: 可选，YAML 配置文件路径（多院区模式）
        hospital_id: 可选，指定院区ID（多院区模式）

    Returns:
        包含完整分析结果的字典
    """
    results = {
        'metadata': {
            'input_xes': input_xes,
            'pathway_xml': pathway_xml,
            'department': department,
            'algorithm': algorithm,
            'timestamp': datetime.now().isoformat(),
            'config_path': config_path,
            'hospital_id': hospital_id
        },
        'status': 'unknown',
        'error': None
    }

    logger = logging.getLogger(__name__)

    try:
        # Stage 1: Parse pathway XML definition
        print_stage("stage_1", "stage_parsing")
        from .pathway_xml_parser import PathwayParser

        parser = PathwayParser()
        pathway = parser.parse_file(pathway_xml)
        logger.info(f"路径 XML 解析完成: {pathway.name}, {len(pathway.nodes)} 活动节点, {len(pathway.transitions)} 转移")
        print_success(f"{get_text('loaded_pathway')}: {colored(pathway.name, Colors.BOLD)}")
        print_info(f"  {get_text('activity_nodes')}: {len(pathway.nodes)}")
        print_info(f"  {get_text('transition_edges')}: {len(pathway.transitions)}")

        # Stage 2: Read and preprocess event log
        print_stage("stage_2", "stage_reading")
        from .event_log_converter import XESReader

        reader = XESReader()
        df = reader.read_xes(input_xes)
        logger.info(f"XES 日志读取完成: {len(df)} 条事件记录")
        print_success(f"{get_text('xes_events_loaded')}: {colored(str(len(df)), Colors.BOLD)} {get_text('events_records')}")

        # Filter by department if specified
        original_count = len(df)
        if department:
            df = reader.filter_by_department(df, [department])
            print_info(f"  {get_text('dept_filter')} [{department}]: {original_count} → {len(df)} 条")
            if len(df) == 0:
                raise ValueError(get_text('dept_no_records').format(department=department))

        # Preprocess
        df = reader.filter_outliers(df, max_duration_days=7.0)
        df = reader.deduplicate(df, method='consecutive')
        df = reader.add_case_duration_features(df)
        print_success(f"{get_text('preprocess_complete')}: {len(df)} {get_text('valid_records')}")

        # Stage 3: Process mining - create reference Petri net from pathway XML
        print_stage("stage_3", "stage_mining")
        from .process_miner import ProcessMiner

        miner = ProcessMiner(max_workers=max_workers)

        # Create Petri net from the standard pathway XML definition (NOT from the log)
        print_info(f"  {get_text('creating_reference_petri')}...")
        parser = PathwayParser()
        pathway = parser.parse_file(pathway_xml)
        places, transitions, arcs = parser.to_petri_net(pathway)
        petri_net, initial_marking, final_marking = miner.create_petri_net_from_pathway(
            places, transitions, arcs, pathway.nodes
        )
        simplicity = miner.evaluate_simplicity(petri_net)
        logger.info(f"标准路径 Petri 网构建完成: {simplicity['num_places']} places, {simplicity['num_transitions']} transitions, {simplicity['num_arcs']} arcs")
        print_success(get_text('dot_generation_note'))
        print_info(f"  {get_text('petri_net_places')}: {simplicity['num_places']}, {get_text('petri_net_transitions')}: {simplicity['num_transitions']}, {get_text('petri_net_arcs')}: {simplicity['num_arcs']}")

        # Also discover process tree from log for visualization purposes
        # Use parallel discovery if max_workers > 1 for large datasets
        print_info(f"  {get_text('discovering_from_log')}...")
        if max_workers > 1:
            logger.info(f"使用并行过程发现，max_workers={max_workers}")
            tree = miner.discover_tree_parallel(df, algorithm=algorithm, force=True)
        else:
            tree = miner.discover_tree(df, algorithm=algorithm)
        print_success(get_text('process_tree_discovery'))

        # Save DOT file
        if output_json or output_html:
            output_dir = Path(output_json).parent if output_json else Path(output_html).parent
            output_dir = output_dir if output_dir.exists() else Path('data/outputs')
            output_dir.mkdir(parents=True, exist_ok=True)
            dot_path = output_dir / 'process_model.dot'
            try:
                miner.save_petri_net_as_dot(petri_net, initial_marking, final_marking, str(dot_path))
                print_success(f"{get_text('petri_net_saved')}: {dot_path}")
            except Exception as e:
                print_warning(f"{get_text('cannot_save_dot')}: {e}")

        # Stage 4: Conformance checking
        print_stage("stage_4", "stage_conformance")
        from .conformance_checker import ConformanceChecker

        checker = ConformanceChecker()
        print_info(f"  {get_text('executing_token_replay')}...")
        conformance_results = checker.replay_log(
            df, petri_net, initial_marking, final_marking
        )
        logger.info(f"Conformance 检测完成: {len(conformance_results)} 个案例")
        print_success(f"{get_text('token_replay_complete')}: {len(conformance_results)} {get_text('cases')}")

        # Aggregate by department
        dept_summary = checker.aggregate_by_department(conformance_results, df)
        compliance_rate = checker.compute_pathway_compliance_rate(conformance_results)

        # Stage 5: Deviation analysis
        print_stage("stage_5", "stage_analysis")
        from .deviation_analyzer import DeviationAnalyzer

        analyzer = DeviationAnalyzer(conformance_results, df)
        deviation_report = analyzer.to_dict()

        # Print summary statistics
        severity = deviation_report['severity']
        sev_color = get_severity_color(severity['overall_severity'])

        compliance_pct = f"{severity['compliance_rate']*100:.1f}%"
        compliance_color = get_compliance_color(severity['compliance_rate']) + Colors.BOLD
        deviation_pct = f"{severity['deviation_rate']*100:.1f}%"
        severity_score_str = f"{severity['severity_score']:.1f}/100"

        print(f"\n{Colors.BOLD}  {'─' * 58}")
        print(f"  📊 {get_text('analysis_summary')}")
        print(f"  {'─' * 58}{Colors.RESET}")
        print(f"  {get_text('total_cases')}:     {colored(str(severity['total_cases']), Colors.BOLD)}")
        print(f"  {get_text('overall_compliance_rate')}:   {colored(compliance_pct, compliance_color)}")
        print(f"  {get_text('deviated_cases')}:   {colored(str(severity['deviated_cases']), sev_color)}")
        print(f"  {get_text('deviation_rate')}:       {colored(deviation_pct, sev_color)}")
        print(f"  {get_text('overall_severity')}:   {colored(severity['overall_severity'].upper(), sev_color + Colors.BOLD)}")
        print(f"  {get_text('severity_score')}:   {colored(severity_score_str, sev_color)}")

        # Department summary
        if dept_summary:
            print(f"\n{Colors.BOLD}  {get_text('department_analysis')}:")
            print(f"  {'─' * 58}{Colors.RESET}")
            for dept, stats in sorted(dept_summary.items()):
                rate = stats['compliance_rate']
                dept_color = get_compliance_color(rate)
                rate_pct = f"{rate*100:.1f}%"
                print(f"  {dept:12s}  {get_text('dept_compliance')}: {colored(rate_pct, dept_color + Colors.BOLD)}  "
                      f"({get_text('cases_count')}: {stats['num_cases']}, {get_text('avg_fitness')}: {stats['avg_fitness']:.3f})")

        # Top deviations
        top_devs = deviation_report['top_deviated_activities'][:5]
        if top_devs:
            print(f"\n{Colors.BOLD}  {get_text('top_deviations')}:")
            print(f"  {'─' * 58}{Colors.RESET}")
            for i, dev in enumerate(top_devs, 1):
                print(f"  {i}. {dev['activity']:20s}  {get_text('deviation_count')}: {colored(str(dev['count']), sev_color)}"
                      f"  {get_text('deviation_types')}: {', '.join(dev['deviation_types'])}")

        # Recommendation
        print(f"\n{Colors.BOLD}  📋 {get_text('recommendations')}:")
        print(f"  {'─' * 58}{Colors.RESET}")
        for line in severity['recommendation'].split('\n'):
            if line.strip():
                print(f"  {line}")

        print(f"\n{Colors.BOLD}  {'─' * 58}{Colors.RESET}\n")

        # Compile final results
        results['status'] = 'success'
        results['pathway_name'] = pathway.name
        results['conformance_results'] = conformance_results
        results['conformance_summary'] = checker.to_dict(conformance_results)
        results['department_summary'] = dept_summary
        results['compliance_rate'] = compliance_rate
        results['deviation_report'] = deviation_report
        results['petri_net_info'] = simplicity

    except Exception as e:
        results['status'] = 'error'
        results['error'] = str(e)
        print_error(f"{get_text('pipeline_execution_failed')}: {e}")
        if verbose:
            import traceback
            traceback.print_exc()
        raise

    # Save JSON report if requested
    if output_json:
        print_stage("stage_report", f"保存 JSON 报告到: {output_json}")
        try:
            output_path = Path(output_json)
            output_path.parent.mkdir(parents=True, exist_ok=True)

            # Create serializable results dict
            output_data = {
                'metadata': results['metadata'],
                'status': results['status'],
                'pathway_name': results.get('pathway_name', ''),
                'compliance_rate': results.get('compliance_rate', 0),
                'conformance_summary': results.get('conformance_summary', {}),
                'department_summary': results.get('department_summary', {}),
                'deviation_report': results.get('deviation_report', {}),
                'petri_net_info': results.get('petri_net_info', {}),
                'config_path': config_path,
                'hospital_id': hospital_id
            }

            with open(output_path, 'w', encoding='utf-8') as f:
                json.dump(output_data, f, indent=2, ensure_ascii=False)

            logger.info(f"JSON 报告已保存: {output_path}")
            print_success(f"{get_text('json_report_saved')}: {output_path}")
        except Exception as e:
            print_warning(f"{get_text('cannot_save_json')}: {e}")

    # Generate HTML report if requested
    if output_html:
        print_stage("stage_report", f"生成 HTML 报告")
        try:
            from .report_generator import HTMLReporter
            reporter = HTMLReporter()
            html_path = Path(output_html)
            html_path.parent.mkdir(parents=True, exist_ok=True)
            reporter.render_full_report(results, str(html_path))
            print_success(f"{get_text('html_report_generated')}: {html_path}")
        except ImportError:
            print_warning(get_text('html_generator_not_ready'))
        except Exception as e:
            print_warning(f"{get_text('cannot_generate_html')}: {e}")

    logger.info(f"流水线执行完成，整体遵从率: {compliance_rate:.4f}")
    return results


def main():
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        prog='clinical-pathway-miner',
        description='临床路径变体挖掘与遵从度量化系统',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例用法:
  python -m src.python.main --input-xes data/log.xes --pathway-xml data/pathway.xml
  python -m src.python.main --input-xes data/log.xes --pathway-xml data/pathway.xml --output-json result.json
  python -m src.python.main --input-xes data/log.xes --pathway-xml data/pathway.xml --department 外科 --output-html report.html
        """
    )

    parser.add_argument(
        '--input-xes', '-i',
        required=True,
        help='XES 格式事件日志文件路径'
    )

    parser.add_argument(
        '--pathway-xml', '-p',
        default=None,
        help='XML 格式临床路径定义文件路径（多院区模式下可用 --hospital-id 替代）'
    )

    parser.add_argument(
        '--department', '-d',
        default=None,
        help='限定分析的科室（如：外科、内科）'
    )

    parser.add_argument(
        '--output-json', '-o',
        default=None,
        help='JSON 报告输出路径'
    )

    parser.add_argument(
        '--output-html', '-H',
        default=None,
        help='HTML 报告输出路径'
    )

    parser.add_argument(
        '--algorithm', '-a',
        choices=['inductive', 'heuristic'],
        default='inductive',
        help='过程发现算法 (default: inductive)'
    )

    parser.add_argument(
        '--config', '-c',
        default=None,
        help='YAML 配置文件路径（多院区模式，支持多院区路径定义映射）'
    )

    parser.add_argument(
        '--hospital-id',
        default=None,
        help='指定院区ID（配合 --config 使用，从配置中选择对应院区的路径XML）'
    )

    parser.add_argument(
        '--verbose', '-v',
        action='store_true',
        help='显示详细错误信息'
    )

    parser.add_argument(
        '--version',
        action='version',
        version='%(prog)s 1.0.0'
    )

    parser.add_argument(
        '--strict',
        action='store_true',
        help='严格模式：对输入文件进行深度验证，发现问题立即退出'
    )

    parser.add_argument(
        '--max-workers',
        type=int,
        default=1,
        help='最大并发进程数，用于大规模日志（>5000案例）并行处理。默认: 1'
    )

    parser.add_argument(
        '--lang',
        choices=['zh', 'en'],
        default='zh',
        help='输出语言 (zh: 中文, en: English)'
    )

    args = parser.parse_args()

    # Read configuration from environment variables
    env_log_level = os.getenv('LOG_LEVEL', 'INFO')
    pm4py_max_cases = int(os.getenv('PM4PY_MAX_CASES', '0'))
    default_output_dir = os.getenv('DEFAULT_OUTPUT_DIR', './data/outputs')
    env_server_port = int(os.getenv('SERVER_PORT', '8000'))
    env_max_workers = int(os.getenv('MAX_WORKERS', '1'))

    # Set internationalization locale
    set_locale(args.lang)

    # Override log level from environment variable if set
    if env_log_level:
        os.environ['LOG_LEVEL'] = env_log_level

    # Setup logging
    logger = logging.getLogger(__name__)
    logger.info("临床路径变体挖掘与遵从度量化系统启动")

    # Validate input files
    if not os.path.exists(args.input_xes):
        print_error(f"{get_text('xes_file_not_exist')}: {args.input_xes}")
        sys.exit(1)

    # Validate XES file format early (even before pathway_xml is provided)
    # This catches cases where XML is passed as --input-xes
    is_valid, error_msg = validate_xes_input(args.input_xes, strict=False)
    if not is_valid:
        print_error(f"{get_text('xes_validation_failed')}: {error_msg}")
        if args.strict:
            sys.exit(1)
        # In non-strict mode, continue but warn (pipeline will likely fail later)

    # Handle multi-hospital config mode
    effective_pathway_xml = args.pathway_xml
    effective_hospital_id = args.hospital_id

    if args.config:
        if not os.path.exists(args.config):
            print_error(f"{get_text('config_file_not_exist')}: {args.config}")
            sys.exit(1)

        import yaml
        with open(args.config, 'r', encoding='utf-8') as f:
            config = yaml.safe_load(f)

        hospitals = config.get('hospitals', {})

        if args.hospital_id:
            # Use specified hospital
            if args.hospital_id not in hospitals:
                print_error(f"{get_text('hospital_not_found')}: {args.hospital_id}")
                print_info(f"{get_text('available_hospitals')}: {', '.join(hospitals.keys())}")
                sys.exit(1)
            hospital_config = hospitals[args.hospital_id]
            effective_pathway_xml = hospital_config.get('pathway_xml')
            if not effective_pathway_xml:
                print_error(get_text('hospital_pathway_not_configured').format(hospital_id=args.hospital_id))
                sys.exit(1)
            if not os.path.exists(effective_pathway_xml):
                print_error(get_text('hospital_pathway_not_exist').format(hospital_id=args.hospital_id))
                sys.exit(1)
        else:
            # No hospital specified, require pathway_xml
            if not args.pathway_xml or not os.path.exists(args.pathway_xml):
                print_error(get_text('multi_hospital_mode_requires'))
                sys.exit(1)

    # Input file type mismatch check - detect swapped files early
    if args.pathway_xml:
        is_valid, error_msg = check_input_file_type_mismatch(args.input_xes, args.pathway_xml)
        if not is_valid:
            print_error(f"{get_text('input_type_mismatch')}: {error_msg}")
            sys.exit(1)

    # Non-config mode: require pathway_xml (only if not using config mode)
    if not args.config and (args.pathway_xml is None or not os.path.exists(args.pathway_xml)):
        print_error(f"{get_text('xml_file_not_exist')}: {args.pathway_xml}")
        sys.exit(1)

    # Update effective_pathway_xml after config processing
    if args.config and args.hospital_id:
        effective_pathway_xml = hospitals[args.hospital_id].get('pathway_xml') if 'hospitals' in dir() else args.pathway_xml

    # Strict mode validation
    if args.strict:
        print_info(get_text('strict_mode_validating'))

        # Validate XES input
        is_valid, error_msg = validate_xes_input(args.input_xes, strict=True)
        if not is_valid:
            print_error(f"{get_text('xes_validation_failed')}: {error_msg}")
            sys.exit(1)
        print_success(get_text('xes_validation_passed'))

        # Validate pathway XML
        if effective_pathway_xml:
            is_valid, error_msg = validate_pathway_xml(effective_pathway_xml, strict=True)
            if not is_valid:
                print_error(f"XML 路径定义验证失败: {error_msg}")
                sys.exit(1)
            print_success(get_text('xml_validation_passed'))

    # Print banner
    print_banner()

    # Run pipeline
    try:
        results = run_full_pipeline(
            input_xes=args.input_xes,
            pathway_xml=effective_pathway_xml,
            department=args.department,
            output_json=args.output_json,
            output_html=args.output_html,
            algorithm=args.algorithm,
            verbose=args.verbose,
            config_path=args.config,
            hospital_id=effective_hospital_id,
            max_workers=args.max_workers
        )

        if results['status'] == 'success':
            print_success(get_text('analysis_complete'))
            sys.exit(0)
        else:
            print_error(f"{get_text('analysis_failed')}: {results.get('error', get_text('unknown_error'))}")
            sys.exit(1)

    except KeyboardInterrupt:
        print_warning(f"\n{get_text('user_interrupted')}")
        sys.exit(130)
    except Exception as e:
        print_error(f"{get_text('execution_error')}: {e}")
        if args.verbose:
            import traceback
            traceback.print_exc()
        sys.exit(1)


if __name__ == '__main__':
    main()
