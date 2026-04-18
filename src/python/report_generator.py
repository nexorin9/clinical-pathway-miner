"""
report_generator.py
====================
HTML 报告生成器模块。

功能：
1. 使用 Jinja2 模板生成 HTML 报告页面
2. 生成概览卡片（总案例数、平均遵从率、偏差率分布）
3. 生成科室遵从率热力图（seaborn heatmap → base64）
4. 生成 TOP 偏差活动柱状图
5. 嵌入过程模型 DOT → SVG 可视化
6. 生成偏差严重度分布饼图

用法示例:
    from report_generator import HTMLReporter

    reporter = HTMLReporter()
    reporter.render_full_report(results, 'output/report.html')
"""

import io
import base64
import json
from pathlib import Path
from typing import Dict, List, Any, Optional, Tuple

import matplotlib
matplotlib.use('Agg')  # Non-interactive backend for server environments
import matplotlib.pyplot as plt
import seaborn as sns
import pandas as pd

try:
    from jinja2 import Environment, FileSystemLoader, Template, select_autoescape
    JINJA2_AVAILABLE = True
except ImportError:
    JINJA2_AVAILABLE = False

try:
    import graphviz
    GRAPHVIZ_AVAILABLE = True
except ImportError:
    GRAPHVIZ_AVAILABLE = False


