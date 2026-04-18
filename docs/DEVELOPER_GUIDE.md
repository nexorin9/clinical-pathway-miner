# Developer Guide - 开发指南

## 1. 开发环境搭建

### 1.1 环境要求

- Python 3.11+（含 pip）
- Node.js 18+（含 npm）
- Git
- graphviz（系统包，用于 Petri 网可视化）

### 1.2 克隆项目

```bash
git clone <repository-url>
cd clinical-pathway-miner
```

### 1.3 Python 环境配置

```bash
# 创建虚拟环境（推荐）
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

# 验证 pm4py 安装
python -c "import pm4py; print('pm4py version:', pm4py.__version__)"
```

### 1.4 Node.js 环境配置

```bash
# 安装 Node.js 依赖
npm install

# TypeScript 类型定义（如需）
npm install -D @types/node

# 构建 TypeScript
npm run build

# 验证构建产物
ls dist/
```

### 1.5 环境变量配置

```bash
# 复制环境变量模板
cp .env.example .env

# 编辑 .env（如需自定义）
# PM4PY_MAX_CASES=10000
# DEFAULT_OUTPUT_DIR=./data/outputs
# LOG_LEVEL=INFO
# SERVER_PORT=8000
```

## 2. 本地测试

### 2.1 运行 Python 单元测试

```bash
# 激活虚拟环境
source venv/bin/activate

# 运行全部测试（verbose 模式）
pytest tests/ -v --tb=short

# 运行特定测试文件
pytest tests/test_pathway_xml_parser.py -v

# 运行特定测试用例
pytest tests/test_pathway_xml_parser.py::test_parse_simple_pathway -v

# 查看测试覆盖
pytest tests/ --cov=src.python --cov-report=html --cov-report=term-missing
open htmlcov/index.html  # 查看 HTML 格式覆盖率报告
```

### 2.2 运行 TypeScript 测试

```bash
# 运行 Jest 测试
npm test

# TypeScript 类型检查
npx tsc --noEmit

# 构建验证
npm run build
```

### 2.3 端到端测试（Full Pipeline）

```bash
# 激活虚拟环境
source venv/bin/activate

# 生成示例数据
python -m src.python.main \
    --generate-simulated-data \
    --output-dir data/simulated_logs \
    --mode normal \
    --num-cases 100

# 全链路分析（正常日志）
python -m src.python.main \
    --input-xes data/simulated_logs/normal_log.xes \
    --pathway-xml data/pathway_definitions/acute_appendicitis.xml \
    --output data/outputs/e2e_result.json \
    --format json

# 全链路分析（偏差日志）
python -m src.python.main \
    --input-xes data/simulated_logs/deviated_log.xes \
    --pathxy-xml data/pathway_definitions/acute_appendicitis.xml \
    --output data/outputs/e2e_deviated_result.json \
    --format json

# 验证 compliance_rate
# 正常日志应 > 0.85
# 偏差日志应 < 0.75
```

### 2.4 API 服务器测试

```bash
# 激活虚拟环境
source venv/bin/activate

# 启动 API 服务器（后台）
uvicorn src.python.api_server:app --host 0.0.0.0 --port 8000 &

# 健康检查
curl http://localhost:8000/health

# 上传分析
curl -X POST http://localhost:8000/analyze \
    -F "xes_file=@data/simulated_logs/normal_log.xes" \
    -F "pathway_xml=@data/pathway_definitions/acute_appendicitis.xml"

# 获取历史报告
curl http://localhost:8000/report/<report_id>

# 停止服务器
pkill -f uvicorn
```

### 2.5 Web 看板测试

```bash
# 先运行分析生成 JSON 报告
python -m src.python.main \
    --input-xes data/simulated_logs/deviated_log.xes \
    --pathway-xml data/pathway_definitions/acute_appendicitis.xml \
    --output data/outputs/web_report.json

# 启动 Web 服务器
node dist/web_server.js

# 访问 http://localhost:3000 查看看板
```

