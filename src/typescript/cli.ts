#!/usr/bin/env node

/**
 * cli.ts
 * Clinical Pathway Miner - TypeScript CLI
 *
 * TypeScript/Node.js CLI wrapper that calls the Python backend
 * for clinical pathway variant mining and compliance quantification.
 */

import { Command } from 'commander';
import { spawn } from 'child_process';
import * as fs from 'fs';
import * as path from 'path';

// ANSI color codes for terminal output
const Colors = {
  RESET: '\x1b[0m',
  BOLD: '\x1b[1m',
  RED: '\x1b[91m',
  GREEN: '\x1b[92m',
  YELLOW: '\x1b[93m',
  BLUE: '\x1b[94m',
  CYAN: '\x1b[96m',
  MAGENTA: '\x1b[95m',
};

function colored(text: string, color: string): string {
  return `${color}${text}${Colors.RESET}`;
}

function getComplianceColor(rate: number): string {
  if (rate >= 0.8) return Colors.GREEN;
  if (rate >= 0.6) return Colors.YELLOW;
  return Colors.RED;
}

function getSeverityColor(severity: string): string {
  if (severity === 'critical') return Colors.RED;
  if (severity === 'medium') return Colors.YELLOW;
  if (severity === 'minor') return Colors.CYAN;
  return Colors.GREEN;
}

function printBanner(): void {
  console.log(`${Colors.CYAN}${Colors.BOLD}
╔══════════════════════════════════════════════════════════════╗
║       临床路径变体挖掘与遵从度量化系统  Clinical Pathway Miner     ║
╚══════════════════════════════════════════════════════════════╝
${Colors.RESET}`);
}

function printError(message: string): void {
  console.error(`${colored('✗', Colors.RED)} ${message}`);
}

function printSuccess(message: string): void {
  console.log(`${colored('✓', Colors.GREEN)} ${message}`);
}

function printWarning(message: string): void {
  console.log(`${colored('⚠', Colors.YELLOW)} ${message}`);
}

function printInfo(message: string): void {
  console.log(`${colored('ℹ', Colors.CYAN)} ${message}`);
}

function printStage(stage: string, message: string = ""): void {
  console.log(`\n${Colors.BLUE}${Colors.BOLD}▶ ${stage}${Colors.RESET}`);
  if (message) {
    console.log(`  ${message}`);
  }
}

interface AnalyzeOptions {
  xes: string;
  pathwayXml: string;
  dept?: string;
  output?: string;
  format?: string;
  algorithm?: string;
  verbose?: boolean;
}

async function callPythonBackend(options: AnalyzeOptions): Promise<any> {
  return new Promise((resolve, reject) => {
    const args = [
      '-m', 'src.python.main',
      '--input-xes', options.xes,
      '--pathway-xml', options.pathwayXml,
    ];

    if (options.dept) {
      args.push('--department', options.dept);
    }

    if (options.output) {
      args.push('--output-json', options.output);
    }

    if (options.algorithm) {
      args.push('--algorithm', options.algorithm);
    }

    if (options.verbose) {
      args.push('--verbose');
    }

    // Use venv Python if available, fallback to system Python
    const projectRoot = path.join(__dirname, '..');
    let pythonCmd: string;
    if (process.platform === 'win32') {
      const venvPython = path.join(projectRoot, 'venv', 'Scripts', 'python.exe');
      pythonCmd = fs.existsSync(venvPython) ? venvPython : 'python';
    } else {
      const venvPython = path.join(projectRoot, 'venv', 'bin', 'python3');
      pythonCmd = fs.existsSync(venvPython) ? venvPython : 'python3';
    }

    printInfo(`Calling Python backend: ${pythonCmd} ${args.join(' ')}`);

    const proc = spawn(pythonCmd, args, {
      cwd: projectRoot,
      stdio: ['inherit', 'pipe', 'pipe'],
    });

    let stdoutData = '';
    let stderrData = '';

    proc.stdout?.on('data', (data: Buffer) => {
      const text = data.toString();
      stdoutData += text;
      process.stdout.write(data);
    });

    proc.stderr?.on('data', (data: Buffer) => {
      const text = data.toString();
      stderrData += text;
      process.stderr.write(data);
    });

    proc.on('close', (code) => {
      if (code === 0) {
        // Try to parse JSON output if --output was specified
        if (options.output && fs.existsSync(options.output)) {
          try {
            const jsonContent = fs.readFileSync(options.output, 'utf-8');
            resolve(JSON.parse(jsonContent));
          } catch (e) {
            // If JSON parsing fails, return the text output
            resolve({ rawOutput: stdoutData });
          }
        } else {
          resolve({ rawOutput: stdoutData });
        }
      } else {
        reject(new Error(`Python process exited with code ${code}: ${stderrData}`));
      }
    });

    proc.on('error', (err) => {
      if (err.message.includes('ENOENT')) {
        printError('Python not found. Please install Python 3.8+ and ensure it is in your PATH.');
        printInfo('On Windows: Download from https://www.python.org/downloads/');
        printInfo('On macOS: brew install python3');
        printInfo('On Linux: sudo apt-get install python3');
      }
      reject(err);
    });
  });
}

