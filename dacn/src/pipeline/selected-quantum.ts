import { createHash } from 'node:crypto';
import { lstatSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { z } from 'zod';
import type { RunHandle } from '../store/run-store.js';
import { parseQuantum, type Handoff } from '../style/handoff.js';
import { artifactSha } from '../style/requests.js';
import { canonicalJson, handoffDir, MAX_PACKAGE_BYTES, quantumStatus } from './quantum-handoff.js';
import { readReviews } from './review-run.js';

export interface SelectedQuantum {
  artifactSha256: string;
  revision: number;
  round: number;
  handoff: Handoff;
}

const reviewEnvelope = z.object({
  source: z.object({
    component_handoff_id: z.string(),
    quantum_round: z.number().int().min(1),
  }),
  review: z.object({
    id: z.string(),
    decision: z.literal('PREFERRED_CANDIDATE'),
    actor: z.string().trim().min(1).max(200),
    rationale: z.string().trim().min(1).max(1500),
    recorded_at: z.iso.datetime({ offset: true }),
    optimization_sha256: artifactSha,
  }),
});

export class StyleConflict extends Error {}

/** Only a server-side, checked receipt can supply an integrated Style input. */
export async function selectedQuantum(root: string, run: RunHandle): Promise<SelectedQuantum> {
  const dir = handoffDir(root);
  const [{ handoff: pkg, receipt, shaMatches, receiptError }, model, reviews] = await Promise.all([
    quantumStatus(root, run, dir), run.json<{ revision: number }>('model.json'), readReviews(run),
  ]);
  if (receiptError) throw new StyleConflict(receiptError);
  const revision = model?.revision;
  const review = reviews.filter((item) => item.revision === revision).at(-1);
  if (!pkg || revision !== pkg.revision || review?.decision !== 'accept' || review.id !== pkg.reviewId) {
    throw new StyleConflict('Send the current accepted component revision to Quantum Studio.');
  }
  if (!receipt || receipt.stage !== 'PARTITION_SELECTED' || !receipt.selection || !receipt.round || shaMatches !== true
      || receipt.review?.round !== receipt.round
      || !['APPROVED', 'APPROVED_WITH_DEFERRED_ITEMS'].includes(receipt.review.decision)) {
    throw new StyleConflict('Select and approve a partition in the current Quantum round.');
  }
  const selection = receipt.selection;
  const path = join(dir, 'style-handoffs', selection.artifact_sha256 + '.json');
  try {
    const file = lstatSync(path);
    if (!file.isFile() || file.size > MAX_PACKAGE_BYTES) throw new Error('Invalid artifact file.');
    const bytes = readFileSync(path);
    if (createHash('sha256').update(bytes).digest('hex') !== selection.artifact_sha256) throw new Error('Artifact hash mismatch.');
    const artifact: unknown = JSON.parse(bytes.toString('utf8'));
    const envelope = reviewEnvelope.parse(artifact);
    const { handoff } = parseQuantum(artifact);
    const source = handoff.source;
    const option = receipt.optimizer?.options?.find((item) => item.id === selection.candidate_id);
    const groups = handoff.partition.groups.map((group) => group.component_ids);
    if (handoff.project_id !== run.caseName || source.component_run_id !== run.runId || source.component_revision !== revision
        || source.component_review_id !== review.id || source.component_handoff_sha256 !== pkg.packageSha256
        || envelope.source.component_handoff_id !== pkg.handoffId || envelope.source.quantum_round !== receipt.round
        || source.quantum_review_id !== selection.review_id || envelope.review.id !== selection.review_id
        || handoff.partition.id !== selection.candidate_id || !handoff.components
        || envelope.review.optimization_sha256 !== receipt.optimizer?.style_source_sha256
        || !option || option.score !== handoff.partition.design_score || canonicalJson(option.groups) !== canonicalJson(groups)) {
      throw new Error('Selection lineage mismatch.');
    }
    return { artifactSha256: selection.artifact_sha256, revision, round: receipt.round, handoff };
  } catch {
    throw new StyleConflict('The selected Quantum artifact is missing, invalid or mismatched. Export the partition again.');
  }
}
