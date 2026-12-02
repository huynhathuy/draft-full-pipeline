import { strict as assert } from 'node:assert';
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import type { SystemInput } from '../../src/contracts/input.js';
import { canonicalJson, handoffDir, quantumStatus, sha256 } from '../../src/pipeline/quantum-handoff.js';
import { readReviews } from '../../src/pipeline/review-run.js';
import { styleState } from '../../src/pipeline/style-run.js';
import type { RunHandle } from '../../src/store/run-store.js';
import { defaultStyleConfig, evaluateStyles } from '../../src/style/engine/recommend.js';
import { rankBundles } from '../../src/style/preview.js';

function sourceVersion(root: string) {
  try {
    const git = (args: string[]) => execFileSync('git', args, { cwd: root, encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'] }).trim();
    return { commit: git(['rev-parse', 'HEAD']), dirty: git(['status', '--porcelain']) !== '' };
  } catch {
    return null;
  }
}

export async function recordEvaluation(root: string, run: RunHandle, output: string, quantumRoot: string,
  mode: 'PREPARED_FIXTURE' | 'CAPTURED_RUN', observations?: unknown) {
  const state = await styleState(root, run);
  const { selection } = state;
  const latest = state.stale ? null : state.latest;
  const review = latest ? state.review : null;
  if (mode === 'PREPARED_FIXTURE') assert.ok(selection && latest && review, state.blockedReason ?? 'The fixture is incomplete.');
  const { handoff: pkg, receipt } = await quantumStatus(root, run);
  const source = selection?.handoff;
  const files: Record<string, string> = {};
  function save(name: string, bytes: Buffer | string) {
    writeFileSync(join(output, name), bytes);
    files[name] = createHash('sha256').update(bytes).digest('hex');
  }
  const json = (name: string, value: unknown) => save(name, JSON.stringify(value, null, 2) + '\n');
  if (selection) {
    assert.ok(pkg && receipt?.selection?.artifact_sha256 === selection.artifactSha256, 'Quantum selection changed during capture.');
    const rawHandoff = readFileSync(join(handoffDir(root), 'style-handoffs', selection.artifactSha256 + '.json'));
    assert.equal(createHash('sha256').update(rawHandoff).digest('hex'), selection.artifactSha256);
    save('quantum-style-handoff.json', rawHandoff);
  }
  if (pkg) {
    const componentPackage = await run.json(pkg.artefactPath);
    assert.ok(componentPackage && sha256(canonicalJson(componentPackage)) === pkg.packageSha256, 'Component package hash mismatch.');
    json('component-package.json', componentPackage);
  }
  const input = await run.json<SystemInput>('0-input/output.json');
  if (input) json('ba-input.json', input);
  json('component-reviews.json', await readReviews(run));
  if (receipt) json('quantum-receipt.json', receipt);
  if (latest) {
    json('style-input.json', latest.input);
    json('style-result.json', latest.result);
    json('style-review.json', review);
  }
  if (state.stale) json('stale-style-run.json', { run: state.latest, review: state.review });
  json('style-review-history.json', (await run.ending('/style-review.json')).map((entry) => entry.value));
  const diagram = await run.text('diagram.svg');
  if (diagram) save('component.svg', diagram);
  const summary = await run.summary();
  if (summary) json('component-run-summary.json', summary);
  const model = await run.json<{ revision: number }>('model.json');
  if (model) json('component-model.json', model);
  const revision = selection?.revision ?? model?.revision ?? null;
  const advisory = revision === null ? null : await run.json('10-llm-review/rev-' + revision + '/output.json');
  if (advisory) json('component-advisory-review.json', advisory);

  const config = latest?.result.config ?? defaultStyleConfig;
  const ranked = rankBundles(config.mu, latest?.result.bundles ?? []);
  if (source && latest) {
    const variants = ([
      ['book-only', { ...config, eta: 0 }, 'book'],
      ['pooled-evidence', { ...config, eta: 0 }, 'all'],
      ['pooled-evidence-with-structure', config, 'all'],
    ] as const).map(([id, settings, evidenceSources]) => {
      const result = evaluateStyles(source, latest.input, settings, evidenceSources);
      return { id, config: settings, status: result.status, bundles: rankBundles(settings.mu, result.bundles),
        candidates: result.candidates, diagnostics: result.diagnostics, excluded: result.excluded };
    });
    assert.deepEqual(variants.at(-1)?.bundles, ranked, 'The saved and recomputed Style rankings differ.');
    json('style-ablation.json', variants);
  }
  const contributions = latest?.result.candidates.flatMap((candidate) => candidate.evidence ?? []) ?? [];
  const sourceIds = input && [...input.functional_requirements, ...input.non_functional_requirements, ...input.constraints].map(({ id }) => id);
  const quantumIds = Array.isArray(source?.requirements) ? new Set(source.requirements.map((item) => item.id as string)) : null;
  const manifest = {
    schema_version: 'DACN_INTEGRATED_EVALUATION@1', mode, capturedAt: new Date().toISOString(),
    case: run.caseName, runId: run.runId, revision,
    componentReviewId: source?.source.component_review_id ?? pkg?.reviewId, componentPackageSha256: pkg?.packageSha256,
    quantumRound: selection?.round ?? receipt?.round, quantumReviewId: source?.source.quantum_review_id,
    quantumArtifactSha256: selection?.artifactSha256, selectedCandidate: source?.partition.id,
    solverLeader: receipt?.optimizer?.recommended_candidate, solverStatus: receipt?.optimizer?.search_status,
    solverBackend: receipt?.optimizer?.backend, feasibleFound: receipt?.optimizer?.feasible_found,
    requirements: { source: sourceIds?.length ?? null, quantum: quantumIds?.size ?? null,
      missingInQuantum: sourceIds && quantumIds ? sourceIds.filter((id) => !quantumIds.has(id)) : null,
      constraintIds: input?.constraints.map(({ id }) => id) },
    qualityObjectives: source?.objectives.length, declaredBlockingGaps: source?.blocking_gaps ?? [],
    evidenceContributions: { total: contributions.length, withRequirementIds: contributions.filter((item) => item.requirement_ids?.length).length },
    styleStatus: latest?.result.status ?? (state.stale ? 'STALE' : 'NOT_SCORED'), styleRunId: latest?.id,
    blockedReason: state.blockedReason, recommendedBundle: ranked[0]?.style ?? null,
    reviewedBundle: review?.bundle ?? null, decision: review?.decision ?? null, datasetVersion: latest?.result.dataset_version,
    datasetHashes: latest?.result.dataset_hashes, configVersion: latest?.result.config_version, configSha256: latest?.result.config_sha256,
    qualityMeasurementStatus: source?.quality_measurement_status ?? 'NOT_MEASURED', sourceNotices: source?.source_notices,
    revisionControl: { dacn: sourceVersion(root), quantum: sourceVersion(quantumRoot) },
    nodeVersion: process.version, observations, files,
  };
  writeFileSync(join(output, 'manifest.json'), JSON.stringify(manifest, null, 2) + '\n');
  return manifest;
}
