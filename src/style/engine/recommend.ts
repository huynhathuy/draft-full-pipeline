import { prioritiesFor, type ArchitectInput } from '../architectInput.js';
import { fingerprint } from '../fingerprint.js';
import { objectiveKey, parseQuantum, type Handoff } from '../handoff.js';
import { knowledge, label, rankBundles, roc, score, type Bundle, type QuantumScore } from '../preview.js';
import { styleConfigSchema, type StyleConfig, type StyleResult } from '../results.js';
import { bookEvidence, bookValue, contextEvidence, contextWarnings, distributed, literatureEvidence, minCompatibility, pool, scoringContext, styles, type Evidence, type Style, type Weights } from './knowledge.js';
import { compatibility, inspectStructure } from './structure.js';

const parameter = (id: string) => Number(knowledge.parameters.find((row) => row.id === id)?.default);
export const defaultStyleConfig: StyleConfig = { eta: parameter('E7'), pi: parameter('E12'), mu: parameter('E14') };
const engineVersion = 'v0.10-basic.1';
const inherited = new Set(['scalability', 'elasticity', 'deployability', 'fault_tolerance', 'availability']);
const distributedFamily = new Set<Style>(distributed);
const mean = (values: number[]) => values.reduce((sum, value) => sum + value, 0) / values.length;
const epsilon = 1e-10;
const topCount = 3;
type Candidate = StyleResult['candidates'][number] & { id: Style };
type Diagnostic = NonNullable<StyleResult['diagnostics']>;
type L2Option = Omit<QuantumScore, 'final' | 'runnerUp' | 'flags'> & { style: Style; coverage: number };

function weightedBook(style: Style, weights: Weights) {
  let fit = 0;
  let coverage = 0;
  for (const [characteristic, weight] of Object.entries(weights)) {
    const value = bookValue(style, characteristic);
    if (value === undefined) continue;
    fit += weight * value;
    coverage += weight;
  }
  return { style, fit: Math.min(fit, 1), coverage: Math.min(coverage, 1) };
}

function compareCandidates(a: Candidate, b: Candidate) {
  const difference = b.utility - a.utility;
  return Math.abs(difference) > epsilon ? difference : (b.evidence_mass ?? 0) - (a.evidence_mass ?? 0) || a.id.localeCompare(b.id);
}

function sourceScores(candidates: Candidate[], weights: Weights) {
  return ['Book', 'Model A', 'Practice case', 'Practice guideline'].map((source) => ({
    source,
    scores: new Map(candidates.flatMap((candidate) => {
      let total = 0;
      let covered = 0;
      for (const [key, weight] of Object.entries(weights)) {
        const evidence = candidate.evidence?.filter((row) => row.characteristic === key && row.kind === source) ?? [];
        const mass = evidence.reduce((sum, row) => sum + (row.mass ?? 0), 0);
        if (!mass) continue;
        covered += weight;
        total += weight * evidence.reduce((sum, row) => sum + (row.mass ?? 0) * (row.value ?? 0), 0) / mass;
      }
      return covered ? [[candidate.id, total / covered] as const] : [];
    })),
  }));
}

function agreement(candidates: Candidate[], weights: Weights): Diagnostic['agreement'] {
  const sources = sourceScores(candidates, weights);
  return sources.flatMap((left, index) => sources.slice(index + 1).map((right) => {
    const common = [...left.scores.keys()].filter((style) => right.scores.has(style));
    let cross = 0;
    let leftPairs = 0;
    let rightPairs = 0;
    common.forEach((a, i) => common.slice(i + 1).forEach((b) => {
      const order = (scores: Map<Style, number>) => {
        const d = scores.get(a)! - scores.get(b)!;
        return Math.abs(d) < epsilon ? 0 : Math.sign(d);
      };
      const x = order(left.scores);
      const y = order(right.scores);
      cross += x * y;
      leftPairs += Math.abs(x);
      rightPairs += Math.abs(y);
    }));
    return { left: left.source, right: right.source, common: common.length,
      tau: leftPairs && rightPairs ? cross / Math.sqrt(leftPairs * rightPairs) : null };
  }));
}

