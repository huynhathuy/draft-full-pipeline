import { z } from 'zod';
import { characteristics } from './preview.js';

const id = z.string().trim().min(1).max(200);
const ids = z.array(id);
const component = z.object({ id, name: id }).passthrough();
const group = z.object({ id, name: id.optional(), component_ids: ids.min(1) });
const interaction = z.object({
  source: id, target: id, mode: z.enum(['SYNC', 'ASYNC', 'UNKNOWN']),
  weight: z.number().nonnegative(), local_transaction: z.boolean(),
}).passthrough();
const store = z.object({ id, members: ids.min(1), policy: z.enum(['KEEP_SHARED', 'SPLITTABLE']) }).passthrough();
const separation = z.object({ left: id, right: id }).passthrough();
const objective = z.object({
  nfr_root: id, iso_characteristic: id, component_ids: ids, quantum_ids: ids,
  provenance: id.optional(), review_status: id.optional(), text: z.string().optional(),
}).passthrough();
const deploymentSchema = z.object({
  quantum_is_deployment_unit: z.boolean().nullable(),
  status: id,
  quanta: z.array(z.object({
    quantum_id: id,
    status: id,
    units: z.array(z.object({ id, component_ids: ids.min(1) })).min(1),
  })).optional(),
}).passthrough();
const styleContextSchema = z.object({
  system: z.record(z.string(), z.unknown()).optional(),
  org: z.record(z.string(), z.unknown()).optional(),
  quanta: z.record(z.string(), z.record(z.string(), z.unknown())).optional(),
}).passthrough();

const handoffSchema = z.object({
  schema_version: z.literal('QUANTUM_STYLE_HANDOFF@1'),
  project_id: id,
  source: z.object({
    component_run_id: id.nullish(), component_revision: z.number().int().nonnegative().nullish(),
    component_review_id: id.optional(), component_handoff_sha256: z.string().regex(/^[a-f0-9]{64}$/).optional(),
    quantum_review_id: id.nullish(), provenance: id,
  }).passthrough(),
  partition: z.object({ id, groups: z.array(group).min(1), design_score: z.number().nullable() }).passthrough(),
  components: z.array(component).optional(),
  objectives: z.array(objective),
  interactions: z.array(interaction),
  stores: z.array(store).optional(),
  keep_apart: z.array(separation).optional(),
  blocking_gaps: z.array(z.string()).optional(),
  deployment: deploymentSchema,
  style_context: styleContextSchema.optional(),
  source_notices: z.array(z.string()).optional(),
  comparison: z.array(z.object({
    id, groups: z.array(ids.min(1)).min(1), score: z.number(), costs: z.record(z.string(), z.number()).optional(),
  }).passthrough()).optional(),
  quality_measurement_status: id,
}).passthrough();
export type Handoff = z.infer<typeof handoffSchema>;
export type Objective = Handoff['objectives'][number];

const quantumReviewSchema = z.object({
  id, decision: z.literal('PREFERRED_CANDIDATE'), selected_candidate: id,
  input_provenance: id, quality_measurement_status: id,
  deployment: deploymentSchema.optional(), style_context: styleContextSchema.optional(),
  note: z.string().optional(), recorded_at: z.string().optional(), actor: id.optional(),
  architecture: z.object({
    components: z.array(component).min(1), interactions: z.array(interaction),
    stores: z.array(store), keep_apart: z.array(separation),
    requirements: z.array(z.object({
      id, text: z.string(), duplicate_of: id.nullish(),
      quality_allocations: z.array(z.object({ characteristic: id, component_ids: ids, source_quote: z.string().optional() }).passthrough()),
    }).passthrough()),
    quality_scenarios: z.array(z.unknown()).optional(),
    interaction_contracts: z.array(z.unknown()).optional(),
    ownership_decisions: z.array(z.unknown()).optional(),
  }).passthrough(),
  comparison: z.array(z.object({
    id, groups: z.array(ids.min(1)).min(1), score: z.number(),
    costs: z.record(z.string(), z.number()).optional(),
  })),
}).passthrough();

export interface ImportedQuantum {
  handoff: Handoff;
  comparison: { id: string; groups: string[][]; score: number; costs?: Record<string, number> }[];
  artifact: unknown;
}