# HTML Report Template
HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>临床路径变体挖掘报告 - {{ pathway_name }}</title>
    <style>
        :root {
            --primary: #2563eb;
            --success: #16a34a;
            --warning: #ca8a04;
            --danger: #dc2626;
            --gray-50: #f9fafb;
            --gray-100: #f3f4f6;
            --gray-200: #e5e7eb;
            --gray-500: #6b7280;
            --gray-700: #374151;
            --gray-900: #111827;
        }
        * { box-sizing: border-box; margin: 0; padding: 0; }
        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
            background: var(--gray-50);
            color: var(--gray-900);
            line-height: 1.6;
        }
        .container { max-width: 1200px; margin: 0 auto; padding: 20px; }
        header {
            background: linear-gradient(135deg, var(--primary) 0%, #1d4ed8 100%);
            color: white;
            padding: 30px 0;
            margin-bottom: 30px;
            border-radius: 0 0 12px 12px;
            box-shadow: 0 4px 6px -1px rgba(0,0,0,0.1);
        }
        header h1 { font-size: 1.8rem; margin-bottom: 8px; }
        header .subtitle { opacity: 0.9; font-size: 0.95rem; }
        .card {
            background: white;
            border-radius: 12px;
            padding: 24px;
            margin-bottom: 20px;
            box-shadow: 0 1px 3px rgba(0,0,0,0.1);
        }
        .card-title {
            font-size: 1.1rem;
            font-weight: 600;
            color: var(--gray-700);
            margin-bottom: 16px;
            padding-bottom: 12px;
            border-bottom: 2px solid var(--gray-200);
        }
        .stats-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 16px;
            margin-bottom: 24px;
        }
        .stat-card {
            background: white;
            border-radius: 10px;
            padding: 20px;
            text-align: center;
            box-shadow: 0 1px 3px rgba(0,0,0,0.08);
            border-left: 4px solid var(--primary);
        }
        .stat-card.success { border-left-color: var(--success); }
        .stat-card.warning { border-left-color: var(--warning); }
        .stat-card.danger { border-left-color: var(--danger); }
        .stat-value {
            font-size: 2rem;
            font-weight: 700;
            color: var(--gray-900);
        }
        .stat-label {
            font-size: 0.85rem;
            color: var(--gray-500);
            margin-top: 4px;
        }
        .heatmap-container { text-align: center; }
        .heatmap-container img { max-width: 100%; height: auto; border-radius: 8px; }
        .chart-container { text-align: center; }
        .chart-container img { max-width: 100%; height: auto; border-radius: 8px; }
        .severity-badge {
            display: inline-block;
            padding: 4px 12px;
            border-radius: 20px;
            font-size: 0.85rem;
            font-weight: 600;
            text-transform: uppercase;
        }
        .severity-critical { background: #fef2f2; color: var(--danger); }
        .severity-medium { background: #fefce8; color: var(--warning); }
        .severity-minor { background: #f0fdf4; color: var(--success); }
        .severity-normal { background: #f0fdf4; color: var(--success); }
        .deviation-list {
            list-style: none;
            padding: 0;
        }
        .deviation-item {
            display: flex;
            justify-content: space-between;
            align-items: center;
            padding: 12px;
            border-bottom: 1px solid var(--gray-200);
        }
        .deviation-item:last-child { border-bottom: none; }
        .deviation-activity { font-weight: 500; }
        .deviation-count {
            background: var(--gray-100);
            padding: 4px 10px;
            border-radius: 12px;
            font-size: 0.85rem;
            color: var(--gray-700);
        }
        .process-model { text-align: center; }
        .process-model img { max-width: 100%; height: auto; border-radius: 8px; }
        .two-col {
            display: grid;
            grid-template-columns: 1fr 1fr;
            gap: 20px;
        }
        @media (max-width: 768px) {
            .two-col { grid-template-columns: 1fr; }
        }
        .recommendation {
            background: var(--gray-50);
            padding: 16px;
            border-radius: 8px;
            border-left: 4px solid var(--primary);
        }
        .recommendation p { margin-bottom: 8px; }
        .recommendation p:last-child { margin-bottom: 0; }
        footer {
            text-align: center;
            padding: 20px;
            color: var(--gray-500);
            font-size: 0.85rem;
        }
    </style>
</head>
<body>
    <header>
        <div class="container">
            <h1>🏥 临床路径变体挖掘与遵从度量化报告</h1>
            <div class="subtitle">{{ pathway_name }} | 生成时间: {{ timestamp }}</div>
        </div>
    </header>

    <div class="container">
        <!-- Overview Stats -->
        <div class="stats-grid">
            <div class="stat-card">
                <div class="stat-value">{{ total_cases }}</div>
                <div class="stat-label">总案例数</div>
            </div>
            <div class="stat-card {{ 'success' if compliance_rate >= 0.8 else ('warning' if compliance_rate >= 0.6 else 'danger') }}">
                <div class="stat-value">{{ "%.1f"|format(compliance_rate * 100) }}%</div>
                <div class="stat-label">整体遵从率</div>
            </div>
            <div class="stat-card {{ 'danger' if deviation_rate > 0.3 else ('warning' if deviation_rate > 0.1 else 'success') }}">
                <div class="stat-value">{{ "%.1f"|format(deviation_rate * 100) }}%</div>
                <div class="stat-label">偏差率</div>
            </div>
            <div class="stat-card">
                <div class="stat-value">{{ deviated_cases }}</div>
                <div class="stat-label">偏差案例数</div>
            </div>
        </div>

        <!-- Severity -->
        <div class="card">
            <div class="card-title">📊 偏差严重度评估</div>
            <div style="display: flex; align-items: center; gap: 16px; flex-wrap: wrap;">
                <span class="severity-badge severity-{{ severity_level }}">{{ severity_level }}</span>
                <span>严重度评分: <strong>{{ "%.1f"|format(severity_score) }}/100</strong></span>
                <span>平均 Fitness: <strong>{{ "%.3f"|format(avg_fitness) }}</strong></span>
            </div>
            {% if critical_departments %}
            <div style="margin-top: 12px;">
                <strong>重点关注科室:</strong>
                {% for dept in critical_departments %}
                <span class="severity-badge severity-critical" style="margin-left: 8px;">{{ dept }}</span>
                {% endfor %}
            </div>
            {% endif %}
        </div>

        <!-- Department Heatmap and Pie Chart -->
        <div class="two-col">
            <div class="card">
                <div class="card-title">🏠 科室遵从率热力图</div>
                <div class="heatmap-container">
                    {% if heatmap_base64 %}
                    <img src="data:image/png;base64,{{ heatmap_base64 }}" alt="科室遵从率热力图">
                    {% else %}
                    <p style="color: var(--gray-500);">暂无科室数据</p>
                    {% endif %}
                </div>
            </div>
            <div class="card">
                <div class="card-title">📈 偏差严重度分布</div>
                <div class="chart-container">
                    {% if pie_chart_base64 %}
                    <img src="data:image/png;base64,{{ pie_chart_base64 }}" alt="偏差严重度分布">
                    {% else %}
                    <p style="color: var(--gray-500);">暂无分布数据</p>
                    {% endif %}
                </div>
            </div>
        </div>

        <!-- TOP Deviations Bar Chart -->
        <div class="card">
            <div class="card-title">🔍 TOP 10 偏差活动</div>
            <div class="chart-container">
                {% if bar_chart_base64 %}
                <img src="data:image/png;base64,{{ bar_chart_base64 }}" alt="TOP偏差活动柱状图">
                {% else %}
                <p style="color: var(--gray-500);">暂无偏差数据</p>
                {% endif %}
            </div>
        </div>

        <!-- TOP Deviations List -->
        <div class="card">
            <div class="card-title">📋 偏差活动详情</div>
            {% if top_deviations %}
            <ul class="deviation-list">
                {% for dev in top_deviations %}
                <li class="deviation-item">
                    <span class="deviation-activity">{{ loop.index }}. {{ dev.activity }}</span>
                    <span>
                        <span class="deviation-count">{{ dev.count }}次</span>
                        <span style="margin-left: 8px; color: var(--gray-500); font-size: 0.85rem;">
                            {% for dtype in dev.deviation_types %}{{ dtype }}{% if not loop.last %}, {% endif %}{% endfor %}
                        </span>
                    </span>
                </li>
                {% endfor %}
            </ul>
            {% else %}
            <p style="color: var(--gray-500);">未检测到明显偏差</p>
            {% endif %}
        </div>

        <!-- Process Model Visualization -->
        {% if process_model_svg %}
        <div class="card">
            <div class="card-title">🔄 过程模型可视化</div>
            <div class="process-model">
                {{ process_model_svg|safe }}
            </div>
        </div>
        {% endif %}

        <!-- Department Details -->
        {% if department_summary %}
        <div class="card">
            <div class="card-title">🏥 各科室详情</div>
            <table style="width: 100%; border-collapse: collapse;">
                <thead>
                    <tr style="background: var(--gray-100);">
                        <th style="padding: 12px; text-align: left; border-bottom: 2px solid var(--gray-200);">科室</th>
                        <th style="padding: 12px; text-align: right; border-bottom: 2px solid var(--gray-200);">案例数</th>
                        <th style="padding: 12px; text-align: right; border-bottom: 2px solid var(--gray-200);">平均Fitness</th>
                        <th style="padding: 12px; text-align: right; border-bottom: 2px solid var(--gray-200);">遵从率</th>
                        <th style="padding: 12px; text-align: right; border-bottom: 2px solid var(--gray-200);">跳过活动</th>
                        <th style="padding: 12px; text-align: right; border-bottom: 2px solid var(--gray-200);">额外活动</th>
                    </tr>
                </thead>
                <tbody>
                    {% for dept, data in department_summary.items() %}
                    <tr>
                        <td style="padding: 12px; border-bottom: 1px solid var(--gray-200); font-weight: 500;">{{ dept }}</td>
                        <td style="padding: 12px; text-align: right; border-bottom: 1px solid var(--gray-200);">{{ data.num_cases }}</td>
                        <td style="padding: 12px; text-align: right; border-bottom: 1px solid var(--gray-200);">{{ "%.3f"|format(data.avg_fitness) }}</td>
                        <td style="padding: 12px; text-align: right; border-bottom: 1px solid var(--gray-200);">
                            <span class="severity-badge severity-{{ 'critical' if data.compliance_rate < 0.3 else ('medium' if data.compliance_rate < 0.6 else ('minor' if data.compliance_rate < 0.8 else 'normal')) }}">
                                {{ "%.1f"|format(data.compliance_rate * 100) }}%
                            </span>
                        </td>
                        <td style="padding: 12px; text-align: right; border-bottom: 1px solid var(--gray-200);">{{ data.total_skipped }}</td>
                        <td style="padding: 12px; text-align: right; border-bottom: 1px solid var(--gray-200);">{{ data.total_extra }}</td>
                    </tr>
                    {% endfor %}
                </tbody>
            </table>
        </div>
        {% endif %}

        <!-- Recommendations -->
        {% if recommendations %}
        <div class="card">
            <div class="card-title">💡 改进建议</div>
            <div class="recommendation">
                {% for line in recommendations.split('\n') %}
                {% if line.strip() %}
                <p>{{ line }}</p>
                {% endif %}
                {% endfor %}
            </div>
        </div>
        {% endif %}

        <!-- Systematic Patterns -->
        {% if systematic_patterns %}
        <div class="card">
            <div class="card-title">🔗 系统性偏差模式</div>
            {% for pattern in systematic_patterns %}
            <div style="padding: 12px; margin-bottom: 12px; background: var(--gray-50); border-radius: 8px;">
                <div style="font-weight: 500; color: var(--primary);">{{ pattern.description }}</div>
                <div style="font-size: 0.85rem; color: var(--gray-500); margin-top: 4px;">
                    支持度: {{ "%.1f"|format(pattern.support * 100) }}% | 置信度: {{ "%.1f"|format(pattern.confidence * 100) }}%
                </div>
            </div>
            {% endfor %}
        </div>
        {% endif %}

        <footer>
            <p>临床路径变体挖掘与遵从度量化系统 | Clinical Pathway Miner v1.0</p>
            <p>由 AI 辅助生成 | Powered by pm4py</p>
        </footer>
    </div>
</body>
</html>
"""


class HTMLReporter:
    """
    HTML 报告生成器

    用法示例:
        reporter = HTMLReporter()
        reporter.render_full_report(results, 'output/report.html')
    """

    def __init__(self):
        """初始化 HTML 报告生成器"""
        self._heatmap_buf: Optional[io.BytesIO] = None
        self._bar_chart_buf: Optional[io.BytesIO] = None
        self._pie_chart_buf: Optional[io.BytesIO] = None

    def _to_base64_png(self, fig) -> str:
        """将 matplotlib figure 转换为 base64 PNG 字符串"""
        buf = io.BytesIO()
        fig.savefig(buf, format='png', dpi=150, bbox_inches='tight',
                    facecolor='white', edgecolor='none')
        buf.seek(0)
        img_base64 = base64.b64encode(buf.read()).decode('utf-8')
        plt.close(fig)
        return img_base64

    def render_heatmap(self, department_summary: Dict[str, Dict[str, Any]]) -> Optional[str]:
        """
        生成科室遵从率热力图

        Args:
            department_summary: 科室汇总数据

        Returns:
            base64 编码的 PNG 图片字符串，无数据时返回 None
        """
        if not department_summary:
            return None

        # 准备数据
        depts = sorted(department_summary.keys())
        compliance_rates = [department_summary[d]['compliance_rate'] for d in depts]

        if len(depts) == 0:
            return None

        # 创建 DataFrame
        df = pd.DataFrame({
            '科室': depts,
            '遵从率': compliance_rates
        })

        # 设置中文字体（尝试多种常见字体）
        plt.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei', 'Arial Unicode MS', 'DejaVu Sans']
        plt.rcParams['axes.unicode_minus'] = False

        fig, ax = plt.subplots(figsize=(max(6, len(depts) * 1.5), 5))

        # 创建颜色映射 DataFrame
        heatmap_data = df.set_index('科室')

        # 绘制热力图
        sns.heatmap(
            heatmap_data,
            annot=True,
            fmt='.1%',
            cmap='RdYlGn',
            center=0.5,
            vmin=0,
            vmax=1,
            ax=ax,
            cbar_kws={'label': '遵从率'}
        )

        ax.set_title('科室遵从率热力图', fontsize=14, fontweight='bold', pad=20)
        ax.set_xlabel('')
        ax.set_ylabel('')

        plt.tight_layout()
        result = self._to_base64_png(fig)
        return result

    def render_bar_chart(self, top_deviations: List[Dict[str, Any]]) -> Optional[str]:
        """
        生成 TOP 偏差活动柱状图

        Args:
            top_deviations: TOP 偏差活动列表

        Returns:
            base64 编码的 PNG 图片字符串，无数据时返回 None
        """
        if not top_deviations:
            return None

        # 准备数据
        activities = [d['activity'] for d in top_deviations]
        counts = [d['count'] for d in top_deviations]

        plt.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei', 'Arial Unicode MS', 'DejaVu Sans']
        plt.rcParams['axes.unicode_minus'] = False

        fig, ax = plt.subplots(figsize=(10, max(5, len(activities) * 0.5)))

        # 根据偏差次数设置颜色
        colors = ['#dc2626' if c > max(counts) * 0.6 else '#ca8a04' if c > max(counts) * 0.3 else '#16a34a'
                  for c in counts]

        bars = ax.barh(range(len(activities)), counts, color=colors, edgecolor='white', height=0.7)

        ax.set_yticks(range(len(activities)))
        ax.set_yticklabels(activities)
        ax.invert_yaxis()  # 最大值在顶部

        ax.set_xlabel('偏差次数', fontsize=11)
        ax.set_title('TOP 10 偏差活动', fontsize=14, fontweight='bold', pad=20)

        # 添加数值标签
        for bar, count in zip(bars, counts):
            ax.text(bar.get_width() + 0.5, bar.get_y() + bar.get_height() / 2,
                    str(count), va='center', fontsize=10)

        ax.set_xlim(0, max(counts) * 1.15)
        ax.spines['top'].set_visible(False)
        ax.spines['right'].set_visible(False)

        plt.tight_layout()
        result = self._to_base64_png(fig)
        return result

    def render_pie_chart(self, deviated_cases: int, total_cases: int) -> Optional[str]:
        """
        生成偏差严重度分布饼图

        Args:
            deviated_cases: 偏差案例数
            total_cases: 总案例数

        Returns:
            base64 编码的 PNG 图片字符串
        """
        if total_cases == 0:
            return None

        compliant_cases = total_cases - deviated_cases

        plt.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei', 'Arial Unicode MS', 'DejaVu Sans']
        plt.rcParams['axes.unicode_minus'] = False

        fig, ax = plt.subplots(figsize=(6, 6))

        sizes = [compliant_cases, deviated_cases]
        labels = [f'遵从\n({compliant_cases})', f'偏差\n({deviated_cases})']
        colors = ['#16a34a', '#dc2626']
        explode = (0, 0.05)  # 偏差部分稍微突出

        if compliant_cases == 0 or deviated_cases == 0:
            # 只有一个类别时，sizes 和 labels 都只保留非零的那个
            if compliant_cases > 0:
                sizes = [compliant_cases]
                labels = [f'遵从\n({compliant_cases})']
            else:
                sizes = [deviated_cases]
                labels = [f'偏差\n({deviated_cases})']
            colors = ['#16a34a'] if compliant_cases > 0 else ['#dc2626']
            explode = (0,)

        wedges, texts, autotexts = ax.pie(
            sizes,
            explode=explode,
            labels=labels,
            colors=colors,
            autopct='%1.1f%%',
            startangle=90,
            textprops={'fontsize': 11}
        )

        for autotext in autotexts:
            autotext.set_color('white')
            autotext.set_fontweight('bold')

        ax.set_title('案例遵从/偏差分布', fontsize=14, fontweight='bold', pad=20)

        plt.tight_layout()
        result = self._to_base64_png(fig)
        return result

    def render_dot_svg(self, dot_content: Optional[str]) -> Optional[str]:
        """
        将 DOT 内容转换为 SVG

        Args:
            dot_content: DOT 文件内容

        Returns:
            SVG 字符串，无数据时返回 None
        """
        if not dot_content or not GRAPHVIZ_AVAILABLE:
            return None

        try:
            # 使用 graphviz 处理 DOT 内容
            graph = graphviz.Source(dot_content)
            svg_content = graph.pipe(format='svg').decode('utf-8')
            return svg_content
        except Exception:
            return None

    def render_full_report(self, results: Dict[str, Any], output_path: str) -> None:
        """
        生成完整的 HTML 报告

        Args:
            results: run_full_pipeline() 返回的结果字典
            output_path: HTML 报告输出路径
        """
        if not JINJA2_AVAILABLE:
            raise ImportError("Jinja2 is not installed. Install with: pip install jinja2")

        # 提取数据
        pathway_name = results.get('pathway_name', '未知路径')

        # 从 deviation_report 中提取信息
        deviation_report = results.get('deviation_report') or {}
        severity = deviation_report.get('severity', {})

        total_cases = severity.get('total_cases', 0)
        deviated_cases = severity.get('deviated_cases', 0)
        compliance_rate = severity.get('compliance_rate', 0)
        deviation_rate = severity.get('deviation_rate', 0)
        severity_level = severity.get('overall_severity', 'unknown')
        severity_score = severity.get('severity_score', 0)
        avg_fitness = severity.get('avg_fitness', 0)
        critical_departments = severity.get('critical_departments', [])
        recommendations = severity.get('recommendation', '')

        # 科室汇总
        department_summary = results.get('department_summary') or {}

        # TOP 偏差活动
        top_deviations = deviation_report.get('top_deviated_activities', [])[:10]

        # 系统性偏差模式
        systematic_patterns = deviation_report.get('systematic_patterns', [])

        # 生成图表
        heatmap_base64 = self.render_heatmap(department_summary)
        bar_chart_base64 = self.render_bar_chart(top_deviations)
        pie_chart_base64 = self.render_pie_chart(deviated_cases, total_cases)

        # 获取 DOT 文件内容并转换为 SVG（如果存在）
        process_model_svg = None
        petri_net_info = results.get('petri_net_info') or {}
        if petri_net_info:
            # 尝试读取 DOT 文件
            dot_path = Path(output_path).parent / 'process_model.dot'
            if dot_path.exists():
                try:
                    with open(dot_path, 'r', encoding='utf-8') as f:
                        dot_content = f.read()
                    process_model_svg = self.render_dot_svg(dot_content)
                except Exception:
                    pass

        # 渲染模板
        from datetime import datetime
        template = Template(HTML_TEMPLATE)
        html_content = template.render(
            pathway_name=pathway_name,
            timestamp=datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            total_cases=total_cases,
            compliance_rate=compliance_rate,
            deviation_rate=deviation_rate,
            deviated_cases=deviated_cases,
            severity_level=severity_level,
            severity_score=severity_score,
            avg_fitness=avg_fitness,
            critical_departments=critical_departments,
            recommendations=recommendations,
            department_summary=department_summary,
            top_deviations=top_deviations,
            systematic_patterns=systematic_patterns,
            heatmap_base64=heatmap_base64,
            bar_chart_base64=bar_chart_base64,
            pie_chart_base64=pie_chart_base64,
            process_model_svg=process_model_svg
        )

        # 写入文件
        output_file = Path(output_path)
        output_file.parent.mkdir(parents=True, exist_ok=True)
        with open(output_file, 'w', encoding='utf-8') as f:
            f.write(html_content)


def generate_html_report(results: Dict[str, Any], output_path: str) -> None:
    """
    生成 HTML 报告的便捷函数

    Args:
        results: run_full_pipeline() 返回的结果字典
        output_path: HTML 报告输出路径
    """
    reporter = HTMLReporter()
    reporter.render_full_report(results, output_path)