import { z } from 'zod';
import type { Handoff } from './handoff.js';
import type { ArchitectInput } from './architectInput.js';
import { fingerprint } from './fingerprint.js';

const key = z.string().min(1);
const probability = z.number().min(0).max(1);
const quantumSchema = z.object({
  id: key, name: key, style: key, fit: probability, compatibility: probability,
  final: z.number().min(-1).max(1), runnerUp: z.string(), flags: z.array(z.string()),
  mismatchRules: z.array(z.string()).optional(),
});
const bundleSchema = z.object({
  style: key, l1: probability, l2: z.number().min(-1).max(1), coherence: probability,
  diversity: z.number().int().nonnegative(), quanta: z.array(quantumSchema).min(1), warnings: z.array(z.string()).optional(),
});
export const styleConfigSchema = z.object({ eta: probability, pi: probability, mu: probability });
export type StyleConfig = z.infer<typeof styleConfigSchema>;

const resultSchema = z.object({
  schema_version: z.literal('STYLE_SELECTION_RESULT@1'),
  handoff_sha256: z.string().regex(/^[a-f0-9]{64}$/), architect_input_sha256: z.string().regex(/^[a-f0-9]{64}$/),
  partition_id: key, dataset_version: key, config_version: key, run_id: key,
  dataset_hashes: z.record(z.string(), z.string().regex(/^[a-f0-9]{64}$/)).optional(),
  generator: z.literal('BUILT_IN_ENGINE').optional(),
  config_sha256: z.string().regex(/^[a-f0-9]{64}$/).optional(),
  config: styleConfigSchema.optional(),
  diagnostics: z.object({
    warnings: z.array(z.string()),
    known_crossing: z.number().nonnegative(),
    crossing_count: z.number().nonnegative(),
    signals: z.array(z.object({ name: key, count: z.number().nonnegative(), matches: z.number().nonnegative() })),
    agreement: z.array(z.object({ left: key, right: key, common: z.number().nonnegative(), tau: z.number().min(-1).max(1).nullable() })),
    weight_sensitivity: z.array(z.object({ characteristic: key, change: z.number(), shortlist: z.array(key) })),
    bundle_sensitivity: z.array(z.object({
      pi: probability, mu: probability, ranking: z.array(z.object({ style: key, score: z.number() })),
    })),
  }).optional(),
  status: z.enum(['RECOMMENDED', 'INCOMPATIBLE', 'INSUFFICIENT_EVIDENCE']),
  candidates: z.array(z.object({
    id: key, quality: probability, structural: probability, utility: probability,
    book_fit: probability.optional(), coverage: probability.optional(), evidence_mass: z.number().nonnegative().optional(),
    flags: z.array(z.string()).optional(),
    warnings: z.array(z.string()).optional(),
    signals: z.array(probability).optional(), evidence: z.array(z.object({
      characteristic: key, source: key, locator: key, requirement_ids: z.array(key).optional(),
      kind: key.optional(), value: probability.optional(), mass: z.number().nonnegative().optional(),
    })).optional(),
  })),
  excluded: z.array(z.object({ style: key, stage: key, reason: key, system: key.optional(), quantum: key.optional() })),
  bundles: z.array(bundleSchema).max(3),
}).superRefine((result, context) => {
  if ((result.status === 'RECOMMENDED') !== (result.bundles.length > 0)) {
    context.addIssue({ code: 'custom', message: 'Bundle availability conflicts with the result status.' });
  }
  if (new Set(result.bundles.map((bundle) => bundle.style)).size !== result.bundles.length ||
      new Set(result.candidates.map((candidate) => candidate.id)).size !== result.candidates.length) {
    context.addIssue({ code: 'custom', message: 'Each style must have a unique ID within a ranking.' });
  }
});

export type StyleResult = z.infer<typeof resultSchema>;

export async function parseResult(value: unknown, handoff: Handoff, input: ArchitectInput) {
  const parsed = resultSchema.safeParse(value);
  if (!parsed.success) throw new Error(`Invalid Style Selection result. ${parsed.error.issues[0]?.message ?? ''}`);
  const result = parsed.data;
  if (result.partition_id !== handoff.partition.id || result.handoff_sha256 !== await fingerprint(handoff)
      || result.architect_input_sha256 !== await fingerprint(input)) {
    throw new Error('This result belongs to a different partition or architect input. Import a result for the current revision.');
  }
  if (handoff.blocking_gaps?.length && result.status === 'RECOMMENDED') throw new Error('Resolve the blocking handoff gaps before importing a recommendation.');
  const quantumIds = new Set(handoff.partition.groups.map((group) => group.id));
  if (result.bundles.some((bundle) => {
    const ids = new Set(bundle.quanta.map((quantum) => quantum.id));
    return ids.size !== quantumIds.size || ids.size !== bundle.quanta.length || [...ids].some((id) => !quantumIds.has(id));
  })) throw new Error('Every bundle must include each quantum in the selected partition exactly once.');
  return result;
}