## 3. 代码规范

### 3.1 Python 代码规范

- **风格**：遵循 PEP 8，使用 ruff 进行代码检查
- **类型注解**：函数参数和返回值应包含类型注解
- **Docstring**：每个模块、类、公共函数应包含 docstring
- **异常处理**：使用具体异常类型，避免裸露的 `except:`

```python
def parse_pathway_xml(file_path: str) -> PathwayNode:
    """
    解析 XML 路径定义文件。

    Args:
        file_path: XML 文件路径

    Returns:
        PathwayNode 对象

    Raises:
        FileNotFoundError: 文件不存在
        ET.ParseError: XML 解析失败
    """
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"XML 文件不存在: {file_path}")
    # ...
```

### 3.2 TypeScript 代码规范

- **风格**：遵循 ESLint + Prettier 配置
- **类型注解**：使用 TypeScript 严格模式，避免 `any` 类型
- **错误处理**：使用 `try/catch` 配合明确的错误类型

```typescript
interface AnalyzeOptions {
  xesPath: string;
  pathwayXmlPath: string;
  outputPath?: string;
  format: 'json' | 'html' | 'cli';
}

export async function analyze(options: AnalyzeOptions): Promise<void> {
  // implementation
}
```

### 3.3 提交规范

```
<type>(<scope>): <subject>

Types:
  feat:     新功能
  fix:      Bug 修复
  docs:     文档更新
  style:    代码格式（不影响功能）
  refactor: 重构
  test:     测试相关
  chore:    构建/工具相关

Examples:
  feat(conformance): add TBR algorithm support
  fix(xml_parser): handle empty activity list
  docs(api): add /report endpoint documentation
```

## 4. 目录结构规范

```
clinical-pathway-miner/
├── src/
│   ├── python/          # Python 源码
│   │   ├── __init__.py
│   │   ├── main.py     # CLI 入口（argparse）
│   │   └── *.py        # 各核心模块
│   └── typescript/      # TypeScript 源码
│       ├── cli.ts       # CLI 入口
│       ├── web_server.ts
│       └── views/       # EJS 模板
├── tests/              # pytest 测试（与 src 同级结构）
│   ├── test_*.py
│   └── conftest.py
├── data/               # 示例数据（提交到 Git）
│   ├── simulated_logs/
│   └── pathway_definitions/
├── docs/               # 技术文档
├── scripts/            # 自动化脚本
├── configs/            # 配置文件
└── i18n/               # 国际化资源
```

## 5. 添加新模块指南

### 5.1 添加新的 Python 模块

1. 在 `src/python/` 创建新模块文件
2. 添加 `__init__.py` 导出（如需要）
3. 在 `tests/` 创建对应测试文件
4. 在 `main.py` 中集成（如适用）
5. 更新 `requirements.txt`（如有新依赖）

```python
# src/python/new_module.py
"""新模块说明"""

class NewClass:
    def __init__(self, config: dict):
        self.config = config

    def process(self, data: DataFrame) -> DataFrame:
        """处理数据"""
        # implementation
        return data
```

### 5.2 添加新的 TypeScript 模块

1. 在 `src/typescript/` 创建新文件
2. 更新 `tsconfig.json`（如修改 rootDir/outDir）
3. 运行 `npm run build` 验证
4. 更新 `package.json` scripts（如需要）

### 5.3 添加新的测试

```bash
# pytest 约定：tests/ 目录下 test_*.py 文件
# 使用 pytest fixture 管理测试依赖

# tests/conftest.py
import pytest
from src.python.pathway_xml_parser import PathwayParser

@pytest.fixture
def sample_pathway_xml(tmp_path):
    xml_content = """<?xml version="1.0"?>
    <pathway>
        <activities>
            <activity id="a1" name="入院评估"/>
        </activities>
    </pathway>"""
    p = tmp_path / "test.xml"
    p.write_text(xml_content)
    return str(p)
```

## 6. 调试指南

