import { objectiveKey, type Allocation, type Handoff } from './handoff.js';
import { defaultPriorities, type Priority } from './preview.js';

export interface ArchitectInput {
  priorities: Record<string, Priority[]>;
  allocations: Record<string, Allocation>;
  context: string;
}

export const emptyArchitectInput: ArchitectInput = { priorities: {}, allocations: {}, context: '' };

export function prioritiesFor(scope: string, input: ArchitectInput, handoff?: Handoff): Priority[] {
  if (Object.hasOwn(input.priorities, scope)) return input.priorities[scope]!;
  if (!handoff) return scope === 'system' ? defaultPriorities : [];
  const mappings = handoff.objectives.flatMap((entry, index) => {
    const allocation = input.allocations[objectiveKey(entry, index)];
    return (scope === 'system' || entry.quantum_ids.includes(scope)) && allocation?.decision === 'keep'
      ? allocation.mapping : [];
  });
  return [...new Set(mappings)].map((characteristic) => ({ characteristic, importance: 'Medium', mustHave: false }));
}
