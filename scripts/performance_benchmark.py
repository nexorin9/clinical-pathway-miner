"""
performance_benchmark.py
========================
性能基准测试脚本 - 测量不同规模事件日志下的过程发现性能。

测试规模：100/500/1000/5000 案例
验证标准：pm4py 在 5000 案例下运行时间 < 60秒
"""

import sys
import os
import time
import json
from pathlib import Path

# Add src/python to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src', 'python'))

from event_log_simulator import EventLogSimulator
from event_log_converter import XESReader
from process_miner import ProcessMiner

# Test sizes
CASE_COUNTS = [100, 500, 1000, 5000]
OUTPUT_DIR = os.path.join(os.path.dirname(__file__), '..', 'data', 'outputs')
BENCHMARK_LOG = os.path.join(os.path.dirname(__file__), '..', 'data', 'outputs', 'benchmark_results.json')

def ensure_output_dir():
    os.makedirs(OUTPUT_DIR, exist_ok=True)

def run_benchmark():
    """运行性能基准测试"""
    ensure_output_dir()

    # Initialize components
    simulator = EventLogSimulator(random_seed=42)
    reader = XESReader()
    miner = ProcessMiner()

    # Get pathway XML path
    pathway_xml = os.path.join(
        os.path.dirname(__file__), '..', 'data', 'pathway_definitions', 'acute_appendicitis.xml'
    )

    results = []

    print("=" * 60)
    print("性能基准测试 - Clinical Pathway Miner")
    print("=" * 60)
    print(f"{'案例数':>10} | {'日志生成(s)':>12} | {'过程发现(s)':>12} | {'总时间(s)':>10} | {'达标':>6}")
    print("-" * 60)

    for num_cases in CASE_COUNTS:
        # Generate log
        log_path = os.path.join(OUTPUT_DIR, f'benchmark_log_{num_cases}.xes')

        gen_start = time.time()
        simulator.generate_normal_log(
            pathway_xml_path=pathway_xml,
            num_cases=num_cases,
            output_path=log_path
        )
        gen_time = time.time() - gen_start

        # Read and convert log
        df = reader.read_xes(log_path)

        # Discover process tree and measure time
        discover_start = time.time()
        tree = miner.discover_tree(df, algorithm='inductive')
        discover_time = time.time() - discover_start

        total_time = gen_time + discover_time

        # Check if meets target (< 60s for 5000 cases on discovery)
        target_met = num_cases != 5000 or discover_time < 60.0
        status = "PASS" if target_met else "FAIL"

        results.append({
            'case_count': num_cases,
            'log_generation_time_sec': round(gen_time, 3),
            'process_discovery_time_sec': round(discover_time, 3),
            'total_time_sec': round(total_time, 3),
            'meets_target': target_met,
            'status': status
        })

        print(f"{num_cases:>10} | {gen_time:>12.3f} | {discover_time:>12.3f} | {total_time:>10.3f} | {status:>6}")

    print("-" * 60)

    # Save results
    with open(BENCHMARK_LOG, 'w', encoding='utf-8') as f:
        json.dump({
            'benchmark_info': {
                'description': 'Clinical Pathway Miner 性能基准测试',
                'test_date': time.strftime('%Y-%m-%d %H:%M:%S'),
                'algorithm': 'pm4py.discover_process_tree_inductive',
                'target': '5000案例 过程发现 < 60秒'
            },
            'results': results
        }, f, indent=2, ensure_ascii=False)

    print(f"\n结果已保存到: {BENCHMARK_LOG}")

    # Verify 5000 case target
    for r in results:
        if r['case_count'] == 5000:
            if r['process_discovery_time_sec'] < 60.0:
                print(f"✓ 5000案例 验证通过: {r['process_discovery_time_sec']:.3f}s < 60s")
            else:
                print(f"✗ 5000案例 验证失败: {r['process_discovery_time_sec']:.3f}s >= 60s")
            break

    return results

if __name__ == "__main__":
    run_benchmark()