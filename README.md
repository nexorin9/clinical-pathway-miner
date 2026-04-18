# Clinical Pathway Miner

临床路径变体挖掘与遵从度量化系统。

## 项目简介

对接 HIS 医嘱事件日志，用 pm4py 过程挖掘自动发现各科室实际执行的路径变体，与标准临床路径（XML 定义）做 conformance 检测，量化各科室遵从率，挖掘系统性偏离模式，输出科室级热力图和 CLI 偏差报告。

## 技术架构

```
┌─────────────────────────────────────────────────────────────────────────┐
│                           Clinical Pathway Miner                        │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                          │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────────────────┐  │
│  │  XES 事件日志 │───▶│ event_log    │───▶│   pm4py Process Miner    │  │
│  │  (HIS 医嘱)   │    │ _converter   │    │  discover_process_tree  │  │
│  └──────────────┘    └──────────────┘    │  discover_petri_net      │  │
│                                          └──────────────┬───────────┘  │
│  ┌──────────────┐                            │                     │  │
│  │ XML 路径定义  │───▶┌──────────────┐         ▼                     │  │
│  │ (标准临床路径) │    │ pathway_xml │    ┌──────────────────────┐   │  │
│  └──────────────┘    │ _parser      │───▶│  Conformance Checker  │   │  │
│                     └──────────────┘    │  token_replay / TBR    │   │  │
│                                          └───────────┬────────────┘   │  │
│                                                      │                 │  │
│                                                      ▼                 │  │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────────────────┐  │
│  │ deviation    │◀───│ deviation    │◀───│   输出报告               │  │
│  │ _analyzer    │    │ _analyzer    │    │   JSON / HTML / CLI     │  │
│  └──────────────┘    └──────────────┘    └──────────────────────────┘  │
│                                                                          │
│  Python 数据层：pm4py / pandas / numpy / matplotlib / seaborn / Jinja2  │
│  Node.js CLI  ：Commander.js / D3.js / Express.js / EJS                │
└─────────────────────────────────────────────────────────────────────────┘
```

## 核心模块

```
clinical-pathway-miner/
├── src/
│   ├── python/            # Python 核心模块
│   │   ├── pathway_xml_parser.py      # XML 路径定义解析 → Petri 网结构
│   │   ├── event_log_simulator.py     # 事件日志模拟器（正常/偏差注入）
│   │   ├── event_log_converter.py     # XES → DataFrame 转换与预处理
│   │   ├── process_miner.py           # pm4py 过程发现引擎
│   │   ├── conformance_checker.py     # Conformance token replay 检测
│   │   ├── deviation_analyzer.py      # 偏差模式分析与严重度评分
│   │   ├── report_generator.py        # HTML 报告生成（Jinja2 模板）
│   │   ├── logging_config.py           # 日志记录框架
│   │   └── main.py                    # Python CLI 主程序
│   └── typescript/       # TypeScript CLI 与 Web 服务
│       ├── cli.ts                    # Commander.js CLI 入口
│       ├── web_server.ts             # Express Web 服务（看板）
│       └── views/dashboard.ejs       # EJS 可视化看板模板
├── data/
│   ├── simulated_logs/     # XES 事件日志（normal_log.xes / deviated_log.xes）
│   ├── pathway_definitions/ # XML 标准路径定义（急性阑尾炎/胆囊切除术/肺炎）
│   └── outputs/            # JSON / HTML 报告输出目录
├── tests/              # pytest 单元测试
├── configs/            # YAML 配置文件（偏差率、多院区）
├── scripts/            # bash 自动化脚本
├── i18n/               # 国际化 locale（en.json / zh.json）
├── docs/               # 技术文档
└── .github/workflows/  # GitHub Actions CI 配置
```

## 安装使用

### 环境要求

- Python 3.11+（含 pip）
- Node.js 18+（含 npm）
- pm4py >= 3.0.0
- graphviz（系统包，用于 Petri 网可视化）

### 安装步骤

#### 1. 克隆项目

```bash
git clone <repository-url>
cd clinical-pathway-miner
```

#### 2. Python 环境（推荐使用虚拟环境）

```bash
# 创建虚拟环境
python -m venv venv

# 激活虚拟环境
# Linux/macOS:
source venv/bin/activate
# Windows (PowerShell):
.\venv\Scripts\Activate.ps1
# Windows (CMD):
venv\Scripts\activate.bat

# 安装 Python 依赖
pip install -r requirements.txt
```

#### 3. Node.js 环境

```bash
# 安装 Node.js 依赖
npm install

# 构建 TypeScript（生成 dist/ 目录）
npm run build
```

#### 4. 验证安装

