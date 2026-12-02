import { strict as assert } from 'node:assert';
import { execFile } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { promisify } from 'node:util';
import type { HandoffRecord } from '../../src/pipeline/quantum-handoff.js';
import type { StoredStyleRun, StyleReview, StyleState } from '../../src/pipeline/style-run.js';
import { createApp } from '../../src/server/app.js';
import { cookieOf, FakeJobs } from '../../src/server/test-kit.js';
import { validateInput } from '../../src/steps/0-input/step.js';
import { renderModel } from '../../src/steps/8-render/step.js';
import { MemoryRunStore } from '../../src/store/memory-run-store.js';
import { MemoryUserStore } from '../../src/store/memory-user-store.js';
import { runOf } from '../../src/store/run-store.js';
import { objectiveKey } from '../../src/style/handoff.js';
import type { StyleRunRequest } from '../../src/style/requests.js';
import { rankBundles } from '../../src/style/preview.js';

const runPython = promisify(execFile);

export async function clinicIntegration(root: string, output: string, quantumRoot: string) {
  const bridge = join(output, 'bridge');
  process.env.QUANTUM_HANDOFF_DIR = bridge;
  const planFile = join(root, 'eval/integrated/clinic-review.json');
  const plan = JSON.parse(readFileSync(planFile, 'utf8')) as {
    componentRationale: string;
    styleCriteria: Record<string, StyleRunRequest['input']['allocations'][string]>;
    styleRationale: string;
  };
  const store = new MemoryRunStore();
  const users = new MemoryUserStore();
  const serveApp = () => createApp(root, new FakeJobs(), store, users, { localDemoAuth: true });
  let app = serveApp();
  const login = await app.request('/api/auth/demo');
  assert.equal(login.status, 302);
  const cookie = cookieOf(login);
  assert.ok(cookie);
  const caseName = 'clinic';
  const runId = 'integrated-fixture';
  const base = '/api/cases/' + caseName + '/runs/' + runId;
  const call = (path: string, body?: unknown) => app.request(base + path, body === undefined ? { headers: { cookie } }
    : { method: 'POST', headers: { cookie, 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  async function json<T>(path: string, expected: number, body?: unknown) {
    const res = await call(path, body);
    const payload = await res.text();
    assert.equal(res.status, expected, path + ' · ' + payload);
    return JSON.parse(payload) as T;
  }

  const start = performance.now();
  const raw = JSON.parse(readFileSync(join(root, 'cases/clinic/input.json'), 'utf8'));
  const input = validateInput(raw);
  assert.ok(input.ok && input.input, JSON.stringify(input.findings));
  const gold = (name: string) => JSON.parse(readFileSync(join(root, 'cases/clinic/gold', name + '.json'), 'utf8'));
  const model = { ...gold('model'), revision: 0, stopped: 'no_issues', openIssueIds: [] };
  const render = await renderModel(model, { title: input.input.title });
  assert.ok(render.ok && render.svg && render.puml, JSON.stringify(render.findings));
  await store.ensureRun(caseName, runId, 'local-demo');
  const run = runOf(store, caseName, runId);
  await run.writeSummary({ phase: 'build', status: 'done', rows: [], useCache: null, evaluation: 'PREPARED_FIXTURE' });
  const artefacts = {
    '0-input/output.json': input.input, '1-clarify/output.json': gold('1-clarify').output,
    '2-workflows/output.json': gold('2-workflows').analysis, '3-components/output.json': gold('3-components').output,
    '4-mapping/output.json': gold('4-mapping').output, '5-interactions/rev-0/output.json': gold('5-interactions').output,
    '6-characteristics/rev-0/output.json': gold('6-characteristics').output, 'model.json': model,
  };
  await run.write(Object.entries(artefacts).filter(([, value]) => value !== undefined)
    .map(([path, value]) => ({ path, value, kind: 'json' })));
  await run.writeText('diagram.svg', render.svg);
  await run.writeText('diagram.puml', render.puml);
  await json('/reviews', 201, { revision: 0, decision: 'accept', comment: plan.componentRationale });
  const { handoff } = await json<{ handoff: HandoffRecord }>('/quantum-handoff', 201, { revision: 0 });
  const handedOff = performance.now();
  const python = process.env.DACN_EVAL_PYTHON?.trim() || 'python';
  const { stdout } = await runPython(python, [
    '-B', join(root, 'eval/integrated/clinic_quantum.py'), resolve(quantumRoot), bridge, handoff.handoffId, planFile, output,
  ], { cwd: quantumRoot, env: { ...process.env, PYTHONUTF8: '1' }, timeout: 120_000, maxBuffer: 1024 * 1024 });
  const quantum = JSON.parse(stdout) as { selected: string; leader: string; backend: string; optimizationStatus: string; feasibleFound: number };
  const exported = performance.now();
  const state = await json<StyleState>('/style', 200);
  const selection = state.selection;
  assert.ok(selection, state.blockedReason ?? '');
  assert.equal(quantum.selected, selection.handoff.partition.id);
  assert.notEqual(quantum.selected, quantum.leader, 'Fixture must exercise explicit selection of a runner-up.');
  const allocations = Object.fromEntries(selection.handoff.objectives.map((objective, index) => {
    const allocation = plan.styleCriteria[objective.nfr_root];
    assert.ok(allocation, 'Missing fixture decision for ' + objective.nfr_root);
    return [objectiveKey(objective, index), allocation];
  }));
  const request: StyleRunRequest = { artifactSha256: selection.artifactSha256,
    input: { priorities: {}, allocations, context: 'Clinic prepared performance-only evaluation.' } };
  const result = await json<StoredStyleRun>('/style/score', 201, request);
  assert.equal(result.result.status, 'RECOMMENDED');
  assert.deepEqual((await json<StoredStyleRun>('/style/score', 201, request)).result, result.result);
  const bundle = rankBundles(result.result.config?.mu ?? 0.5, result.result.bundles)[0]!;
  const reviewed = await json<StyleReview>('/style/reviews', 201, { artifactSha256: selection.artifactSha256, styleRunId: result.id,
    bundle: bundle.style, decision: 'accept', rationale: plan.styleRationale });
  app = serveApp();
  assert.deepEqual((await json<StyleState>('/style', 200)).review, reviewed);
  return { run, quantumRoot, quantum, observations: {
    repeatedScoreMatches: true, reviewReloadedThroughNewApp: true,
    milliseconds: { componentFixtureAndHandoff: Math.round(handedOff - start),
      quantumReviewAndSolver: Math.round(exported - handedOff), styleAndReview: Math.round(performance.now() - exported) },
  } };
}
