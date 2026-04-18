#!/bin/bash
# verify_build.sh - Build verification script for Clinical Pathway Miner
# This script verifies all build artifacts and runs smoke tests

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
cd "$PROJECT_ROOT"

echo "=========================================="
echo "Clinical Pathway Miner - Build Verification"
echo "=========================================="
echo ""

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Track failures
FAILURES=0

# Function to report status
report_status() {
    if [ $1 -eq 0 ]; then
        echo -e "${GREEN}[PASS]${NC} $2"
    else
        echo -e "${RED}[FAIL]${NC} $2"
        FAILURES=$((FAILURES + 1))
    fi
}

echo "--- Step 1: TypeScript Build ---"
if [ -f "dist/cli.js" ] && [ -f "dist/web_server.js" ]; then
    report_status 0 "TypeScript build artifacts exist"
else
    report_status 1 "TypeScript build artifacts missing"
fi

# Check file sizes
CLI_SIZE=$(stat -c%s "dist/cli.js" 2>/dev/null || stat -f%z "dist/cli.js" 2>/dev/null)
WEB_SIZE=$(stat -c%s "dist/web_server.js" 2>/dev/null || stat -f%z "dist/web_server.js" 2>/dev/null)
echo "  cli.js: $CLI_SIZE bytes"
echo "  web_server.js: $WEB_SIZE bytes"

echo ""
echo "--- Step 2: Python Virtual Environment ---"
if [ -d "venv" ]; then
    report_status 0 "Python virtual environment exists"
else
    report_status 1 "Python virtual environment not found"
fi

echo ""
echo "--- Step 3: Required Files Check ---"
REQUIRED_FILES=(
    "README.md"
    "requirements.txt"
    "package.json"
    "Dockerfile"
    "docker-compose.yml"
    ".gitignore"
)

for file in "${REQUIRED_FILES[@]}"; do
    if [ -f "$file" ]; then
        report_status 0 "$file exists"
    else
        report_status 1 "$file missing"
    fi
done

echo ""
echo "--- Step 4: Python Full Pipeline Smoke Test ---"
PYTHON_CMD="./venv/Scripts/python"
if [ ! -f "./venv/Scripts/python" ]; then
    PYTHON_CMD="python"
fi

if $PYTHON_CMD -m src.python.main --input-xes data/simulated_logs/normal_log.xes --pathway-xml data/pathway_definitions/acute_appendicitis.xml --output-json data/outputs/smoke_verify.json 2>&1 >/dev/null; then
    report_status 0 "Python pipeline smoke test passed"
else
    report_status 1 "Python pipeline smoke test failed"
fi

echo ""
echo "--- Step 5: TypeScript CLI Test ---"
if node dist/cli.js --help >/dev/null 2>&1; then
    report_status 0 "TypeScript CLI executable test passed"
else
    report_status 1 "TypeScript CLI executable test failed"
fi

echo ""
echo "--- Step 6: Test Data Existence ---"
TEST_DATA=(
    "data/simulated_logs/normal_log.xes"
    "data/simulated_logs/deviated_log.xes"
    "data/pathway_definitions/acute_appendicitis.xml"
    "data/pathway_definitions/laparoscopic_cholecystectomy.xml"
    "data/pathway_definitions/cap_pneumonia.xml"
)

for data in "${TEST_DATA[@]}"; do
    if [ -f "$data" ]; then
        report_status 0 "$data exists"
    else
        report_status 1 "$data missing"
    fi
done

echo ""
echo "--- Step 7: Configuration Files ---"
CONFIG_FILES=(
    "configs/deviation_rates.yaml"
    "configs/pathway_configs.yaml"
    ".env.example"
)

for cfg in "${CONFIG_FILES[@]}"; do
    if [ -f "$cfg" ]; then
        report_status 0 "$cfg exists"
    else
        report_status 1 "$cfg missing"
    fi
done

echo ""
echo "=========================================="
if [ $FAILURES -eq 0 ]; then
    echo -e "${GREEN}All verification checks passed!${NC}"
    echo "=========================================="
    exit 0
else
    echo -e "${RED}$FAILURES verification check(s) failed${NC}"
    echo "=========================================="
    exit 1
fi