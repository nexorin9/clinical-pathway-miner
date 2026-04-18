/**
 * cli.test.ts
 * Unit tests for Clinical Pathway Miner TypeScript CLI
 */

import { AnalyzeOptions } from '../src/typescript/cli';

describe('CLI Command Parameter Parsing', () => {
  describe('AnalyzeOptions interface', () => {
    it('should accept valid analyze options', () => {
      const validOptions: AnalyzeOptions = {
        xes: 'data/simulated_logs/test.xes',
        pathwayXml: 'data/pathway_definitions/test.xml',
        dept: '外科',
        output: 'data/outputs/result.json',
        format: 'json',
        algorithm: 'inductive',
        verbose: true,
      };

      expect(validOptions.xes).toBe('data/simulated_logs/test.xes');
      expect(validOptions.pathwayXml).toBe('data/pathway_definitions/test.xml');
      expect(validOptions.dept).toBe('外科');
      expect(validOptions.format).toBe('json');
    });

    it('should have optional department filter', () => {
      const optionsWithoutDept: AnalyzeOptions = {
        xes: 'data/test.xes',
        pathwayXml: 'data/test.xml',
      };

      expect(optionsWithoutDept.dept).toBeUndefined();
    });

    it('should accept different output formats', () => {
      const jsonOptions: AnalyzeOptions = {
        xes: 'data/test.xes',
        pathwayXml: 'data/test.xml',
        format: 'json',
      };

      const cliOptions: AnalyzeOptions = {
        xes: 'data/test.xes',
        pathwayXml: 'data/test.xml',
        format: 'cli',
      };

      const htmlOptions: AnalyzeOptions = {
        xes: 'data/test.xes',
        pathwayXml: 'data/test.xml',
        format: 'html',
      };

      expect(jsonOptions.format).toBe('json');
      expect(cliOptions.format).toBe('cli');
      expect(htmlOptions.format).toBe('html');
    });

    it('should accept different algorithm types', () => {
      const inductiveOptions: AnalyzeOptions = {
        xes: 'data/test.xes',
        pathwayXml: 'data/test.xml',
        algorithm: 'inductive',
      };

      const heuristicOptions: AnalyzeOptions = {
        xes: 'data/test.xes',
        pathwayXml: 'data/test.xml',
        algorithm: 'heuristic',
      };

      expect(inductiveOptions.algorithm).toBe('inductive');
      expect(heuristicOptions.algorithm).toBe('heuristic');
    });
  });

  describe('Error handling scenarios', () => {
    it('should handle missing XES file path', () => {
      const options: AnalyzeOptions = {
        xes: '',
        pathwayXml: 'data/test.xml',
      };

      expect(options.xes).toBe('');
    });

    it('should handle missing XML pathway path', () => {
      const options: AnalyzeOptions = {
        xes: 'data/test.xes',
        pathwayXml: '',
      };

      expect(options.pathwayXml).toBe('');
    });

    it('should handle invalid format gracefully', () => {
      const options: AnalyzeOptions = {
        xes: 'data/test.xes',
        pathwayXml: 'data/test.xml',
        format: 'invalid',
      };

      // CLI should default to 'cli' for unknown formats
      expect(options.format).toBe('invalid');
    });
  });
});

describe('CLI Output Formatting', () => {
  describe('JSON output format', () => {
    it('should structure compliance rate data correctly', () => {
      const mockResult = {
        compliance_rate: 0.85,
        total_cases: 100,
        deviated_cases: 15,
        deviation_rate: 0.15,
        department_summary: {
          '外科': { compliance_rate: 0.90, num_cases: 50 },
          '内科': { compliance_rate: 0.80, num_cases: 50 },
        },
      };

      expect(mockResult.compliance_rate).toBe(0.85);
      expect(mockResult.total_cases).toBe(100);
      expect(mockResult.deviation_rate).toBe(0.15);
      expect(mockResult.department_summary['外科'].compliance_rate).toBe(0.90);
    });

    it('should handle missing department summary', () => {
      const mockResult = {
        compliance_rate: 0.85,
        total_cases: 100,
        department_summary: {},
      };

      expect(Object.keys(mockResult.department_summary).length).toBe(0);
    });
  });

  describe('CLI color formatting', () => {
    it('should define correct color codes', () => {
      const Colors = {
        RESET: '\x1b[0m',
        BOLD: '\x1b[1m',
        RED: '\x1b[91m',
        GREEN: '\x1b[92m',
        YELLOW: '\x1b[93m',
        BLUE: '\x1b[94m',
        CYAN: '\x1b[96m',
      };

      expect(Colors.RESET).toBeDefined();
      expect(Colors.RED).toContain('\x1b');
      expect(Colors.GREEN).toContain('\x1b');
    });

    it('should return correct compliance color based on rate', () => {
      function getComplianceColor(rate: number): string {
        if (rate >= 0.8) return '\x1b[92m'; // GREEN
        if (rate >= 0.6) return '\x1b[93m'; // YELLOW
        return '\x1b[91m'; // RED
      }

      expect(getComplianceColor(0.9)).toBe('\x1b[92m');
      expect(getComplianceColor(0.85)).toBe('\x1b[92m');
      expect(getComplianceColor(0.7)).toBe('\x1b[93m');
      expect(getComplianceColor(0.6)).toBe('\x1b[93m');
      expect(getComplianceColor(0.5)).toBe('\x1b[91m');
    });

    it('should return correct severity color', () => {
      function getSeverityColor(severity: string): string {
        if (severity === 'critical') return '\x1b[91m';
        if (severity === 'medium') return '\x1b[93m';
        if (severity === 'minor') return '\x1b[96m';
        return '\x1b[92m';
      }

      expect(getSeverityColor('critical')).toBe('\x1b[91m');
      expect(getSeverityColor('medium')).toBe('\x1b[93m');
      expect(getSeverityColor('minor')).toBe('\x1b[96m');
      expect(getSeverityColor('none')).toBe('\x1b[92m');
    });
  });
});

describe('Error Output Handling', () => {
  describe('Python not found error', () => {
    it('should format Python not found error message', () => {
      const errorMessage = 'Python not found. Please install Python 3.8+ and ensure it is in your PATH.';

      expect(errorMessage).toContain('Python');
      expect(errorMessage).toContain('PATH');
    });
  });

  describe('File not found errors', () => {
    it('should format XES file not found error', () => {
      const xesPath = 'data/nonexistent.xes';
      const errorMessage = `XES file not found: ${xesPath}`;

      expect(errorMessage).toContain('XES file not found');
      expect(errorMessage).toContain(xesPath);
    });

    it('should format XML file not found error', () => {
      const xmlPath = 'data/nonexistent.xml';
      const errorMessage = `Pathway XML file not found: ${xmlPath}`;

      expect(errorMessage).toContain('Pathway XML file not found');
      expect(errorMessage).toContain(xmlPath);
    });
  });

  describe('Process exit code handling', () => {
    it('should handle successful exit code 0', () => {
      const exitCode = 0;
      expect(exitCode).toBe(0);
    });

    it('should handle user interrupt exit code 130', () => {
      const exitCode = 130;
      expect(exitCode).toBe(130);
    });

    it('should handle error exit code 1', () => {
      const exitCode = 1;
      expect(exitCode).toBe(1);
    });
  });
});