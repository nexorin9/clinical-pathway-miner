console.log('cwd:', process.cwd());
console.log('__dirname:', __dirname);
const p = require('path');
const DEFAULT_REPORT_PATH = p.join(__dirname, '..', 'data', 'outputs', 'latest_report.json');
console.log('DEFAULT_REPORT_PATH:', DEFAULT_REPORT_PATH);
console.log('exists:', require('fs').existsSync(DEFAULT_REPORT_PATH));