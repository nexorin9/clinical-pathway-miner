# Clinical Pathway Miner 系统架构文档

## 1. 系统概述

Clinical Pathway Miner（临床路径变体挖掘与遵从度量化系统）是一款面向医院质控部门和信息科的数据分析工具，通过对接 HIS 医嘱事件日志，利用过程挖掘技术（pm4py）自动发现各科室实际执行的路径变体，与标准临床路径（XML 定义）进行一致性（Conformance）检测，量化各科室遵从率，挖掘系统性偏离模式。

## 2. 技术架构图

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                              Clinical Pathway Miner                               │
├─────────────────────────────────────────────────────────────────────────────────┤
│                                                                                  │
│  ┌────────────────┐    ┌─────────────────┐    ┌────────────────────────────┐ │
│  │  XES 事件日志   │───▶│ event_log       │───▶│    pm4py Process Miner     │ │
│  │  (HIS 医嘱)     │    │ _converter      │    │  discover_process_tree    │ │
│  └────────────────┘    └─────────────────┘    │  discover_petri_net        │ │
│                                                └──────────────┬───────────────┘ │
│  ┌────────────────┐                            │              │                │
│  │ XML 路径定义   │───▶┌─────────────────┐     ▼              ▼                │
│  │ (标准临床路径)  │    │ pathway_xml     │  ┌────────────────────────────┐  │
│  └────────────────┘    │ _parser         │──▶│  Conformance Checker       │  │
│                        └─────────────────┘   │  token_replay / TBR        │  │
│                                              └──────────────┬───────────────┘  │
│                                                              │                  │
│                                                              ▼                  │
│  ┌────────────────┐    ┌─────────────────┐    ┌────────────────────────────┐  │
│  │ deviation       │◀───│ deviation       │◀───│     输出报告               │  │
│  │ _analyzer       │    │ _analyzer       │    │  JSON / HTML / CLI        │  │
│  └────────────────┘    └─────────────────┘    └────────────────────────────┘  │
│                                                                                  │
│  ═══════════════════════════════════════════════════════════════════════════════│
│  Python 数据层：pm4py / pandas / numpy / matplotlib / seaborn / Jinja2 / graphviz│
│  Node.js CLI  ：Commander.js / D3.js / Express.js / EJS                        │
│  API 服务     ：FastAPI / uvicorn                                               │
│  容器化       ：Docker / docker-compose                                          │
│  持续集成     ：GitHub Actions                                                  │
│  国际化       ：i18n (en.json / zh.json)                                        │
│  配置管理     ：YAML / .env / python-dotenv                                      │
│  日志框架     ：Python logging / logs/pipeline.log                              │
│  并发处理     ：multiprocessing.Pool                                            │
│  ═══════════════════════════════════════════════════════════════════════════════│
└─────────────────────────────────────────────────────────────────────────────────┘
```

## 3. 模块职责与依赖关系

### 3.1 Python 核心模块（src/python/）

| 模块 | 文件 | 职责 | 依赖 |
|------|------|------|------|
| **路径定义解析** | `pathway_xml_parser.py` | 解析 XML 标准临床路径定义，构建 Petri 网结构（places, transitions, arcs） | xml.etree.ElementTree |
| **事件日志模拟** | `event_log_simulator.py` | 生成模拟 XES 事件日志，支持正常遵从和偏差注入模式（skip/reorder/extra） | pm4py, pandas |
| **事件日志转换** | `event_log_converter.py` | 读取 XES 文件，转换为 pm4py 兼容的 DataFrame，执行过滤和去重 | pm4py, pandas |
| **过程挖掘引擎** | `process_miner.py` | 封装 pm4py discover_process_tree/discover_petri_net，支持并发（multiprocessing.Pool） | pm4py, pandas, multiprocessing |
| **一致性检测** | `conformance_checker.py` | Token Replay 检测，计算 fitness score，汇总科室维度指标 | pm4py, pandas |
| **偏差分析引擎** | `deviation_analyzer.py` | TOP-K 偏差活动、系统性模式检测（关联规则）、严重度评分 | pandas, numpy |
| **HTML 报告生成** | `report_generator.py` | Jinja2 模板渲染，生成包含热力图、柱状图、Petri 网可视化的 HTML 报告 | Jinja2, matplotlib, seaborn, graphviz |
| **日志框架** | `logging_config.py` | 配置 Python logging（INFO 级别，控制台+文件双输出，写入 logs/pipeline.log） | logging |
| **国际化** | `i18n.py` | gettext 风格字符串替换，支持 --lang en/zh | json |
| **CLI 主程序** | `main.py` | 命令行入口（argparse），调用全链路，输出彩色 CLI 报告 | argparse, 所有上述模块 |
| **API 服务器** | `api_server.py` | FastAPI REST API（/analyze, /report/{report_id}, /health） | FastAPI, uvicorn |

### 3.2 TypeScript/Node.js 模块（src/typescript/）

| 模块 | 文件 | 职责 | 依赖 |
|------|------|------|------|
| **CLI 入口** | `cli.ts` | Commander.js CLI 包装，调用 Python 后端，格式化输出 | commander, child_process |
| **Web 服务** | `web_server.ts` | Express.js Web 看板（GET /, /api/report, /health） | express, ejs, d3 |
| **看板模板** | `views/dashboard.ejs` | EJS 可视化看板页面（热力图、柱状图、Petri 网查看器） | EJS 模板语法 |

### 3.3 数据流依赖链

```
XML 路径定义 (pathway_xml_parser.py)
    ↓ 输出：places, transitions, arcs (Petri 网元组)
    ↓
