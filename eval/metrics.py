"""Pure evaluation metrics. No I/O.

Seeded recall is a human root-cause match. Precision counts real bugs the
human accepts, including unseeded bugs. A duplicate left in the report is
not valid. See METRICS.md.
"""

from __future__ import annotations

from urllib.parse import urlsplit


def _is_count(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _whole_count(value, label):
    if not _is_count(value):
        raise TypeError(f"{label} must be a count or a sequence")
    if isinstance(value, float) and not value.is_integer():
        raise ValueError(f"{label} must be a whole number")
    if value < 0:
        raise ValueError(f"{label} must be >= 0")
    return int(value)


def _identity(item):
    if isinstance(item, dict):
        if "id" not in item:
            raise ValueError("finding object needs an id")
        return item["id"]
    if item is None or isinstance(item, bool):
        raise TypeError(f"unsupported id {item!r}")
    return item


def _as_id_list(value, label):
    if isinstance(value, (str, bytes)) or _is_count(value):
        raise TypeError(f"{label} must be a sequence of ids")
    return [_identity(item) for item in value]


def _pair_counts(valid_findings, reported_findings):
    """Return (valid_count, reported_count).

    Duplicates left in a reported sequence count in the denominator and
    do not add another valid hit. Numeric arguments are used as given;
    the caller has already left duplicates out of the valid count.
    """
    valid_is_count = _is_count(valid_findings)
    reported_is_count = _is_count(reported_findings)
    if valid_is_count or reported_is_count:
        if not (valid_is_count and reported_is_count):
            raise TypeError("valid_findings and reported_findings must both be counts or both be sequences")
        return (
            _whole_count(valid_findings, "valid_findings"),
            _whole_count(reported_findings, "reported_findings"),
        )
    valid_ids = set(_as_id_list(valid_findings, "valid_findings"))
    reported_ids = _as_id_list(reported_findings, "reported_findings")
    seen = set()
    valid_count = 0
    for item in reported_ids:
        if item in seen:
            continue
        seen.add(item)
        if item in valid_ids:
            valid_count += 1
    return valid_count, len(reported_ids)


def _sequence_count(value, label):
    if _is_count(value):
        return _whole_count(value, label)
    if isinstance(value, (str, bytes)):
        raise TypeError(f"{label} must be a count or a sequence")
    return len(list(value))


def seeded_recall(matched_seed_ids, seed_ids):
    """Fraction of seeds whose root cause a human matched. None if no seeds."""
    seeds = set(_as_id_list(seed_ids, "seed_ids"))
    if not seeds:
        return None
    matched = set(_as_id_list(matched_seed_ids, "matched_seed_ids"))
    return len(matched & seeds) / len(seeds)


def precision(valid_findings, reported_findings):
    """Valid findings over reported findings. None if nothing was reported.

    A duplicate left in the report is not valid. Real unseeded bugs count
    when the human put them in valid_findings.
    """
    valid_count, reported_count = _pair_counts(valid_findings, reported_findings)
    if reported_count == 0:
        return None
    return valid_count / reported_count


def accepted_valid_count(valid_findings, reported_findings):
    """Valid findings after dropping duplicates left in the report.

    This is the numerator precision uses and the valid_count passed to
    cost_per_valid.
    """
    valid_count, _reported_count = _pair_counts(valid_findings, reported_findings)
    return valid_count


def replay_rate(reproduced, reported_findings):
    """Share of reported findings whose replay reproduces the defect.

    A reproducing script exits non-zero while the defect is present.
    ``reproduced`` is those finding ids, or a count of them. The rate is
    capped at 1. None if nothing was reported.
    """
    if reproduced is None:
        return None
    hit = _sequence_count(reproduced, "reproduced")
    reported = _sequence_count(reported_findings, "reported_findings")
    if reported == 0:
        return None
    if hit > reported:
        hit = reported
    return hit / reported


def journey_coverage(completed, defined):
    """Fraction of defined journeys that were completed. None if none defined."""
    defined_ids = set(_as_id_list(defined, "defined"))
    if not defined_ids:
        return None
    completed_ids = set(_as_id_list(completed, "completed"))
    return len(completed_ids & defined_ids) / len(defined_ids)


def same_origin_paths(urls, origin=None):
    """Unique same-origin path strings from http(s) URLs or already-path ids.

    Query strings are dropped. When origin is set, http(s) URLs from other
    hosts are ignored. Bare paths such as ``/qa/`` are kept. Does not invent
    pages that were never listed.
    """
    wanted = None
    if origin:
        parsed = urlsplit(str(origin))
        wanted = (parsed.scheme.casefold(), parsed.netloc.casefold())
    seen = set()
    paths = []
    for raw in urls:
        text = str(raw or "").strip()
        if not text:
            continue
        parsed = urlsplit(text)
        if parsed.scheme in ("http", "https") and parsed.netloc:
            if wanted and (parsed.scheme.casefold(), parsed.netloc.casefold()) != wanted:
                continue
            path = parsed.path or "/"
        elif text.startswith("/"):
            path = text.split("?", 1)[0] or "/"
        else:
            continue
        if path not in seen:
            seen.add(path)
            paths.append(path)
    return paths


def page_coverage(visited, discovered):
    """Fraction of discovered pages that were visited. None if none discovered."""
    discovered_ids = set(_as_id_list(discovered, "discovered"))
    if not discovered_ids:
        return None
    visited_ids = set(_as_id_list(visited, "visited"))
    return len(visited_ids & discovered_ids) / len(discovered_ids)


def cost_per_valid(cost, valid_count):
    """Cost divided by valid findings. None when valid_count is 0."""
    count = _whole_count(valid_count, "valid_count")
    if count == 0:
        return None
    return cost / count


def mean_and_range(numbers):
    """Arithmetic mean, min, and max. Empty input yields nulls for all three."""
    values = [float(number) for number in numbers]
    if not values:
        return {"mean": None, "min": None, "max": None}
    return {"mean": sum(values) / len(values), "min": min(values), "max": max(values)}
