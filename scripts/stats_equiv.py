#!/usr/bin/env python3
"""Revision analysis of decision quality (no new runs):

1. Equivalence (TOST) of FIX64 and PACK64 against F64_CAS: the paired agreement difference
   is called equivalent when its 90% bootstrap interval (states resampled) lies inside
   +-MARGIN. The margin (1 point) was chosen AFTER the first analysis, not pre-registered.
2. Holm correction of the 12 eight-thread comparisons of the extension (PACK64, PACK64+C(2,16),
   PACK64+C(4,64) against F64_CAS at N = 1e4..1e7). Two-sided bootstrap p-values.

Writes results/summary/equivalence.csv and results/summary/holm.csv.
"""
import collections

import numpy as np

from analyze import per_state_table, reference
from common import load, write_csv

MARGIN = 0.01
B = 20000


def paired_diffs(rows, ref, f, base="F64_CAS"):
    """{(threads, budget): per-state mean agreement difference f - base}."""
    groups = collections.defaultdict(list)
    for r in rows:
        groups[r["threads"], r["budget"]].append(r)
    out = {}
    for key, g in groups.items():
        t = per_state_table(g, ref)
        if f not in t or base not in t:
            continue
        states = sorted(set(t[f]) & set(t[base]))
        out[key] = np.array([np.mean([x[0] for x in t[f][s]]) - np.mean([x[0] for x in t[base][s]])
                             for s in states])
    return out


def boot_means(d, rng):
    idx = rng.integers(0, len(d), (B, len(d)))
    return d[idx].mean(1)


def main():
    ref = reference()
    rng = np.random.default_rng(11)
    main_rows = load("quality/p1_*.csv") + load("quality/p8_*.csv")
    # PACK64 at one thread is paired with the main study's F64_CAS (same states and seeds,
    # deterministic), as in analyze.ext().
    ext_rows = (load("ext/quality/p1_*.csv")
                + [r for r in load("quality/p1_*.csv") if r["format"] == "F64_CAS"]
                + load("ext/quality/p8_*.csv"))
    eq = []
    for f, rows in (("FIX64", main_rows), ("PACK64", ext_rows)):
        for (p, b), d in sorted(paired_diffs(rows, ref, f).items(),
                                key=lambda kv: (int(kv[0][0]), int(kv[0][1]))):
            m = boot_means(d, rng)
            lo90, hi90 = np.percentile(m, [5, 95])
            lo95, hi95 = np.percentile(m, [2.5, 97.5])
            eq.append(dict(series=f, threads=p, budget=b, states=len(d), diff=d.mean(),
                           ci90_lo=lo90, ci90_hi=hi90, ci95_lo=lo95, ci95_hi=hi95, margin=MARGIN,
                           equivalent=int(-MARGIN < lo90 and hi90 < MARGIN)))
    write_csv("equivalence.csv", eq)

    tests = []
    for f in ("PACK64", "PACK64_D2B16", "PACK64_D4B64"):
        for (p, b), d in paired_diffs(load("ext/quality/p8_*.csv"), ref, f).items():
            m = boot_means(d, rng)
            # Two-sided percentile-bootstrap p-value for "mean difference = 0".
            pv = min(1.0, 2 * min((m <= 0).mean(), (m >= 0).mean()) + 1 / B)
            tests.append(dict(series=f, threads=p, budget=b, states=len(d), diff=d.mean(), p=pv))
    tests.sort(key=lambda x: x["p"])
    k = len(tests)
    running = 0.0
    for i, t in enumerate(tests):
        running = max(running, min(1.0, (k - i) * t["p"]))  # Holm step-down, monotone
        t["p_holm"] = running
        t["significant_holm"] = int(running < 0.05)
    tests.sort(key=lambda x: (x["series"], int(x["budget"])))
    write_csv("holm.csv", tests)


if __name__ == "__main__":
    main()
