# Trace viewer

Static HTML page for one agent run. Nothing is uploaded. This is the run UI the assignment asked for.

## Open it

Double-click `index.html`, or from the repo root:

```bash
python3 -m http.server 8765
```

Then go to http://localhost:8765/viewer/

## Load a run with screenshots

From the repo root, `python3 -m http.server 8765`, then open:

http://localhost:8765/viewer/?run=live_warm_7

The **Saved run** menu lists reported pack folders first (`clean_cold_2`, `v2_warm_3`, …). Earlier local runs sit under an `archive/` prefix so they stay available without looking like the set to open in a demo. Screenshots load from `runs/<id>/shots/` when that copy exists.

Or choose the run folder on disk (the folder that contains `trace.jsonl` and `shots/`). Picking only the JSONL file has no pictures.

Redacted copies of scored runs live under `eval/pack/`. Leftover traces are in `eval/pack/archive/`. Full screenshot sets stay in gitignored `runs/`.

`sample.jsonl` is a tiny fake run for the layout.
