# API Reference - API 参考文档

## 1. Python 模块 API

### 1.1 pathway_xml_parser.py

路径 XML 定义解析器，将 XML 格式的标准临床路径定义解析为 Python 对象，并可转换为 Petri 网结构。

```python
from src.python.pathway_xml_parser import PathwayParser, PathwayNode, ActivityNode
```

#### `PathwayParser`

路径解析器类。

**方法：**

##### `parse(file_path: str) -> PathwayNode`

解析 XML 路径定义文件。

```python
parser = PathwayParser()
root = parser.parse("data/pathway_definitions/acute_appendicitis.xml")
print(root.activities)  # [ActivityNode, ...]
```

##### `from_yaml_config(config_path: str, hospital_id: str) -> PathwayNode`

从 YAML 配置文件加载多院区路径定义。

```python
parser = PathwayParser()
root = parser.from_yaml_config("configs/pathway_configs.yaml", "hospital_a")
```

##### `to_petri_net(pathway_node: PathwayNode) -> Tuple[List[str], List[str], List[Tuple[str, str]]]`

将路径节点转换为 Petri 网元组格式。

```python
parser = PathwayParser()
root = parser.parse("pathway.xml")
places, transitions, arcs = parser.to_petri_net(root)
# places: ['p1', 'p2', ...]
# transitions: ['t1', 't2', ...]
# arcs: [('p1', 't1'), ('t1', 'p2'), ...]
```

#### `PathwayNode`

路径根节点。

**属性：**

| 属性 | 类型 | 说明 |
|------|------|------|
| `id` | str | 路径 ID |
| `name` | str | 路径名称 |
| `activities` | List[ActivityNode] | 活动节点列表 |
| `transitions` | List[TransitionEdge] | 转换边列表 |

#### `ActivityNode`

活动节点。

**属性：**

| 属性 | 类型 | 说明 |
|------|------|------|
| `id` | str | 活动 ID |
| `name` | str | 活动名称 |
| `duration_hours` | Optional[int] | 预期持续时间（小时） |
| `department` | Optional[str] | 执行科室 |

---

### 1.2 event_log_converter.py

XES 事件日志读取与预处理模块。

```python
from src.python.event_log_converter import XESReader
```

#### `XESReader`

XES 文件读取器。

**方法：**

##### `read_xes(file_path: str) -> pd.DataFrame`

读取 XES 文件并转换为 pm4py 兼容的 DataFrame。

```python
reader = XESReader()
df = reader.read_xes("data/simulated_logs/normal_log.xes")
# DataFrame columns: case_id, activity, timestamp, department, resource
```

##### `filter_outliers(df: pd.DataFrame, max_time_diff_days: int = 7) -> pd.DataFrame`

过滤时间差超过阈值的异常记录。

```python
clean_df = reader.filter_outliers(df, max_time_diff_days=7)
```

##### `deduplicate(df: pd.DataFrame) -> pd.DataFrame`

合并同一活动重复记录。

```python
deduped_df = reader.deduplicate(df)
```

##### `add_case_duration_features(df: pd.DataFrame) -> pd.DataFrame`

添加案例时长特征。

```python
featured_df = reader.add_case_duration_features(df)
```

---

### 1.3 event_log_simulator.py

HIS 医嘱事件日志模拟器。

```python
from src.python.event_log_simulator import EventLogSimulator
```

#### `EventLogSimulator`

事件日志模拟器。

**构造参数：**

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `pathway_xml_dir` | str | "data/pathway_definitions" | 路径 XML 目录 |
| `random_seed` | int | 42 | 随机种子 |

**方法：**

##### `generate_normal_log(num_cases: int, output_path: str) -> None`

生成正常遵从事件日志。

```python
sim = EventLogSimulator()
sim.generate_normal_log(num_cases=100, output_path="data/simulated_logs/normal_log.xes")
```

##### `generate_deviated_log(num_cases: int, output_path: str, config_path: Optional[str] = None) -> None`

生成含系统性偏差的事件日志。

