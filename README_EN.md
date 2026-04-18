# Clinical Pathway Miner

Clinical Pathway Variant Mining and Compliance Quantification System.

## Project Overview

Integrates with HIS order event logs, uses pm4py process mining to automatically discover actual pathway variants executed by different departments, performs conformance checking against standard clinical pathways (XML definitions), quantifies department-level compliance rates, mines systematic deviation patterns, and outputs department-level heatmaps and CLI deviation reports.

## Technical Architecture

```
┌─────────────────────────────────────────────────────────────────────────┐
│                           Clinical Pathway Miner                        │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                          │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────────────────┐  │
│  │  XES Event   │───▶│ event_log    │───▶│   pm4py Process Miner    │  │
│  │  Log (HIS)   │    │ _converter   │    │  discover_process_tree  │  │
│  └──────────────┘    └──────────────┘    │  discover_petri_net      │  │
│                                          └──────────────┬───────────┘  │
│  ┌──────────────┐                            │                     │  │
│  │ XML Pathway  │───▶┌──────────────┐         ▼                     │  │
│  │ Definition   │    │ pathway_xml │    ┌──────────────────────┐   │  │
│  └──────────────┘    │ _parser      │───▶│  Conformance Checker  │   │  │
│                     └──────────────┘    │  token_replay / TBR    │   │  │
│                                          └───────────┬────────────┘   │  │
│                                                      │                 │  │
│                                                      ▼                 │  │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────────────────┐  │
│  │ deviation    │◀───│ deviation    │◀───│   Output Reports         │  │
│  │ _analyzer    │    │ _analyzer    │    │   JSON / HTML / CLI     │  │
│  └──────────────┘    └──────────────┘    └──────────────────────────┘  │
│                                                                          │
│  Python Data Layer: pm4py / pandas / numpy / matplotlib / seaborn / Jinja2  │
│  Node.js CLI  : Commander.js / D3.js / Express.js / EJS                │
└─────────────────────────────────────────────────────────────────────────┘
```

## Core Modules

```
clinical-pathway-miner/
├── src/
│   ├── python/            # Python core modules
│   │   ├── pathway_xml_parser.py      # XML pathway definition → Petri net structure
│   │   ├── event_log_simulator.py     # Event log simulator (normal/deviation injection)
│   │   ├── event_log_converter.py     # XES → DataFrame conversion & preprocessing
│   │   ├── process_miner.py           # pm4py process discovery engine
│   │   ├── conformance_checker.py     # Conformance token replay detection
│   │   ├── deviation_analyzer.py      # Deviation pattern analysis & severity scoring
│   │   ├── report_generator.py        # HTML report generation (Jinja2 templates)
│   │   ├── logging_config.py           # Logging configuration framework
│   │   └── main.py                    # Python CLI main program
│   └── typescript/       # TypeScript CLI & Web services
│       ├── cli.ts                    # Commander.js CLI entry point
│       ├── web_server.ts             # Express Web service (dashboard)
│       └── views/dashboard.ejs       # EJS visualization dashboard template
├── data/
│   ├── simulated_logs/     # XES event logs (normal_log.xes / deviated_log.xes)
│   ├── pathway_definitions/ # XML standard pathway definitions (appendicitis/cholecystectomy/pneumonia)
│   └── outputs/            # JSON / HTML report output directory
├── tests/              # pytest unit tests
├── configs/            # YAML configuration files (deviation rates, multi-campus)
├── scripts/            # bash automation scripts
├── i18n/               # Internationalization locale (en.json / zh.json)
├── docs/               # Technical documentation
└── .github/workflows/  # GitHub Actions CI configuration
```

## Installation

### Requirements

- Python 3.11+ (with pip)
- Node.js 18+ (with npm)
- pm4py >= 3.0.0
- graphviz (system package, for Petri net visualization)

### Installation Steps

#### 1. Clone the Project

```bash
git clone <repository-url>
cd clinical-pathway-miner
```

#### 2. Python Environment (virtual environment recommended)

```bash
# Create virtual environment
python -m venv venv

# Activate virtual environment
# Linux/macOS:
source venv/bin/activate
# Windows (PowerShell):
.\venv\Scripts\Activate.ps1
# Windows (CMD):
venv\Scripts\activate.bat

# Install Python dependencies
pip install -r requirements.txt
```

