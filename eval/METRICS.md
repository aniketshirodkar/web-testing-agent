# Metric definitions

These are pure functions in `metrics.py`. They do not read a run file and they do not decide whether a bug is real. A person does that, then passes the ids in.

Seeded recall uses a root-cause match decided by a human. Precision includes real unseeded bugs the human accepts. A duplicate left in the report is not valid.

## seeded_recall(matched_seed_ids, seed_ids)

Seeded recall is the fraction of known seed ids whose root cause the human marked as matched. The match is that human decision, not a text overlap between a finding title and a seed name. Ids in the matched list that are not seeds do not count, and listing the same seed twice does not count twice. If there are no seeds, recall is undefined and the function returns None.

## precision(valid_findings, reported_findings)

Precision is the number of valid findings divided by the number of reported findings. The human accepts a finding as valid when it is a real bug. That includes bugs that were not seeded. A duplicate left in the report is not valid: a repeated id adds to the denominator and does not add another valid hit. The first copy can still be valid if the human accepted it. If nothing was reported, precision is undefined and the function returns None.

Counts may be passed instead of id lists. In that form the caller has already left duplicates out of the valid count.

`accepted_valid_count` is the numerator precision uses. The harness passes that count to cost per valid so a duplicate cannot make a run look cheaper.

## replay_rate(reproduced, reported_findings)

Replay rate is the fraction of reported findings whose replay reproduces the defect. A reproducing script exits non-zero while the defect is present. `reproduced` is those finding ids, or a count of them. The rate is capped at 1. If nothing was reported, the function returns None.

Older run records store `replay_failures` instead: findings whose script did not reproduce. The harness turns that list into the reproduced count before it calls this function, so those records keep the same rate.

## journey_coverage(completed, defined)

Journey coverage is the fraction of defined journeys that appear in the completed set. A completed name that was not defined does not count. Duplicate names count once. If no journeys are defined, the function returns None.

## page_coverage(visited, discovered)

Page coverage is the fraction of discovered pages that were visited. A visited page that was not discovered does not count. Duplicates count once. If nothing was discovered, the function returns None.

## cost_per_valid(cost, valid_count)

Cost per valid finding is cost divided by `valid_count`. `valid_count` of 0 returns None, because the ratio is undefined when a run found nothing a human accepts. A cost of 0 with a positive valid count is 0, which is the scripted baseline's case.

## mean_and_range(numbers)

`mean_and_range` returns the arithmetic mean, the minimum, and the maximum of the numbers as a dict with keys `mean`, `min`, and `max`. The range is those two ends, not max minus min. An empty input returns null for all three. The harness skips undefined per-run metrics before it calls this, so a None recall does not enter the mean.