```python
sim = EventLogSimulator()
sim.generate_deviated_log(num_cases=100, output_path="data/simulated_logs/deviated_log.xes",
                          config_path="configs/deviation_rates.yaml")
```

##### `inject_deviation(trace: List[dict], deviation_type: str, **kwargs) -> List[dict]`

注入偏差到单条 trace。

```python
# deviation_type: 'skip_activity', 'reorder', 'insert_extra_activity'
deviated_trace = sim.inject_deviation(trace, 'skip_activity', activity_id='pre_op_check')
```

---

### 1.4 process_miner.py

pm4py 过程发现引擎。

```python
from src.python.process_miner import ProcessMiner
```

#### `ProcessMiner`

过程挖掘器。

**构造参数：**

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `algorithm` | str | "inductive" | 算法："inductive" / "heuristic" |

**方法：**

##### `discover_tree(df: pd.DataFrame) -> ProcessTree`

从事件日志发现过程树。

```python
miner = ProcessMiner(algorithm='inductive')
tree = miner.discover_tree(df)
```

##### `discover_petri_net(df: pd.DataFrame) -> Tuple[PetriNet, Marking, Marking]`

从事件日志发现 Petri 网。

```python
net, im, fm = miner.discover_petri_net(df)
```

##### `save_model(net, im, fm, output_dir: str, name: str) -> Dict[str, str]`

保存模型到文件。

```python
paths = miner.save_model(net, im, fm, output_dir="data/outputs", name="process_model")
# 返回 {'petri_net': 'path/to/net.pnml', 'dot': 'path/to/model.dot'}
```

##### `load_model(model_path: str) -> Tuple[PetriNet, Marking, Marking]`

加载模型。

```python
net, im, fm = miner.load_model("data/outputs/process_model.pnml")
```

---

### 1.5 conformance_checker.py

pm4py Conformance 检测引擎。

```python
from src.python.conformance_checker import ConformanceChecker
```

#### `ConformanceChecker`

一致性检测器。

**方法：**

##### `replay_log(df: pd.DataFrame, net: PetriNet, im: Marking, fm: Marking) -> List[Dict]`

对事件日志执行 Token Replay。

```python
checker = ConformanceChecker()
results = checker.replay_log(df, net, im, fm)
# 每个元素: {case_id, fitness, skipped_activities, extra_activities, replay_time}
```

##### `aggregate_by_department(results: List[Dict]) -> Dict[str, Dict]`

按科室汇总 conformance 指标。

```python
dept_summary = checker.aggregate_by_department(results)
# {'外科': {'avg_fitness': 0.92, 'cases': 35}, ...}
```

##### `compute_pathway_compliance_rate(results: List[Dict], threshold: float = 0.8) -> float`

计算路径遵从率。

```python
compliance_rate = checker.compute_pathway_compliance_rate(results, threshold=0.8)
```

---

### 1.6 deviation_analyzer.py

偏差模式分析与统计引擎。

```python
from src.python.deviation_analyzer import DeviationAnalyzer
```

#### `DeviationAnalyzer`

偏差分析器。

**方法：**

##### `top_deviated_activities(results: List[Dict], top_k: int = 10) -> List[Dict]`

获取 TOP-K 最常偏离的活动。

```python
analyzer = DeviationAnalyzer()
top_deviations = analyzer.top_deviated_activities(results, top_k=10)
# [{'activity': '术前检查', 'count': 8, 'severity': 'high', 'type': 'skip'}, ...]
```

##### `department_compliance_summary(results: List[Dict]) -> Dict[str, Dict]`

科室遵从率摘要。

```python
summary = analyzer.department_compliance_summary(results)
```

##### `systematic_pattern_detection(results: List[Dict], min_support: float = 0.1) -> List[Dict]`

识别系统性偏差模式（关联规则）。

```python
patterns = analyzer.systematic_pattern_detection(results, min_support=0.1)
# [{'antecedent': '外科', 'consequent': '跳过抗生素', 'support': 0.15}, ...]
```

