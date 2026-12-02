import data from './knowledge.json';
import { datasetVersion } from './datasetVersion.js';

export const knowledge = { ...data, version: datasetVersion };

const labels: Record<string, string> = {
  orchestration_soa: 'Orchestration-driven SOA',
  event_driven: 'Event-driven',
  service_based: 'Service-based',
  space_based: 'Space-based',
};

export const label = (key: string) => labels[key] ?? key.replaceAll('_', ' ').replace(/^./, (initial) => initial.toUpperCase());
export const score = (value: number) => value.toFixed(3);
export const percent = (value: number, decimals = 0) => `${(value * 100).toFixed(decimals)}%`;
export const characteristics = ['performance', 'reliability', 'scalability', 'modularity', 'testability', 'evolutionary', 'simplicity', 'elasticity', 'deployability', 'fault_tolerance', 'overall_cost', 'availability', 'security', 'privacy', 'data_integrity', 'data_residency', 'maintainability', 'portability', 'usability', 'extensibility', 'observability', 'consistency', 'team_autonomy'];

export interface QuantumScore {
  id: string;
  name: string;
  style: string;
  fit: number;
  compatibility: number;
  final: number;
  runnerUp: string;
  flags: string[];
  mismatchRules?: string[];
}

export interface Bundle {
  style: string;
  l1: number;
  l2: number;
  coherence: number;
  diversity: number;
  quanta: QuantumScore[];
  referenceScore?: number;
  warnings?: string[];
}

export const candidates = knowledge.l1.map((row) => ({
  id: row.L1, quality: Number(row.U_char), structural: Number(row.SF), utility: Number(row.U_L1),
  signals: [Number(row.async_part), Number(row.shared_part), Number(row.atomic_part)],
}));

const workedBundles: Bundle[] = knowledge.bundles.map((row) => ({
  style: row.L1,
  l1: Number(row.U_L1),
  l2: Number(row.Q_mean_final),
  coherence: Number(row.coherence),
  diversity: Number(row.distinct_L2_styles),
  referenceScore: Number(row.B),
  quanta: knowledge.l2.filter((entry) => entry.L1 === row.L1).map((entry) => ({
    id: entry.quantum.split(' ')[0]!,
    name: entry.quantum.slice(entry.quantum.indexOf(' ') + 1).replace('/', ' / '),
    style: entry.style,
    fit: Number(entry.fit), compatibility: Number(entry.compat), final: Number(entry.final),
    runnerUp: entry.runner_up.replace(/^\w+/, label),
    flags: entry.flags.split(';').map((flag) => flag.trim()).filter(Boolean),
  })),
}));

export function rankBundles(mu: number, bundles: Bundle[] = workedBundles) {
  return bundles
    .map((bundle) => ({ ...bundle, score: mu === 0.5 && bundle.referenceScore !== undefined
      ? bundle.referenceScore
      : mu * bundle.l1 + (1 - mu) * bundle.l2 }))
    .sort((a, b) => b.score - a.score || a.style.localeCompare(b.style));
}

export const workedQuanta = workedBundles[0]?.quanta ?? [];
export type Importance = 'High' | 'Medium' | 'Low';
export type Priority = { characteristic: string; importance: Importance; mustHave: boolean };
export const importanceLevels = ['High', 'Medium', 'Low'] as const;
export const defaultPriorities: Priority[] = [
  { characteristic: 'performance', importance: 'High', mustHave: true },
  { characteristic: 'reliability', importance: 'High', mustHave: false },
  { characteristic: 'scalability', importance: 'Medium', mustHave: false },
  { characteristic: 'modularity', importance: 'Low', mustHave: false },
];

export function roc(priorities: Priority[]) {
  const count = priorities.length;
  const positionWeights = priorities.map((_, index) =>
    priorities.slice(index).reduce((sum, __, offset) => sum + 1 / (index + offset + 1), 0) / count);
  let offset = 0;
  const weights: Record<string, number> = {};
  for (const importance of importanceLevels) {
    const group = priorities.filter((priority) => priority.importance === importance);
    if (!group.length) continue;
    const mean = positionWeights.slice(offset, offset + group.length).reduce((sum, weight) => sum + weight, 0) / group.length;
    group.forEach((priority) => { weights[priority.characteristic] = mean; });
    offset += group.length;
  }
  return weights;
}
