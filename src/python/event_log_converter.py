"""
event_log_converter.py
=====================
XES 格式事件日志读取与预处理模块。

功能：
1. 读取 XES 格式事件日志
2. 转换为 pm4py 所需的 DataFrame 格式
3. 过滤逻辑：去除时间差超过阈值（如7天）的异常记录
4. 合并同一活动的重复记录
5. 添加案例时长等特征

输出 DataFrame 列：case_id, activity, timestamp, department, resource
"""

import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from typing import List, Dict, Tuple, Optional
import pandas as pd
import re
import logging

# 获取模块日志记录器
logger = logging.getLogger(__name__)


class XESReader:
    """
    XES 格式事件日志读取器

    用法示例:
        reader = XESReader()
        df = reader.read_xes("data/simulated_logs/normal_log.xes")
        df_filtered = reader.filter_outliers(df, max_duration_days=7)
        df_dedup = reader.deduplicate(df_filtered)
        df_featured = reader.add_case_duration_features(df_dedup)
    """

    # XES 命名空间
    XES_NS = {
        'xes': 'http://www.xes-standard.org/',
        'log': 'http://www.xes-standard.org/'
    }

    def __init__(self, datetime_format: str = "%Y-%m-%dT%H:%M:%S.%f%z"):
        """
        初始化 XES 读取器

        Args:
            datetime_format: 时间戳格式字符串
        """
        self.datetime_format = datetime_format

    def read_xes(self, file_path: str) -> pd.DataFrame:
        """
        读取 XES 文件并转换为 DataFrame

        Args:
            file_path: XES 文件路径

        Returns:
            pm4py 兼容的 DataFrame，包含列：
            - case_id: 案例ID
            - activity: 活动名称
            - timestamp: 时间戳（datetime类型）
            - department: 科室
            - resource: 资源（医生/护士等）
        """
        logger.info(f"开始读取 XES 文件: {file_path}")
        tree = ET.parse(file_path)
        root = tree.getroot()

        traces = []
        for trace in root.findall('.//trace'):
            case_id = self._get_trace_id(trace)
            for event in trace.findall('event'):
                event_data = self._parse_event(event)
                event_data['case_id'] = case_id
                traces.append(event_data)

        df = pd.DataFrame(traces)

        # 确保必要的列存在
        required_cols = ['case_id', 'activity', 'timestamp', 'department', 'resource']
        for col in required_cols:
            if col not in df.columns:
                df[col] = None

        # 转换时间戳为 datetime 类型
        df['timestamp'] = pd.to_datetime(df['timestamp'], errors='coerce')

        # 重命名列为 pm4py 兼容格式
        df = df.rename(columns={
            'activity': 'concept:name',
            'timestamp': 'time:timestamp'
        })

        # 按案例和时间排序
        df = df.sort_values(['case_id', 'time:timestamp']).reset_index(drop=True)

        num_cases = df['case_id'].nunique()
        num_events = len(df)
        logger.info(f"XES 文件读取完成: {num_cases} 个案例, {num_events} 条事件记录")

        return df

    def _get_trace_id(self, trace: ET.Element) -> str:
        """从 trace 元素获取案例ID"""
        for string_elem in trace.findall('.//string[@key="concept:name"]'):
            return string_elem.get('value', 'unknown')
        return 'unknown'

    def _parse_event(self, event: ET.Element) -> Dict:
        """解析单个事件元素"""
        event_data = {}

        # 解析 string 类型属性
        for string_elem in event.findall('.//string'):
            key = string_elem.get('key', '')
            value = string_elem.get('value', '')

            if key == 'concept:name':
                event_data['activity'] = value
            elif key == 'department':
                event_data['department'] = value
            elif key == 'resource':
                event_data['resource'] = value
            else:
                event_data[key] = value

        # 解析 timestamp 类型属性
        for timestamp_elem in event.findall('.//timestamp'):
            key = timestamp_elem.get('key', '')
            value = timestamp_elem.get('value', '')
            if key == 'time:timestamp':
                event_data['timestamp'] = value

        # 解析 date 类型属性
        for date_elem in event.findall('.//date'):
            key = date_elem.get('key', '')
            value = date_elem.get('value', '')
            if key == 'time:timestamp':
                event_data['timestamp'] = value

        return event_data

    def filter_outliers(
        self,
        df: pd.DataFrame,
        max_duration_days: float = 7.0
    ) -> pd.DataFrame:
        """
        过滤时间差超过阈值的异常记录

        Args:
            df: 事件日志 DataFrame
            max_duration_days: 最大时间差阈值（天）

        Returns:
            过滤后的 DataFrame
        """
        if df.empty:
            return df

        logger.info(f"开始过滤异常记录，阈值: {max_duration_days} 天")
        original_count = len(df)
        df = df.copy()
        df = df.sort_values(['case_id', 'time:timestamp'])

        # 计算每个案例内相邻事件的时间差
        df['prev_timestamp'] = df.groupby('case_id')['time:timestamp'].shift(1)
        df['duration'] = df['time:timestamp'] - df['prev_timestamp']

        # 将时间差转换为天数
        df['duration_days'] = df['duration'].dt.total_seconds() / (24 * 60 * 60)

        # 标记异常记录（时间差超过阈值）
        outlier_mask = df['duration_days'] > max_duration_days

        # 对于每个案例的第一个事件，不考虑时间差
        first_event_mask = df['prev_timestamp'].isna()
        outlier_mask = outlier_mask & ~first_event_mask

        # 保留非异常记录
        df_filtered = df[~outlier_mask].copy()

        # 清理辅助列
        df_filtered = df_filtered.drop(
            columns=['prev_timestamp', 'duration', 'duration_days'],
            errors='ignore'
        )

        filtered_count = original_count - len(df_filtered)
        logger.info(f"异常记录过滤完成，移除 {filtered_count} 条异常记录，保留 {len(df_filtered)} 条")

        return df_filtered.reset_index(drop=True)

    def deduplicate(
        self,
        df: pd.DataFrame,
        method: str = 'consecutive'
    ) -> pd.DataFrame:
        """
        合并同一活动的重复记录

        Args:
            df: 事件日志 DataFrame
            method: 去重方法
                - 'consecutive': 仅合并连续的相同活动
                - 'all': 合并所有相同活动（保留第一个）

        Returns:
            去重后的 DataFrame
        """
        if df.empty:
            return df

        logger.info(f"开始去重操作，方法: {method}")
        original_count = len(df)
        df = df.copy()
        df = df.sort_values(['case_id', 'time:timestamp']).reset_index(drop=True)

        if method == 'consecutive':
            # 仅合并连续的相同活动（保留第一个）
            df['prev_activity'] = df.groupby('case_id')['concept:name'].shift(1)
            df['is_duplicate'] = (
                (df['concept:name'] == df['prev_activity']) &
                (df['concept:name'].notna())
            )
            df_dedup = df[~df['is_duplicate']].copy()
            df_dedup = df_dedup.drop(columns=['prev_activity', 'is_duplicate'], errors='ignore')
        else:
            # 保留每个案例中每个活动的第一次出现
            df_dedup = df.drop_duplicates(
                subset=['case_id', 'concept:name'],
                keep='first'
            ).copy()

        dedup_count = original_count - len(df_dedup)
        logger.info(f"去重完成，移除 {dedup_count} 条重复记录，保留 {len(df_dedup)} 条")

        return df_dedup.reset_index(drop=True)

    def add_case_duration_features(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        添加案例时长特征

        Args:
            df: 事件日志 DataFrame

        Returns:
            添加了特征的 DataFrame，新增列：
            - case_duration_hours: 案例总时长（小时）
            - case_start_time: 案例开始时间
            - case_end_time: 案例结束时间
            - activity_index: 活动在案例中的顺序
            - activity_count: 案例中的活动总数
        """
        if df.empty:
            return df

        logger.info("开始添加案例时长特征")
        df = df.copy()
        df = df.sort_values(['case_id', 'time:timestamp'])

        # 案例开始和结束时间
        case_times = df.groupby('case_id')['time:timestamp'].agg(['min', 'max'])
        case_times.columns = ['case_start_time', 'case_end_time']
        case_times['case_duration_hours'] = (
            (case_times['case_end_time'] - case_times['case_start_time'])
            .dt.total_seconds() / 3600
        )

        df = df.merge(case_times, on='case_id', how='left')

        # 活动在案例中的顺序
        df['activity_index'] = df.groupby('case_id').cumcount() + 1

        # 案例中的活动总数
        activity_counts = df.groupby('case_id')['concept:name'].count()
        activity_counts.name = 'activity_count'
        df = df.merge(activity_counts, on='case_id', how='left')

        # 相对时间（从案例开始到事件发生的小时数）
        df['relative_time_hours'] = (
            (df['time:timestamp'] - df['case_start_time'])
            .dt.total_seconds() / 3600
        )

        num_cases = df['case_id'].nunique()
        logger.info(f"案例时长特征添加完成，处理 {num_cases} 个案例")

        return df

    def filter_by_department(
        self,
        df: pd.DataFrame,
        departments: List[str]
    ) -> pd.DataFrame:
        """
        按科室过滤记录

        Args:
            df: 事件日志 DataFrame
            departments: 要保留的科室列表

        Returns:
            过滤后的 DataFrame
        """
        if df.empty or not departments:
            return df

        df = df.copy()
        df = df[df['department'].isin(departments)]
        return df.reset_index(drop=True)

    def filter_by_date_range(
        self,
        df: pd.DataFrame,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None
    ) -> pd.DataFrame:
        """
        按日期范围过滤记录

        Args:
            df: 事件日志 DataFrame
            start_date: 开始日期（包含）
            end_date: 结束日期（包含）

        Returns:
            过滤后的 DataFrame
        """
        if df.empty:
            return df

        df = df.copy()

        # 获取 DataFrame 时间戳的时区信息
        ts_tz = df['time:timestamp'].dt.tz

        if start_date is not None:
            start_ts = pd.Timestamp(start_date)
            # 如果 DataFrame 是时区感知的，转换 start_ts 到相同时区
            if ts_tz is not None:
                start_ts = start_ts.tz_localize(ts_tz)
            df = df[df['time:timestamp'] >= start_ts]

        if end_date is not None:
            end_ts = pd.Timestamp(end_date)
            # 如果 DataFrame 是时区感知的，转换 end_ts 到相同时区
            if ts_tz is not None:
                end_ts = end_ts.tz_localize(ts_tz)
            df = df[df['time:timestamp'] <= end_ts]

        return df.reset_index(drop=True)

    def get_case_summary(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        获取案例汇总统计

        Args:
            df: 事件日志 DataFrame

        Returns:
            案例汇总 DataFrame，包含：
            - case_id
            - num_activities: 活动数量
            - duration_hours: 总时长
            - start_time: 开始时间
            - end_time: 结束时间
            - departments: 涉及的科室列表
        """
        if df.empty:
            return pd.DataFrame()

        df = df.sort_values(['case_id', 'time:timestamp'])

        summary = df.groupby('case_id').agg(
            num_activities=('concept:name', 'count'),
            start_time=('time:timestamp', 'min'),
            end_time=('time:timestamp', 'max'),
            departments=('department', lambda x: ','.join(sorted(set(x.dropna()))))
        )

        summary['duration_hours'] = (
            (summary['end_time'] - summary['start_time'])
            .dt.total_seconds() / 3600
        )

        return summary.reset_index()


def read_xes_file(file_path: str) -> pd.DataFrame:
    """
    读取 XES 文件的便捷函数

    Args:
        file_path: XES 文件路径

    Returns:
        pm4py 兼容的 DataFrame
    """
    reader = XESReader()
    return reader.read_xes(file_path)


def preprocess_xes_log(
    file_path: str,
    max_duration_days: float = 7.0,
    deduplicate: bool = True,
    add_features: bool = True
) -> pd.DataFrame:
    """
    预处理 XES 日志的便捷函数

    Args:
        file_path: XES 文件路径
        max_duration_days: 最大时间差阈值
        deduplicate: 是否去重
        add_features: 是否添加特征

    Returns:
        预处理后的 DataFrame
    """
    reader = XESReader()

    # 读取
    df = reader.read_xes(file_path)

    # 过滤异常
    df = reader.filter_outliers(df, max_duration_days=max_duration_days)

    # 去重
    if deduplicate:
        df = reader.deduplicate(df)

    # 添加特征
    if add_features:
        df = reader.add_case_duration_features(df)

    return df