##### `severity_scoring(results: List[Dict], thresholds: Dict[str, float] = None) -> List[Dict]`

计算偏差严重度评分。

```python
scored = analyzer.severity_scoring(results)
# [{'case_id': 'case_001', 'severity': 'critical', 'score': 0.9}, ...]
```

##### `to_json() -> str`

导出为 JSON 格式报告。

```python
report = analyzer.to_json()
```

---

### 1.7 report_generator.py

HTML 报告生成器。

```python
from src.python.report_generator import HTMLReporter
```

#### `HTMLReporter`

HTML 报告生成器。

**方法：**

##### `render_overview_card(summary: Dict) -> str`

渲染概览卡片。

##### `render_heatmap(department_data: Dict[str, float]) -> str`

渲染科室遵从率热力图（返回 base64 PNG）。

##### `render_bar_chart(data: List[Dict]) -> str`

渲染 TOP 偏差活动柱状图（返回 SVG）。

##### `render_dog_svg(dot_file_path: str) -> str`

渲染 DOT 文件为 SVG（Petri 网可视化）。

##### `render_full_report(report_data: Dict, output_path: str) -> None`

生成完整 HTML 报告。

```python
reporter = HTMLReporter()
reporter.render_full_report(report_data, output_path="data/outputs/report.html")
```

---

### 1.8 main.py

Python CLI 主程序。

```bash
python -m src.python.main [OPTIONS]
```

**命令行参数：**

| 参数 | 说明 | 示例 |
|------|------|------|
| `--input-xes <path>` | 输入 XES 事件日志路径 | `--input-xes data/log.xes` |
| `--pathway-xml <path>` | 标准临床路径 XML 定义路径 | `--pathway-xml data/pathway.xml` |
| `--output <path>` | 输出报告路径 | `--output data/outputs/result.json` |
| `--format <format>` | 输出格式：`json` / `html` / `cli`（默认 cli） | `--format html` |
| `--department <name>` | 仅分析指定科室 | `--department 外科` |
| `--config <path>` | 多院区配置文件路径 | `--config configs/pathway_configs.yaml` |
| `--hospital-id <id>` | 院区 ID | `--hospital-id hospital_a` |
| `--lang <lang>` | 输出语言：`zh`（默认）/ `en` | `--lang en` |
| `--max-workers <n>` | 并发工作进程数 | `--max-workers 4` |
| `--strict` | 严格模式：输入校验失败则退出 | `--strict` |
| `--generate-simulated-data` | 生成模拟数据模式 | `--generate-simulated-data` |
| `--mode <mode>` | 生成模式：`normal` / `deviated` | `--mode deviated` |
| `--deviation-config <path>` | 偏差注入配置文件 | `--deviation-config configs/deviation_rates.yaml` |
| `--output-dir <path>` | 模拟数据输出目录 | `--output-dir data/simulated_logs` |
| `--num-cases <n>` | 生成案例数量 | `--num-cases 100` |
| `--server` | 启动 API 服务器模式 | `--server` |

---

### 1.9 api_server.py

FastAPI REST API 服务器。

```bash
uvicorn src.python.api_server:app --host 0.0.0.0 --port 8000
```

#### API Endpoints

##### `POST /analyze`

上传 XES + XML 文件，执行分析。

**请求：**

```
Content-Type: multipart/form-data

xes_file: <XES 文件>
pathway_xml: <XML 文件>
department: <可选，科室过滤>
lang: <可选，语言 (zh/en)>
max_workers: <可选，并发数>
```

**响应：**

```json
{
  "report_id": "550e8400-e29b-41d4-a716-446655440000",
  "status": "completed",
  "summary": {
    "total_cases": 100,
    "compliance_rate": 0.85,
    "avg_fitness": 0.89,
    "total_deviations": 15
  }
}
```

##### `GET /report/{report_id}`

获取历史报告。

**响应：**

```json
{
  "report_id": "550e8400-e29b-41d4-a716-446655440000",
  "created_at": "2024-01-15T10:30:00",
  "summary": {...},
  "conformance_results": [...],
  "deviation_summary": {...}
}
```