function validateMembership(handoff: Handoff) {
  const membership = new Map<string, string>();
  const quantumIds = new Set<string>();
  for (const quantum of handoff.partition.groups) {
    if (quantumIds.has(quantum.id)) throw new Error(`Duplicate quantum ID ${quantum.id}.`);
    quantumIds.add(quantum.id);
    for (const member of quantum.component_ids) {
      if (membership.has(member)) throw new Error(`Component ${member} belongs to multiple groups or appears twice.`);
      membership.set(member, quantum.id);
    }
  }
  if (handoff.components) {
    const ids = new Set(handoff.components.map((entry) => entry.id));
    if (ids.size !== handoff.components.length || ids.size !== membership.size || [...ids].some((key) => !membership.has(key))) {
      throw new Error('The partition must assign each declared component exactly once.');
    }
  }
  function quantumFor(member: string) {
    const result = membership.get(member);
    if (!result) throw new Error(`Unknown component ${member} in handoff evidence.`);
    return result;
  }
  const gaps = [...(handoff.blocking_gaps ?? [])];
  const declaredQuanta = new Set<string>();
  for (const topology of handoff.deployment.quanta ?? []) {
    if (!quantumIds.has(topology.quantum_id) || declaredQuanta.has(topology.quantum_id)) {
      throw new Error(`Invalid or duplicate deployment topology for ${topology.quantum_id}.`);
    }
    declaredQuanta.add(topology.quantum_id);
    const units = new Set(topology.units.map((unit) => unit.id));
    const deployed = topology.units.flatMap((unit) => unit.component_ids);
    const expected = handoff.partition.groups.find((entry) => entry.id === topology.quantum_id)!.component_ids;
    if (units.size !== topology.units.length || new Set(deployed).size !== expected.length ||
        deployed.length !== expected.length || deployed.some((member) => quantumFor(member) !== topology.quantum_id)) {
      throw new Error(`Deployment units for ${topology.quantum_id} must cover its components exactly once.`);
    }
    if (['APPROVED', 'CONFIRMED'].includes(topology.status) && topology.units.length > 1 &&
        handoff.deployment.quantum_is_deployment_unit && ['APPROVED', 'CONFIRMED'].includes(handoff.deployment.status)) {
      gaps.push(`Deployment topology for ${topology.quantum_id} conflicts with the confirmed single-deployable constraint.`);
    }
  }
  for (const edge of handoff.interactions) {
    const crosses = quantumFor(edge.source) !== quantumFor(edge.target);
    if (edge.local_transaction && crosses) gaps.push(`${edge.source} → ${edge.target} crosses a local-transaction boundary.`);
  }
  for (const dataStore of handoff.stores ?? []) {
    const groups = new Set(dataStore.members.map(quantumFor));
    if (dataStore.policy === 'KEEP_SHARED' && groups.size > 1) gaps.push(`${dataStore.id} crosses a KEEP_SHARED boundary.`);
  }
  for (const pair of handoff.keep_apart ?? []) {
    if (quantumFor(pair.left) === quantumFor(pair.right)) gaps.push(`${pair.left} and ${pair.right} violate a keep-apart rule.`);
  }
  for (const entry of handoff.objectives) {
    const scope = new Set(entry.component_ids.map(quantumFor));
    if (entry.quantum_ids.some((key) => !quantumIds.has(key)) ||
        (scope.size && (scope.size !== new Set(entry.quantum_ids).size || entry.quantum_ids.some((key) => !scope.has(key))))) {
      throw new Error(`Objective ${entry.nfr_root} has a quantum scope inconsistent with the partition.`);
    }
  }
  return { ...handoff, blocking_gaps: [...new Set(gaps)] };
}

