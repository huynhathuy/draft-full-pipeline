# English edition of the combined research report

This is a separate English LaTeX/PDF edition of the combined DACN and EQCR + QAME report, originally prepared on 30 November 2026. A descriptive qwen3:4b partition benchmark section has now been added; the earlier Vietnamese report and the clinic fixture experiment remain separate artifacts.

The edition retains all 68 mathematical blocks: 58 equation and 10 align environments. The new benchmark section adds three methodological references and one internal results note. The reported pilot has 48 generation prompts plus three warm-ups and covers 3/24 test fixtures. F2-N08 was selected after the first outcomes were seen, so the combined results are descriptive, not a blind holdout. There are no independent semantic labels or human decisions, and no semantic accuracy is reported. Bibliographic titles retain their original publication language. English requirement descriptions are identified as glosses; stored source texts, IDs, hashes and raw responses are not translated or rewritten.

## Build

The main source and `references.bib` are self-contained: diagrams are drawn with TikZ/PGFPlots, with no external images or raw-run dependency. From the workspace root, with XeLaTeX and Biber installed:

```powershell
.\docs\integrated-report-en\build_report.ps1
```

Output: `output/pdf/integrated_dacn_quantum_report_en.pdf`. Intermediate files go to `build/integrated-latex-report-en/`. These paths are distinct from both Vietnamese builds. On Overleaf, upload the `.tex` and `.bib`, select XeLaTeX/Biber and choose the English main source. Fonts have fallbacks for systems without Times New Roman, Arial or Consolas.

## Evidence and reproduction

The computational snapshots remain DACN `06c7a24836fb2d2fbb7872d019aa5038ae761e31` and EQCR + QAME `3cde83c1aa8caa201d5b5ac1b1b4f0f288569e48`. The benchmark addition documents a separate live Ollama inference run; it adds no human labels or semantic metric. Upstream author-reported LLM-judge results remain separate from locally checked software/fixture results.

The clinic experiment uses the existing research harness; its modes, ISO allocations, weights and isolation rule are PREPARED_FIXTURE. It is not a UI importer or a live LLM-to-Quantum integration. With a separate upstream checkout at the pinned SHA:

```powershell
.\.venv\Scripts\python.exe -X utf8 docs/integrated-report/reproduce_clinic_bridge.py --dacn-root build/report-integration/DACN_new
```

See the adjacent Vietnamese-edition README for checkout preparation. The harness checks the snapshot and writes generated inputs/results/manifest only under `build/integrated-report-evidence/`. The three feasible trial candidates change from scores 8/11/13 to 14/17/11 in the same order when REL2 changes mode, moving the leader P004 to P002. No new run was needed to translate those results.

## Final artifact checks

- Successful XeLaTeX/Biber build: **36 A4 pages**, 311,589 bytes; 41/41 reference keys cited.
- Final log has no overfull boxes, undefined citations/references, missing glyphs or font warnings. Six fonts are embedded with Unicode mappings; extracted text has no replacement glyph.
- All 36 pages were rendered as a contact sheet and the benchmark, clinic and bibliography pages were inspected at full size.
- All 68 mathematical blocks remain aligned with the Vietnamese edition; the added benchmark subsection is translated with identical values and provenance labels. Application code, prompts, fixtures and raw runs were not changed.

Reviewed PDF SHA-256:

```text
3c59c22dca886b1fdf1254f3da68a507fa8e9bb4a7d8fac18b7758db4d7c7ddf
```

The hash identifies this local reviewed build; PDF metadata can change when recompiling. Generated PDFs, logs, rendered images and result JSON are not committed.
