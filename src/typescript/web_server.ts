import express, { Application, Request, Response, NextFunction } from 'express';
import path from 'path';
import fs from 'fs';

interface ReportData {
    total_cases?: number;
    avg_compliance_rate?: number;
    deviated_cases?: number;
    departments?: string[];
    department_summary?: DepartmentSummary[];
    pathway_name?: string;
    generated_at?: string;
}

interface DepartmentSummary {
    department: string;
    case_count: number;
    compliance_rate: number;
    deviation_types: string[];
    severity?: string;
}

const app: Application = express();
const PORT = process.env.PORT || 3000;
const DEFAULT_REPORT_PATH = path.join(__dirname, '..', 'data', 'outputs', 'latest_report.json');

// View engine setup
app.set('view engine', 'ejs');
app.set('views', path.join(__dirname, 'views'));

// Middleware
app.use(express.json());
app.use(express.urlencoded({ extended: true }));

// Helper function to load raw report data (no transformation)
function loadRawReport(reportPath?: string): RawReport | null {
    const filePath = reportPath || DEFAULT_REPORT_PATH;
    try {
        if (fs.existsSync(filePath)) {
            const data = fs.readFileSync(filePath, 'utf-8');
            return JSON.parse(data);
        }
    } catch (error) {
        console.error(`Error loading report from ${filePath}:`, error);
    }
    return null;
}

// Helper function to load and transform report data for dashboard
function loadReport(reportPath?: string): ReportData | null {
    const raw = loadRawReport(reportPath);
    if (!raw) return null;
    return transformReportForDashboard(raw);
}

// Transform Python pipeline output to dashboard-expected structure
interface RawReport {
    metadata?: any;
    status?: string;
    pathway_name?: string;
    compliance_rate?: number;
    conformance_summary?: {
        total_cases?: number;
        compliance_rate?: number;
        avg_fitness?: number;
        min_fitness?: number;
        max_fitness?: number;
        skipped_activities_summary?: Record<string, number>;
        extra_activities_summary?: Record<string, number>;
        results?: any[];
    };
    deviation_summary?: any;
    department_summary?: DepartmentSummary[];
}

function transformReportForDashboard(raw: RawReport): ReportData {
    // If already in dashboard format, return as-is
    if (raw.department_summary && Array.isArray(raw.department_summary)) {
        return raw as ReportData;
    }

    // Transform Python pipeline output to dashboard format
    const summary = raw.conformance_summary || {};
    const results = summary.results || [];

    // Group results by department to build department_summary
    const deptMap = new Map<string, { case_count: number, fitness_sum: number, deviations: Set<string> }>();

    results.forEach((r: any) => {
        const dept = r.department || '未知科室';
        if (!deptMap.has(dept)) {
            deptMap.set(dept, { case_count: 0, fitness_sum: 0, deviations: new Set() });
        }
        const entry = deptMap.get(dept)!;
        entry.case_count++;
        entry.fitness_sum += r.fitness || 0;
        if (r.skipped_activities && r.skipped_activities.length > 0) {
            entry.deviations.add('跳过活动');
        }
        if (r.extra_activities && r.extra_activities.length > 0) {
            entry.deviations.add('额外活动');
        }
    });

    const department_summary: DepartmentSummary[] = Array.from(deptMap.entries()).map(([dept, data]) => ({
        department: dept,
        case_count: data.case_count,
        compliance_rate: data.fitness_sum / data.case_count,
        deviation_types: Array.from(data.deviations),
        severity: (data.fitness_sum / data.case_count) < 0.6 ? '严重' : (data.fitness_sum / data.case_count) < 0.8 ? '中等' : '轻微'
    }));

    // Calculate deviated cases (fitness < 1)
    const deviated_cases = results.filter((r: any) => r.fitness < 1).length;

    return {
        total_cases: summary.total_cases || results.length || 0,
        avg_compliance_rate: summary.avg_fitness || raw.compliance_rate || 0,
        deviated_cases,
        departments: department_summary.map(d => d.department),
        department_summary,
        pathway_name: raw.pathway_name,
        generated_at: raw.metadata?.timestamp || new Date().toISOString()
    };
}

// Health check endpoint
app.get('/health', (_req: Request, res: Response) => {
    res.json({ status: 'ok', timestamp: new Date().toISOString() });
});

// API endpoint to get report data as JSON
app.get('/api/report', (req: Request, res: Response) => {
    const reportPath = req.query.path as string | undefined;
    const report = loadRawReport(reportPath);

    if (report) {
        res.json(report);
    } else {
        res.status(404).json({
            error: 'Report not found',
            message: 'Please run the analysis first or check the report path',
            default_path: DEFAULT_REPORT_PATH
        });
    }
});

