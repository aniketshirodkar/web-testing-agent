# Fixture only — not the Plane trial score

These cells are harness output from `eval/fixtures/sample_runs.json`.
They are synthetic sample numbers used to exercise the table and charts.
They are **not** scores from `runs/` against Plane.

Live numbers from on-disk runs are in `eval/live_results.md`. Live charts are `eval/live_coverage_vs_cost.png` and `eval/live_learning_curve.png`.
The sample table's journey coverage includes a synthetic `guest_denied` cell; that is not a live Plane score. Live runs left **Guest is denied a change** uncovered on purpose — see `eval/live_results.md`.
The PNG/CSV charts next to this file (`recall_vs_cost.png`, `learning_curve.png`) still come from the sample fixture. Do not treat them as trial measurements.

# Evaluation results

Each cell is the mean across runs of that config, with the range in parentheses (min–max).
Definitions are in METRICS.md. Seeded recall uses a root-cause match decided by a human.
Precision includes real unseeded bugs the human accepts. A duplicate left in the report is not valid.

| config | runs | recall | precision | replay rate | journey coverage | page coverage | cost USD | seconds | cost per valid |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| warm | 3 | 0.917 (0.750–1.000) | 0.933 (0.800–1.000) | 0.933 (0.800–1.000) | 0.944 (0.833–1.000) | 0.875 (0.750–1.000) | 1.500 (1.200–1.800) | 770.000 (690.000–840.000) | 0.425 (0.300–0.600) |
| cold | 3 | 0.500 (0.250–0.750) | 0.667 (0.500–1.000) | 0.722 (0.500–1.000) | 0.500 (0.333–0.667) | 0.500 (0.375–0.625) | 2.500 (2.000–3.100) | 1566.667 (1300.000–1900.000) | 1.411 (1.033–2.000) |
| naive | 3 | 0.333 (0.250–0.500) | 0.528 (0.250–1.000) | 0.667 (0.500–1.000) | 0.278 (0.167–0.333) | 0.375 (0.250–0.500) | 3.767 (3.500–4.000) | 2266.667 (2100.000–2400.000) | 3.133 (1.900–4.000) |
| scripted | 3 | 0.250 (0.000–0.500) | 0.917 (0.750–1.000) | 1.000 (1.000–1.000) | 0.000 (0.000–0.000) | 0.458 (0.375–0.500) | 0.000 (0.000–0.000) | 8.000 (7.000–9.000) | 0.000 (0.000–0.000) |

## Charts

These charts are fixture output from `eval/fixtures/sample_runs.json`, not live Plane runs.

- `recall_vs_cost.csv` — config, run, recall, cost
- `learning_curve.csv` — run_index, recall, cost
- `recall_vs_cost.png`
- `learning_curve.png`