```bash
# 验证 Python 依赖
python -c "import pm4py; print('pm4py version:', pm4py.__version__)"

# 验证 TypeScript 构建
node dist/cli.js --help
```

### 完整使用示例

#### 方式一：Python CLI（推荐，直接调用核心引擎）

```bash
# 激活虚拟环境
source venv/bin/activate  # Windows: venv\Scripts\activate

# 全链路分析（JSON 输出）
python -m src.python.main \
    --input-xes data/simulated_logs/normal_log.xes \
    --pathway-xml data/pathway_definitions/acute_appendicitis.xml \
    --output data/outputs/result.json

# 全链路分析（HTML 报告）
python -m src.python.main \
    --input-xes data/simulated_logs/deviated_log.xes \
    --pathway-xml data/pathway_definitions/acute_appendicitis.xml \
    --output data/outputs/report.html \
    --format html

# 指定科室分析
python -m src.python.main \
    --input-xes data/simulated_logs/deviated_log.xes \
    --pathway-xml data/pathway_definitions/acute_appendicitis.xml \
    --output data/outputs/surgical_result.json \
    --department 外科

# 仅 CLI 彩色输出（不写文件）
python -m src.python.main \
    --input-xes data/simulated_logs/deviated_log.xes \
    --pathway-xml data/pathway_definitions/acute_appendicitis.xml
```

#### 方式二：TypeScript CLI（跨平台包装）

```bash
# 分析并输出 JSON
node dist/cli.js analyze \
    --xes data/simulated_logs/deviated_log.xes \
    --pathway-xml data/pathway_definitions/acute_appendicitis.xml \
    --output data/outputs/ts_result.json \
    --format json

# 分析并输出 HTML
node dist/cli.js analyze \
    --xes data/simulated_logs/deviated_log.xes \
    --pathway-xml data/pathway_definitions/acute_appendicitis.xml \
    --output data/outputs/ts_report.html \
    --format html

# 查看帮助
node dist/cli.js analyze --help
```

#### 方式三：启动 Web 可视化看板

```bash
# 先确保存在分析结果 JSON（看板读取此文件）
node dist/web_server.js

# 访问 http://localhost:3000 查看可视化看板
# 看板路由：
#   GET /              → HTML 可视化看板
#   GET /api/report    → 返回分析报告 JSON
#   GET /health        → 健康检查 {status: 'ok'}
```

#### 方式四：生成示例数据（不依赖真实 HIS 系统）

```bash
source venv/bin/activate

# 生成正常遵从事件日志（100 案例）
python -m src.python.main \
    --generate-simulated-data \
    --output-dir data/simulated_logs \
    --mode normal \
    --num-cases 100

# 生成含偏差事件日志（100 案例）
python -m src.python.main \
    --generate-simulated-data \
    --output-dir data/simulated_logs \
    --mode deviated \
    --num-cases 100 \
    --deviation-config configs/deviation_rates.yaml
```

### CLI 参数说明

| 参数 | 说明 | 示例 |
|------|------|------|
| `--input-xes <path>` | 输入 XES 事件日志路径 | `--input-xes data/simulated_logs/normal_log.xes` |
| `--pathway-xml <path>` | 标准临床路径 XML 定义路径 | `--pathway-xml data/pathway_definitions/acute_appendicitis.xml` |
| `--output <path>` | 输出报告路径（JSON/HTML） | `--output data/outputs/result.json` |
| `--format <format>` | 输出格式：`json` / `html` / `cli`（默认 cli） | `--format html` |
| `--department <name>` | 仅分析指定科室案例 | `--department 外科` |
| `--config <path>` | 多院区配置文件路径 | `--config configs/pathway_configs.yaml` |
| `--lang <lang>` | 输出语言：`zh`（默认）/ `en` | `--lang en` |
| `--max-workers <n>` | 并发工作进程数（大规模日志） | `--max-workers 4` |
| `--strict` | 严格模式：输入校验失败则退出 | `--strict` |
| `--generate-simulated-data` | 生成模拟数据模式（不执行分析） | `--generate-simulated-data` |
| `--mode <mode>` | 生成模式：`normal` / `deviated` | `--mode deviated` |
| `--deviation-config <path>` | 偏差注入配置文件 | `--deviation-config configs/deviation_rates.yaml` |

## 输出格式说明

### JSON 报告结构