function formatJsonOutput(data: any): void {
  if (!data || !data.rawOutput) {
    printWarning('No structured data available. Check the output above.');
    return;
  }

  const report = data.rawOutput;
  if (typeof report === 'string') {
    console.log(report);
    return;
  }

  // Format structured JSON output
  console.log(JSON.stringify(report, null, 2));
}

function formatHtmlOutput(data: any): void {
  if (data && data.rawOutput) {
    console.log(data.rawOutput);
  }
  if (data && data.outputPath) {
    printSuccess(`HTML report generated: ${data.outputPath}`);
  }
}

function formatCliOutput(data: any): void {
  // CLI output already formatted by Python backend
  if (data && data.rawOutput) {
    console.log(data.rawOutput);
  }
}

async function main() {
  const program = new Command();

  program
    .name('clinical-pathway-miner')
    .description('临床路径变体挖掘与遵从度量化系统 - Clinical pathway variant mining and compliance quantification')
    .version('1.0.0');

  program
    .command('analyze')
    .description('Analyze clinical pathway compliance from XES event logs')
    .requiredOption('--xes <path>', 'Path to XES event log file')
    .requiredOption('--pathway-xml <path>', 'Path to pathway XML definition file')
    .option('-d, --dept <name>', 'Filter by department name')
    .option('-o, --output <path>', 'Output file path (JSON format)')
    .option('-f, --format <type>', 'Output format: json, html, cli', 'cli')
    .option('-a, --algorithm <type>', 'Process mining algorithm: inductive, heuristic', 'inductive')
    .option('-v, --verbose', 'Show detailed error information')
    .action(async (options) => {
      printBanner();

      // Validate input files
      if (!fs.existsSync(options.xes)) {
        printError(`XES file not found: ${options.xes}`);
        process.exit(1);
      }

      if (!fs.existsSync(options.pathwayXml)) {
        printError(`Pathway XML file not found: ${options.pathwayXml}`);
        process.exit(1);
      }

      try {
        const analyzeOptions: AnalyzeOptions = {
          xes: options.xes,
          pathwayXml: options.pathwayXml,
          dept: options.dept,
          output: options.output,
          format: options.format,
          algorithm: options.algorithm,
          verbose: options.verbose,
        };

        const result = await callPythonBackend(analyzeOptions);

        // Format output based on requested format
        switch (options.format) {
          case 'json':
            formatJsonOutput(result);
            break;
          case 'html':
            formatHtmlOutput(result);
            break;
          case 'cli':
          default:
            formatCliOutput(result);
            break;
        }

        printSuccess('Analysis completed!');
        process.exit(0);
      } catch (error) {
        printError(`Analysis failed: ${(error as Error).message}`);
        if (options.verbose) {
          console.error(error);
        }
        process.exit(1);
      }
    });

  // Add generate-data command for completeness
  program
    .command('generate-data')
    .description('Generate simulated event logs for testing')
    .option('--output-dir <path>', 'Output directory for generated logs', 'data/simulated_logs')
    .option('--mode <type>', 'Generation mode: normal, deviated', 'normal')
    .option('--num-cases <number>', 'Number of cases to generate', '100')
    .action(async (options) => {
      printBanner();
      printInfo('Data generation is handled by Python backend.');
      printInfo(`Run: python -m src.python.main --generate-simulated-data --output-dir ${options.outputDir} --mode ${options.mode} --num-cases ${options.numCases}`);
    });

  // Shell completion command
  program
    .command('completion')
    .description('Install shell completion scripts')
    .option('--bash', 'Generate bash completion script')
    .option('--zsh', 'Generate zsh completion script')
    .option('--fish', 'Generate fish completion script')
    .option('--install', 'Install completion script to ~/.config or /etc')
    .action(async (options) => {
      const cmdName = 'clinical-pathway-miner';
      const binPath = path.join(__dirname, '..', 'dist', 'cli.js');

      // Bash completion script
      const bashScript = `#!/bin/bash
# Bash completion for ${cmdName}
_${cmdName}_completion() {
  local cur prev opts
  COMPREPLY=()
  cur="\${COMP_WORDS[COMP_CWORD]}"
  prev="\${COMP_WORDS[COMP_CWORD-1]}"

  opts="analyze generate-data completion --help --version --xes --pathway-xml --dept --output --format --algorithm --verbose"

  case "\${prev}" in
    --format|-f)
      COMPREPLY=($(compgen -W "json html cli" -- "\${cur}"))
      return 0
      ;;
    --algorithm|-a)
      COMPREPLY=($(compgen -W "inductive heuristic" -- "\${cur}"))
      return 0
      ;;
    --dept|-d)
      COMPREPLY=($(compgen -W "内科 外科 儿科 妇产科 急诊科 重症医学科" -- "\${cur}"))
      return 0
      ;;
    --xes)
      compopt -o filenames
      COMPREPLY=($(compgen -f -- "\${cur}"))
      return 0
      ;;
    --pathway-xml)
      compopt -o filenames
      COMPREPLY=($(compgen -f -- "\${cur}"))
      return 0
      ;;
    --output|-o)
      compopt -o filenames
      COMPREPLY=($(compgen -f -- "\${cur}"))
      return 0
      ;;
    analyze)
      opts="--xes --pathway-xml --dept --output --format --algorithm --verbose"
      ;;
    generate-data)
      opts="--output-dir --mode --num-cases"
      ;;
    completion)
      opts="--bash --zsh --fish --install"
      ;;
  esac

  if [[ "\${cur}" == -* ]]; then
    COMPREPLY=($(compgen -W "\${opts}" -- "\${cur}"))
    return 0
  fi
}
complete -F _${cmdName}_completion ${cmdName}
`;

      // Zsh completion script
      const zshScript = `#compdef ${cmdName}
# Zsh completion for ${cmdName}

_${cmdName}_completion() {
  local -a commands
  commands=(
    'analyze:Analyze clinical pathway compliance from XES event logs'
    'generate-data:Generate simulated event logs for testing'
    'completion:Install shell completion scripts'
  )

  local -a analyze_opts
  analyze_opts=(
    '--xes[Path to XES event log file]:file:_files'
    '--pathway-xml[Path to pathway XML definition file]:file:_files'
    '-d[Filter by department name]:dept:(内科 外科 儿科 妇产科 急诊科 重症医学科)'
    '-o[Output file path]:file:_files'
    '-f[Output format]:format:(json html cli)'
    '-a[Process mining algorithm]:algorithm:(inductive heuristic)'
    '-v[Show detailed error information]'
  )

  local -a generate_data_opts
  generate_data_opts=(
    '--output-dir[Output directory]:dir:_files -/'
    '--mode[Generation mode]:mode:(normal deviated)'
    '--num-cases[Number of cases]:number:'
  )

  local -a completion_opts
  completion_opts=(
    '--bash[Generate bash completion script]'
    '--zsh[Generate zsh completion script]'
    '--fish[Generate fish completion script]'
    '--install[Install completion script]'
  )

  _arguments -s \
    '(-v --verbose)'{-v,--verbose}'[Show detailed error information]' \
    '(-h --help)'{-h,--help}'[Show help information]' \
    '(-V --version)'{-V,--version}'[Show version information]' \
    '1: :->command' \
    '*: :->args'

  case $state in
    command)
      _describe 'commands' commands
      ;;
    args)
      case $line[1] in
        analyze)
          _arguments -s $analyze_opts
          ;;
        generate-data)
          _arguments -s $generate_data_opts
          ;;
        completion)
          _arguments -s $completion_opts
          ;;
      esac
      ;;
  esac
}

_${cmdName}_completion
`;

      // Fish completion script
      const fishScript = `# Fish completion for ${cmdName}
# Install: copy to ~/.config/fish/completions/${cmdName}.fish

complete -c ${cmdName} -f

# Global options
complete -c ${cmdName} -l help -s h -d 'Show help information'
complete -c ${cmdName} -l version -s V -d 'Show version information'

# analyze command
complete -c ${cmdName} -n '__fish_seen_subcommand_from analyze' -l xes -d 'Path to XES event log file' -r
complete -c ${cmdName} -n '__fish_seen_subcommand_from analyze' -l pathway-xml -d 'Path to pathway XML definition' -r
complete -c ${cmdName} -n '__fish_seen_subcommand_from analyze' -s d -l dept -d 'Filter by department' -a '内科 外科 儿科 妇产科 急诊科 重症医学科'
complete -c ${cmdName} -n '__fish_seen_subcommand_from analyze' -s o -l output -d 'Output file path' -r
complete -c ${cmdName} -n '__fish_seen_subcommand_from analyze' -s f -l format -d 'Output format' -a 'json html cli'
complete -c ${cmdName} -n '__fish_seen_subcommand_from analyze' -s a -l algorithm -d 'Process mining algorithm' -a 'inductive heuristic'
complete -c ${cmdName} -n '__fish_seen_subcommand_from analyze' -s v -l verbose -d 'Show detailed error information'

# generate-data command
complete -c ${cmdName} -n '__fish_seen_subcommand_from generate-data' -l output-dir -d 'Output directory' -r
complete -c ${cmdName} -n '__fish_seen_subcommand_from generate-data' -l mode -d 'Generation mode' -a 'normal deviated'
complete -c ${cmdName} -n '__fish_seen_subcommand_from generate-data' -l num-cases -d 'Number of cases'

# completion command
complete -c ${cmdName} -n '__fish_seen_subcommand_from completion' -l bash -d 'Generate bash completion script'
complete -c ${cmdName} -n '__fish_seen_subcommand_from completion' -l zsh -d 'Generate zsh completion script'
complete -c ${cmdName} -n '__fish_seen_subcommand_from completion' -l fish -d 'Generate fish completion script'
complete -c ${cmdName} -n '__fish_seen_subcommand_from completion' -l install -d 'Install completion script'
`;

      const homedir = require('os').homedir();

      if (options.bash) {
        console.log(bashScript);
      } else if (options.zsh) {
        console.log(zshScript);
      } else if (options.fish) {
        console.log(fishScript);
      } else if (options.install) {
        const fs = require('fs');
        const configDir = path.join(homedir, '.config', 'clinical-pathway-miner');

        // Ensure directory exists
        try {
          fs.mkdirSync(configDir, { recursive: true });
          fs.writeFileSync(path.join(configDir, 'completion.bash'), bashScript);
          fs.writeFileSync(path.join(configDir, 'completion.zsh'), zshScript);
          fs.writeFileSync(path.join(configDir, 'completion.fish'), fishScript);
          console.log(colored('✓', Colors.GREEN) + ' Completion scripts installed to ~/.config/clinical-pathway-miner/');
          console.log('To enable bash completion, add to your ~/.bashrc:');
          console.log('  source ~/.config/clinical-pathway-miner/completion.bash');
          console.log('To enable zsh completion, add to your ~/.zshrc:');
          console.log('  fpath=(~/.config/clinical-pathway-miner $fpath) && autoload -U compinit && compinit');
        } catch (err) {
          console.log(colored('✗', Colors.RED) + ' Failed to install completion scripts: ' + (err as Error).message);
        }
      } else {
        // Default: show all completion scripts with instructions
        console.log(`${Colors.BOLD}Shell Completion Installer for ${cmdName}${Colors.RESET}\n`);
        console.log('Usage:');
        console.log(`  ${cmdName} completion --bash      # Show bash completion script`);
        console.log(`  ${cmdName} completion --zsh      # Show zsh completion script`);
        console.log(`  ${cmdName} completion --fish    # Show fish completion script`);
        console.log(`  ${cmdName} completion --install  # Install to ~/.config/\n`);
        console.log('Examples:');
        console.log(`  # Bash: add to ~/.bashrc`);
        console.log(`  eval "$(${cmdName} completion --bash)"`);
        console.log(`  # Zsh: add to ~/.zshrc`);
        console.log(`  eval "$(${cmdName} completion --zsh)"`);
        console.log(`  # Fish`);
        console.log(`  ${cmdName} completion --fish > ~/.config/fish/completions/${cmdName}.fish`);
      }
    });

  await program.parseAsync(process.argv);
}

// Run if this is the main module
main().catch((err) => {
  printError(`CLI error: ${err.message}`);
  process.exit(1);
});

export { main, callPythonBackend, AnalyzeOptions };