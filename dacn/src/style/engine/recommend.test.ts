import { describe, expect, it } from 'vitest';
import { emptyArchitectInput, type ArchitectInput } from '../architectInput.js';
import { clinic, objectiveKey, type Handoff } from '../handoff.js';
import { parseResult } from '../results.js';
import { bookValue, contextEvidence } from './knowledge.js';
import { defaultStyleConfig, evaluateStyles, recommendStyles } from './recommend.js';
import { inspectStructure } from './structure.js';

const reviewed: Handoff = { ...clinic, source: { provenance: 'USER_SUPPLIED', quantum_review_id: 'review-1' } };
const confirmed: ArchitectInput = {
  ...emptyArchitectInput,
  allocations: { [objectiveKey(clinic.objectives[0]!, 0)]: { decision: 'keep', mapping: ['performance'], reason: 'Reviewed p95 requirement.' } },
};

describe('Style Selection BASIC v0.10', () => {
  it('scores a reviewed partition deterministically and exports a valid result', async () => {
    const result = await recommendStyles(reviewed, confirmed);
    expect(result).toEqual(await recommendStyles(reviewed, confirmed));
    expect(await parseResult(result, reviewed, confirmed)).toEqual(result);
    expect(result.status).toBe('RECOMMENDED');
    expect(result.candidates).toHaveLength(4);
    expect(result.bundles).toHaveLength(3);
    expect(result.bundles.every((bundle) => bundle.quanta.length === 2)).toBe(true);
    expect(result.candidates.find((row) => row.id === 'event_driven')).toMatchObject({ quality: 0.75, evidence_mass: 2, coverage: 1 });
    expect(result.candidates.find((row) => row.id === 'event_driven')?.structural).toBeCloseTo(4 / 9);
    expect(result.bundles.find((row) => row.style === 'event_driven')?.warnings?.[0]).toContain('SYNC_UNDER_EDA');
    expect(result.diagnostics?.bundle_sensitivity).toHaveLength(9);
    expect(result.diagnostics?.weight_sensitivity).toHaveLength(2);
  });

  it('applies weighted coverage and the must-have veto without padding the shortlist', () => {
    const systems = [{ characteristic: 'simplicity', importance: 'High', mustHave: true }] as const;
    const result = evaluateStyles(reviewed, { ...confirmed, priorities: { system: [...systems] } });
    expect(result.bundles.map((bundle) => bundle.style)).toEqual(['service_based']);
    expect(result.excluded.filter((entry) => entry.stage.includes('veto'))).toHaveLength(3);
    const advisory = evaluateStyles(reviewed, { ...confirmed, priorities: { system: [
      { ...systems[0], importance: 'Low' }, { characteristic: 'security', importance: 'High', mustHave: true },
    ] } });
    expect(advisory.excluded.some((entry) => entry.stage.includes('veto'))).toBe(false);
    expect(advisory.candidates[0]?.coverage).toBeCloseTo(0.25);
    expect(advisory.diagnostics.warnings.join(' ')).toContain('missing for must-have criteria');
  });

  it('reports unconfirmed allocations and empty quantum scopes without partial bundle scores', () => {
    expect(evaluateStyles(reviewed, emptyArchitectInput).status).toBe('INSUFFICIENT_EVIDENCE');
    const result = evaluateStyles(reviewed, { ...confirmed, priorities: { Q2: [] } });
    expect(result.status).toBe('INSUFFICIENT_EVIDENCE');
    expect(result.bundles).toEqual([]);
    expect(result.diagnostics.warnings[0]).toContain('Q2');
  });

  it('halts when an atomic link or KEEP_SHARED store crosses quantum boundaries', () => {
    const structure: Handoff = { ...reviewed, stores: [{ id: 'db', policy: 'KEEP_SHARED', members: ['C1', 'C3'] }],
      interactions: reviewed.interactions.map((edge) => ({ ...edge, local_transaction: true })) };
    const result = evaluateStyles(structure, confirmed);
    expect(result.status).toBe('INCOMPATIBLE');
    expect(result.diagnostics.warnings.join(' ')).toMatch(/local-transaction.*KEEP_SHARED/);
    expect(result.candidates).toEqual([]);
  });

  it('requires confirmed separately deployed processors for nested Event-driven', () => {
    const topology: Handoff = {
      ...reviewed,
      stores: [{ id: 'events', policy: 'KEEP_SHARED', members: ['C1', 'C2'] }],
      interactions: reviewed.interactions.map((edge) => edge.target === 'C2' && edge.source === 'C1' ? { ...edge, mode: 'ASYNC' } : edge),
    };
    expect(inspectStructure(topology).l2Gate('event_driven', 'Q1', false)).toContain('UNSUPPORTED_BY_STRUCTURE');
    const confirmedUnits: Handoff = { ...topology, deployment: {
      ...topology.deployment, quanta: [{ quantum_id: 'Q1', status: 'CONFIRMED', units: [
        { id: 'processor-1', component_ids: ['C1'] }, { id: 'processor-2', component_ids: ['C2'] },
      ] }],
    } };
    expect(inspectStructure(confirmedUnits).l2Gate('event_driven', 'Q1', false)).toBeUndefined();
    expect(inspectStructure({ ...topology, deployment: { status: 'CONFIRMED', quantum_is_deployment_unit: true } })
      .l2Gate('space_based', 'Q1', false)).toContain('single deployable');
  });

  it('uses the same system and quantum style for a single quantum', () => {
    const single: Handoff = { ...reviewed,
      partition: { ...reviewed.partition, groups: [{ id: 'Q1', component_ids: ['C1', 'C2', 'C3'] }] },
      objectives: reviewed.objectives.map((entry) => ({ ...entry, quantum_ids: ['Q1'] })),
    };
    const result = evaluateStyles(single, confirmed);
    expect(result.status).toBe('RECOMMENDED');
    expect(result.bundles.every((bundle) => bundle.quanta[0]?.style === bundle.style && bundle.coherence === 1)).toBe(true);
    expect(bookValue('modular_monolith', 'modularity')).toBe(0.5);
    expect(bookValue('modular_monolith', 'evolutionary')).toBe(0.25);
  });

  it('pools matching practice sources and leaves unknown conditions unscored', async () => {
    expect(contextEvidence('event_driven', 'scalability', {}, { scalability: 1 })).toEqual([]);
    const evidence = contextEvidence('event_driven', 'scalability',
      { q: { workflow_shape: 'event_stream', data_topology: 'event_log' }, org: { team_scale: 'many_teams' } }, { scalability: 1 });
    expect(evidence.map(({ source, mass }) => [source, mass])).toEqual([['PC12', 0.18], ['PG11', 0.3]]);
    expect(contextEvidence('layered', 'deployability', { system: { greenfield: false, current_style: 'n_tier' } }, {}).map(({ source }) => source)).toContain('PG01');
    expect(contextEvidence('space_based', 'performance', {
      q: { scaling_profile: { peak_to_avg: 8 }, data_profile: { working_set_fits_memory: true } },
    }, { performance: 0.7 }).map(({ source }) => source)).toContain('PG14');
    const base = await recommendStyles(reviewed, confirmed);
    const tuned = await recommendStyles(reviewed, confirmed, { ...defaultStyleConfig, eta: 0.35 });
    expect(tuned.run_id).not.toBe(base.run_id);
    expect(tuned.candidates[0]?.utility).not.toBe(base.candidates[0]?.utility);
  });
});