function perturb(weights: Weights, characteristic: string, change: number) {
  const values = Object.entries(weights).map(([key, value]) => [key, key === characteristic ? value * (1 + change) : value] as const);
  const total = values.reduce((sum, [, value]) => sum + value, 0);
  return Object.fromEntries(values.map(([key, value]) => [key, value / total]));
}

export function evaluateStyles(handoff: Handoff, input: ArchitectInput, config: StyleConfig = defaultStyleConfig,
  evidenceSources: 'all' | 'book' = 'all') {
  config = styleConfigSchema.parse(config);
  // Use the same hard-constraint and membership validation for imported handoffs and standalone callers.
  handoff = parseQuantum(handoff).handoff;
  const excluded: StyleResult['excluded'] = [];
  const bundles: Bundle[] = [];
  const candidates: Candidate[] = [];
  const structure = inspectStructure(handoff);
  const diagnostics: Diagnostic = {
    warnings: [], known_crossing: structure.knownCrossing, crossing_count: structure.crossingCount,
    signals: structure.structuralSignals, agreement: [], weight_sensitivity: [], bundle_sensitivity: [],
  };
  const output = (status: StyleResult['status']) => ({ status, excluded, bundles, candidates, diagnostics });
  if (handoff.blocking_gaps?.length) {
    diagnostics.warnings.push(...handoff.blocking_gaps);
    return output('INCOMPATIBLE');
  }
  const unresolved = handoff.objectives.filter((objective, index) => {
    const allocation = input.allocations[objectiveKey(objective, index)];
    return !allocation || (allocation.decision === 'keep' && !allocation.mapping.length);
  });
  if (unresolved.length) {
    diagnostics.warnings.push(`Confirm or remove ${unresolved.length} objective allocations in Architect priorities.`);
    return output('INSUFFICIENT_EVIDENCE');
  }
  const systems = prioritiesFor('system', input, handoff);
  const systemWeights = roc(systems);
  if (!systems.length) {
    diagnostics.warnings.push('Set at least one system-level quality characteristic in Architect priorities.');
    return output('INSUFFICIENT_EVIDENCE');
  }
  const sameScope = handoff.partition.groups.length === 1;
  const groupPriorities = handoff.partition.groups.map((group) => ({ group, weights: roc(prioritiesFor(group.id, input, handoff)) }));
  const empty = groupPriorities.filter(({ weights }) => !Object.keys(weights).length).map(({ group }) => group.id);
  if (empty.length) diagnostics.warnings.push(`Set quantum-level quality characteristics for ${empty.join(', ')} to produce complete bundles.`);
  if (!handoff.style_context) diagnostics.warnings.push('Practice evidence requires structured project context. Book and literature evidence are available for this run.');
  const allowed = styles.filter((style) => {
    const reason = sameScope ? structure.l2Gate(style, handoff.partition.groups[0]!.id, true)
      : distributedFamily.has(style) ? undefined : 'A partition with multiple quanta requires a distributed system style.';
    if (reason) excluded.push({ style, stage: 'S1 · Hard gate', reason });
    return !reason;
  });
  if (!allowed.length) return output('INCOMPATIBLE');

  const weighted = allowed.map((style) => weightedBook(style, systemWeights));
  const advisory = Math.max(...weighted.map((row) => row.coverage)) + epsilon < parameter('E5');
  if (advisory) diagnostics.warnings.push('S2 advisory mode · weighted book coverage is below 50%. The book filter records fit and coverage without exclusions.');
  const mustHave = systems.filter((priority) => priority.mustHave);
  const unmappedMustHave = mustHave.filter(({ characteristic }) => weighted.some(({ style }) => bookValue(style, characteristic) === undefined));
  if (unmappedMustHave.length) diagnostics.warnings.push(`Book evidence is missing for must-have criteria: ${unmappedMustHave.map(({ characteristic }) => label(characteristic)).join(', ')}.`);
  const eligible = weighted.filter(({ style }) => {
    if (advisory) return true;
    const veto = mustHave.filter(({ characteristic }) => bookValue(style, characteristic) === 0);
    if (veto.length) excluded.push({ style, stage: 'S2 · Must-have veto', reason: `One book star for ${veto.map(({ characteristic }) => label(characteristic)).join(', ')}.` });
    return !veto.length;
  }).sort((a, b) => b.fit - a.fit || a.style.localeCompare(b.style));
  if (!eligible.length) return output('INCOMPATIBLE');
  const survivors = eligible.filter(({ style, fit }, index) => {
    const keep = advisory || index < parameter('E4') || fit + epsilon >= eligible[0]!.fit - parameter('E3');
    if (!keep) excluded.push({ style, stage: 'S2 · Book filter', reason: 'Book Fit falls outside the keep band and the minimum candidate count was met.' });
    return keep;
  });
  const context = scoringContext(handoff);
  const requirementIds = new Map(Object.keys(systemWeights).map((characteristic) => [characteristic, [...new Set(handoff.objectives.flatMap((objective, index) => {
    const entry = input.allocations[objectiveKey(objective, index)];
    return entry?.decision === 'keep' && entry.mapping.includes(characteristic) ? [objective.nfr_root] : [];
  }))]]));
  const scopedEvidence = (style: Style, characteristic: string, weights: Weights): Evidence[] => {
    const book = bookEvidence(style, characteristic);
    return evidenceSources === 'book' ? book
      : [...book, ...literatureEvidence(style, characteristic), ...contextEvidence(style, characteristic, context, weights)];
  };
  const rank = (weights: Weights) => survivors.map(({ style, fit, coverage }): Candidate => {
    const evidence = Object.keys(weights).flatMap((characteristic) => scopedEvidence(style, characteristic, weights)
      .map((entry) => ({ ...entry, characteristic, requirement_ids: requirementIds.get(characteristic) })));
    const quality = Object.entries(weights).reduce((sum, [key, weight]) =>
      sum + weight * pool(evidence.filter((entry) => entry.characteristic === key)).value, 0);
    const mass = evidence.reduce((sum, entry) => sum + entry.mass, 0);
    const signals = structure.fit(style);
    const structural = mean(signals);
    return { id: style, quality, structural, utility: (1 - config.eta) * quality + config.eta * structural,
      book_fit: fit, coverage, evidence_mass: mass, signals, evidence,
      flags: [...(mass < 2 ? ['LOW_EVIDENCE'] : []), ...(advisory ? ['BOOK_ADVISORY'] : [])],
      warnings: contextWarnings(style, context, weights),
    };
  }).sort(compareCandidates);
  candidates.push(...rank(systemWeights));
  const third = candidates[2];
  const fourth = candidates[3];
  if (third && fourth && third.utility - fourth.utility < 0.02) {
    third.flags?.push('TOSS_UP');
    fourth.flags?.push('TOSS_UP');
  }
  if (candidates.every((candidate) => !candidate.evidence_mass)) {
    diagnostics.warnings.push('The shortlisted system styles have no quality evidence for the selected characteristics.');
    return output('INSUFFICIENT_EVIDENCE');
  }
  diagnostics.agreement = agreement(candidates, systemWeights);
  diagnostics.weight_sensitivity = Object.keys(systemWeights).flatMap((characteristic) => [-0.1, 0.1].map((change) => ({
    characteristic, change, shortlist: rank(perturb(systemWeights, characteristic, change)).slice(0, topCount).map(({ id }) => id),
  })));
  if (empty.length) return output('INSUFFICIENT_EVIDENCE');
  let missingEvidence = false;
  const options = candidates.slice(0, topCount).map((candidate) => {
    const system = candidate.id;
    const quantumOptions = groupPriorities.map(({ group, weights }) => {
      const localContext = scoringContext(handoff, group.id);
      const value = (style: Style, characteristic: string) => {
        const local = contextEvidence(style, characteristic, localContext, weights);
        return local.length ? pool([...bookEvidence(style, characteristic), ...local]).value : bookValue(style, characteristic);
      };
      const reject = (style: Style, reason: string) => {
        excluded.push({ style, stage: 'L2 · Eligibility', reason, system, quantum: group.id });
        return [];
      };
      return (sameScope ? [system] : styles.filter((style) => style !== 'microservices')).flatMap((style): L2Option[] => {
        const blocked = structure.l2Gate(style, group.id, sameScope);
        if (blocked) return reject(style, blocked);
        const compatible = compatibility(system, style, sameScope);
        if (!compatible || compatible.value < minCompatibility) return reject(style, 'Compatibility v2 is below 0.40 or unavailable for this pair.');
        let fit = 0;
        let coverage = 0;
        for (const [key, weight] of Object.entries(weights)) {
          const local = value(style, key);
          const systemic = !sameScope && inherited.has(key) ? value(system, key) : undefined;
          if (local === undefined && systemic === undefined) continue;
          fit += weight * Math.max(local ?? 0, systemic ?? 0);
          coverage += weight;
        }
        if (coverage === 0) {
          missingEvidence = true;
          return reject(style, 'INSUFFICIENT_EVIDENCE · No L2 rating for the selected quality characteristics.');
        }
        return [{ id: group.id, name: group.name ?? group.id, style, fit: Math.min(1, fit),
          compatibility: compatible.value, mismatchRules: compatible.rules, coverage }];
      });
    });
    return { candidate, quantumOptions };
  });

  function withPenalty(pi: number): Bundle[] {
    return options.flatMap(({ candidate, quantumOptions }) => {
      const system = candidate.id;
      if (quantumOptions.some((entries) => !entries.length)) return [];
      const quanta = quantumOptions.map((entries): QuantumScore => {
        const [first, second] = entries.map(({ coverage, ...entry }) => ({ ...entry, coverage, final: entry.fit - pi * (1 - entry.compatibility) }))
          .sort((a, b) => b.final - a.final || a.style.localeCompare(b.style));
        const { coverage, ...winner } = first!;
        return { ...winner, runnerUp: second ? `${label(second.style)} (${score(second.final)})` : '',
          flags: [
            ...(second && winner.final - second.final < 0.02 ? ['L2_TOSS_UP'] : []),
            ...(winner.compatibility < 0.7 ? ['WEAK_COMPAT'] : []),
            ...(winner.fit < 0.5 ? ['LOW_FIT'] : []),
            ...(coverage + epsilon < 1 ? ['PARTIAL_EVIDENCE'] : []),
          ] };
      });
      return [{ style: system, l1: candidate.utility, l2: mean(quanta.map((quantum) => quantum.final)),
        coherence: mean(quanta.map((quantum) => quantum.compatibility)), diversity: new Set(quanta.map((quantum) => quantum.style)).size, quanta,
        warnings: [...structure.systemWarnings(system), ...quanta.flatMap((entry) => structure.warnings(system, entry.id, entry.style as Style, sameScope))] }];
    });
  }
  bundles.push(...rankBundles(config.mu, withPenalty(config.pi)).map(({ score: _score, ...bundle }) => bundle));
  if (bundles.length < options.length) diagnostics.warnings.push('Incomplete shortlisted branches are excluded from the bundle ranking. See Candidate analysis for their L2 decisions.');
  if (!bundles.length) return output(missingEvidence ? 'INSUFFICIENT_EVIDENCE' : 'INCOMPATIBLE');
  diagnostics.bundle_sensitivity = [0.15, 0.25, 0.4].flatMap((pi) => {
    const variants = withPenalty(pi);
    return [0.3, 0.5, 0.7].map((mu) => ({ pi, mu, ranking: rankBundles(mu, variants).map(({ style, score }) => ({ style, score })) }));
  });
  return output('RECOMMENDED');
}

export async function recommendStyles(handoff: Handoff, input: ArchitectInput, config = defaultStyleConfig): Promise<StyleResult> {
  const computed = evaluateStyles(handoff, input, config);
  const [handoff_sha256, architect_input_sha256, config_sha256] = await Promise.all([
    fingerprint(handoff), fingerprint(input), fingerprint({ engineVersion, config }),
  ]);
  const runId = await fingerprint({ handoff_sha256, architect_input_sha256, config_sha256, datasets: knowledge.hashes });
  return {
    ...computed, schema_version: 'STYLE_SELECTION_RESULT@1', partition_id: handoff.partition.id,
    handoff_sha256, architect_input_sha256, config_sha256, config, run_id: `style-${runId.slice(0, 16)}`,
    dataset_version: knowledge.version, dataset_hashes: knowledge.hashes, config_version: engineVersion, generator: 'BUILT_IN_ENGINE',
  };
}