##### `GET /health`

健康检查。

**响应：**

```json
{
  "status": "ok",
  "version": "1.0.0",
  "timestamp": "2024-01-15T10:30:00"
}
```

---

## 2. TypeScript API

### 2.1 CLI (cli.ts)

```bash
node dist/cli.js analyze [OPTIONS]
```

**命令参数：**

| 参数 | 说明 | 示例 |
|------|------|------|
| `--xes <path>` | 输入 XES 事件日志路径 | `--xes data/log.xes` |
| `--pathway-xml <path>` | 标准临床路径 XML 定义路径 | `--pathway-xml data/pathway.xml` |
| `--output <path>` | 输出报告路径 | `--output data/outputs/result.json` |
| `--format <format>` | 输出格式：`json` / `html` / `cli` | `--format json` |
| `--dept <name>` | 仅分析指定科室 | `--dept 外科` |
| `--lang <lang>` | 输出语言：`zh` / `en` | `--lang en` |

### 2.2 Web Server (web_server.ts)

```bash
node dist/web_server.js
```

**路由：**

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/` | 渲染可视化看板页面 |
| `GET` | `/api/report` | 返回当前报告 JSON |
| `GET` | `/health` | 健康检查 `{status: 'ok'}` |

---

## 3. 数据模型

### 3.1 JSON 报告结构

```typescript
interface AnalysisReport {
  report_id: string;
  created_at: string;
  summary: {
    total_cases: number;
    compliance_rate: number;      // 0.0 - 1.0
    avg_fitness: number;          // 0.0 - 1.0
    total_deviations: number;
  };
  conformance_results: ConformanceResult[];
  deviation_summary: DeviationSummary;
  department_compliance: Record<string, DepartmentStats>;
  process_model: ProcessModelInfo;
}

interface ConformanceResult {
  case_id: string;
  fitness: number;                 // 0.0 - 1.0
  skipped_activities: string[];
  extra_activities: string[];
  replayed_time: string;
  department: string;
}

interface DeviationSummary {
  skip_activities: DeviationItem[];
  reorder_activities: DeviationItem[];
  extra_activities: DeviationItem[];
}

interface DeviationItem {
  activity: string;
  count: number;
  severity: 'critical' | 'medium' | 'minor';
}

interface DepartmentStats {
  compliance_rate: number;
  cases: number;
  avg_fitness: number;
}

interface ProcessModelInfo {
  petri_net_places: number;
  petri_net_transitions: number;
  fitness: number;
  dot_file: string;
}
```

### 3.2 XES 事件日志格式

```xml
<?xml version="1.0" encoding="UTF-8"?>
<log>
  <trace>
    <string key="concept:name" value="case_001"/>
    <event>
      <string key="concept:name" value="入院评估"/>
      <date key="time:timestamp" value="2024-01-15T08:00:00+08:00"/>
      <string key="department" value="外科"/>
      <string key="resource" value="护士A"/>
    </event>
    <!-- more events -->
  </trace>
  <!-- more traces -->
</log>
```

### 3.3 XML 路径定义格式

```xml
<?xml version="1.0" encoding="UTF-8"?>
<pathway id="acute_appendicitis" name="急性阑尾炎临床路径">
  <activities>
    <activity id="a1" name="入院评估" duration_hours="24" department="急诊"/>
    <activity id="a2" name="术前检查" duration_hours="4" department="外科"/>
    <activity id="a3" name="手术" duration_hours="2" department="外科"/>
    <activity id="a4" name="术后观察" duration_hours="48" department="ICU"/>
    <activity id="a5" name="出院评估" duration_hours="24" department="外科"/>
  </activities>
  <transitions>
    <transition from="a1" to="a2" type="normal"/>
    <transition from="a2" to="a3" type="normal"/>
    <transition from="a3" to="a4" type="normal"/>
    <transition from="a4" to="a5" type="normal"/>
  </transitions>
</pathway>
```