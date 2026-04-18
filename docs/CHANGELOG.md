# Changelog - 更新日志

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - 2024-04-18

### Added

#### 核心功能

- **路径 XML 定义解析器** (`pathway_xml_parser.py`)
  - 支持解析 XML 格式的标准临床路径定义
  - 支持转换为 Petri 网结构（places, transitions, arcs 元组）
  - 支持从 YAML 配置加载多院区路径定义

- **HIS 医嘱事件日志模拟器** (`event_log_simulator.py`)
  - 支持生成正常遵从事件日志（XES 格式）
  - 支持生成含系统性偏差的事件日志（XES 格式）
  - 偏差注入类型：跳过活动（skip）、重排序（reorder）、额外插入（extra）
  - 支持多病种路径（急性阑尾炎、腹腔镜胆囊切除术、社区获得性肺炎）

- **XES 事件日志读取与预处理** (`event_log_converter.py`)
  - 读取 XES 格式事件日志，转换为 pm4py 兼容的 DataFrame
  - 支持过滤时间差超过阈值的异常记录
  - 支持合并同一活动重复记录
  - 支持添加案例时长特征

- **pm4py 过程发现引擎** (`process_miner.py`)
  - 支持 Inductive Miner（默认）和 Heuristic Miner 算法
  - 支持发现过程树和 Petri 网
  - 支持模型持久化（pickle + DOT 文件）
  - 支持 multiprocessing.Pool 并发处理（大规模日志场景）

- **pm4py Conformance 检测引擎** (`conformance_checker.py`)
  - 支持 Token Replay 和 TBR（Token-Based Replay）算法
  - 计算每个案例的 fitness score、跳过的 activities、额外插入的 activities
  - 支持按科室汇总 conformance 指标
  - 支持计算路径遵从率

- **偏差模式分析与统计引擎** (`deviation_analyzer.py`)
  - 挖掘 TOP-K 最常偏离的活动
  - 按科室统计偏差率分布
  - 识别系统性偏差模式（关联规则）
  - 生成偏差严重度评分（critical / medium / minor）

#### 报告与可视化

- **HTML 报告生成器** (`report_generator.py`)
  - 基于 Jinja2 模板生成 HTML 报告
  - 包含概览卡片（总案例数、平均遵从率、偏差率分布）
  - 科室遵从率热力图（seaborn → base64 PNG）
  - TOP 偏差活动柱状图（SVG）
  - 过程模型 DOT → SVG 可视化嵌入
  - 偏差严重度分布饼图

- **CLI 彩色报告输出**
  - ANSI escape code 彩色输出
  - 遵从率颜色分级（绿色 > 0.85 / 黄色 0.60-0.85 / 红色 < 0.60）
  - 偏差活动列表缩进显示

- **Web 可视化看板** (Express.js + EJS)
  - 导航栏、概览统计卡片
  - 科室热力图（SVG 嵌入）
  - TOP 偏差柱状图（SVG 嵌入）
  - 过程模型查看器（DOT 渲染）

#### 系统集成

- **TypeScript CLI** (Commander.js)
  - 跨平台 CLI 包装，调用 Python 后端
  - 支持 --format json/html/cli 参数
  - 错误处理：Python not found、Python script error

- **REST API 服务器** (FastAPI)
  - `POST /analyze` - 上传 XES + XML，返回分析报告
  - `GET /report/{report_id}` - 获取历史报告
  - `GET /health` - 健康检查
  - CORS 中间件支持

- **国际化** (i18n)
  - 支持 `--lang en/zh` 中英文输出
  - `i18n/en.json` 和 `i18n/zh.json` locale 文件
  - gettext 风格的字符串替换

- **配置管理**
  - `.env` 文件支持（python-dotenv）
  - `configs/deviation_rates.yaml` - 偏差注入比例配置
  - `configs/pathway_configs.yaml` - 多院区路径映射

#### 运维支持

- **日志记录框架** (`logging_config.py`)
  - Python logging 配置（INFO 级别）
  - 控制台 + 文件双输出（`logs/pipeline.log`）
  - 时间戳 + 级别 + 消息格式

- **容器化支持**
  - `Dockerfile` - Python 3.11 + Node 18
  - `docker-compose.yml` - API + Web 服务
  - `.dockerignore` - 构建上下文优化

- **Shell 命令补全**
  - bash / zsh / fish 命令补全支持
  - `scripts/install_completions.bash` 安装脚本

- **持续集成**
  - `.github/workflows/ci.yml` - GitHub Actions CI
  - Python 测试 + TypeScript 构建
  - `scripts/run_pipeline.sh` - 全链路自动化脚本
  - `scripts/run_tests.sh` - 测试脚本

- **性能优化**
  - multiprocessing.Pool 并发处理（5000+ 案例场景）
  - `--max-workers` 参数控制并发数
  - 性能基准测试文档（`docs/performance_benchmark.md`）

### Changed

- **技术栈更新**
  - pm4py >= 3.0.0（过程挖掘）
  - pandas >= 2.0.0（数据处理）
  - TypeScript >= 5（CLI 编译）
  - FastAPI + uvicorn（API 服务器）

- **输入数据验证增强**
  - XES 文件格式校验（必需字段检查）
  - XML 路径定义校验（循环引用检测）
  - `--strict` 严格模式支持

### Fixed

- 偏差日志 compliance_rate 计算逻辑（已验证 < 0.75）
- 跳过活动计数验证
- 多院区配置加载路径解析

### Documentation

- **ARCHITECTURE.md** - 系统架构文档（模块职责、依赖关系、部署模式）
- **DEVELOPER_GUIDE.md** - 开发指南（环境搭建、本地测试、代码规范、调试）
- **API_REFERENCE.md** - API 参考文档（Python 模块 API、REST API、TypeScript API、数据模型）
- **CHANGELOG.md** - 更新日志
- **performance_benchmark.md** - 性能基准测试结果

### Technical Details

| 组件 | 技术 | 版本 |
|------|------|------|
| 过程挖掘 | pm4py | >= 3.0.0 |
| 数据处理 | pandas | >= 2.0.0 |
| 数值计算 | numpy | >= 1.24.0 |
| 可视化 | matplotlib, seaborn | >= 3.7.0, >= 0.12.0 |
| HTML 模板 | Jinja2 | >= 3.1.0 |
| Petri 网可视化 | graphviz | system |
| CLI | Commander.js | >= 12 |
| Web 服务 | Express.js | >= 4 |
| 看板模板 | EJS | >= 3 |
| Web 可视化 | D3.js | >= 7 |
| API 框架 | FastAPI | latest |
| API 服务器 | uvicorn | latest |
| 构建工具 | TypeScript | >= 5 |
| 容器化 | Docker | latest |

---

## 版本说明

- **MAJOR** version: 不兼容的 API 变更
- **MINOR** version: 向后兼容的功能新增
- **PATCH** version: 向后兼容的 bug 修复