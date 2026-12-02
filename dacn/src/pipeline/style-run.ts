import { randomUUID } from 'node:crypto';
import type { RunHandle } from '../store/run-store.js';
import { recommendStyles } from '../style/engine/recommend.js';
import { objectiveKey } from '../style/handoff.js';
import type { StyleReviewRequest, StyleRunRequest } from '../style/requests.js';
import type { StyleResult } from '../style/results.js';
import { selectedQuantum, StyleConflict, type SelectedQuantum } from './selected-quantum.js';

const latestPath = '12-style/latest.json';
const runPath = (revision: number, id: string) => '12-style/rev-' + revision + '/runs/' + id;

interface StyleRunPointer {
  id: string;
  revision: number;
  artifactSha256: string;
}

export interface StoredStyleRun extends StyleRunPointer {
  recordedAt: string;
  input: StyleRunRequest['input'];
  quantumReviewId: string;
  result: StyleResult;
}

export interface StyleReview {
  id: string;
  revision: number;
  quantumReviewId: string;
  artifactSha256: string;
  styleRunId: string;
  bundle: string;
  decision: 'accept' | 'reject';
  rationale: string;
  actorId: string;
  recordedAt: string;
}

export interface StyleState {
  selection: SelectedQuantum | null;
  blockedReason: string | null;
  latest: StoredStyleRun | null;
  review: StyleReview | null;
  stale: boolean;
}

async function lastRun(run: RunHandle) {
  const pointer = await run.json<StyleRunPointer>(latestPath);
  return pointer ? run.json<StoredStyleRun>(runPath(pointer.revision, pointer.id) + '/output.json') : null;
}

export async function styleState(root: string, run: RunHandle): Promise<StyleState> {
  const latest = await lastRun(run);
  const review = latest ? await run.json<StyleReview>(runPath(latest.revision, latest.id) + '/latest-review.json') : null;
  try {
    const selection = await selectedQuantum(root, run);
    return { selection, latest, review, stale: !!latest && latest.artifactSha256 !== selection.artifactSha256, blockedReason: null };
  } catch (error) {
    if (!(error instanceof StyleConflict)) throw error;
    return { selection: null, latest, review, stale: !!latest, blockedReason: error.message };
  }
}

async function requireSelection(root: string, run: RunHandle, artifactSha256: string) {
  const selection = await selectedQuantum(root, run);
  if (selection.artifactSha256 !== artifactSha256) throw new StyleConflict('The approved partition changed. Reload Style Selection.');
  return selection;
}

export async function scoreStyle(root: string, run: RunHandle, request: StyleRunRequest, now: Date): Promise<StoredStyleRun> {
  const { revision, handoff } = await requireSelection(root, run, request.artifactSha256);
  const input = request.input;
  const objectiveIds = new Set(handoff.objectives.map(objectiveKey));
  const scopes = new Set(['system', ...handoff.partition.groups.map(({ id }) => id)]);
  if (Object.keys(input.allocations).some((key) => !objectiveIds.has(key))
      || Object.values(input.allocations).some(({ mapping }) => new Set(mapping).size !== mapping.length)
      || Object.entries(input.priorities).some(([key, rows]) =>
        !scopes.has(key) || new Set(rows.map(({ characteristic }) => characteristic)).size !== rows.length)) {
    throw new StyleConflict('Architect inputs must reference the current objectives and unique characteristics per scope.');
  }
  const result = await recommendStyles(handoff, input, request.config);
  const path = runPath(revision, result.run_id);
  const pointer = { id: result.run_id, revision, artifactSha256: request.artifactSha256 };
  const saved = await run.json<StoredStyleRun>(path + '/output.json');
  if (saved && saved.artifactSha256 !== pointer.artifactSha256) throw new StyleConflict('The Style run ID is already bound to a different artifact.');
  const record = saved ?? { ...pointer, input, result, recordedAt: now.toISOString(), quantumReviewId: handoff.source.quantum_review_id! };
  await requireSelection(root, run, request.artifactSha256);
  await run.write([
    { path: path + '/handoff.json', kind: 'json', value: handoff },
    { path: path + '/output.json', kind: 'json', value: record },
    { path: latestPath, kind: 'json', value: pointer },
  ]);
  return record;
}

export async function reviewStyle(root: string, run: RunHandle, request: StyleReviewRequest, actorId: string, now: Date): Promise<StyleReview> {
  const { artifactSha256, revision } = await requireSelection(root, run, request.artifactSha256);
  const latest = await lastRun(run);
  if (!latest || latest.id !== request.styleRunId || latest.artifactSha256 !== artifactSha256 || latest.revision !== revision) {
    throw new StyleConflict('The Style result is stale. Reload and score the current partition before reviewing.');
  }
  if (latest.result.status !== 'RECOMMENDED' || !latest.result.bundles.some(({ style }) => style === request.bundle)) {
    throw new StyleConflict('Select a bundle from the current recommendation.');
  }
  const path = runPath(revision, latest.id);
  const previous = await run.json<StyleReview>(path + '/latest-review.json');
  if (previous?.actorId === actorId && previous.bundle === request.bundle && previous.decision === request.decision
      && previous.rationale === request.rationale) return previous;
  const record: StyleReview = {
    id: 'style-review-' + randomUUID(), revision, quantumReviewId: latest.quantumReviewId, artifactSha256, styleRunId: latest.id,
    bundle: request.bundle, decision: request.decision, rationale: request.rationale, actorId, recordedAt: now.toISOString(),
  };
  await requireSelection(root, run, artifactSha256);
  await run.write([
    { path: path + '/reviews/' + record.id + '/style-review.json', kind: 'json', value: record },
    { path: path + '/latest-review.json', kind: 'json', value: record },
  ]);
  return record;
}
