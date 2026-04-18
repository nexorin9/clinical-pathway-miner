#!/bin/bash
# run_tests.sh - 运行所有测试
# 用法: bash scripts/run_tests.sh

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
TEST_LOG="$PROJECT_DIR/logs/test_output.log"

echo "=========================================="
echo "Clinical Pathway Miner - 测试套件"
echo "=========================================="
echo ""

# 创建日志目录
mkdir -p "$PROJECT_DIR/logs"

# 激活 Python 虚拟环境
if [ -d "$PROJECT_DIR/venv" ]; then
    source "$PROJECT_DIR/venv/bin/activate"
elif [ -d "$PROJECT_DIR/.venv" ]; then
    source "$PROJECT_DIR/.venv/bin/activate"
else
    echo "[错误] 未找到 Python 虚拟环境，请先运行 run_pipeline.sh 创建环境"
    exit 1
fi

echo "[1/3] 运行 Python 单元测试 (pytest)..."
cd "$PROJECT_DIR"
python -m pytest tests/ -v --tb=short 2>&1 | tee "$TEST_LOG"
PYTEST_EXIT=${PIPESTATUS[0]}

echo ""
echo "[2/3] TypeScript 类型检查..."
cd "$PROJECT_DIR"
npx tsc --noEmit 2>&1 | tee -a "$TEST_LOG"
TSC_EXIT=${PIPESTATUS[0]}

echo ""
echo "[3/3] TypeScript CLI 测试..."
cd "$PROJECT_DIR"
if [ -f "dist/cli.js" ]; then
    node dist/cli.js analyze --help > /dev/null 2>&1
    TS_CLI_EXIT=$?
else
    npx tsc
    node dist/cli.js analyze --help > /dev/null 2>&1
    TS_CLI_EXIT=$?
fi

echo ""
echo "=========================================="
echo "测试结果汇总"
echo "=========================================="
echo "pytest 退出码: $PYTEST_EXIT"
echo "tsc    退出码: $TSC_EXIT"
echo "CLI    退出码: $TS_CLI_EXIT"
echo "详细日志: $TEST_LOG"
echo ""

if [ $PYTEST_EXIT -eq 0 ] && [ $TSC_EXIT -eq 0 ] && [ $TS_CLI_EXIT -eq 0 ]; then
    echo "✓ 所有测试通过"
    exit 0
else
    echo "✗ 部分测试失败，请查看日志"
    exit 1
fi
