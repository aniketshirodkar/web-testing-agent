# Naive baseline (Plane Target A @ http://localhost:8080)

Three live `--mode naive` runs. Same caps as the real agent: `$4.00`, 40 minutes, 200 steps (`--live`). Naive keeps no memory and only runs the explore phase, so `journeys_defined` is empty. 0 kept findings is valid.

Each run: `./target/reset.sh restore`, HTTP 200 on `/`, then:

`.venv/bin/python -m agent.run --mode naive --url http://localhost:8080 --live --run-id naive_rN --out runs/naive_rN`

| Run | stop_reason | steps | cost USD | journeys covered | kept findings |
| --- | --- | ---: | ---: | --- | ---: |
| naive_r1 | completed | 17 | 0.030313 | none | 0 |
| naive_r2 | completed | 7 | 0.007843 | none | 0 |
| naive_r3 | completed | 19 | 0.032816 | none | 0 |

Notes:

- Caps confirmed in each `run.json`: `budget_usd` 4.0, `time_cap_s` 2400, `step_cap` 200.
- naive_r1 proposed 1 finding (`bug-002`); replay was `inconclusive` (`unsupported_observation_field`). Not kept.
- naive_r2 and naive_r3 proposed none.
- Seconds: r1 150.8, r2 52.6, r3 110.6.
