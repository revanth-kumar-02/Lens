export interface ModelOption {
  id: string;
  label: string;
}

export interface ExecutionActivity {
  id: string;
  kind: 'file' | 'command';
  label: string;
  detail: string;
}

export interface ExecutionTask {
  id: string;
  title: string;
  completed: boolean;
  details: string;
}

export interface ArtifactItem {
  id: string;
  kind: 'web' | 'document';
  title: string;
  subtitle: string;
  route: string;
}

export interface PerformancePoint {
  period: string;
  msciEm: number;
  msciEafe: number;
  sp500: number;
}

export interface NarrowingPoint {
  label: string;
  cap: number;
  equal: number;
}

export const MODEL_OPTIONS: ModelOption[] = [
  { id: 'clair-4.5', label: 'Clair 4.5' },
  { id: 'gpt-oss-120b', label: 'GPT-OSS 120B' },
  { id: 'gpt-oss-20b', label: 'GPT-OSS 20B' },
];

export const SUGGESTED_PROMPTS = [
  'Extract 100 latest prompts and build data...',
  'Profile 50 investment banker legends bio...',
];

export const EXECUTION_ACTIVITIES: ExecutionActivity[] = [
  { id: 'act-1', kind: 'file', label: 'Creating file', detail: 'generate_stock_charts.py' },
  { id: 'act-2', kind: 'command', label: 'Executing command', detail: 'python3 /home/ubuntu...' },
];

export const EXECUTION_TASKS: ExecutionTask[] = [
  {
    id: 't-1',
    title: 'Create web app to visualize trends',
    completed: true,
    details: 'Built responsive trend viewer with multi-series comparison charts and dark theme tokens.',
  },
  {
    id: 't-2',
    title: 'Compile comprehensive trend summary',
    completed: true,
    details: 'Synthesized regional equity outperformance, cap-weighted concentration, and macro drivers.',
  },
  {
    id: 't-3',
    title: 'Deliver finding to user',
    completed: true,
    details: 'Published interactive web report and downloadable text document artifact.',
  },
];

export const EXECUTION_ARTIFACTS: ArtifactItem[] = [
  {
    id: 'art-web',
    kind: 'web',
    title: 'Stock Market Trends: December 2025 Review',
    subtitle: 'f74qhe.clair.site',
    route: '/runs/demo/results',
  },
  {
    id: 'art-doc',
    kind: 'document',
    title: 'Stock Market Trends: December 2025 Review',
    subtitle: 'Text document',
    route: '/runs/demo/results',
  },
];

export const PERFORMANCE_SERIES: PerformancePoint[] = [
  { period: 'Jan', msciEm: 100, msciEafe: 100, sp500: 100 },
  { period: 'Feb', msciEm: 104, msciEafe: 105, sp500: 101 },
  { period: 'Mar', msciEm: 102, msciEafe: 108, sp500: 96 },
  { period: 'Apr', msciEm: 105, msciEafe: 107, sp500: 93 },
  { period: 'May', msciEm: 109, msciEafe: 111, sp500: 94 },
  { period: 'Jun', msciEm: 112, msciEafe: 114, sp500: 95 },
  { period: 'Jul', msciEm: 121, msciEafe: 116, sp500: 97 },
  { period: 'Aug', msciEm: 124, msciEafe: 119, sp500: 99 },
  { period: 'Sep', msciEm: 120, msciEafe: 115, sp500: 97 },
  { period: 'Oct', msciEm: 126, msciEafe: 112, sp500: 101 },
  { period: 'Nov', msciEm: 129, msciEafe: 108, sp500: 104 },
  { period: 'Dec', msciEm: 127, msciEafe: 104, sp500: 106 },
];

export const NARROWING_SERIES: NarrowingPoint[] = Array.from({ length: 28 }, (_, i) => ({
  label: `${i + 1}`,
  cap: Math.round(18 + ((i * 17) % 38) + Math.sin(i * 0.5) * 8),
  equal: -Math.round(8 + ((i * 11) % 18) + Math.cos(i * 0.4) * 4),
}));
