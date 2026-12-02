import type { Handoff } from '../handoff.js';
import { knowledge } from '../preview.js';

export const distributed = ['service_based', 'event_driven', 'space_based', 'microservices'] as const;
export const styles = ['layered', 'modular_monolith', 'pipeline', 'microkernel', 'orchestration_soa', ...distributed] as const;
export type Style = typeof styles[number];
export type Weights = Record<string, number>;

const book = new Map(knowledge.book.map((row) => [
  row.architecture_style.startsWith('Orchestration') ? 'orchestration_soa' : row.architecture_style.toLowerCase().replaceAll('-', '_'),
  row as Record<string, string>,
]));
const aliases: Record<string, string> = { cost: 'overall_cost', evolvability: 'evolutionary' };
const canonical = (name: string) => aliases[name.trim()] ?? name.trim();
const attributes = (source: string) => new Set(source.split(';').filter(Boolean).map(canonical));
const unitInterval = (n: string) => n.trim() !== '' && Number(n) >= 0 && Number(n) <= 1;
const confidence: Record<string, number> = { high: 1, medium: 0.6, low: 0.3 };
const modelStrength: Record<string, number> = { EXTRACTED: 2, DERIVED: 1, MEASURED: 3 };
export const minCompatibility = 0.4;

export function bookValue(style: Style, characteristic: string) {
  // D2 uses the proposal's placeholder. The source CSV stores stars divided by five.
  const placeholder: Record<string, string> = { modularity: '0.6', evolutionary: '0.4' };
  const entry = style === 'modular_monolith'
    ? placeholder[characteristic] ?? book.get('layered')?.[characteristic]
    : book.get(style)?.[characteristic];
  return entry && unitInterval(entry) && Number(entry) >= 0.2 ? (Number(entry) * 5 - 1) / 4 : undefined;
}

export type Evidence = { kind: 'Book' | 'Model A' | 'Practice case' | 'Practice guideline'; source: string; locator: string; value: number; mass: number };

export function bookEvidence(style: Style, characteristic: string): Evidence[] {
  const value = bookValue(style, characteristic);
  return value === undefined ? [] : [{
    kind: 'Book', source: 'Book ratings', value, mass: 2,
    locator: style === 'modular_monolith'
      ? `D2 placeholder based on Layered · ${characteristic}`
      : `${knowledge.sources.book} · ${style} · ${characteristic}`,
  }];
}

export function literatureEvidence(style: Style, characteristic: string): Evidence[] {
  const sources = new Set<string>();
  return knowledge.literature.flatMap((row) => {
    const mass = modelStrength[row.status];
    if (row.style !== style || canonical(row.quality_attribute) !== characteristic || !mass ||
        !unitInterval(row.x_norm) || sources.has(row.source_id)) return [];
    sources.add(row.source_id);
    return [{ kind: 'Model A', source: row.source_id, locator: row.source_locator, value: Number(row.x_norm), mass }];
  });
}

export type Context = { system?: Record<string, unknown>; q?: Record<string, unknown>; org?: Record<string, unknown> };
export function scoringContext(handoff: Handoff, quantum?: string): Context {
  const context = handoff.style_context;
  return { system: context?.system, org: context?.org, q: quantum ? context?.quanta?.[quantum] : context?.system };
}

function readPath(context: Context, path: string): unknown {
  return path.split('.').reduce<unknown>((object, key) =>
    object && typeof object === 'object' && Object.hasOwn(object, key) ? Reflect.get(object, key) : undefined, context);
}

function caseEvidence(style: Style, characteristic: string, context: Context): Evidence[] {
  return knowledge.practices.flatMap((row) => {
    const toStyle = row.style_to_norm === style;
    const reversed = !toStyle && row.style_from_norm === style && ['revert', 'consolidate'].includes(row.decision_type);
    if (!toStyle && !reversed) return [];
    const improved = attributes(row.improved).has(characteristic);
    const degraded = attributes(row.degraded).has(characteristic);
    if (improved === degraded) return [];
    const comparisons = [
      [row.ctx_workflow_shape, context.q?.workflow_shape],
      [row.ctx_team_scale, context.org?.team_scale],
      [row.ctx_data_topology_after, context.q?.data_topology],
    ].filter(([reference]) => reference && reference !== 'unknown');
    const similarity = comparisons.length ? comparisons.filter(([reference, project]) => reference === project).length / comparisons.length : 0;
    const mass = 0.5 * (confidence[row.source_confidence] ?? 0) * (confidence[row.label_confidence] ?? 0) * similarity;
    return mass > 0 ? [{
      kind: 'Practice case', source: row.case_id, locator: `${row.organization} · ${row.source_url}`,
      value: Number(reversed ? degraded : improved), mass,
    }] : [];
  });
}

function atomMatches(atom: string, context: Context, weights: Weights) {
  if (/^weight\([\w_]+\)(?:\+weight\([\w_]+\))* high$/.test(atom)) {
    const fields = [...atom.matchAll(/weight\((\w+)\)/g)];
    return fields.reduce((sum, [, field]) => sum + (weights[canonical(field!)] ?? 0), 0) >= 0.5;
  }
  const match = /^(\w+(?:\.\w+)+)\s*(==|!=|>=|\sin\s|\sincludes\s|\s)\s*(\{[^}]+\}|[\w.]+)$/.exec(atom);
  if (!match) return false;
  const [, path, operator, expected] = match;
  const actual = readPath(context, path!);
  if (actual === undefined || actual === null) return false;
  switch (operator?.trim()) {
    case 'in': return typeof actual === 'string' && expected!.slice(1, -1).split(',').includes(actual);
    case 'includes': return Array.isArray(actual) ? actual.includes(expected) : actual === expected;
    case '>=': return typeof actual === 'number' && actual >= Number(expected);
    default: {
      const token = expected === 'true' ? true : expected === 'false' ? false : expected;
      return operator?.trim() === '!=' ? actual !== token : actual === token;
    }
  }
}

const applies = (condition: string, context: Context, weights: Weights) =>
  condition.split(/\s+AND\s+/).every((atom) => atomMatches(atom, context, weights));

function guidelineEvidence(style: Style, characteristic: string, context: Context, weights: Weights): Evidence[] {
  return knowledge.guidelines.flatMap((row) => {
    if (row.style !== style || !['favor', 'disfavor'].includes(row.polarity) ||
        !attributes(row.affected_characteristics).has(characteristic) || !applies(row.condition_machine, context, weights)) return [];
    const mass = 0.5 * (confidence[row.source_confidence] ?? 0);
    return mass > 0 ? [{ kind: 'Practice guideline', source: row.rule_id, locator: `${row.statement} · ${row.source_url}`,
      value: Number(row.polarity === 'favor'), mass }] : [];
  });
}

export function contextEvidence(style: Style, characteristic: string, context: Context, weights: Weights) {
  return [...caseEvidence(style, characteristic, context), ...guidelineEvidence(style, characteristic, context, weights)];
}

export function contextWarnings(style: Style, context: Context, weights: Weights) {
  return knowledge.guidelines.filter((row) => row.style === style && row.polarity === 'precondition' &&
    applies(row.condition_machine, context, weights)).map((row) => `${row.rule_id} · ${row.statement}`);
}

export function pool(evidence: Evidence[]) {
  const mass = evidence.reduce((sum, entry) => sum + entry.mass, 0);
  return { mass, value: (1 + evidence.reduce((sum, entry) => sum + entry.mass * entry.value, 0)) / (2 + mass) };
}
