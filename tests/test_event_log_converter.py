"""
test_event_log_converter.py
===========================
event_log_converter.py 的单元测试

测试内容：
1. XES 文件读取与 DataFrame 格式验证
2. 过滤逻辑验证（去除时间差超过7天的异常记录）
3. 去重逻辑验证（合并连续相同活动）
4. 案例时长特征添加验证
"""

import os
import sys
import tempfile
from datetime import datetime, timedelta

import pandas as pd
import pytest

# 添加 src/python 到路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src', 'python'))

from event_log_converter import XESReader, read_xes_file, preprocess_xes_log


class TestXESReader:
    """XESReader 类的单元测试"""

    @pytest.fixture
    def sample_xes_content(self):
        """创建示例 XES 内容"""
        return '''<?xml version="1.0" encoding="UTF-8"?>
<log xes.version="1.0">
  <trace>
    <string key="concept:name" value="case_001"/>
    <event>
      <string key="concept:name" value="入院评估"/>
      <timestamp key="time:timestamp" value="2024-01-01T08:00:00.000+08:00"/>
      <string key="department" value="内科"/>
      <string key="resource" value="医生-张"/>
    </event>
    <event>
      <string key="concept:name" value="血常规检查"/>
      <timestamp key="time:timestamp" value="2024-01-01T10:00:00.000+08:00"/>
      <string key="department" value="检验科"/>
      <string key="resource" value="技师-吴"/>
    </event>
    <event>
      <string key="concept:name" value="腹部CT"/>
      <timestamp key="time:timestamp" value="2024-01-01T14:00:00.000+08:00"/>
      <string key="department" value="影像科"/>
      <string key="resource" value="技师-吴"/>
    </event>
  </trace>
  <trace>
    <string key="concept:name" value="case_002"/>
    <event>
      <string key="concept:name" value="入院评估"/>
      <timestamp key="time:timestamp" value="2024-01-02T09:00:00.000+08:00"/>
      <string key="department" value="外科"/>
      <string key="resource" value="医生-李"/>
    </event>
    <event>
      <string key="concept:name" value="术前评估"/>
      <timestamp key="time:timestamp" value="2024-01-02T11:00:00.000+08:00"/>
      <string key="department" value="外科"/>
      <string key="resource" value="医生-李"/>
    </event>
  </trace>
</log>'''

    @pytest.fixture
    def xes_with_outliers(self):
        """创建包含时间异常的 XES 内容（包含超过7天的间隔）"""
        return '''<?xml version="1.0" encoding="UTF-8"?>
<log xes.version="1.0">
  <trace>
    <string key="concept:name" value="case_outlier"/>
    <event>
      <string key="concept:name" value="入院评估"/>
      <timestamp key="time:timestamp" value="2024-01-01T08:00:00.000+08:00"/>
      <string key="department" value="内科"/>
      <string key="resource" value="医生-张"/>
    </event>
    <event>
      <string key="concept:name" value="检查"/>
      <timestamp key="time:timestamp" value="2024-01-10T08:00:00.000+08:00"/>
      <string key="department" value="检验科"/>
      <string key="resource" value="技师-吴"/>
    </event>
  </trace>
</log>'''

    @pytest.fixture
    def xes_with_duplicates(self):
        """创建包含重复活动的 XES 内容"""
        return '''<?xml version="1.0" encoding="UTF-8"?>
<log xes.version="1.0">
  <trace>
    <string key="concept:name" value="case_dup"/>
    <event>
      <string key="concept:name" value="入院评估"/>
      <timestamp key="time:timestamp" value="2024-01-01T08:00:00.000+08:00"/>
      <string key="department" value="内科"/>
      <string key="resource" value="医生-张"/>
    </event>
    <event>
      <string key="concept:name" value="入院评估"/>
      <timestamp key="time:timestamp" value="2024-01-01T08:05:00.000+08:00"/>
      <string key="department" value="内科"/>
      <string key="resource" value="医生-张"/>
    </event>
    <event>
      <string key="concept:name" value="检查"/>
      <timestamp key="time:timestamp" value="2024-01-01T10:00:00.000+08:00"/>
      <string key="department" value="检验科"/>
      <string key="resource" value="技师-吴"/>
    </event>
    <event>
      <string key="concept:name" value="检查"/>
      <timestamp key="time:timestamp" value="2024-01-01T10:10:00.000+08:00"/>
      <string key="department" value="检验科"/>
      <string key="resource" value="技师-吴"/>
    </event>
  </trace>
</log>'''

    def test_read_xes_basic(self, sample_xes_content):
        """测试基本 XES 读取功能"""
        with tempfile.NamedTemporaryFile(
            mode='w',
            suffix='.xes',
            delete=False,
            encoding='utf-8'
        ) as f:
            f.write(sample_xes_content)
            temp_path = f.name

        try:
            reader = XESReader()
            df = reader.read_xes(temp_path)

            # 验证 DataFrame 结构
            assert len(df) == 5  # 3 events in case_001 + 2 events in case_002
            assert 'case_id' in df.columns
            assert 'concept:name' in df.columns
            assert 'time:timestamp' in df.columns
            assert 'department' in df.columns
            assert 'resource' in df.columns

            # 验证案例数量
            assert df['case_id'].nunique() == 2

            # 验证时间戳类型
            assert pd.api.types.is_datetime64_any_dtype(df['time:timestamp'])

        finally:
            os.unlink(temp_path)

    def test_read_xes_datetime_parsing(self, sample_xes_content):
        """测试时间戳解析"""
        with tempfile.NamedTemporaryFile(
            mode='w',
            suffix='.xes',
            delete=False,
            encoding='utf-8'
        ) as f:
            f.write(sample_xes_content)
            temp_path = f.name

        try:
            reader = XESReader()
            df = reader.read_xes(temp_path)

            # 验证第一个事件的时间戳
            first_event = df[df['case_id'] == 'case_001'].iloc[0]
            assert first_event['time:timestamp'].year == 2024
            assert first_event['time:timestamp'].month == 1
            assert first_event['time:timestamp'].day == 1

        finally:
            os.unlink(temp_path)

    def test_filter_outliers(self, xes_with_outliers):
        """测试过滤时间异常记录"""
        with tempfile.NamedTemporaryFile(
            mode='w',
            suffix='.xes',
            delete=False,
            encoding='utf-8'
        ) as f:
            f.write(xes_with_outliers)
            temp_path = f.name

        try:
            reader = XESReader()
            df = reader.read_xes(temp_path)

            # 原始数据有2条记录
            assert len(df) == 2

            # 过滤后应只剩1条（入院评估），因为检查与入院评估间隔超过7天
            df_filtered = reader.filter_outliers(df, max_duration_days=7.0)
            assert len(df_filtered) == 1
            assert df_filtered.iloc[0]['concept:name'] == '入院评估'

        finally:
            os.unlink(temp_path)

    def test_filter_outliers_preserves_first_event(self, xes_with_outliers):
        """测试过滤时保留每个案例的第一个事件"""
        with tempfile.NamedTemporaryFile(
            mode='w',
            suffix='.xes',
            delete=False,
            encoding='utf-8'
        ) as f:
            f.write(xes_with_outliers)
            temp_path = f.name

        try:
            reader = XESReader()
            df = reader.read_xes(temp_path)
            df_filtered = reader.filter_outliers(df, max_duration_days=7.0)

            # 案例的第一个事件应被保留
            assert df_filtered['case_id'].iloc[0] == 'case_outlier'
            assert df_filtered['concept:name'].iloc[0] == '入院评估'

        finally:
            os.unlink(temp_path)

    def test_deduplicate_consecutive(self, xes_with_duplicates):
        """测试合并连续相同活动"""
        with tempfile.NamedTemporaryFile(
            mode='w',
            suffix='.xes',
            delete=False,
            encoding='utf-8'
        ) as f:
            f.write(xes_with_duplicates)
            temp_path = f.name

        try:
            reader = XESReader()
            df = reader.read_xes(temp_path)

            # 原始数据有4条记录
            assert len(df) == 4

            # 去重后应剩2条（入院评估和检查各一条）
            df_dedup = reader.deduplicate(df, method='consecutive')
            assert len(df_dedup) == 2

            # 验证保留的是第一个
            activities = df_dedup['concept:name'].tolist()
            assert '入院评估' in activities
            assert '检查' in activities

        finally:
            os.unlink(temp_path)

    def test_deduplicate_all(self, xes_with_duplicates):
        """测试合并所有相同活动"""
        with tempfile.NamedTemporaryFile(
            mode='w',
            suffix='.xes',
            delete=False,
            encoding='utf-8'
        ) as f:
            f.write(xes_with_duplicates)
            temp_path = f.name

        try:
            reader = XESReader()
            df = reader.read_xes(temp_path)
            df_dedup = reader.deduplicate(df, method='all')

            # 也应该剩2条
            assert len(df_dedup) == 2

        finally:
            os.unlink(temp_path)

    def test_add_case_duration_features(self, sample_xes_content):
        """测试添加案例时长特征"""
        with tempfile.NamedTemporaryFile(
            mode='w',
            suffix='.xes',
            delete=False,
            encoding='utf-8'
        ) as f:
            f.write(sample_xes_content)
            temp_path = f.name

        try:
            reader = XESReader()
            df = reader.read_xes(temp_path)
            df_featured = reader.add_case_duration_features(df)

            # 验证新列存在
            assert 'case_duration_hours' in df_featured.columns
            assert 'case_start_time' in df_featured.columns
            assert 'case_end_time' in df_featured.columns
            assert 'activity_index' in df_featured.columns
            assert 'activity_count' in df_featured.columns
            assert 'relative_time_hours' in df_featured.columns

            # 验证 case_001 有3个活动
            case_001 = df_featured[df_featured['case_id'] == 'case_001']
            assert case_001['activity_count'].iloc[0] == 3
            assert case_001['activity_index'].max() == 3

            # 验证 case_002 有2个活动
            case_002 = df_featured[df_featured['case_id'] == 'case_002']
            assert case_002['activity_count'].iloc[0] == 2

            # 验证时长计算（case_001: 8:00 -> 14:00 = 6小时）
            case_001_duration = case_001['case_duration_hours'].iloc[0]
            assert 5.5 <= case_001_duration <= 6.5

        finally:
            os.unlink(temp_path)

    def test_filter_by_department(self, sample_xes_content):
        """测试按科室过滤"""
        with tempfile.NamedTemporaryFile(
            mode='w',
            suffix='.xes',
            delete=False,
            encoding='utf-8'
        ) as f:
            f.write(sample_xes_content)
            temp_path = f.name

        try:
            reader = XESReader()
            df = reader.read_xes(temp_path)

            # 只保留内科
            df_filtered = reader.filter_by_department(df, ['内科'])
            assert len(df_filtered) == 1
            assert df_filtered.iloc[0]['department'] == '内科'

        finally:
            os.unlink(temp_path)

    def test_filter_by_date_range(self, sample_xes_content):
        """测试按日期范围过滤"""
        with tempfile.NamedTemporaryFile(
            mode='w',
            suffix='.xes',
            delete=False,
            encoding='utf-8'
        ) as f:
            f.write(sample_xes_content)
            temp_path = f.name

        try:
            reader = XESReader()
            df = reader.read_xes(temp_path)

            # 只保留2024年1月1日的数据
            df_filtered = reader.filter_by_date_range(
                df,
                start_date=datetime(2024, 1, 1),
                end_date=datetime(2024, 1, 1, 23, 59, 59)
            )

            # 应该只包含 case_001 的3个事件（都在1月1日）
            assert df_filtered['case_id'].nunique() == 1
            assert df_filtered.iloc[0]['case_id'] == 'case_001'

        finally:
            os.unlink(temp_path)

    def test_get_case_summary(self, sample_xes_content):
        """测试案例汇总统计"""
        with tempfile.NamedTemporaryFile(
            mode='w',
            suffix='.xes',
            delete=False,
            encoding='utf-8'
        ) as f:
            f.write(sample_xes_content)
            temp_path = f.name

        try:
            reader = XESReader()
            df = reader.read_xes(temp_path)
            summary = reader.get_case_summary(df)

            assert len(summary) == 2
            assert 'case_id' in summary.columns
            assert 'num_activities' in summary.columns
            assert 'duration_hours' in summary.columns
            assert 'departments' in summary.columns

            # case_001 有3个活动
            case_001_summary = summary[summary['case_id'] == 'case_001'].iloc[0]
            assert case_001_summary['num_activities'] == 3

            # case_002 有2个活动
            case_002_summary = summary[summary['case_id'] == 'case_002'].iloc[0]
            assert case_002_summary['num_activities'] == 2

        finally:
            os.unlink(temp_path)

    def test_empty_dataframe(self):
        """测试空 DataFrame 处理"""
        reader = XESReader()
        empty_df = pd.DataFrame()

        # 过滤空 DataFrame 应该返回空 DataFrame
        result = reader.filter_outliers(empty_df)
        assert result.empty

        # 去重空 DataFrame 应该返回空 DataFrame
        result = reader.deduplicate(empty_df)
        assert result.empty

        # 添加特征空 DataFrame 应该返回空 DataFrame
        result = reader.add_case_duration_features(empty_df)
        assert result.empty

    def test_read_xes_file_convenience_function(self, sample_xes_content):
        """测试便捷函数 read_xes_file"""
        with tempfile.NamedTemporaryFile(
            mode='w',
            suffix='.xes',
            delete=False,
            encoding='utf-8'
        ) as f:
            f.write(sample_xes_content)
            temp_path = f.name

        try:
            df = read_xes_file(temp_path)

            assert len(df) == 5
            assert 'case_id' in df.columns
            assert 'concept:name' in df.columns

        finally:
            os.unlink(temp_path)

    def test_preprocess_xes_log(self, sample_xes_content):
        """测试预处理便捷函数"""
        with tempfile.NamedTemporaryFile(
            mode='w',
            suffix='.xes',
            delete=False,
            encoding='utf-8'
        ) as f:
            f.write(sample_xes_content)
            temp_path = f.name

        try:
            df = preprocess_xes_log(
                temp_path,
                max_duration_days=7.0,
                deduplicate=True,
                add_features=True
            )

            # 应该返回包含特征的 DataFrame
            assert 'case_duration_hours' in df.columns
            assert 'activity_count' in df.columns

        finally:
            os.unlink(temp_path)

    def test_read_xes_file_not_found(self):
        """测试读取不存在的文件"""
        reader = XESReader()
        with pytest.raises(FileNotFoundError):
            reader.read_xes('/nonexistent/path/file.xes')

    def test_xes_without_optional_fields(self):
        """测试缺少可选字段的 XES 文件"""
        minimal_xes = '''<?xml version="1.0" encoding="UTF-8"?>
<log xes.version="1.0">
  <trace>
    <string key="concept:name" value="case_min"/>
    <event>
      <string key="concept:name" value="活动A"/>
      <timestamp key="time:timestamp" value="2024-01-01T08:00:00.000+08:00"/>
    </event>
  </trace>
</log>'''

        with tempfile.NamedTemporaryFile(
            mode='w',
            suffix='.xes',
            delete=False,
            encoding='utf-8'
        ) as f:
            f.write(minimal_xes)
            temp_path = f.name

        try:
            reader = XESReader()
            df = reader.read_xes(temp_path)

            # 应该能处理缺失字段，填充为 None
            assert len(df) == 1
            assert df['case_id'].iloc[0] == 'case_min'
            assert df['concept:name'].iloc[0] == '活动A'
            # department 和 resource 应该是 None 或 NaN
            assert df['department'].iloc[0] is None or pd.isna(df['department'].iloc[0])

        finally:
            os.unlink(temp_path)


class TestDataFrameFormat:
    """DataFrame 格式测试"""

    def test_pm4py_compatible_columns(self, tmp_path):
        """验证生成的 DataFrame 列名与 pm4py 兼容"""
        xes_content = '''<?xml version="1.0" encoding="UTF-8"?>
<log xes.version="1.0">
  <trace>
    <string key="concept:name" value="case_test"/>
    <event>
      <string key="concept:name" value="测试活动"/>
      <timestamp key="time:timestamp" value="2024-01-01T08:00:00.000+08:00"/>
      <string key="department" value="测试科"/>
      <string key="resource" value="测试员"/>
    </event>
  </trace>
</log>'''

        temp_file = tmp_path / "test.xes"
        temp_file.write_text(xes_content, encoding='utf-8')

        reader = XESReader()
        df = reader.read_xes(str(temp_file))

        # pm4py 期望的列名
        pm4py_columns = ['case_id', 'concept:name', 'time:timestamp']
        for col in pm4py_columns:
            assert col in df.columns

        # 自定义列也应该存在
        assert 'department' in df.columns
        assert 'resource' in df.columns


if __name__ == '__main__':
    pytest.main([__file__, '-v', '--tb=short'])