import { mkdirSync, mkdtempSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { openRunStore } from '../src/store/pg-run-store.js';
import { runOf } from '../src/store/run-store.js';
import { clinicIntegration } from './integrated/clinic.js';
import { recordEvaluation } from './integrated/record.js';

const root = fileURLToPath(new URL('../', import.meta.url));
const [mode, ...args] = process.argv.slice(2);
const outputRoot = join(root, '.runtime', 'evaluation');
const quantumRoot = resolve(process.env.DACN_EVAL_QUANTUM_ROOT?.trim() || join(root, '..', 'quantum-dacn-integration'));

function outputDirectory(path?: string) {
  if (path) {
    const directory = resolve(path);
    mkdirSync(directory);
    return directory;
  }
  mkdirSync(outputRoot, { recursive: true });
  return mkdtempSync(join(outputRoot, mode + '-'));
}

if (mode === 'clinic-fixture' && args.length <= 1) {
  const output = outputDirectory(args[0]);
  const { run, quantum, observations } = await clinicIntegration(root, output, quantumRoot);
  const manifest = await recordEvaluation(root, run, output, quantumRoot, 'PREPARED_FIXTURE', { ...observations, quantum });
  console.log(JSON.stringify({ output, ...manifest }, null, 2));
} else if (mode === 'capture' && (args.length === 2 || args.length === 3)) {
  const [caseName, runId, requestedOutput] = args;
  if (!caseName || !runId || !/^[\w-]+$/.test(caseName) || !/^[\w-]+$/.test(runId)) throw new Error('Invalid case or run ID.');
  const store = await openRunStore();
  try {
    if (!(await store.hasRun(caseName, runId))) throw new Error('DACN run not found.');
    const output = outputDirectory(requestedOutput);
    const manifest = await recordEvaluation(root, runOf(store, caseName, runId), output, quantumRoot, 'CAPTURED_RUN');
    console.log(JSON.stringify({ output, ...manifest }, null, 2));
  } finally {
    await store.close();
  }
} else {
  console.error('Usage: pnpm eval:integrated clinic-fixture [new-output-dir] | capture <case> <run> [new-output-dir]');
  process.exitCode = 2;
}