export function parseQuantum(artifact: unknown): ImportedQuantum {
  const supplied = handoffSchema.safeParse(artifact);
  if (supplied.success) {
    if (!supplied.data.source.quantum_review_id && supplied.data.source.provenance !== 'PREPARED_FIXTURE') {
      throw new Error('A project handoff needs a Quantum Studio review ID.');
    }
    return { handoff: validateMembership(supplied.data), comparison: supplied.data.comparison ?? [], artifact };
  }
  const review = quantumReviewSchema.safeParse(artifact);
  if (!review.success) throw new Error('Choose a QUANTUM_STYLE_HANDOFF@1 file or the decision JSON from a Quantum Studio preferred-candidate review.');
  const { architecture, comparison } = review.data;
  const selected = comparison.filter((candidate) => candidate.id === review.data.selected_candidate);
  if (selected.length !== 1) throw new Error('The preferred candidate must appear exactly once in the comparison.');
  const candidate = selected[0]!;
  const groups = candidate.groups.map((component_ids, index) => ({ id: `Q${index + 1}`, component_ids }));
  const requirements = new Map(architecture.requirements.map((requirement) => [requirement.id, requirement]));
  const objectives = architecture.requirements.flatMap((requirement) => {
    let root = requirement;
    const visited = new Set<string>();
    while (root.duplicate_of) {
      visited.add(root.id);
      const next = requirements.get(root.duplicate_of);
      if (!next || visited.has(next.id)) throw new Error(`Invalid objective lineage for ${requirement.id}.`);
      root = next;
    }
    return requirement.quality_allocations.map((allocation) => ({
      nfr_root: root.id, source_requirement_id: requirement.id, text: root.text,
      iso_characteristic: allocation.characteristic, component_ids: allocation.component_ids,
      quantum_ids: groups.filter((entry) => entry.component_ids.some((member) => allocation.component_ids.includes(member))).map((entry) => entry.id),
      provenance: review.data.input_provenance, review_status: 'UNCONFIRMED', source_quote: allocation.source_quote,
      allocation_evidence: allocation,
    }));
  });
  const handoff: Handoff = {
    schema_version: 'QUANTUM_STYLE_HANDOFF@1', project_id: `quantum-${review.data.id}`,
    source: { quantum_review_id: review.data.id, provenance: review.data.input_provenance },
    partition: { id: candidate.id, groups, design_score: candidate.score },
    components: architecture.components, objectives, interactions: architecture.interactions,
    stores: architecture.stores, keep_apart: architecture.keep_apart, requirements: architecture.requirements,
    quality_scenarios: architecture.quality_scenarios, interaction_contracts: architecture.interaction_contracts,
    ownership_decisions: architecture.ownership_decisions,
    review: { id: review.data.id, actor: review.data.actor, recorded_at: review.data.recorded_at, note: review.data.note },
    deployment: review.data.deployment ?? { quantum_is_deployment_unit: null, status: 'UNKNOWN' },
    style_context: review.data.style_context,
    quality_measurement_status: review.data.quality_measurement_status,
  };
  return { handoff: validateMembership(handoff), comparison, artifact };
}

export const clinic: Handoff = {
  schema_version: 'QUANTUM_STYLE_HANDOFF@1', project_id: 'clinic',
  source: { component_run_id: 'example-run', component_revision: 0, provenance: 'PREPARED_FIXTURE' },
  partition: { id: 'P002', design_score: 11, groups: [
    { id: 'Q1', name: 'Appointment management', component_ids: ['C1', 'C2'] },
    { id: 'Q2', name: 'Data lookup', component_ids: ['C3'] },
  ] },
  components: [{ id: 'C1', name: 'Appointment Management' }, { id: 'C2', name: 'Notification' }, { id: 'C3', name: 'Data Lookup' }],
  objectives: [{
    nfr_root: 'R3', iso_characteristic: 'Performance efficiency', component_ids: ['C1', 'C3'], quantum_ids: ['Q1', 'Q2'],
    text: 'Server p95 response time must stay within 2 seconds under a 50-user workload for 30 minutes.',
    provenance: 'PREPARED_FIXTURE', review_status: 'UNCONFIRMED',
  }],
  interactions: [{ source: 'C1', target: 'C2', mode: 'SYNC', weight: 2, local_transaction: false },
    { source: 'C3', target: 'C2', mode: 'SYNC', weight: 1, local_transaction: false }],
  deployment: { quantum_is_deployment_unit: null, status: 'UNKNOWN' },
  quality_measurement_status: 'NOT_MEASURED',
};

export const objectiveKey = (entry: Objective, index: number) => `${entry.nfr_root}:${entry.iso_characteristic}:${index}`;
export type Allocation = { decision: 'keep' | 'remove'; mapping: string[]; reason: string };

export function suggestMapping(isoLabel: string) {
  const normalized = isoLabel.toLowerCase().replaceAll(' ', '_');
  if (normalized === 'performance_efficiency') return 'performance';
  return characteristics.includes(normalized) ? normalized : '';
}
