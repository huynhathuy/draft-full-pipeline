import { useState } from 'react';
import type { StoredStyleRun, StyleReview } from '../../../../src/pipeline/style-run.js';
import type { StyleReviewRequest } from '../../../../src/style/requests.js';
import { label, rankBundles, score } from '../../../../src/style/preview.js';
import { Button } from '../../ui';

interface Props {
  record: StoredStyleRun;
  review: StyleReview | null;
  busy: boolean;
  onReview: (input: Pick<StyleReviewRequest, 'bundle' | 'decision' | 'rationale'>) => void;
}

export function StyleResultPanel({ record, review, busy, onReview }: Props) {
  const result = record.result;
  const ranked = rankBundles(result.config?.mu ?? 0.5, result.bundles);
  const [bundle, setBundle] = useState(review?.bundle ?? '');
  const [decision, setDecision] = useState<StyleReviewRequest['decision']>(review?.decision ?? 'accept');
  const [rationale, setRationale] = useState(review?.rationale ?? '');
  return <section className="grid gap-3 border border-line bg-sheet p-3" aria-label="Style result">
    <header>
      <h2 className="m-0 text-head font-semibold">Architecture bundles</h2>
      <p className="m-0 text-ink-2" role="status">{label(result.status.toLowerCase())} · {result.dataset_version} · {record.id}</p>
    </header>
    {result.diagnostics?.warnings.map((warning) => <p className="m-0 text-ink-2" key={warning}>{warning}</p>)}
    {ranked.length > 0 && <ul className="m-0 grid list-none gap-2 p-0 lg:grid-cols-3">
      {ranked.map((option, index) => <li className="border border-line p-3" key={option.style}>
        <div className="flex flex-wrap justify-between gap-1"><b>{label(option.style)}</b><span>{score(option.score)}</span></div>
        {index === 0 && <span className="text-meta text-accent">Recommended</span>}
        <ul className="mt-2 pl-4">
          {option.quanta.map((quantum) => <li key={quantum.id}>{quantum.id} · {label(quantum.style)}</li>)}
        </ul>
        {option.warnings?.map((warning) => <p className="mb-0 text-ink-2" key={warning}>{warning}</p>)}
      </li>)}
    </ul>}
    {(result.candidates.length > 0 || result.excluded.length > 0) && <details className="border border-line p-2">
      <summary className="cursor-pointer font-semibold">Candidate evidence and exclusions</summary>
      {result.candidates.map((candidate) => <div className="border-t border-line py-2" key={candidate.id}>
        <b>{label(candidate.id)} · {score(candidate.utility)}</b>
        <ul className="mb-0 pl-4">{candidate.evidence?.map((evidence, index) => <li key={evidence.locator + index}>
          {label(evidence.characteristic)} · {evidence.source} · {evidence.locator}
          {!!evidence.requirement_ids?.length && ' · ' + evidence.requirement_ids.join(', ')}
        </li>)}</ul>
      </div>)}
      {result.excluded.map((entry, index) => <p className="mb-0" key={entry.style + index}>{label(entry.style)} · {entry.stage} · {entry.reason}</p>)}
    </details>}
    {review && <p className="m-0 text-accent" role="status">
      Saved {review.decision === 'accept' ? 'approval' : 'rejection'} · {label(review.bundle)} · revision {review.revision}
    </p>}
    {ranked.length > 0 && <form className="grid gap-2 border-t border-line pt-3" onSubmit={(event) => {
      event.preventDefault();
      onReview({ bundle, decision, rationale });
    }}>
      <div className="grid gap-2 sm:grid-cols-2">
        <label className="grid gap-1">Bundle under review
          <select className="border border-line bg-sheet p-2" required value={bundle} onChange={(event) => setBundle(event.target.value)}>
            <option value="">Choose a bundle</option>
            {ranked.map((option) => <option key={option.style} value={option.style}>{label(option.style)}</option>)}
          </select>
        </label>
        <label className="grid gap-1">Decision
          <select className="border border-line bg-sheet p-2" value={decision}
            onChange={(event) => setDecision(event.target.value as StyleReviewRequest['decision'])}>
            <option value="accept">Approve</option><option value="reject">Reject</option>
          </select>
        </label>
      </div>
      <label className="grid gap-1">Decision rationale
        <textarea className="border border-line bg-sheet p-2" required maxLength={1500} rows={3} value={rationale}
          onChange={(event) => setRationale(event.target.value)} />
      </label>
      <div><Button variant="accent" type="submit" disabled={busy || !bundle || !rationale.trim()}>Save review</Button></div>
    </form>}
  </section>;
}
