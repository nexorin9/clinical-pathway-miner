#!/bin/bash
# run_pipeline.sh - 临床路径挖掘全链路脚本
# 用法: bash scripts/run_pipeline.sh [normal|deviated|both]

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
OUTPUT_DIR="$PROJECT_DIR/data/outputs"
LOG_DIR="$PROJECT_DIR/logs"

MODE="${1:-both}"

echo "=========================================="
echo "Clinical Pathway Miner - 全链路执行"
echo "=========================================="
echo "模式: $MODE"
echo "项目目录: $PROJECT_DIR"
echo ""

# 创建必要目录
mkdir -p "$OUTPUT_DIR" "$LOG_DIR" "$PROJECT_DIR/logs"

# 激活 Python 虚拟环境
if [ -d "$PROJECT_DIR/venv" ]; then
    echo "[1/6] 激活 Python 虚拟环境..."
    source "$PROJECT_DIR/venv/bin/activate"
elif [ -d "$PROJECT_DIR/.venv" ]; then
    echo "[1/6] 激活 Python 虚拟环境..."
    source "$PROJECT_DIR/.venv/bin/activate"
else
    echo "[1/6] 创建 Python 虚拟环境..."
    python -m venv "$PROJECT_DIR/venv"
    source "$PROJECT_DIR/venv/bin/activate"
    pip install --upgrade pip
    pip install -r "$PROJECT_DIR/requirements.txt"
fi

echo "[2/6] 安装 Python 依赖..."
pip install -r "$PROJECT_DIR/requirements.txt" -q

echo "[3/6] 生成示例数据..."
python -m src.python.main \
    --generate-simulated-data \
    --output-dir "$PROJECT_DIR/data/simulated_logs" \
    --mode normal \
    --num-cases 50 \
    2>&1 | tee "$LOG_DIR/generate_normal.log"

python -m src.python.main \
    --generate-simulated-data \
    --output-dir "$PROJECT_DIR/data/simulated_logs" \
    --mode deviated \
    --num-cases 50 \
    --deviation-config "$PROJECT_DIR/configs/deviation_rates.yaml" \
    2>&1 | tee "$LOG_DIR/generate_deviated.log"

echo "[4/6] 全链路分析（正常日志）..."
python -m src.python.main \
    --input-xes "$PROJECT_DIR/data/simulated_logs/normal_log.xes" \
    --pathway-xml "$PROJECT_DIR/data/pathway_definitions/acute_appendicitis.xml" \
    --output "$OUTPUT_DIR/normal_result.json" \
    --format json \
    2>&1 | tee "$LOG_DIR/analyze_normal.log"

python -m src.python.main \
    --input-xes "$PROJECT_DIR/data/simulated_logs/normal_log.xes" \
    --pathway-xml "$PROJECT_DIR/data/pathway_definitions/acute_appendicitis.xml" \
    --output "$OUTPUT_DIR/normal_report.html" \
    --format html \
    2>&1 | tee -a "$LOG_DIR/analyze_normal.log"

echo "[5/6] 全链路分析（偏差日志）..."
python -m src.python.main \
    --input-xes "$PROJECT_DIR/data/simulated_logs/deviated_log.xes" \
    --pathway-xml "$PROJECT_DIR/data/pathway_definitions/acute_appendicitis.xml" \
    --output "$OUTPUT_DIR/deviated_result.json" \
    --format json \
    2>&1 | tee "$LOG_DIR/analyze_deviated.log"

python -m src.python.main \
    --input-xes "$PROJECT_DIR/data/simulated_logs/deviated_log.xes" \
    --pathway-xml "$PROJECT_DIR/data/pathway_definitions/acute_appendicitis.xml" \
    --output "$OUTPUT_DIR/deviated_report.html" \
    --format html \
    2>&1 | tee -a "$LOG_DIR/analyze_deviated.log"

echo "[6/6] 多病种路径测试..."
for pathway in laparoscopic_cholecystectomy cap_pneumonia; do
    case "$pathway" in
        laparoscopic_cholecystectomy)
            xml_file="$PROJECT_DIR/data/pathway_definitions/laparoscopic_cholecystectomy.xml"
            ;;
        cap_pneumonia)
            xml_file="$PROJECT_DIR/data/pathway_definitions/cap_pneumonia.xml"
            ;;
    esac
    python -m src.python.main \
        --input-xes "$PROJECT_DIR/data/simulated_logs/normal_log.xes" \
        --pathway-xml "$xml_file" \
        --output "$OUTPUT_DIR/${pathway}_result.json" \
        --format json \
        2>&1 | tee "$LOG_DIR/analyze_${pathway}.log"
done

echo ""
echo "=========================================="
echo "全链路执行完成！"
echo "=========================================="
echo "输出文件: $OUTPUT_DIR/"
ls -lh "$OUTPUT_DIR/"
echo "日志文件: $LOG_DIR/"
ls -lh "$LOG_DIR/"
