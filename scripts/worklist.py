#!/usr/bin/env python3
"""Print the shards of the experiments, one per line:  est_seconds <TAB> output <TAB> command.

Usage: worklist.py {scaling|quality|match|ext|all}. Shards are independent and resumable;
scripts/run_queue.sh executes those whose output file does not exist yet.
"""
import sys

FORMATS = "F64_LOCK,F64_CAS,F32_CAS,FIX64,BF16_CAS"
UCB = "--c 0.25"


def scaling():
    # 100 states x 5 seeds x m in {1, 8, 64}; blocks of 25 states per shard. Ordered by
    # repetition so that a partial run is already balanced over m and states.
    est = {1: 300, 8: 360, 64: 720}
    for rep in range(5):
        for b in range(0, 100, 25):
            for m in (1, 8, 64):
                out = f"results/raw/scaling/m{m}_rep{rep}_b{b}.csv"
                yield est[m], out, (
                    f"./build/main_bench --count 100 --begin {b} --end {b + 25} --playouts {m} "
                    f"--rep-begin {rep} --rep-end {rep + 1} --budgets 100000,1000000 "
                    f"--threads 1,2,4,8,16 {UCB}")


def quality():
    for b in range(0, 1000, 250):
        # Reference: seeds 100..102 are disjoint from the test seeds 0..2.
        yield 400, f"results/raw/quality/ref_b{b}.csv", (
            f"./build/main_quality --begin {b} --end {b + 250} --workers 16 --formats F64_CAS "
            f"--budgets 10000000 --seed-begin 100 --seed-end 103 {UCB}")
    for budget, est in ((10000, 60), (100000, 60), (1000000, 120), (10000000, 1200)):
        for b in range(0, 1000, 250):
            yield est, f"results/raw/quality/p1_N{budget}_b{b}.csv", (
                f"./build/main_quality --begin {b} --end {b + 250} --workers 16 "
                f"--formats F64_CAS,F32_CAS,FIX64,BF16_CAS --budgets {budget} "
                f"--seed-begin 0 --seed-end 3 {UCB}")
    for budget, est in ((10000, 60), (100000, 180), (1000000, 600)):
        for b in range(0, 1000, 100):
            yield est, f"results/raw/quality/p8_N{budget}_b{b}.csv", (
                f"./build/main_quality --begin {b} --end {b + 100} --threads 8 "
                f"--formats {FORMATS},root,pimc --budgets {budget} --seed-begin 0 --seed-end 3 {UCB}")
    # 1e7 with 8 threads is restricted to 250 states and one seed (calibrated cost).
    for b in range(0, 250, 50):
        yield 900, f"results/raw/quality/p8_N10000000_b{b}.csv", (
            f"./build/main_quality --begin {b} --end {b + 50} --threads 8 "
            f"--formats {FORMATS},root,pimc --budgets 10000000 --seed-begin 0 --seed-end 1 {UCB}")
    # Equal wall-clock time, for the speed-quality Pareto plot.
    for m in (1, 8, 64):
        for t in (0.001, 0.01, 0.1):
            for b in range(0, 1000, 250):
                yield max(40, int(250 * 7 * t * 1.2)), f"results/raw/quality/t{t}_m{m}_b{b}.csv", (
                    f"./build/main_quality --begin {b} --end {b + 250} --threads 8 "
                    f"--formats {FORMATS},root,pimc --budgets 1 --seconds {t} --playouts {m} "
                    f"--seed-begin 0 --seed-end 1 {UCB}")


def match():
    # Seed differs from every calibration match.
    for agent in ("ismcts:10000", "ismcts:100000", "pimc:10000", "pimc:100000"):
        yield 400, f"results/raw/match/{agent.replace(':', '_')}.csv", (
            f"./build/main_match --agents {agent} --opponents random,call,rule --c 0.25 "
            f"--pairs 5000 --threads 16 --seed 777")


# Extension (added after the main study): the fused PACK64 word and write combining.
PACK = "PACK64,PACK64_D2B16,PACK64_D4B64"
SWEEP = ("PACK64_D1B64,PACK64_D2B64,PACK64_D3B64,PACK64_D4B64,PACK64_D6B64,PACK64_D32B64,"
         "PACK64_D4B1,PACK64_D4B4,PACK64_D4B16,PACK64_D4B256")