### 6.1 Python 调试

```bash
# 激活虚拟环境
source venv/bin/activate

# 查看详细日志
python -m src.python.main --input-xes data/simulated_logs/normal_log.xes \
    --pathway-xml data/pathway_definitions/acute_appendicitis.xml \
    --output result.json 2>&1 | tee debug.log

# 检查日志文件
tail -f logs/pipeline.log

# Python 调试器
python -m pdb -m src.python.main --args...

# VS Code 调试配置 (.vscode/launch.json)
{
    "version": "0.2.0",
    "configurations": [
        {
            "name": "Python: Current File",
            "type": "python",
            "request": "launch",
            "program": "${workspaceFolder}/venv/bin/python",
            "args": ["-m", "src.python.main", "--input-xes", "data/simulated_logs/normal_log.xes",
                     "--pathway-xml", "data/pathway_definitions/acute_appendicitis.xml"]
        }
    ]
}
```

### 6.2 TypeScript 调试

```bash
# 查看构建输出
npx tsc --pretty

# 逐步调试
node --inspect dist/cli.js analyze --xes data/simulated_logs/normal_log.xes \
    --pathway-xml data/pathway_definitions/acute_appendicitis.xml
```

## 7. 性能分析与优化

### 7.1 Python 性能分析

```bash
# 激活虚拟环境
source venv/bin/activate

# 使用 cProfile
python -m cProfile -s cumulative -m src.python.main \
    --input-xes data/simulated_logs/large_log.xes \
    --pathway-xml data/pathway_definitions/acute_appendicitis.xml 2>&1 | head -30

# 使用 memory_profiler
pip install memory_profiler
python -m memory_profiler src/python/main.py \
    --input-xes data/simulated_logs/large_log.xes \
    --pathway-xml data/pathway_definitions/acute_appendicitis.xml
```

### 7.2 性能基准测试

```bash
# 运行内置基准测试
python -c "
import time
from src.python.event_log_simulator import EventLogSimulator
from src.python.process_miner import ProcessMiner

for num_cases in [100, 500, 1000, 5000]:
    # 生成日志
    sim = EventLogSimulator()
    # ... (见 docs/performance_benchmark.md)
"
```

## 8. CI/CD 流水线

### 8.1 本地运行 CI 检查

```bash
# 运行完整 CI 检查
bash scripts/run_pipeline.sh

# 仅运行测试
bash scripts/run_tests.sh

# 验证构建产物
bash scripts/verify_build.sh
```

### 8.2 GitHub Actions

```yaml
# .github/workflows/ci.yml
jobs:
  test_python:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Setup Python
        uses: actions/setup-python@v5
        with:
          python-version: '3.11'
      - name: Install dependencies
        run: |
          python -m venv venv
          source venv/bin/activate
          pip install -r requirements.txt
      - name: Run tests
        run: pytest tests/ -v

  test_typescript:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Setup Node.js
        uses: actions/setup-node@v4
        with:
          node-version: '18'
      - name: Install dependencies
        run: npm install
      - name: Build
        run: npm run build
      - name: Test
        run: npm test
```

## 9. 常见问题

### Q: pm4py 导入失败

```bash
# 确认虚拟环境已激活
source venv/bin/activate
pip install pm4py --upgrade
python -c "import pm4py; print(pm4py.__version__)"
```

### Q: graphviz 渲染失败

```bash
# Ubuntu/Debian:
sudo apt-get install graphviz

# macOS:
brew install graphviz

# Windows: 从 https://graphviz.org/download/ 下载安装
```

### Q: 内存不足（5000+ 案例）

```bash
# 使用 --max-workers 限制并发
python -m src.python.main --input-xes large_log.xes \
    --pathway-xml pathway.xml --output result.json --max-workers 2
```

### Q: API 服务器端口被占用

```bash
# 修改端口
uvicorn src.python.api_server:app --port 8001

# 或设置环境变量
SERVER_PORT=8001 uvicorn src.python.api_server:app
```