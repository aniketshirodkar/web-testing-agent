# Clean Target A v1 results

Commit c7a914b. Mean (min–max) over n=3 runs.

| metric | cold | warm | naive | scripted |
|---|---|---|---|---|
| recall | 0.33 (0.20–0.50) | 0.30 (0.20–0.40) | 0.00 (0.00–0.00) | 0.20 (0.20–0.20) |
| precision | 1.00 (1.00–1.00) | 0.92 (0.75–1.00) | n/a | 0.04 (0.04–0.04) |
| replay rate | 1.00 (1.00–1.00) | 1.00 (1.00–1.00) | n/a | 0.00 (0.00–0.00) |
| journey coverage | 0.61 (0.17–0.83) | 0.44 (0.17–0.83) | n/a | 0.17 (0.17–0.17) |
| page coverage | n/a | n/a | n/a | n/a |
| cost/run ($) | 1.50 (0.72–2.11) | 0.99 (0.85–1.16) | 0.02 (0.01–0.03) | 0.00 (0.00–0.00) |
| cost/valid ($) | 0.47 (0.34–0.70) | 0.37 (0.21–0.58) | n/a | 0.00 (0.00–0.00) |
| seconds | 843.84 (578.74–1006.31) | 693.08 (598.70–838.82) | 124.10 (42.03–244.72) | 144.36 (142.41–146.34) |

Recall is matched planted seeds out of 10. Journey coverage uses the journeys recorded on each run. Duplicate reports of the same seeded defect count once in precision.

The chain from cold_1 through warm_3 reached 7 distinct seeds.
