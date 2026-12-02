import { describe, expect, it } from 'vitest';
import { clinic, parseQuantum } from './handoff.js';
import { defaultPriorities, rankBundles, roc } from './preview.js';
import { fingerprint } from './fingerprint.js';
import { parseResult } from './results.js';

describe('Architecture Studio artifacts', () => {
  it('reproduces the published ranking and varies only the bundle mix', () => {
    expect(rankBundles(0.5).map((bundle) => bundle.score)).toEqual([0.822, 0.754, 0.705]);
    expect(rankBundles(0)[0]?.score).toBe(0.794);
    expect(rankBundles(1)[0]?.score).toBe(0.851);
    expect(rankBundles(0.35)[0]?.quanta).toEqual(rankBundles(0.5)[0]?.quanta);
  });

  it('shares the ROC weight between characteristics of equal importance', () => {
    const weights = roc(defaultPriorities);
    expect(weights.performance).toBeCloseTo(0.395833);
    expect(weights.performance).toBe(weights.reliability);
    expect(weights.scalability).toBeCloseTo(0.145833);
    expect(weights.modularity).toBeCloseTo(0.0625);
    expect(Object.values(weights).reduce((sum, value) => sum + value, 0)).toBeCloseTo(1);
    expect(roc([])).toEqual({});
  });

  it('flags declared constraints that cross the selected partition', () => {
    const handoff = parseQuantum({
      ...clinic,
      stores: [{ id: 'database', members: ['C1', 'C3'], policy: 'KEEP_SHARED' }],
      interactions: clinic.interactions.map((interaction) => ({ ...interaction, local_transaction: true })),
    }).handoff;
    expect(handoff.blocking_gaps).toEqual([
      'C3 → C2 crosses a local-transaction boundary.',
      'database crosses a KEEP_SHARED boundary.',
    ]);
  });

  it('rejects mismatched partition membership and leaves unverified review imports blocked', () => {
    expect(() => parseQuantum({
      ...clinic,
      partition: { ...clinic.partition, groups: [clinic.partition.groups[0], { id: 'Q2', component_ids: ['C1'] }] },
    })).toThrow('belongs to multiple groups');
    expect(() => parseQuantum({ ...clinic, source: { provenance: 'USER_SUPPLIED' } })).toThrow('review ID');
  });

  it('uses the preferred candidate in a Quantum Studio decision export', () => {
    const decision = {
      id: 'review-1', decision: 'PREFERRED_CANDIDATE', selected_candidate: 'P002',
      input_provenance: 'USER_SUPPLIED', quality_measurement_status: 'NOT_MEASURED',
      architecture: {
        components: clinic.components, interactions: clinic.interactions, stores: [], keep_apart: [],
        requirements: [
          { id: 'R3', text: 'p95 within two seconds.', quality_allocations: [] },
          { id: 'R4', duplicate_of: 'R3', text: 'Fast response.', quality_allocations: [{ characteristic: 'Performance efficiency', component_ids: ['C3'] }] },
        ],
      },
      comparison: [{ id: 'P001', groups: [['C1', 'C2', 'C3']], score: 7 }, { id: 'P002', groups: [['C1', 'C2'], ['C3']], score: 11 }],
    };
    const { handoff } = parseQuantum(decision);
    expect(handoff.partition.id).toBe('P002');
    expect(handoff.objectives[0]).toMatchObject({ nfr_root: 'R3', quantum_ids: ['Q2'], review_status: 'UNCONFIRMED' });
  });

  it('binds imported results to the exact handoff and architect input', async () => {
    const input = { priorities: {}, allocations: {}, context: '' };
    const artifact = {
      schema_version: 'STYLE_SELECTION_RESULT@1',
      handoff_sha256: await fingerprint(clinic), architect_input_sha256: await fingerprint(input),
      partition_id: clinic.partition.id, dataset_version: 'v0.10', config_version: 'test', run_id: 'test',
      status: 'INSUFFICIENT_EVIDENCE', candidates: [], excluded: [], bundles: [],
    };
    await expect(parseResult(artifact, clinic, input)).resolves.toMatchObject({ run_id: 'test' });
    await expect(parseResult(artifact, clinic, { ...input, context: 'Changed' })).rejects.toThrow('different partition or architect input');
  });
});
