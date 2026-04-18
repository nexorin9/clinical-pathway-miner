import { app, loadReport, generateHeatmapSvg, generateBarChartSvg } from '../src/typescript/web_server';
import request from 'supertest';
import fs from 'fs';
import path from 'path';

describe('Web Server Tests', () => {
    const testReportPath = path.join(__dirname, 'test_data', 'test_report.json');

    beforeAll(() => {
        // Create test data directory and file
        const testDir = path.join(__dirname, 'test_data');
        if (!fs.existsSync(testDir)) {
            fs.mkdirSync(testDir, { recursive: true });
        }

        const testReport = {
            total_cases: 100,
            avg_compliance_rate: 0.85,
            deviated_cases: 15,
            departments: ['内科', '外科', '儿科'],
            department_summary: [
                {
                    department: '内科',
                    case_count: 40,
                    compliance_rate: 0.92,
                    deviation_types: ['skip_activity'],
                    severity: '轻微'
                },
                {
                    department: '外科',
                    case_count: 35,
                    compliance_rate: 0.78,
                    deviation_types: ['reorder', 'extra_activity'],
                    severity: '中等'
                },
                {
                    department: '儿科',
                    case_count: 25,
                    compliance_rate: 0.65,
                    deviation_types: ['skip_activity', 'reorder'],
                    severity: '严重'
                }
            ],
            pathway_name: '急性阑尾炎',
            generated_at: new Date().toISOString()
        };

        fs.writeFileSync(testReportPath, JSON.stringify(testReport, null, 2));
    });

    afterAll(() => {
        // Clean up test data
        const testDir = path.join(__dirname, 'test_data');
        if (fs.existsSync(testDir)) {
            fs.rmSync(testDir, { recursive: true });
        }
    });

    describe('Health Check Endpoint', () => {
        it('GET /health should return status ok', async () => {
            const response = await request(app).get('/health');
            expect(response.status).toBe(200);
            expect(response.body.status).toBe('ok');
            expect(response.body.timestamp).toBeDefined();
        });
    });

    describe('API Endpoints', () => {
        it('GET /api/report should return report data', async () => {
            const response = await request(app)
                .get('/api/report')
                .query({ path: testReportPath });

            expect(response.status).toBe(200);
            expect(response.body.total_cases).toBe(100);
            expect(response.body.avg_compliance_rate).toBe(0.85);
            expect(response.body.departments).toContain('内科');
        });

        it('GET /api/report should return 404 when no report found', async () => {
            const response = await request(app)
                .get('/api/report')
                .query({ path: '/nonexistent/path/report.json' });

            expect(response.status).toBe(404);
            expect(response.body.error).toBe('Report not found');
        });

        it('GET /api/reports should return list of available reports', async () => {
            const response = await request(app).get('/api/reports');
            expect(response.status).toBe(200);
            expect(Array.isArray(response.body)).toBe(true);
        });
    });

    describe('Dashboard Page', () => {
        it('GET / should render dashboard with report data', async () => {
            const response = await request(app)
                .get('/')
                .query({ report: testReportPath });

            expect(response.status).toBe(200);
            expect(response.text).toContain('临床路径遵从度可视化看板');
            expect(response.text).toContain('总案例数');
            expect(response.text).toContain('100');
        });

        it('GET / should render dashboard without report', async () => {
            const response = await request(app).get('/');
            expect(response.status).toBe(200);
        });
    });

    describe('SVG Generation', () => {
        it('generateHeatmapSvg should create valid SVG', () => {
            const departments = [
                { department: '内科', case_count: 40, compliance_rate: 0.92, deviation_types: [] },
                { department: '外科', case_count: 35, compliance_rate: 0.78, deviation_types: [] }
            ];

            const svg = generateHeatmapSvg(departments);
            expect(svg).toContain('<svg');
            expect(svg).toContain('</svg>');
            expect(svg).toContain('内科');
            expect(svg).toContain('92%');
        });

        it('generateHeatmapSvg should handle empty data', () => {
            const svg = generateHeatmapSvg([]);
            expect(svg).toContain('暂无数据');
        });

        it('generateBarChartSvg should create valid SVG', () => {
            const departments = [
                { department: '内科', case_count: 40, compliance_rate: 0.92, deviation_types: [] },
                { department: '外科', case_count: 35, compliance_rate: 0.78, deviation_types: [] }
            ];

            const svg = generateBarChartSvg(departments);
            expect(svg).toContain('<svg');
            expect(svg).toContain('</svg>');
            expect(svg).toContain('内科');
        });

        it('generateBarChartSvg should handle empty data', () => {
            const svg = generateBarChartSvg([]);
            expect(svg).toContain('暂无数据');
        });
    });

    describe('loadReport function', () => {
        it('should load valid report JSON', () => {
            const report = loadReport(testReportPath);
            expect(report).not.toBeNull();
            expect(report?.total_cases).toBe(100);
        });

        it('should return null for nonexistent file', () => {
            const report = loadReport('/nonexistent/file.json');
            expect(report).toBeNull();
        });
    });
});