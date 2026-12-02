import { useState } from 'react';
import { emptyArchitectInput, prioritiesFor, type ArchitectInput } from '../../../../src/style/architectInput.js';
import { objectiveKey, suggestMapping, type Handoff } from '../../../../src/style/handoff.js';
import { characteristics, importanceLevels, label, type Importance } from '../../../../src/style/preview.js';
import { Button } from '../../ui';

interface Props {
  handoff: Handoff;
  initial?: ArchitectInput | undefined;
  busy: boolean;
  onScore: (input: ArchitectInput) => void;
  onEdit: () => void;
}

const field = 'w-full rounded-[2px] border border-line bg-sheet px-2 py-1.5';

export function StylePrioritiesForm({ handoff, initial, busy, onScore, onEdit }: Props) {
  const [input, setInput] = useState(initial ?? emptyArchitectInput);
  const change = (next: ArchitectInput) => {
    setInput(next);
    onEdit();
  };
  return <form className="grid gap-3 border border-line bg-sheet p-3" onSubmit={(event) => { event.preventDefault(); onScore(input); }}>
    <h2 className="m-0 text-head font-semibold">Architect priorities</h2>
    <fieldset disabled={busy} className="m-0 grid min-w-0 gap-3 border-0 p-0" aria-label="Style inputs">
    {handoff.objectives.length === 0 && <p className="m-0 text-ink-2">This partition has no reviewed quality objectives.</p>}
    <div className="grid gap-2">
      {handoff.objectives.map((objective, index) => {
        const key = objectiveKey(objective, index);
        const allocation = input.allocations[key];
        const value = allocation?.decision === 'remove' ? 'remove' : allocation?.mapping[0] ?? '';
        function update(next: string, reason: string) {
          const allocations = { ...input.allocations };
          if (next === '') delete allocations[key];
          else allocations[key] = next === 'remove'
            ? { decision: 'remove', mapping: [], reason } : { decision: 'keep', mapping: [next], reason };
          change({ ...input, allocations, priorities: value === next ? input.priorities : {} });
        }
        const suggestion = suggestMapping(objective.iso_characteristic);
        return <fieldset key={key} className="grid min-w-0 gap-2 border border-line px-3 pb-3 sm:grid-cols-2">
          <legend className="font-semibold">{objective.nfr_root} · {objective.iso_characteristic} · {objective.quantum_ids.join(', ')}</legend>
          {objective.text && <p className="m-0 sm:col-span-2">{objective.text}</p>}
          <label>Style criterion
            <select className={field} value={value} onChange={(event) => update(event.target.value, allocation?.reason ?? '')}>
              <option value="">Choose a criterion</option>
              <option value="remove">Exclude this objective</option>
              {characteristics.map((criterion) => <option value={criterion} key={criterion}>
                {label(criterion)}{criterion === suggestion ? ' · suggested' : ''}
              </option>)}
            </select>
          </label>
          <label>Rationale
            <input className={field} value={allocation?.reason ?? ''} required={!!value} disabled={!value}
              maxLength={1500} onChange={(event) => update(value, event.target.value)} />
          </label>
        </fieldset>;
      })}
    </div>
    {['system', ...handoff.partition.groups.map(({ id }) => id)].map((scope) => {
      const priorities = prioritiesFor(scope, input, handoff);
      return priorities.length > 0 && <fieldset key={scope} className="grid gap-1 border border-line px-3 pb-3">
        <legend className="font-semibold">{scope === 'system' ? 'System priorities' : scope + ' priorities'}</legend>
        {priorities.map((priority, index) => {
          const update = (patch: Partial<typeof priority>) => change({ ...input, priorities: { ...input.priorities,
            [scope]: priorities.map((row, rowIndex) => rowIndex === index ? { ...row, ...patch } : row) } });
          return <div className="grid items-center gap-1 sm:grid-cols-[1fr_150px_170px]" key={priority.characteristic}>
            <span>{label(priority.characteristic)}</span>
            <select className={field} aria-label={scope + ' ' + label(priority.characteristic) + ' importance'}
              value={priority.importance} onChange={(event) => update({ importance: event.target.value as Importance })}>
              {importanceLevels.map((level) => <option key={level}>{level}</option>)}
            </select>
            {scope === 'system' && <label className="flex gap-2">
              <input type="checkbox" checked={priority.mustHave} onChange={(event) => update({ mustHave: event.target.checked })} />
              Must-have
            </label>}
          </div>;
        })}
      </fieldset>;
    })}
    </fieldset>
    <div><Button type="submit" variant="accent" disabled={busy}>{busy ? 'Working…' : 'Run Style Selection'}</Button></div>
  </form>;
}
