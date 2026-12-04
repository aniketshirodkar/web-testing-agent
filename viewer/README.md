# Trace viewer

Static HTML page for one agent run. Nothing is uploaded.

## Open it

Double-click `index.html`, or from the repo root:

```bash
python3 -m http.server 8765
```

Then go to http://localhost:8765/viewer/

## Load a run with screenshots

1. Click **Run folder with screenshots**.
2. Choose a folder that contains `trace.jsonl` and `shots/` (for example `runs/live_warm_6`).
3. Click a step. The screenshot for that step appears on the right.

If you only pick the JSONL file, you get the steps and cost. Screenshot files stay on disk, so the folder picker is what shows the pictures.

`sample.jsonl` is a tiny fake run for the layout.