XES 事件日志 (event_log_converter.py)
    ↓ 输出：DataFrame (case_id, activity, timestamp, department, resource)
    ↓
pm4py 过程发现 (process_miner.py)
    ↓ 输出：Petri 网模型、过程树
    ↓
Conformance 检测 (conformance_checker.py)
    ↓ 输出：{case_id, fitness, skipped_activities, extra_activities, department}
    ↓
偏差分析 (deviation_analyzer.py)
    ↓ 输出：{top_deviated_activities, department_compliance, severity_score}
    ↓
报告生成 (report_generator.py / CLI / API)
    ↓ 输出：JSON / HTML / CLI 彩色报告
```

## 4. 配置体系

| 配置文件 | 路径 | 用途 |
|----------|------|------|
| `deviation_rates.yaml` | configs/ | 偏差注入比例（skip_rate, reorder_rate, extra_activity_rate） |
| `pathway_configs.yaml` | configs/ | 多院区路径映射（hospital_id → pathway_xml_path） |
| `.env` | 项目根目录 | 环境变量（PM4PY_MAX_CASES, DEFAULT_OUTPUT_DIR, LOG_LEVEL, SERVER_PORT） |
| `.env.example` | 项目根目录 | 环境变量模板 |
| `i18n/en.json` | i18n/ | 英文 locale 字符串 |
| `i18n/zh.json` | i18n/ | 中文 locale 字符串 |

## 5. 数据目录结构

```
clinical-pathway-miner/
├── data/
│   ├── simulated_logs/          # XES 事件日志（normal_log.xes, deviated_log.xes）
│   ├── pathway_definitions/      # XML 标准路径定义
│   │   ├── acute_appendicitis.xml
│   │   ├── laparoscopic_cholecystectomy.xml
│   │   └── cap_pneumonia.xml
│   ├── outputs/                 # JSON / HTML / DOT 报告输出
│   └── api_reports/             # API 模式报告存储（JSON）
├── logs/
│   └── pipeline.log             # Python pipeline 日志
```

## 6. 部署模式

### 6.1 本地 CLI 模式（推荐）

```bash
# Python 直接调用
source venv/bin/activate
python -m src.python.main --input-xes data/simulated_logs/normal_log.xes \
    --pathway-xml data/pathway_definitions/acute_appendicitis.xml --output result.json

# TypeScript CLI 包装
node dist/cli.js analyze --xes data/simulated_logs/normal_log.xes \
    --pathway-xml data/pathway_definitions/acute_appendicitis.xml --output result.json
```

### 6.2 API 服务器模式

```bash
source venv/bin/activate
uvicorn src.python.api_server:app --host 0.0.0.0 --port 8000

# REST API 端点
POST /analyze      # 上传 XES + XML，返回分析报告
GET /report/{id}   # 获取历史报告
GET /health        # 健康检查
```

### 6.3 Web 可视化看板

```bash
node dist/web_server.js
# 访问 http://localhost:3000
```

### 6.4 Docker 容器模式

```bash
docker build -t clinical-pathway-miner:latest .
docker-compose up -d
```

## 7. 技术选型理由

| 技术 | 选型理由 |
|------|----------|
| **pm4py** | 过程挖掘领域最成熟的 Python 库，支持过程发现、一致性检测、变体分析 |
| **FastAPI** | 现代化 Python ASGI 框架，自动生成 OpenAPI 文档，高性能 |
| **TypeScript + Node.js** | CLI 跨平台包装层，与 Python 解耦，便于非 Python 环境使用 |
| **multiprocessing.Pool** | 5000+ 案例场景下 pm4py discovery 可并行化，提升性能 |
| **Jinja2 + seaborn + graphviz** | 服务器端 HTML 报告生成，无需浏览器即可输出可视化图表 |
| **i18n** | 支持中英文输出，适应国内医院和海外用户 |