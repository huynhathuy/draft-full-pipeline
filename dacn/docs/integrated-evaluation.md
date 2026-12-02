# Component, Quantum and Style evaluation

Stage 4.6 consumes the partition selected by the architect in Quantum Studio. The two applications share
the directory in QUANTUM_HANDOFF_DIR. Use the DACN integration branch based on PR #9 and the Quantum
integration branch based on feat/dacn-component-import. The capture records the two commit SHAs and
whether each working tree has changes.

## Run Clinic with the prepared input

Run from the DACN checkout with Node 24, pnpm, JDK and the PlantUML JAR described in the README.
Install the Python requirements from the Quantum checkout. Set DACN_EVAL_PYTHON if its environment
uses a different executable. DACN_EVAL_QUANTUM_ROOT defaults to the sibling quantum-dacn-integration.

~~~sh
pnpm install --frozen-lockfile
pnpm eval:integrated clinic-fixture
~~~

The fixture validates the published BA input, uses the published gold component artefacts, renders the model,
and submits the component decision and PR #9 package through authenticated Hono routes. It uses the
review inputs in eval/integrated/clinic-review.json to drive the actual Quantum forms, then runs the real
solver, selects the declared alternate grouping, and submits the scored Style review through Hono. The
fixture uses the in-memory store and reloads the review through a fresh Hono instance on that store.
Component and Quantum LLM inference are outside this fixture. The fixture captures the p95 scoring
scenario, retaining R4 security and R5 local deployment as source evidence for later verification.

The command writes a fresh folder under .runtime/evaluation and prints its path. It contains the component
package and SVG, review log, Quantum receipt and exact Style handoff bytes, Style inputs and result,
Style decision and its history, three ablation results and a manifest with artifact hashes.

## Run and capture the evaluation suite

1. Start PostgreSQL, DACN and Quantum Studio using the same QUANTUM_HANDOFF_DIR. Configure Ollama
   using the repository setup. For a fresh-inference run, turn off cache replay and record the model and
   configuration before sampling.
2. Start the case in DACN. Record BA answers, the 4.4 LLM advisory result when used, and the architect's
   component decision. Send the accepted revision to Quantum.
3. In Quantum, review modes, mappings and quality evidence. Preserve UNKNOWN where evidence is missing.
   Record which candidate the architect chooses and why. Use **Duyệt phân hoạch và gửi sang Style**.
4. Open DACN 4.6, enter the agreed criterion mappings and priorities, score, and record the Style review
   if the result has a bundle. Preserve INSUFFICIENT_EVIDENCE or INCOMPATIBLE when returned.
5. Capture each run from the DACN checkout. The capture reads the configured PostgreSQL store and
   current shared-folder artifacts. It records the last available stage and retains partial results,
   including cases that stopped before scoring or that need a new review.

~~~sh
pnpm eval:integrated capture clinic <run-id>
pnpm eval:integrated capture biking2 <run-id>
pnpm eval:integrated capture mama-crm <run-id>
~~~

| Case | Check | Expected observation |
|---|---|---|
| Clinic prepared | Cross-language integration and review persistence | Explicit alternate candidate, matching package and handoff hashes, identical recomputation, saved review |
| Clinic fresh | BA-to-Style reproducibility | Record clarified scope, all source IDs, held-out review judgments, and three fresh runs with the same declared settings |
| Biking2 fresh | Transfer across domain and input size | Record import/optimization status, mapped objectives per Quantum, style status, and evidence-linked decisions |
| MaMa-CRM fresh | Capacity and provenance | Verify all 51 source requirements carry through; report constraint IDs separately and record bounded search status |
| Ticket Support | Sensitivity of Quantum grouping | Rerun the Quantum repository's scripts.evaluate_studio_requirements and record the impact of changing a reviewed allocation |
| Worked example, four Quanta | Numerical regression | Verify the published bundle ordering in src/style/preview.test.ts |

For each captured case, style-ablation.json holds Book-only with eta=0, pooled evidence with eta=0,
and the configured full model. These variants share the same selected partition, architect input,
dataset and L2 rules. Compare bundle order, coverage, contribution references, exclusions and
diagnostics. Record measured latency and tokens from the component summary when available.

As acceptance checks, confirm each declared component is assigned exactly once, no accepted candidate
violates an encoded hard constraint, every approved bundle belongs to the current result, and a changed
component approval or Quantum selection makes the existing result stale without deleting its review.
Report missing or deferred evidence with its original IDs. Architecture quality remains NOT_MEASURED
until verified against deployment evidence or workload measurements. Use independent reviewer labels
before calculating agreement or accuracy.
