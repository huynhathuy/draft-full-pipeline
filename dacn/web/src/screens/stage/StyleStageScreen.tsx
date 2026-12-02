import { useEffect, useState } from 'react';
import type { StyleState } from '../../../../src/pipeline/style-run.js';
import type { StyleReviewRequest, StyleRunRequest } from '../../../../src/style/requests.js';
import { api } from '../../api/client';
import { Scroll } from '../../layout/Page';
import { useRun } from '../../run/context';
import { Button, PageHead } from '../../ui';
import { StylePrioritiesForm } from './StylePrioritiesForm';
import { StyleResultPanel } from './StyleResultPanel';

export function StyleStageScreen() {
  const { caseName, run } = useRun();
  return <StyleWorkspace key={caseName + '/' + run} />;
}

function StyleWorkspace() {
  const { caseName, run, go } = useRun();
  const [state, setState] = useState<StyleState>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [draftDirty, setDraftDirty] = useState(false);
  useEffect(() => {
    let live = true;
    void api.styleState(caseName, run).then((value) => { if (live) setState(value); })
      .catch((cause: Error) => { if (live) setError(cause.message); });
    return () => { live = false; };
  }, [caseName, run]);

  async function submit(action?: () => Promise<unknown>) {
    setBusy(true);
    setError('');
    try {
      await action?.();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Style request failed.');
    } finally {
      try {
        setState(await api.styleState(caseName, run));
      } catch (cause) {
        setError(cause instanceof Error ? cause.message : 'Unable to load Style Selection.');
      }
      setBusy(false);
    }
  }

  const selection = state?.selection;
  const active = !state?.stale ? state?.latest : null;
  useEffect(() => { setDraftDirty(false); }, [selection?.artifactSha256]);
  const score = (input: StyleRunRequest['input']) => selection && void submit(async () => {
    await api.scoreStyle(caseName, run, { artifactSha256: selection.artifactSha256, input });
    setDraftDirty(false);
  });
  const review = (input: Pick<StyleReviewRequest, 'bundle' | 'decision' | 'rationale'>) => selection && active &&
    void submit(() => api.reviewStyle(caseName, run, { ...input, artifactSha256: selection.artifactSha256, styleRunId: active.id }));

  return <Scroll>
    <PageHead tag="Stage 4.6 · Architectural style recommendation" title="Style Selection"
      right={<div className="flex flex-wrap gap-2">
        <Button onClick={() => go('stage-4.5-candidates')}>← Quantum</Button>
        <Button disabled={busy} onClick={() => void submit()}>Refresh</Button>
      </div>} />
    {error && <p role="alert" className="m-0 border border-bad bg-sheet p-3 text-bad">{error}</p>}
    {!state && !error && <p role="status">Loading the approved partition…</p>}
    {state?.blockedReason && <p role="status" className="m-0 border border-line bg-sheet p-3">{state.blockedReason}</p>}
    {state?.stale && state.latest && <section className="border border-line bg-sheet p-3" aria-label="Previous Style result">
      <b>Stale result · revision {state.latest.revision} · partition {state.latest.result.partition_id}</b>
      <p className="mb-0 text-ink-2">The upstream approval or partition changed. Score the current selection to record a new decision.</p>
      {state.review && <p className="mb-0">{state.review.decision} · {state.review.bundle} · {state.review.rationale}</p>}
    </section>}
    {selection && <>
      <section className="border border-line bg-sheet p-3">
        <b>Partition {selection.handoff.partition.id} · revision {selection.revision} · Quantum round {selection.round}</b>
        <ul className="mb-0 grid gap-1 pl-5 sm:grid-cols-2">
          {selection.handoff.partition.groups.map((group) => <li key={group.id}>{group.id} · {group.component_ids.join(', ')}</li>)}
        </ul>
        {selection.handoff.source_notices?.map((notice) => <p className="mb-0 text-ink-2" key={notice}>{notice}</p>)}
      </section>
      <StylePrioritiesForm key={selection.artifactSha256 + '/' + (active?.id ?? '')} handoff={selection.handoff} initial={active?.input} busy={busy}
        onScore={score} onEdit={() => setDraftDirty(true)} />
      {draftDirty && active && <p role="status" className="my-0 text-ink-2">Priorities changed. Run Style Selection again to review the updated result.</p>}
      {active && <StyleResultPanel key={active.id} record={active} review={state.review} busy={busy || draftDirty} onReview={review} />}
    </>}
  </Scroll>;
}
