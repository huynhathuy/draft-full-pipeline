import type { Handoff } from '../handoff.js';
import { knowledge } from '../preview.js';
import { distributed, type Style } from './knowledge.js';

type Interaction = Handoff['interactions'][number];
const multiUnit = new Set<Style>([...distributed, 'orchestration_soa']);
const confirmed = (status: string) => ['APPROVED', 'CONFIRMED'].includes(status);
const byCompatibility = new Map(knowledge.compatibility.map((row) => [`${row.system_style_L1}/${row.quantum_style_L2}`, row]));

export function compatibility(system: Style, nested: Style, sameScope: boolean) {
  if (sameScope) return { value: 1, rules: [] };
  const row = byCompatibility.get(`${system}/${nested}`);
  if (!row) return undefined;
  return { value: Number(row.value), rules: row.rules_fired.split(';').filter((rule) => rule && rule !== 'none') };
}

export function inspectStructure(handoff: Handoff) {
  const membership = new Map(handoff.partition.groups.flatMap((group) => group.component_ids.map((member) => [member, group.id])));
  const crosses = (edge: Interaction) => membership.get(edge.source) !== membership.get(edge.target);
  const crossing = handoff.interactions.filter(crosses);
  const known = crossing.filter((edge) => edge.mode !== 'UNKNOWN');
  const stores = handoff.stores ?? [];
  const atomic = handoff.interactions.filter((edge) => edge.local_transaction);
  const observations = {
    async_share: [known.filter((edge) => edge.mode === 'ASYNC').length, known.length],
    shared_store_share: [stores.filter((store) => store.policy === 'KEEP_SHARED' && new Set(store.members.map((member) => membership.get(member))).size > 1).length, stores.length],
    crossing_atomic_share: [atomic.filter(crosses).length, atomic.length],
  } as const;
  const deployment = new Map(handoff.deployment.quanta?.filter((entry) => confirmed(entry.status)).map((entry) => [entry.quantum_id, entry.units]));
  const confirmedSingle = handoff.deployment.quantum_is_deployment_unit === true && confirmed(handoff.deployment.status);
  const inside = (id: string, edge: Interaction) => membership.get(edge.source) === id && membership.get(edge.target) === id;
  const structuralSignals = knowledge.directions.map((signal) => ({
    name: signal.signal,
    matches: observations[signal.signal as keyof typeof observations][0],
    count: observations[signal.signal as keyof typeof observations][1],
  }));

  return {
    structuralSignals,
    knownCrossing: known.length,
    crossingCount: crossing.length,
    fit(style: Style) {
      return knowledge.directions.map((signal, index) => {
        const direction = Number((signal as Record<string, string>)[style] ?? 0);
        const { matches, count } = structuralSignals[index]!;
        const positive = direction > 0 ? matches : direction < 0 ? count - matches : count / 2;
        return (positive + 1) / (count + 2);
      });
    },
    l2Gate(style: Style, quantum: string, sameScope: boolean) {
      const units = deployment.get(quantum);
      if ((confirmedSingle || units?.length === 1) && multiUnit.has(style)) {
        return `Confirmed single deployable for ${quantum} excludes styles that require multiple deployment units.`;
      }
      if (style !== 'event_driven' || sameScope) return undefined;
      const unitOf = new Map(units?.flatMap((unit) => unit.component_ids.map((id) => [id, unit.id])));
      const processors = new Set(handoff.interactions
        .filter((edge) => inside(quantum, edge) && edge.mode === 'ASYNC' && unitOf.get(edge.source) !== unitOf.get(edge.target))
        .flatMap((edge) => [unitOf.get(edge.source), unitOf.get(edge.target)]));
      const shared = stores.some((store) => store.policy === 'KEEP_SHARED' && new Set(store.members
        .map((id) => unitOf.get(id)).filter((unit) => unit !== undefined && processors.has(unit))).size > 1);
      return units && shared ? undefined
        : `L2_STYLE_UNSUPPORTED_BY_STRUCTURE · ${quantum} needs a confirmed deployment topology with an async edge and a KEEP_SHARED store across processor units.`;
    },
    warnings(system: Style, quantum: string, nested: Style, sameScope: boolean) {
      return [
        ...(!sameScope && system === nested && multiUnit.has(nested) ? [`SAME_DISTRIBUTED_STYLE_NESTED · ${quantum}`] : []),
        ...(['event_driven', 'space_based'].includes(nested) && atomic.some((edge) => inside(quantum, edge))
          ? [`EVENTUAL_ON_ATOMIC · ${quantum} contains local-transaction links.`] : []),
      ];
    },
    systemWarnings(system: Style) {
      const sync = crossing.filter((edge) => edge.mode === 'SYNC' && edge.weight > 0);
      return system === 'event_driven' && sync.length
        ? [`SYNC_UNDER_EDA · ${sync.length} weighted synchronous interactions cross quantum boundaries.`] : [];
    },
  };
}