#### 3. Node.js Environment

```bash
# Install Node.js dependencies
npm install

# Build TypeScript (generates dist/ directory)
npm run build
```

#### 4. Verify Installation

```bash
# Verify Python dependencies
python -c "import pm4py; print('pm4py version:', pm4py.__version__)"

# Verify TypeScript build
node dist/cli.js --help
```

### Complete Usage Examples

#### Method 1: Python CLI (recommended, directly calls core engine)

```bash
# Activate virtual environment
source venv/bin/activate  # Windows: venv\Scripts\activate

# Full pipeline analysis (JSON output)
python -m src.python.main \
    --input-xes data/simulated_logs/normal_log.xes \
    --pathway-xml data/pathway_definitions/acute_appendicitis.xml \
    --output data/outputs/result.json

# Full pipeline analysis (HTML report)
python -m src.python.main \
    --input-xes data/simulated_logs/deviated_log.xes \
    --pathway-xml data/pathway_definitions/acute_appendicitis.xml \
    --output data/outputs/report.html \
    --format html

# Analyze specific department
python -m src.python.main \
    --input-xes data/simulated_logs/deviated_log.xes \
    --pathway-xml data/pathway_definitions/acute_appendicitis.xml \
    --output data/outputs/surgical_result.json \
    --department 外科

# CLI color output only (no file write)
python -m src.python.main \
    --input-xes data/simulated_logs/deviated_log.xes \
    --pathway-xml data/pathway_definitions/acute_appendicitis.xml
```

#### Method 2: TypeScript CLI (cross-platform wrapper)

```bash
# Analyze and output JSON
node dist/cli.js analyze \
    --xes data/simulated_logs/deviated_log.xes \
    --pathway-xml data/pathway_definitions/acute_appendicitis.xml \
    --output data/outputs/ts_result.json \
    --format json

# Analyze and output HTML
node dist/cli.js analyze \
    --xes data/simulated_logs/deviated_log.xes \
    --pathway-xml data/pathway_definitions/acute_appendicitis.xml \
    --output data/outputs/ts_report.html \
    --format html

# View help
node dist/cli.js analyze --help
```

#### Method 3: Start Web Visualization Dashboard

```bash
# Ensure analysis result JSON exists first (dashboard reads this file)
node dist/web_server.js

# Access http://localhost:3000 to view visualization dashboard
# Dashboard routes:
#   GET /              → HTML visualization dashboard
#   GET /api/report    → Return analysis report JSON
#   GET /health        → Health check {status: 'ok'}
```

#### Method 4: Generate Sample Data (no real HIS system required)

```bash
source venv/bin/activate

# Generate normal compliance event log (100 cases)
python -m src.python.main \
    --generate-simulated-data \
    --output-dir data/simulated_logs \
    --mode normal \
    --num-cases 100

# Generate deviated event log (100 cases)
python -m src.python.main \
    --generate-simulated-data \
    --output-dir data/simulated_logs \
    --mode deviated \
    --num-cases 100 \
    --deviation-config configs/deviation_rates.yaml
```

### CLI Parameter Reference

| Parameter | Description | Example |
|-----------|-------------|---------|
| `--input-xes <path>` | Input XES event log path | `--input-xes data/simulated_logs/normal_log.xes` |
| `--pathway-xml <path>` | Standard clinical pathway XML definition path | `--pathway-xml data/pathway_definitions/acute_appendicitis.xml` |
| `--output <path>` | Output report path (JSON/HTML) | `--output data/outputs/result.json` |
| `--format <format>` | Output format: `json` / `html` / `cli` (default cli) | `--format html` |
| `--department <name>` | Only analyze cases for specified department | `--department 外科` |
| `--config <path>` | Multi-campus configuration file path | `--config configs/pathway_configs.yaml` |
| `--lang <lang>` | Output language: `zh` (default) / `en` | `--lang en` |
| `--max-workers <n>` | Concurrent worker processes (large-scale logs) | `--max-workers 4` |
| `--strict` | Strict mode: exit on input validation failure | `--strict` |
| `--generate-simulated-data` | Generate simulated data mode (skip analysis) | `--generate-simulated-data` |
| `--mode <mode>` | Generation mode: `normal` / `deviated` | `--mode deviated` |
| `--deviation-config <path>` | Deviation injection configuration file | `--deviation-config configs/deviation_rates.yaml` |

