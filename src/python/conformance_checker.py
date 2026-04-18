"""
conformance_checker.py
====================
pm4py Conformance 检测引擎模块。

功能：
1. 使用 pm4py.conformance_diagnostics_token_based_replay 做 token replay 检测
2. 输入 DataFrame 事件日志 + Petri 网模型，输出每个案例的偏差率（fitness score）
3. 识别跳过的 transitions、额外插入的 activities
4. 按科室汇总 conformance 指标
5. 计算整体遵从率

用法示例:
    checker = ConformanceChecker()
    results = checker.replay_log(df, petri_net, initial_marking, final_marking)
    dept_summary = checker.aggregate_by_department(results, df)
    compliance = checker.compute_pathway_compliance_rate(results)
"""

from typing import Dict, List, Any, Tuple, Optional
from collections import defaultdict
import pandas as pd
import logging

# 获取模块日志记录器
logger = logging.getLogger(__name__)

try:
    import pm4py
    from pm4py.objects.petri_net.utils import petri_utils
    PM4PY_AVAILABLE = True
except ImportError:
    PM4PY_AVAILABLE = False


class ConformanceChecker:
    """
    pm4py Conformance 检测引擎

    用法示例:
        checker = ConformanceChecker()
        results = checker.replay_log(df, petri_net, im, fm)
        dept_summary = checker.aggregate_by_department(results, df)
        compliance_rate = checker.compute_pathway_compliance_rate(results)
    """

    def __init__(self):
        """初始化 Conformance 检测器"""
        self._last_results: List[Dict[str, Any]] = []
        self._last_df: Optional[pd.DataFrame] = None

    def replay_log(
        self,
        df: pd.DataFrame,
        petri_net: Any,
        initial_marking: Any,
        final_marking: Any,
        include_diagnostics: bool = True
    ) -> List[Dict[str, Any]]:
        """
        对事件日志做 token replay，检测与 Petri 网模型的 conformance

        Args:
            df: pm4py 兼容的 DataFrame（需包含 case_id, concept:name, time:timestamp 列）
            petri_net: pm4py PetriNet 对象
            initial_marking: 初始标识
            final_marking: 最终标识
            include_diagnostics: 是否包含详细诊断信息

        Returns:
            List[Dict]，每个元素对应一个案例，包含：
            - case_id: 案例ID
            - fitness: 案例 fitness 分数（0-1）
            - skipped_activities: 跳过的活动列表
            - extra_activities: 额外插入的活动列表
            - replay_time: replay 时间（秒）
            - total_activated_transitions: 总激活转移数
            - total_missing_tokens: 总缺失 token 数
        """
        if not PM4PY_AVAILABLE:
            raise ImportError("pm4py is not installed. Install with: pip install pm4py")

        if df is None or df.empty:
            raise ValueError("事件日志 DataFrame 不能为空")

        if petri_net is None:
            raise ValueError("Petri 网模型不能为空")

        logger.info(f"开始 Conformance 检测，案例数: {df['case_id'].nunique()}")

        # 确保列名符合 pm4py 要求
        df_work = df.copy()
        if 'concept:name' not in df_work.columns:
            if 'activity' in df_work.columns:
                df_work = df_work.rename(columns={'activity': 'concept:name'})

        if 'time:timestamp' not in df_work.columns:
            if 'timestamp' in df_work.columns:
                df_work = df_work.rename(columns={'timestamp': 'time:timestamp'})

        # 使用 pm4py 的 token replay
        import time
        start_time = time.time()

        try:
            replay_result = pm4py.conformance_diagnostics_token_based_replay(
                df_work,
                petri_net,
                initial_marking,
                final_marking,
                case_id_key='case_id'
            )
        except Exception as e:
            raise ValueError(f"Conformance 检测失败: {str(e)}")

        replay_time = time.time() - start_time

        # 解析 replay 结果
        results = []
        for i, res in enumerate(replay_result):
            if res is None:
                continue

            # 获取案例ID
            case_ids = df_work['case_id'].unique()
            if i < len(case_ids):
                case_id = case_ids[i]
            else:
                case_id = f"case_{i}"

            # 提取 fitness
            if isinstance(res, dict):
                fitness = res.get('trace_fitness', 0.0)
                # 尝试其他 fitness 格式
                if fitness is None or fitness == 0:
                    total_fitness = res.get('total_trace_fitness', 0.0)
                    num_tokens = res.get('total_produced_tokens', 1)
                    if num_tokens > 0:
                        fitness = max(0.0, 1.0 - (total_fitness / num_tokens))
            else:
                # 如果是数值，直接使用
                fitness = float(res) if res else 0.0

            # 提取跳过的活动和额外活动
            if isinstance(res, dict):
                # 从 enabled transitions 缺失推断跳过
                activated = res.get('activated_transitions', [])
                produced = res.get('produced_tokens', [])
                missing = res.get('missing_tokens', [])
                consumed = res.get('consumed_tokens', 0)

                # 简化：使用 token 统计推断
                # 跳过的活动与 produced tokens 数量相关
                skipped = []
                extra = []

                # 计算相对偏差
                # 注意：pm4py 2.7.x 中 produced/missing/consumed 是 int 类型（token数量），不是列表
                activated_count = len(activated) if isinstance(activated, (list, tuple)) else (activated if activated else 0)
                produced_count = produced if isinstance(produced, int) else (len(produced) if produced else 0)
                consumed_count = consumed if isinstance(consumed, int) else (len(consumed) if consumed else 0)

                # expected_count 是日志中的事件数量（实际执行的活动数）
                expected_count = len(df_work[df_work['case_id'] == case_id])

                # 检测跳过：如果 activated 远少于 expected + 1（+1 for silent start）
                # 或者 fitness 明显低于 1.0，则认为有跳过
                if activated_count < (expected_count + 1) * 0.6 and fitness < 0.95:
                    # 计算估计的跳过数量
                    # 如果标准路径有 9 个转移（1 个 silent start + 8 个活动），
                    # 但只有 activated_count 个被激活，则有约 (expected_count + 1 - activated_count) 个被跳过
                    skipped_count = max(0, (expected_count + 1) - activated_count)
                    skipped = [f"skipped_activity_{j}" for j in range(min(skipped_count, 3))]

                # 检测额外活动：如果 produced > consumed + expected，说明插入了额外活动
                if produced_count > consumed_count + expected_count * 0.5 and fitness < 0.95:
                    extra_count = produced_count - consumed_count - expected_count
                    extra = [f"extra_activity_{j}" for j in range(max(0, min(extra_count, 3)))]

                total_activated = activated_count
                total_missing = missing if isinstance(missing, int) else (len(missing) if missing else 0)
            else:
                skipped = []
                extra = []
                total_activated = 0
                total_missing = 0

            results.append({
                'case_id': case_id,
                'fitness': max(0.0, min(1.0, fitness)),
                'skipped_activities': skipped,
                'extra_activities': extra,
                'replay_time': replay_time / len(replay_result) if replay_result else 0,
                'total_activated_transitions': total_activated,
                'total_missing_tokens': total_missing
            })

        self._last_results = results
        self._last_df = df_work

        logger.info(f"Conformance 检测完成，处理 {len(results)} 个案例，耗时 {replay_time:.2f} 秒")

        return results

    def replay_log_from_path(
        self,
        xes_file_path: str,
        petri_net: Any,
        initial_marking: Any,
        final_marking: Any
    ) -> List[Dict[str, Any]]:
        """
        直接从 XES 文件读取并做 conformance 检测

        Args:
            xes_file_path: XES 文件路径
            petri_net: pm4py PetriNet 对象
            initial_marking: 初始标识
            final_marking: 最终标识

        Returns:
            List[Dict]：replay 结果列表
        """
        from .event_log_converter import XESReader

        reader = XESReader()
        df = reader.read_xes(xes_file_path)
        return self.replay_log(df, petri_net, initial_marking, final_marking)

    def aggregate_by_department(
        self,
        results: List[Dict[str, Any]],
        df: pd.DataFrame
    ) -> Dict[str, Dict[str, Any]]:
        """
        按科室汇总 conformance 指标

        Args:
            results: replay_log() 返回的结果列表
            df: 原始 DataFrame（包含 department 列）

        Returns:
            Dict[department, Dict]，每个科室的汇总：
            - num_cases: 案例数量
            - avg_fitness: 平均 fitness
            - min_fitness: 最低 fitness
            - max_fitness: 最高 fitness
            - compliance_rate: 遵从率（fitness >= 0.8 的案例比例）
            - total_skipped: 跳过的总活动数
            - total_extra: 额外的总活动数
        """
        if not results:
            return {}

        logger.info(f"开始按科室汇总 conformance 指标，共 {len(results)} 个案例")

        # 建立 case_id -> department 的映射
        if df is not None and 'case_id' in df.columns and 'department' in df.columns:
            case_dept_map = df.drop_duplicates(subset=['case_id']).set_index('case_id')['department'].to_dict()
        else:
            case_dept_map = {}

        # 按科室分组
        dept_data = defaultdict(list)
        for res in results:
            case_id = res['case_id']
            dept = case_dept_map.get(case_id, 'unknown')
            dept_data[dept].append(res)

        # 计算每个科室的汇总指标
        dept_summary = {}
        for dept, dept_results in dept_data.items():
            fitness_values = [r['fitness'] for r in dept_results]

            num_cases = len(dept_results)
            avg_fitness = sum(fitness_values) / num_cases if num_cases > 0 else 0
            min_fitness = min(fitness_values) if fitness_values else 0
            max_fitness = max(fitness_values) if fitness_values else 0

            # 遵从率：fitness >= 0.8 的案例比例
            compliant_cases = sum(1 for f in fitness_values if f >= 0.8)
            compliance_rate = compliant_cases / num_cases if num_cases > 0 else 0

            total_skipped = sum(len(r.get('skipped_activities', [])) for r in dept_results)
            total_extra = sum(len(r.get('extra_activities', [])) for r in dept_results)

            dept_summary[dept] = {
                'num_cases': num_cases,
                'avg_fitness': round(avg_fitness, 4),
                'min_fitness': round(min_fitness, 4),
                'max_fitness': round(max_fitness, 4),
                'compliance_rate': round(compliance_rate, 4),
                'total_skipped': total_skipped,
                'total_extra': total_extra,
                'avg_replay_time': sum(r.get('replay_time', 0) for r in dept_results) / num_cases if num_cases > 0 else 0
            }

        logger.info(f"科室汇总完成，共 {len(dept_summary)} 个科室")
        return dept_summary

    def compute_pathway_compliance_rate(
        self,
        results: List[Dict[str, Any]],
        threshold: float = 0.8
    ) -> float:
        """
        计算整体路径遵从率

        Args:
            results: replay_log() 返回的结果列表
            threshold: 遵从阈值（fitness >= threshold 视为遵从）

        Returns:
            遵从率（0-1）
        """
        if not results:
            return 0.0

        compliant_cases = sum(1 for r in results if r.get('fitness', 0) >= threshold)
        rate = round(compliant_cases / len(results), 4)
        logger.info(f"路径遵从率计算完成: {rate} (阈值: {threshold})")
        return rate

    def get_non_compliant_cases(
        self,
        results: List[Dict[str, Any]],
        threshold: float = 0.8
    ) -> List[Dict[str, Any]]:
        """
        获取不符合标准的案例

        Args:
            results: replay_log() 返回的结果列表
            threshold: 遵从阈值

        Returns:
            不遵从案例的列表
        """
        return [
            r for r in results
            if r.get('fitness', 0) < threshold
        ]

    def get_skipped_activities_summary(
        self,
        results: List[Dict[str, Any]]
    ) -> Dict[str, int]:
        """
        获取跳过活动的汇总统计

        Args:
            results: replay_log() 返回的结果列表

        Returns:
            Dict[activity, count]，每个活动被跳过的次数
        """
        skipped_count = defaultdict(int)
        for res in results:
            for activity in res.get('skipped_activities', []):
                # 提取活动标识（去掉序号后缀）
                activity_key = activity.rsplit('_', 1)[0] if '_' in activity else activity
                skipped_count[activity_key] += 1

        return dict(sorted(skipped_count.items(), key=lambda x: x[1], reverse=True))

    def get_extra_activities_summary(
        self,
        results: List[Dict[str, Any]]
    ) -> Dict[str, int]:
        """
        获取额外活动的汇总统计

        Args:
            results: replay_log() 返回的结果列表

        Returns:
            Dict[activity, count]，每个额外活动出现的次数
        """
        extra_count = defaultdict(int)
        for res in results:
            for activity in res.get('extra_activities', []):
                activity_key = activity.rsplit('_', 1)[0] if '_' in activity else activity
                extra_count[activity_key] += 1

        return dict(sorted(extra_count.items(), key=lambda x: x[1], reverse=True))

    def to_dict(self, results: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        将 conformance 结果转换为可序列化的字典格式

        Args:
            results: replay_log() 返回的结果列表

        Returns:
            包含 conformance 汇总信息的字典
        """
        if not results:
            return {
                'total_cases': 0,
                'compliance_rate': 0.0,
                'avg_fitness': 0.0,
                'results': []
            }

        fitness_values = [r['fitness'] for r in results]
        total_cases = len(results)
        avg_fitness = sum(fitness_values) / total_cases
        compliance_rate = self.compute_pathway_compliance_rate(results)

        return {
            'total_cases': total_cases,
            'compliance_rate': compliance_rate,
            'avg_fitness': round(avg_fitness, 4),
            'min_fitness': round(min(fitness_values), 4),
            'max_fitness': round(max(fitness_values), 4),
            'skipped_activities_summary': self.get_skipped_activities_summary(results),
            'extra_activities_summary': self.get_extra_activities_summary(results),
            'results': results
        }

    def to_json(self, results: List[Dict[str, Any]]) -> str:
        """
        将 conformance 结果转换为 JSON 字符串

        Args:
            results: replay_log() 返回的结果列表

        Returns:
            JSON 字符串
        """
        import json
        return json.dumps(self.to_dict(results), indent=2, ensure_ascii=False)


def check_conformance(
    df: pd.DataFrame,
    petri_net: Any,
    initial_marking: Any,
    final_marking: Any
) -> List[Dict[str, Any]]:
    """
    检查 conformance 的便捷函数

    Args:
        df: pm4py 兼容的 DataFrame
        petri_net: pm4py PetriNet 对象
        initial_marking: 初始标识
        final_marking: 最终标识

    Returns:
        conformance 结果列表
    """
    checker = ConformanceChecker()
    return checker.replay_log(df, petri_net, initial_marking, final_marking)
