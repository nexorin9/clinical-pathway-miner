"""
deviation_analyzer.py
====================
偏差模式分析与统计引擎模块。

功能：
1. 对 conformance 检测结果做统计分析
2. 挖掘 TOP 偏离活动（最常被跳过/重排/插入的活动）
3. 按科室统计偏差率分布
4. 识别系统性偏差模式（关联规则）
5. 生成偏差严重度评分（严重/中等/轻微）
6. 输出 JSON 格式偏差报告

用法示例:
    from deviation_analyzer import DeviationAnalyzer

    analyzer = DeviationAnalyzer(conformance_results, df)
    top_deviations = analyzer.top_deviated_activities(k=10)
    dept_summary = analyzer.department_compliance_summary()
    patterns = analyzer.systematic_pattern_detection(min_support=0.05)
    severity = analyzer.severity_scoring()
    report = analyzer.to_json()
"""

from typing import Dict, List, Any, Optional, Tuple
from collections import defaultdict
import pandas as pd
import json


class DeviationAnalyzer:
    """
    偏差模式分析与统计引擎

    用法示例:
        analyzer = DeviationAnalyzer(conformance_results, df)
        top_deviations = analyzer.top_deviated_activities(k=10)
        dept_summary = analyzer.department_compliance_summary()
        report = analyzer.to_json()
    """

    # 严重度等级
    SEVERITY_CRITICAL = 'critical'
    SEVERITY_MEDIUM = 'medium'
    SEVERITY_MINOR = 'minor'

    def __init__(
        self,
        conformance_results: List[Dict[str, Any]],
        df: Optional[pd.DataFrame] = None,
        severity_thresholds: Optional[Dict[str, float]] = None
    ):
        """
        初始化偏差分析器

        Args:
            conformance_results: ConformanceChecker.replay_log() 返回的结果列表
            df: 原始事件日志 DataFrame（可选，用于科室等维度分析）
            severity_thresholds: 严重度阈值配置
                - critical: 严重阈值（默认 0.3，表示 compliance_rate < 0.3 为严重）
                - medium: 中等阈值（默认 0.6）
                - minor: 轻微阈值（默认 0.8）
        """
        self.conformance_results = conformance_results
        self.df = df

        # 默认严重度阈值
        self.severity_thresholds = severity_thresholds or {
            'critical': 0.3,
            'medium': 0.6,
            'minor': 0.8
        }

        # 建立 case_id -> department 的映射
        self._case_dept_map: Dict[str, str] = {}
        if df is not None and 'case_id' in df.columns and 'department' in df.columns:
            self._case_dept_map = (
                df.drop_duplicates(subset=['case_id'])
                .set_index('case_id')['department']
                .to_dict()
            )

        # 预计算偏差活动统计
        self._deviation_stats: Optional[Dict[str, Any]] = None

    def _compute_deviation_stats(self) -> Dict[str, Any]:
        """
        计算偏差统计数据

        Returns:
            包含各种偏差统计的字典
        """
        if self._deviation_stats is not None:
            return self._deviation_stats

        # 统计跳过活动
        skipped_count: Dict[str, int] = defaultdict(int)
        skipped_by_dept: Dict[str, Dict[str, int]] = defaultdict(lambda: defaultdict(int))

        # 统计额外活动
        extra_count: Dict[str, int] = defaultdict(int)
        extra_by_dept: Dict[str, Dict[str, int]] = defaultdict(lambda: defaultdict(int))

        # 统计重排序活动
        reordered_count: Dict[str, int] = defaultdict(int)

        # 偏差案例计数
        total_cases = len(self.conformance_results)
        deviated_cases = 0

        for res in self.conformance_results:
            case_id = res['case_id']
            fitness = res.get('fitness', 1.0)

            # 记录偏差案例
            if fitness < 0.8:
                deviated_cases += 1

            dept = self._case_dept_map.get(case_id, 'unknown')

            # 处理跳过活动
            for activity in res.get('skipped_activities', []):
                # 提取活动标识
                activity_key = self._normalize_activity_key(activity)
                skipped_count[activity_key] += 1
                skipped_by_dept[dept][activity_key] += 1

            # 处理额外活动
            for activity in res.get('extra_activities', []):
                activity_key = self._normalize_activity_key(activity)
                extra_count[activity_key] += 1
                extra_by_dept[dept][activity_key] += 1

        # 计算总偏差数
        total_skipped = sum(skipped_count.values())
        total_extra = sum(extra_count.values())
        deviation_rate = deviated_cases / total_cases if total_cases > 0 else 0

        self._deviation_stats = {
            'skipped_count': dict(skipped_count),
            'skipped_by_dept': {k: dict(v) for k, v in skipped_by_dept.items()},
            'extra_count': dict(extra_count),
            'extra_by_dept': {k: dict(v) for k, v in extra_by_dept.items()},
            'reordered_count': dict(reordered_count),
            'total_cases': total_cases,
            'deviated_cases': deviated_cases,
            'deviation_rate': round(deviation_rate, 4),
            'total_skipped': total_skipped,
            'total_extra': total_extra
        }

        return self._deviation_stats

    def _normalize_activity_key(self, activity: str) -> str:
        """
        标准化活动键（去掉序号等后缀）

        Args:
            activity: 活动标识

        Returns:
            标准化后的活动键
        """
        # 去掉常见后缀模式：skipped_activity_N -> skipped, extra_activity_N -> extra
        if '_' in activity:
            parts = activity.rsplit('_', 1)
            if len(parts) == 2 and parts[-1].isdigit():
                base = parts[0]
                # 进一步标准化：skipped_activity -> skipped, extra_activity -> extra
                if base.endswith('_activity'):
                    return base.replace('_activity', '')
                return base
        return activity

    def top_deviated_activities(
        self,
        k: int = 10,
        deviation_type: str = 'all'
    ) -> List[Dict[str, Any]]:
        """
        获取 TOP-K 最常偏差的活动

        Args:
            k: 返回的活动数量
            deviation_type: 偏差类型过滤
                - 'all': 所有偏差活动
                - 'skipped': 仅跳过活动
                - 'extra': 仅额外活动

        Returns:
            List[Dict]，每个元素包含：
            - activity: 活动名称
            - count: 出现次数
            - deviation_types: 涉及的偏差类型列表
            - department_breakdown: 按科室统计
        """
        stats = self._compute_deviation_stats()

        # 合并偏差统计
        activity_stats: Dict[str, Dict[str, Any]] = defaultdict(
            lambda: {'count': 0, 'deviation_types': set(), 'department_breakdown': defaultdict(int)}
        )

        if deviation_type in ('all', 'skipped'):
            for activity, count in stats['skipped_count'].items():
                activity_stats[activity]['count'] += count
                activity_stats[activity]['deviation_types'].add('skipped')
                for dept, dept_count in stats['skipped_by_dept'].items():
                    if activity in dept_count:
                        activity_stats[activity]['department_breakdown'][dept] += dept_count[activity]

        if deviation_type in ('all', 'extra'):
            for activity, count in stats['extra_count'].items():
                activity_stats[activity]['count'] += count
                activity_stats[activity]['deviation_types'].add('extra')
                for dept, dept_count in stats['extra_by_dept'].items():
                    if activity in dept_count:
                        activity_stats[activity]['department_breakdown'][dept] += dept_count[activity]

        # 排序并返回 TOP-K
        sorted_activities = sorted(
            activity_stats.items(),
            key=lambda x: x[1]['count'],
            reverse=True
        )

        result = []
        for activity, stat in sorted_activities[:k]:
            result.append({
                'activity': activity,
                'count': stat['count'],
                'deviation_types': list(stat['deviation_types']),
                'department_breakdown': dict(stat['department_breakdown'])
            })

        return result

    def department_compliance_summary(self) -> Dict[str, Dict[str, Any]]:
        """
        按科室统计偏差率分布

        Returns:
            Dict[department, Dict]，每个科室的偏差汇总：
            - num_cases: 案例数量
            - deviated_cases: 偏差案例数
            - deviation_rate: 偏差率
            - avg_fitness: 平均 fitness
            - top_skipped: 该科室最常跳过的活动
            - top_extra: 该科室最常额外的活动
        """
        stats = self._compute_deviation_stats()

        # 按科室分组
        dept_cases: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        for res in self.conformance_results:
            case_id = res['case_id']
            dept = self._case_dept_map.get(case_id, 'unknown')
            dept_cases[dept].append(res)

        summary = {}
        for dept, cases in dept_cases.items():
            num_cases = len(cases)
            deviated = sum(1 for c in cases if c.get('fitness', 1.0) < 0.8)
            fitness_values = [c.get('fitness', 0) for c in cases]

            # 该科室的 TOP 偏差活动
            dept_skipped = stats['skipped_by_dept'].get(dept, {})
            dept_extra = stats['extra_by_dept'].get(dept, {})

            top_skipped = sorted(
                dept_skipped.items(),
                key=lambda x: x[1],
                reverse=True
            )[:3]

            top_extra = sorted(
                dept_extra.items(),
                key=lambda x: x[1],
                reverse=True
            )[:3]

            summary[dept] = {
                'num_cases': num_cases,
                'deviated_cases': deviated,
                'deviation_rate': round(deviated / num_cases if num_cases > 0 else 0, 4),
                'avg_fitness': round(sum(fitness_values) / num_cases if num_cases > 0 else 0, 4),
                'top_skipped': [{'activity': a, 'count': c} for a, c in top_skipped],
                'top_extra': [{'activity': a, 'count': c} for a, c in top_extra]
            }

        return summary

    def systematic_pattern_detection(
        self,
        min_support: float = 0.05,
        min_confidence: float = 0.5
    ) -> List[Dict[str, Any]]:
        """
        识别系统性偏差模式（关联规则挖掘简化版）

        检测模式例如：
        - "如果跳过活动A，则很可能也跳过活动B"（共同跳过模式）
        - "科室X的案例更可能发生偏差"（科室偏差模式）

        Args:
            min_support: 最小支持度（模式在多少比例的案例中出现）
            min_confidence: 最小置信度

        Returns:
            List[Dict]，检测到的系统性模式：
            - pattern_type: 模式类型
            - antecedent: 前置条件
            - consequent: 结果
            - support: 支持度
            - confidence: 置信度
            - description: 模式描述
        """
        patterns = []
        total_cases = len(self.conformance_results)

        if total_cases == 0:
            return patterns

        # 构建案例的活动集合
        case_activities: Dict[str, set] = defaultdict(set)
        case_skipped: Dict[str, set] = defaultdict(set)
        case_extra: Dict[str, set] = defaultdict(set)

        for res in self.conformance_results:
            case_id = res['case_id']
            for activity in res.get('skipped_activities', []):
                activity_key = self._normalize_activity_key(activity)
                case_skipped[case_id].add(f"SKIP:{activity_key}")
            for activity in res.get('extra_activities', []):
                activity_key = self._normalize_activity_key(activity)
                case_extra[case_id].add(f"EXTRA:{activity_key}")

        # 检测共同跳过模式
        skipped_activities = set()
        for skipped_set in case_skipped.values():
            skipped_activities.update(skipped_set)

        for act1 in skipped_activities:
            for act2 in skipped_activities:
                if act1 >= act2:
                    continue

                # 计算共同出现支持度
                count_both = sum(
                    1 for case_id in case_skipped
                    if act1 in case_skipped[case_id] and act2 in case_skipped[case_id]
                )
                count_act1 = sum(1 for case_id in case_skipped if act1 in case_skipped[case_id])

                if count_act1 == 0:
                    continue

                support = count_both / total_cases
                confidence = count_both / count_act1

                if support >= min_support and confidence >= min_confidence:
                    patterns.append({
                        'pattern_type': 'co_skip',
                        'antecedent': act1,
                        'consequent': act2,
                        'support': round(support, 4),
                        'confidence': round(confidence, 4),
                        'description': f'跳过"{act1.replace("SKIP:", "")}"的案例中，{confidence*100:.1f}%也跳过"{act2.replace("SKIP:", "")}"'
                    })

        # 检测科室偏差模式
        dept_deviation: Dict[str, Tuple[int, int]] = defaultdict(lambda: (0, 0))
        for res in self.conformance_results:
            case_id = res['case_id']
            dept = self._case_dept_map.get(case_id, 'unknown')
            is_deviated = res.get('fitness', 1.0) < 0.8
            dept_deviation[dept] = (
                dept_deviation[dept][0] + (1 if is_deviated else 0),
                dept_deviation[dept][1] + 1
            )

        # 整体偏差率作为基准
        overall_deviation_rate = sum(d[0] for d in dept_deviation.values()) / total_cases

        for dept, (deviated, total) in dept_deviation.items():
            dept_rate = deviated / total if total > 0 else 0
            if dept_rate > overall_deviation_rate + 0.1:  # 科室偏差率显著高于整体
                patterns.append({
                    'pattern_type': 'dept_high_deviation',
                    'antecedent': f"科室:{dept}",
                    'consequent': '高偏差率',
                    'support': round(total / total_cases, 4),
                    'confidence': round(dept_rate, 4),
                    'description': f'科室"{dept}"的偏差率为{dept_rate*100:.1f}%，高于整体平均水平{overall_deviation_rate*100:.1f}%'
                })

        # 检测偏差严重度聚类
        severe_cases = sum(1 for r in self.conformance_results if r.get('fitness', 1.0) < 0.5)
        if severe_cases / total_cases >= min_support:
            patterns.append({
                'pattern_type': 'severe_deviation_cluster',
                'antecedent': '案例子群',
                'consequent': '严重偏差（fitness < 0.5）',
                'support': round(severe_cases / total_cases, 4),
                'confidence': 1.0,
                'description': f'发现{severe_cases}个严重偏差案例（占比{severe_cases/total_cases*100:.1f}%），建议优先关注'
            })

        return patterns

    def severity_scoring(
        self,
        custom_thresholds: Optional[Dict[str, float]] = None
    ) -> Dict[str, Any]:
        """
        计算偏差严重度评分

        Args:
            custom_thresholds: 自定义严重度阈值（覆盖默认配置）

        Returns:
            Dict，包含：
            - overall_severity: 整体严重度等级
            - severity_score: 0-100 的量化评分
            - compliance_rate: 整体遵从率
            - deviation_rate: 偏差率
            - critical_departments: 严重度为 critical 的科室列表
            - recommendation: 改进建议
        """
        thresholds = custom_thresholds or self.severity_thresholds

        stats = self._compute_deviation_stats()

        total_cases = stats['total_cases']
        deviated_cases = stats['deviated_cases']
        deviation_rate = stats['deviation_rate']
        compliance_rate = 1.0 - deviation_rate

        # 计算严重度评分（0-100）
        # 基于偏差率和 fitness 分布
        fitness_values = [r.get('fitness', 0) for r in self.conformance_results]
        avg_fitness = sum(fitness_values) / total_cases if total_cases > 0 else 1.0

        # 严重度评分 = 100 * (1 - avg_fitness) * (1 + deviation_rate)
        severity_score = min(100, round(
            100 * (1 - avg_fitness) * (1 + deviation_rate), 2
        ))

        # 确定严重度等级
        if compliance_rate < thresholds['critical']:
            overall_severity = self.SEVERITY_CRITICAL
        elif compliance_rate < thresholds['medium']:
            overall_severity = self.SEVERITY_MEDIUM
        elif compliance_rate < thresholds['minor']:
            overall_severity = self.SEVERITY_MINOR
        else:
            overall_severity = 'normal'

        # 找出严重度为 critical 的科室
        dept_summary = self.department_compliance_summary()
        critical_departments = [
            dept for dept, summary in dept_summary.items()
            if summary['deviation_rate'] > thresholds['critical']
        ]

        # 生成改进建议
        recommendation = self._generate_recommendation(
            overall_severity, stats, dept_summary
        )

        return {
            'overall_severity': overall_severity,
            'severity_score': severity_score,
            'compliance_rate': round(compliance_rate, 4),
            'deviation_rate': round(deviation_rate, 4),
            'avg_fitness': round(avg_fitness, 4),
            'total_cases': total_cases,
            'deviated_cases': deviated_cases,
            'critical_departments': critical_departments,
            'recommendation': recommendation
        }

    def _generate_recommendation(
        self,
        severity: str,
        stats: Dict[str, Any],
        dept_summary: Dict[str, Dict[str, Any]]
    ) -> str:
        """
        生成改进建议

        Args:
            severity: 严重度等级
            stats: 偏差统计数据
            dept_summary: 科室汇总

        Returns:
            改进建议字符串
        """
        recommendations = []

        if severity == self.SEVERITY_CRITICAL:
            recommendations.append('⚠️ 整体偏差情况严重，建议立即开展根因分析')

            # 找出最严重的问题
            if stats['skipped_count']:
                top_skipped = sorted(
                    stats['skipped_count'].items(),
                    key=lambda x: x[1],
                    reverse=True
                )[:2]
                recommendations.append(
                    f'最常被跳过的活动：{", ".join(a for a, _ in top_skipped)}，'
                    f'建议优先检查这些环节的执行必要性'
                )

            if stats['extra_count']:
                top_extra = sorted(
                    stats['extra_count'].items(),
                    key=lambda x: x[1],
                    reverse=True
                )[:2]
                recommendations.append(
                    f'最常额外执行的活动：{", ".join(a for a, _ in top_extra)}，'
                    f'建议评估是否存在过度医疗'
                )

            if dept_summary:
                worst_dept = max(
                    dept_summary.items(),
                    key=lambda x: x[1]['deviation_rate']
                )
                if worst_dept[1]['deviation_rate'] > 0.5:
                    recommendations.append(
                        f'科室"{worst_dept[0]}"偏差率最高（{worst_dept[1]["deviation_rate"]*100:.1f}%），'
                        f'建议对该科室进行专项督查'
                    )

        elif severity == self.SEVERITY_MEDIUM:
            recommendations.append('📋 偏差情况中等，建议持续监控并逐步改进')

            top_skipped = self.top_deviated_activities(k=3)
            if top_skipped:
                recommendations.append(
                    f'重点关注活动：{", ".join(t["activity"] for t in top_skipped)}'
                )

        else:
            recommendations.append('✅ 整体执行情况良好，继续保持')

        return '\n'.join(recommendations) if recommendations else '暂无明确建议'

    def to_dict(self) -> Dict[str, Any]:
        """
        将偏差分析结果转换为可序列化的字典格式

        Returns:
            包含完整偏差报告的字典
        """
        stats = self._compute_deviation_stats()
        dept_summary = self.department_compliance_summary()
        top_deviations = self.top_deviated_activities(k=10)
        patterns = self.systematic_pattern_detection()
        severity = self.severity_scoring()

        return {
            'summary': {
                'total_cases': stats['total_cases'],
                'deviated_cases': stats['deviated_cases'],
                'deviation_rate': stats['deviation_rate'],
                'total_skipped': stats['total_skipped'],
                'total_extra': stats['total_extra']
            },
            'top_deviated_activities': top_deviations,
            'department_summary': dept_summary,
            'systematic_patterns': patterns,
            'severity': severity
        }

    def to_json(self, indent: int = 2) -> str:
        """
        将偏差分析结果转换为 JSON 字符串

        Args:
            indent: JSON 缩进空格数

        Returns:
            JSON 字符串
        """
        return json.dumps(
            self.to_dict(),
            indent=indent,
            ensure_ascii=False
        )

    def get_activity_correlation_matrix(
        self,
        deviation_type: str = 'skipped'
    ) -> pd.DataFrame:
        """
        获取活动偏差关联矩阵

        Args:
            deviation_type: 'skipped' 或 'extra'

        Returns:
            DataFrame，相关矩阵
        """
        case_key = f'case_{deviation_type}'
        case_set = case_skipped if deviation_type == 'skipped' else case_extra

        # 重新计算 case_set
        case_set: Dict[str, set] = defaultdict(set)
        for res in self.conformance_results:
            case_id = res['case_id']
            activities = res.get(f'{deviation_type}_activities', [])
            for activity in activities:
                activity_key = self._normalize_activity_key(activity)
                case_set[case_id].add(f"{deviation_type.upper()}:{activity_key}")

        # 获取所有活动
        all_activities = set()
        for activities in case_set.values():
            all_activities.update(activities)

        if not all_activities:
            return pd.DataFrame()

        # 构建共现矩阵
        activity_list = sorted(all_activities)
        n = len(activity_list)
        matrix = [[0] * n for _ in range(n)]

        for case_id, activities in case_set.items():
            for act1 in activities:
                for act2 in activities:
                    if act1 != act2:
                        i = activity_list.index(act1)
                        j = activity_list.index(act2)
                        matrix[i][j] += 1

        return pd.DataFrame(matrix, index=activity_list, columns=activity_list)


def analyze_deviations(
    conformance_results: List[Dict[str, Any]],
    df: Optional[pd.DataFrame] = None
) -> Dict[str, Any]:
    """
    分析偏差的便捷函数

    Args:
        conformance_results: ConformanceChecker.replay_log() 返回的结果
        df: 事件日志 DataFrame

    Returns:
        偏差分析结果字典
    """
    analyzer = DeviationAnalyzer(conformance_results, df)
    return analyzer.to_dict()


def generate_deviation_report(
    conformance_results: List[Dict[str, Any]],
    df: Optional[pd.DataFrame] = None,
    output_path: Optional[str] = None
) -> str:
    """
    生成偏差报告的便捷函数

    Args:
        conformance_results: ConformanceChecker.replay_log() 返回的结果
        df: 事件日志 DataFrame
        output_path: 输出文件路径（可选）

    Returns:
        JSON 格式报告字符串
    """
    analyzer = DeviationAnalyzer(conformance_results, df)
    report = analyzer.to_json()

    if output_path:
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(report)

    return report