```json
{
  "summary": {
    "total_cases": 100,
    "compliance_rate": 0.85,
    "avg_fitness": 0.89,
    "total_deviations": 15
  },
  "conformance_results": [
    {
      "case_id": "case_001",
      "fitness": 0.95,
      "skipped_activities": [],
      "extra_activities": [],
      "replayed_time": "2024-01-15T10:30:00",
      "department": "外科"
    }
  ],
  "deviation_summary": {
    "skip_activities": [
      {"activity": "术前检查", "count": 8, "severity": "high"}
    ],
    "reorder_activities": [
      {"activity": "抗生素给药", "count": 5, "severity": "medium"}
    ],
    "extra_activities": [
      {"activity": "额外检验", "count": 3, "severity": "low"}
    ]
  },
  "department_compliance": {
    "外科": {"compliance_rate": 0.92, "cases": 35},
    "内科": {"compliance_rate": 0.78, "cases": 40},
    "ICU": {"compliance_rate": 0.85, "cases": 25}
  },
  "process_model": {
    "petri_net_places": 12,
    "petri_net_transitions": 10,
    "fitness": 0.89,
    "dot_file": "data/outputs/process_model.dot"
  }
}
```

### HTML 报告内容

| 模块 | 说明 |
|------|------|
| 概览卡片 | 总案例数、平均遵从率、偏差率分布、严重度评分 |
| 科室遵从率热力图 | 各科室遵从率 seaborn 热力图（base64 PNG） |
| TOP 偏差活动柱状图 | 最常被跳过/重排/插入的活动（SVG） |
| 过程模型可视化 | DOT → SVG 渲染的 Petri 网过程模型 |
| 偏差严重度分布饼图 | 严重 / 中等 / 轻微偏差占比 |

### CLI 彩色输出

默认 CLI 模式输出彩色报告（ANSI escape code）：

- **遵从率 > 0.85**：绿色（正常）
- **遵从率 0.60–0.85**：黄色（警告）
- **遵从率 < 0.60**：红色（严重偏差）

### Web 看板

访问 `http://localhost:3000` 实时查看：

- 概览统计卡片（总案例、遵从率、偏差数）
- 科室热力图（SVG 嵌入）
- TOP 偏差柱状图（SVG 嵌入）
- 过程模型查看器（DOT 渲染）

## 示例数据说明

| 文件 | 路径 | 说明 |
|------|------|------|
| 急性阑尾炎路径 | `data/pathway_definitions/acute_appendicitis.xml` | 入院评估→检查→诊断→抗生素→手术→术后→出院 |
| 腹腔镜胆囊切除术路径 | `data/pathway_definitions/laparoscopic_cholecystectomy.xml` | 入院→检查→手术→ICU→恢复→出院 |
| 社区获得性肺炎路径 | `data/pathway_definitions/cap_pneumonia.xml` | 入院→病原学检查→抗感染→支持治疗→评估→出院 |
| 正常事件日志 | `data/simulated_logs/normal_log.xes` | 100 案例，正常遵从，含正常变体 |
| 偏差事件日志 | `data/simulated_logs/deviated_log.xes` | 100 案例，含系统性偏差（跳过活动、重排序、插入） |

### 偏差注入类型

| 偏差类型 | 比例 | 说明 |
|----------|------|------|
| 跳过活动（skip） | 10% | 跳过术前检查等关键活动 |
| 重排序（reorder） | 5% | 活动执行顺序颠倒（如先出院评估再手术） |
| 额外插入（extra） | 5% | 插入标准路径中不存在的额外活动 |

## 技术栈

| 层级 | 技术 | 用途 |
|------|------|------|
| Python 数据层 | pm4py >= 3.0.0 | 过程挖掘、Petri 网发现、Conformance 检测 |
| Python 数据层 | pandas >= 2.0.0 | 事件日志 DataFrame 处理 |
| Python 数据层 | numpy >= 1.24.0 | 数值计算 |
| Python 可视化 | matplotlib >= 3.7.0, seaborn >= 0.12.0 | 热力图、柱状图、饼图 |
| Python 报告 | Jinja2 >= 3.1.0, graphviz | HTML 模板渲染、Petri 网可视化 |
| Python 配置 | PyYAML >= 6.0 | YAML 配置文件解析 |
| Node.js CLI | Commander.js >= 12 | CLI 命令解析 |
| Node.js Web | Express.js >= 4, EJS >= 3 | Web 服务、模板渲染 |
| Node.js 可视化 | D3.js >= 7 | Web 端数据可视化 |
| 构建工具 | TypeScript >= 5, ts-node >= 10 | TypeScript 编译与运行 |

## 项目背景

临床路径（Clinical Pathway）是医院为规范诊疗流程而制定的标准化的、已循证医学证据和临床实践为指导的主动工作量表。本工具帮助医院管理者和质控部门发现实际执行与标准路径之间的系统性偏差，为持续改进提供数据支撑。

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
