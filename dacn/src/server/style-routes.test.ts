import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { sha256, type HandoffRecord } from '../pipeline/quantum-handoff.js';
import type { StoredStyleRun, StyleState } from '../pipeline/style-run.js';
import { runOf } from '../store/run-store.js';
import { clinic, objectiveKey } from '../style/handoff.js';
import { testServer } from './test-kit.js';

const base = '/api/cases/clinic/runs/r1';
const shared = () => mkdtempSync(join(tmpdir(), 'dacn-style-'));
const sourceSha = '1'.repeat(64);
const optimizationSha = '2'.repeat(64);
const handoffId = 'clinic__r1__rev0__fixture';
const recordedAt = '2026-12-02T00:00:00.000Z';

let dir: string | undefined;
let caseRoot: string | undefined;

afterEach(() => {
  vi.unstubAllEnvs();
  for (const temporary of [dir, caseRoot]) if (temporary) rmSync(temporary, { recursive: true, force: true });
  dir = caseRoot = undefined;
});

async function setup() {
  dir = shared();
  vi.stubEnv('QUANTUM_HANDOFF_DIR', dir);
  const server = testServer();
  caseRoot = server.root;
  const cookie = await server.signUp('style-owner@example.org');
  const call = (url: string, body?: unknown) => server.call(base + url, { body }, cookie);
  const user = await (await server.call('/api/auth/me', {}, cookie)).json() as { user: { id: string } };
  await server.store.ensureRun('clinic', 'r1', user.user.id);
  const run = runOf(server.store, 'clinic', 'r1');
  await run.writeJson('model.json', { revision: 0, stopped: 'no_issues' });
  await run.writeText('diagram.svg', '<svg/>');
  const review = await call('/reviews', { revision: 0, decision: 'accept', comment: 'Reviewed component revision.' });
  expect(review.status).toBe(201);
  const { record } = await review.json() as { record: { id: string } };
  const handoff = { handoffId, revision: 0, reviewId: record.id, packageSha256: sourceSha,
    bytes: 1, file: '', sentAt: recordedAt, artefactPath: '' } satisfies HandoffRecord;
  await run.writeJson('11-quantum-handoff/latest.json', handoff);
  const receiptPath = join(dir, 'receipts', handoffId + '.json');
  mkdirSync(join(dir, 'receipts'));
  mkdirSync(join(dir, 'style-handoffs'));
  const candidate = { rank: 1, id: clinic.partition.id, origin: 'SOLVER', pareto: true, score: clinic.partition.design_score!,
    groups: clinic.partition.groups.map((group) => group.component_ids),
    vector: { sync_cross: 0, data_split: 0, async_shared: 0, characteristic_spread: 1, characteristic_mix: 0 } };
  const makeSelection = (round: number) => {
    const reviewId = 'qreview-' + String(round).repeat(32);
    const artifact = { ...clinic, source: { ...clinic.source, component_run_id: 'r1', component_review_id: handoff.reviewId,
      component_handoff_id: handoffId, component_handoff_sha256: sourceSha, quantum_round: round, quantum_review_id: reviewId },
    review: { id: reviewId, decision: 'PREFERRED_CANDIDATE', actor: 'Fixture', rationale: 'Reviewed the selected boundaries.',
      recorded_at: recordedAt, optimization_sha256: optimizationSha } };
    const bytes = JSON.stringify(artifact);
    const digest = sha256(bytes);
    const file = join(dir!, 'style-handoffs', digest + '.json');
    writeFileSync(file, bytes);
    writeFileSync(receiptPath, JSON.stringify({ handoff_id: handoffId, package_sha256: sourceSha, stage: 'PARTITION_SELECTED',
      round, updated_at: recordedAt, events: [], review: { actor: 'Fixture', decision: 'APPROVED', recorded_at: recordedAt, round },
      optimizer: { candidates: 1, options: [candidate], style_source_sha256: optimizationSha },
      selection: { candidate_id: candidate.id, review_id: reviewId, artifact_sha256: digest } }));
    return { digest, file };
  };
  return { call, run, user, makeSelection, server };
}

const input = { allocations: { [objectiveKey(clinic.objectives[0]!, 0)]: {
  decision: 'keep', mapping: ['performance'], reason: 'Review p95 as a performance criterion.',
} }, priorities: {}, context: '' };

describe('Style stage on a reviewed Quantum revision', () => {
  it('scores and saves independent decisions while refusing other users and stale results', async () => {
    const { call, run, user, makeSelection, server } = await setup();
    expect((await (await call('/style')).json() as StyleState).selection).toBeNull();
    const { digest } = makeSelection(1);
    const score = await call('/style/score', { artifactSha256: digest, input });
    expect(score.status).toBe(201);
    const result = await score.json() as StoredStyleRun;
    expect(result.result.status).toBe('RECOMMENDED');
    const body = { artifactSha256: digest, styleRunId: result.id, bundle: result.result.bundles[0]!.style,
      decision: 'accept', rationale: 'Accepted the trade-offs.' };
    const request = await call('/style/reviews', body);
    expect(request.status).toBe(201);
    const approved = await request.json();
    expect(await (await call('/style/reviews', body)).json()).toEqual(approved);
    expect(await (await call('/style')).json()).toMatchObject({ stale: false, review: { actorId: user.user.id, revision: 0 } });
    const another = await server.signUp('style-other@example.org');
    expect((await server.call(base + '/style', {}, another)).status).toBe(404);
    expect((await server.call(base + '/style/reviews', { body }, another)).status).toBe(404);

    const declined = await call('/style/reviews', { ...body, decision: 'reject', rationale: 'Revised the decision after comparison.' });
    expect(declined.status).toBe(201);
    const revised = await declined.json();
    expect(revised.id).not.toBe(approved.id);
    makeSelection(2);
    expect(await (await call('/style')).json()).toMatchObject({ stale: true, review: revised });
    expect((await call('/style/reviews', body)).status).toBe(409);
    expect((await run.ending('/style-review.json')).map((item) => item.value)).toEqual(expect.arrayContaining([approved, revised]));
  });

  it('refuses tampered files and component approvals that were replaced', async () => {
    const { call, makeSelection } = await setup();
    const { digest, file } = makeSelection(1);
    const bytes = readFileSync(file);
    writeFileSync(file, Buffer.concat([bytes, Buffer.from('\n')]));
    expect((await call('/style/score', { artifactSha256: digest, input })).status).toBe(409);
    writeFileSync(file, bytes);
    expect((await call('/reviews', { revision: 0, decision: 'reject', comment: 'Withdrawn for revised constraints.' })).status).toBe(201);
    expect((await call('/style/score', { artifactSha256: digest, input })).status).toBe(409);
  });
});