def ext():
    # Scaling: same design as scaling(), with F64_CAS and FIX64 rerun alongside so that
    # every comparison is paired within the same shard.
    yield 900, "results/raw/ext/tsan.txt", "scripts/tsan_check.sh"
    est = {1: 200, 8: 250, 64: 500}
    tree = ",".join(f"tree:{f}" for f in ("F64_CAS,FIX64," + PACK).split(","))
    for rep in range(5):
        for b in range(0, 100, 25):
            for m in (1, 8, 64):
                yield est[m], f"results/raw/ext/scaling/m{m}_rep{rep}_b{b}.csv", (
                    f"./build/main_bench --count 100 --begin {b} --end {b + 25} --playouts {m} "
                    f"--rep-begin {rep} --rep-end {rep + 1} --budgets 100000,1000000 "
                    f"--threads 1,2,4,8,16 --schemes serial,{tree} {UCB}")
        if rep == 0:
            yield from ext_quality()
    # Sensitivity to the combining depth D and interval B (8 and 16 threads).
    sweep = ",".join(f"tree:{f}" for f in ("PACK64," + SWEEP).split(","))
    for m in (1, 64):
        for rep in range(2):
            yield 600, f"results/raw/ext/sweep/m{m}_rep{rep}.csv", (
                f"./build/main_bench --count 100 --begin 0 --end 50 --playouts {m} "
                f"--rep-begin {rep} --rep-end {rep + 1} --budgets 1000000 --threads 8,16 "
                f"--schemes serial,{sweep} {UCB}")
    for b in range(0, 1000, 250):
        yield 200, f"results/raw/ext/sweep/q_N100000_b{b}.csv", (
            f"./build/main_quality --begin {b} --end {b + 250} --threads 8 "
            f"--formats F64_CAS,PACK64,{SWEEP} --budgets 100000 --seed-begin 0 --seed-end 1 {UCB}")


def ext_quality():
    # p = 1: combining has no effect with one thread, so PACK64 alone.
    for budget, est in ((10000, 20), (100000, 20), (1000000, 40), (10000000, 400)):
        for b in range(0, 1000, 250):
            yield est, f"results/raw/ext/quality/p1_N{budget}_b{b}.csv", (
                f"./build/main_quality --begin {b} --end {b + 250} --workers 16 "
                f"--formats PACK64 --budgets {budget} --seed-begin 0 --seed-end 3 {UCB}")
    for budget, est in ((10000, 30), (100000, 80), (1000000, 300)):
        for b in range(0, 1000, 100):
            yield est, f"results/raw/ext/quality/p8_N{budget}_b{b}.csv", (
                f"./build/main_quality --begin {b} --end {b + 100} --threads 8 "
                f"--formats F64_CAS,{PACK} --budgets {budget} --seed-begin 0 --seed-end 3 {UCB}")
    for b in range(0, 250, 50):
        yield 450, f"results/raw/ext/quality/p8_N10000000_b{b}.csv", (
            f"./build/main_quality --begin {b} --end {b + 50} --threads 8 "
            f"--formats F64_CAS,{PACK} --budgets 10000000 --seed-begin 0 --seed-end 1 {UCB}")
    for m in (1, 8, 64):
        for t in (0.001, 0.01, 0.1):
            for b in range(0, 1000, 250):
                yield max(30, int(250 * 5 * t * 1.2)), f"results/raw/ext/quality/t{t}_m{m}_b{b}.csv", (
                    f"./build/main_quality --begin {b} --end {b + 250} --threads 8 "
                    f"--formats FIX64,{PACK},root --budgets 1 --seconds {t} --playouts {m} "
                    f"--seed-begin 0 --seed-end 1 {UCB}")


# Revision rerun (2026-11-30): every scheme compared in the paper's scaling results, in one
# binary and one queue, interleaved in random order within each (state, seed); see NOTES.md.
RERUN = ("serial,tree:F64_LOCK,tree:F64_CAS,tree:F32_CAS,tree:FIX64,tree:PACK64,"
         "tree:PACK64_D2B16,tree:PACK64_D4B64,root")


def rerun():
    # Hardware evidence first (short): contended-update microbenchmark (cluster part), and
    # visits per tree level after PACK64 + combining searches (Appendix, depth D). Built
    # into build-mb/ so that build/ stays the binary of the scaling runs.
    yield 200, "results/raw/rerun/microbench_cluster.csv", (
        "./build-mb/contended_update --threads 1,2,4,8,16 --reps 5")
    yield 200, "results/raw/rerun/depth_profile.csv", (
        f"./build-mb/depth_profile --count 100 --states-used 50 --threads 8 --playouts 1 "
        f"--budget 1000000 --depths 0,1,2,3,4,5,6 {UCB}")
    est = {1: 250, 8: 330, 64: 780}
    for m in (1, 64, 8):  # m = 8 last: it is run only if time allows
        for rep in range(5):
            for b in range(0, 100, 25):
                # F32 with 32-byte-aligned nodes tests the cache-line-straddle explanation (m = 1).
                schemes = RERUN + (",tree:F32_CAS_A32" if m == 1 else "")
                yield est[m], f"results/raw/rerun/scaling/m{m}_rep{rep}_b{b}.csv", (
                    f"./build/main_bench --count 100 --begin {b} --end {b + 25} --playouts {m} "
                    f"--rep-begin {rep} --rep-end {rep + 1} --budgets 1000000 --threads 1,2,4,8,16 "
                    f"--shuffle 1 --schemes {schemes} {UCB}")


LISTS = {"scaling": scaling, "quality": quality, "match": match, "ext": ext, "rerun": rerun}
which = sys.argv[1] if len(sys.argv) > 1 else "all"
for name in (("scaling", "quality", "match") if which == "all" else [which]):
    for est, out, cmd in LISTS[name]():
        print(est, out, cmd, sep="\t")