// API endpoint to list available reports
app.get('/api/reports', (_req: Request, res: Response) => {
    const outputsDir = path.join(__dirname, '..', 'data', 'outputs');
    try {
        if (fs.existsSync(outputsDir)) {
            const files = fs.readdirSync(outputsDir)
                .filter(f => f.endsWith('.json'))
                .map(f => ({
                    name: f,
                    path: path.join(outputsDir, f),
                    modified: fs.statSync(path.join(outputsDir, f)).mtime
                }))
                .sort((a, b) => b.modified.getTime() - a.modified.getTime());
            res.json(files);
        } else {
            res.json([]);
        }
    } catch (error) {
        res.status(500).json({ error: 'Failed to list reports' });
    }
});

// Main dashboard page
app.get('/', (req: Request, res: Response) => {
    const reportPath = req.query.report as string | undefined;
    const report = loadReport(reportPath);

    // Generate simple SVG visualizations if report exists
    let heatmapSvg: string | null = null;
    let barChartSvg: string | null = null;

    if (report && report.department_summary) {
        heatmapSvg = generateHeatmapSvg(report.department_summary);
        barChartSvg = generateBarChartSvg(report.department_summary);
    }

    res.render('dashboard', {
        report,
        heatmapSvg,
        barChartSvg
    });
});

// Generate simple heatmap SVG for department compliance
function generateHeatmapSvg(departments: DepartmentSummary[]): string {
    if (!departments || !Array.isArray(departments) || departments.length === 0) {
        return '<text>暂无数据</text>';
    }

    const width = 400;
    const height = Math.max(200, departments.length * 40);
    const cellHeight = 30;
    const labelWidth = 120;

    let svg = `<svg width="${width}" height="${height}" xmlns="http://www.w3.org/2000/svg">`;

    departments.forEach((dept, i) => {
        const y = i * cellHeight;
        const rate = dept.compliance_rate;
        let color: string;

        if (rate >= 0.8) {
            color = '#27ae60';
        } else if (rate >= 0.6) {
            color = '#f39c12';
        } else {
            color = '#e74c3c';
        }

        svg += `<rect x="${labelWidth}" y="${y + 5}" width="${width - labelWidth - 20}" height="${cellHeight - 10}" fill="${color}" rx="3"/>`;
        svg += `<text x="${labelWidth - 10}" y="${y + cellHeight / 2 + 5}" text-anchor="end" font-size="12" fill="#333">${dept.department}</text>`;
        svg += `<text x="${width - 10}" y="${y + cellHeight / 2 + 5}" text-anchor="end" font-size="12" fill="white" font-weight="bold">${(rate * 100).toFixed(0)}%</text>`;
    });

    svg += '</svg>';
    return svg;
}

// Generate bar chart SVG for deviation activities
function generateBarChartSvg(departments: DepartmentSummary[]): string {
    if (!departments || !Array.isArray(departments) || departments.length === 0) {
        return '<text>暂无数据</text>';
    }

    // Sort by compliance rate (lowest first to highlight problems)
    const sorted = [...departments].sort((a, b) => a.compliance_rate - b.compliance_rate);
    const top5 = sorted.slice(0, 5);

    const width = 400;
    const height = 200;
    const barHeight = 25;
    const labelWidth = 100;
    const chartWidth = width - labelWidth - 20;

    let svg = `<svg width="${width}" height="${height}" xmlns="http://www.w3.org/2000/svg">`;

    top5.forEach((dept, i) => {
        const y = i * (barHeight + 10);
        const barWidth = (1 - dept.compliance_rate) * chartWidth;
        const rate = dept.compliance_rate;

        let color: string;
        if (rate >= 0.8) {
            color = '#27ae60';
        } else if (rate >= 0.6) {
            color = '#f39c12';
        } else {
            color = '#e74c3c';
        }

        svg += `<rect x="${labelWidth}" y="${y}" width="${chartWidth}" height="${barHeight}" fill="#eee" rx="3"/>`;
        svg += `<rect x="${labelWidth}" y="${y}" width="${barWidth}" height="${barHeight}" fill="${color}" rx="3"/>`;
        svg += `<text x="${labelWidth - 5}" y="${y + barHeight / 2 + 4}" text-anchor="end" font-size="11" fill="#333">${dept.department}</text>`;
    });

    svg += '</svg>';
    return svg;
}

// Error handling middleware
app.use((err: Error, _req: Request, res: Response, _next: NextFunction) => {
    console.error('Server error:', err);
    res.status(500).json({
        error: 'Internal server error',
        message: err.message
    });
});

// Start server
if (require.main === module) {
    app.listen(PORT, () => {
        console.log(`🏥 Clinical Pathway Dashboard running at http://localhost:${PORT}`);
        console.log(`📊 Health check: http://localhost:${PORT}/health`);
        console.log(`📈 API report: http://localhost:${PORT}/api/report`);
        console.log(`📁 Default report path: ${DEFAULT_REPORT_PATH}`);
    });
}

export { app, loadReport, generateHeatmapSvg, generateBarChartSvg };