## Output Format Reference

### JSON Report Structure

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

### HTML Report Contents

| Module | Description |
|--------|-------------|
| Overview Cards | Total cases, average compliance rate, deviation rate distribution, severity score |
| Department Compliance Heatmap | Seaborn heatmap of compliance rates by department (base64 PNG) |
| TOP Deviation Activities Bar Chart | Most frequently skipped/reordered/inserted activities (SVG) |
| Process Model Visualization | DOT → SVG rendered Petri net process model |
| Deviation Severity Distribution Pie Chart | Proportion of severe/medium/minor deviations |

### CLI Color Output

Default CLI mode outputs colored reports (ANSI escape codes):

- **Compliance rate > 0.85**: Green (normal)
- **Compliance rate 0.60–0.85**: Yellow (warning)
- **Compliance rate < 0.60**: Red (severe deviation)

### Web Dashboard

Access `http://localhost:3000` for real-time viewing:

- Overview statistics cards (total cases, compliance rate, deviation count)
- Department heatmap (SVG embedded)
- TOP deviation bar chart (SVG embedded)
- Process model viewer (DOT rendering)

## Sample Data Reference

| File | Path | Description |
|------|------|-------------|
| Acute Appendicitis Pathway | `data/pathway_definitions/acute_appendicitis.xml` | Admission→Exams→Diagnosis→Antibiotics→Surgery→Post-op→Discharge |
| Laparoscopic Cholecystectomy Pathway | `data/pathway_definitions/laparoscopic_cholecystectomy.xml` | Admission→Exams→Surgery→ICU→Recovery→Discharge |
| Community-Acquired Pneumonia Pathway | `data/pathway_definitions/cap_pneumonia.xml` | Admission→Pathogen Exam→Anti-infection→Supportive Care→Assessment→Discharge |
| Normal Event Log | `data/simulated_logs/normal_log.xes` | 100 cases, normal compliance, with normal variants |
| Deviated Event Log | `data/simulated_logs/deviated_log.xes` | 100 cases, with systematic deviations (skip/reorder/insert) |

### Deviation Injection Types

| Deviation Type | Ratio | Description |
|----------------|-------|-------------|
| Skip Activity | 10% | Skip key activities such as pre-operative examinations |
| Reorder | 5% | Activity execution order reversed (e.g., discharge assessment before surgery) |
| Extra Insert | 5% | Insert extra activities not existing in standard pathway |

## Tech Stack

| Layer | Technology | Purpose |
|-------|------------|---------|
| Python Data Layer | pm4py >= 3.0.0 | Process mining, Petri net discovery, Conformance checking |
| Python Data Layer | pandas >= 2.0.0 | Event log DataFrame processing |
| Python Data Layer | numpy >= 1.24.0 | Numerical computation |
| Python Visualization | matplotlib >= 3.7.0, seaborn >= 0.12.0 | Heatmaps, bar charts, pie charts |
| Python Reporting | Jinja2 >= 3.1.0, graphviz | HTML template rendering, Petri net visualization |
| Python Config | PyYAML >= 6.0 | YAML configuration file parsing |
| Node.js CLI | Commander.js >= 12 | CLI command parsing |
| Node.js Web | Express.js >= 4, EJS >= 3 | Web services, template rendering |
| Node.js Visualization | D3.js >= 7 | Web data visualization |
| Build Tools | TypeScript >= 5, ts-node >= 10 | TypeScript compilation and execution |

## Project Background

Clinical pathways are standardized, evidence-based, and clinically practice-guided active workload sheets developed by hospitals to standardize diagnosis and treatment processes. This tool helps hospital administrators and quality control departments discover systematic deviations between actual execution and standard pathways, providing data support for continuous improvement.

---

## Support the Author

If you find this project helpful, feel free to buy me a coffee! ☕

![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| Chain | Address |
|-------|---------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
