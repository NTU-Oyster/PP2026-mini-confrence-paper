# Numeric Precision of Node Statistics in Parallel ISMCTS

Code, raw data and paper for *Numeric Precision of Node Statistics in Parallel ISMCTS for
Texas Hold'em: Speed, Synchronization, and Decision Quality*.

Single-observer ISMCTS for heads-up limit Texas Hold'em with five formats for the shared
reward sum (`F64_LOCK`, `F64_CAS`, `F32_CAS`, `FIX64`, `BF16_CAS`), root parallelization and
PIMC. Every number in the paper is generated from `results/` by the scripts in `scripts/`.

## Layout

| Path | Contents |
|---|---|
| `src/game/` | HULH and Leduc rules, 7-card hand evaluator (own code, no third-party tables) |
| `src/stats/policies.hpp` | the reward-sum formats (one policy class each) |
| `src/search/` | tree, ISMCTS iteration, serial / tree / root / PIMC drivers, agents |
| `src/main_*.cpp` | experiment programs: `main_bench` (scaling), `main_quality`, `main_match`, `main_gen_states` |
| `tests/` | rule, evaluator, search and parallel-consistency tests; ThreadSanitizer negative control |
| `scripts/` | build, Slurm job, experiment lists, analysis and plotting |
| `results/states.txt` | the 1000 fixed decision states |
| `results/raw/` | one CSV row per run; `queue.log` has per-shard timing, load average and CPU set |
| `results/summary/` | aggregated CSVs (output of `analyze.py`, `fit_model.py`) |
| `results/env/` | `lscpu`, compiler, build flags and Slurm variables of every job |
| `paper/` | LaTeX source; `paper/generated/` and `paper/figures/` are script output |

## Requirements

- Linux x86-64, CMake >= 3.16, a C++17 compiler with OpenMP (tested with GCC 15.2).
- Python 3 with numpy and matplotlib for analysis and plots (not needed on the compute node).
- TeX Live with `latexmk` and TikZ for the paper (the `acmart` class is included).

## Build and test

```sh
scripts/build.sh                 # release build in build/ (-O3 -march=native -fopenmp -DNDEBUG)
./build/test_game                # rules and hand evaluator
./build/test_search              # search correctness, serial == tree-parallel at p = 1, formats
TSAN=1 scripts/build.sh          # ThreadSanitizer build in build-tsan/ (std::thread instead of OpenMP)
./build-tsan/test_search         # expect no warnings
./build-tsan/tsan_negative_control  # deliberately racy; expect warnings
```

On a Slurm cluster, run these through `srun` (for example `srun -c 16 --mem=16G -t 10 ...`).
On a machine where `/usr/bin/sbatch` exists, the programs refuse to start outside a Slurm job
(`src/util/slurm_guard.hpp`), so that nothing runs on a login node by accident.

## Reproduce the experiments

The experiments are split into 155 independent shards (`scripts/worklist.py`). Each shard
writes one CSV under `results/raw/`; finished shards are skipped, so jobs can be resubmitted
until all are done.

```sh
scripts/gen_states.py                        # results/states.txt (already included; seed 2026)
sbatch scripts/queue.sbatch all              # or: scaling | quality | match
# second rerun (results/rerun_v2): lists v2 and v2seeds (equal time, seeds 1-2)
```

`queue.sbatch` requests 16 CPUs (8 cores with SMT), 16 GB and 60 minutes, records the
environment (`scripts/record_env.sh`) and runs shards until its time is nearly used. In the
paper, all jobs ran on the same node (`sbatch -w <node>`). The shards took 10 hours of run time in
total (sum over `results/raw/queue.log`). Without Slurm, `scripts/run_queue.sh all` runs the same list directly.

The paper's multi-threaded quality, equal-time, combining-sweep and BF16/PIMC scaling results
come from a second list run with the same executable (`results/rerun_v2/`, 147 shards, 6 hours):

```sh
QLOG=results/rerun_v2/queue.log sbatch scripts/queue.sbatch v2all
```

`results/provenance.md` lists which code version produced each figure and table.

Thread placement is fixed by `OMP_PROC_BIND=close OMP_PLACES=cores` (set in `run_queue.sh`).

## Reproduce the tables, figures and paper

```sh
cd scripts
python3 analyze.py       # results/raw -> results/summary/*.csv
python3 fit_model.py     # RQ4 model, Fig. 7
python3 plot_scaling.py  # Figs. 2-4
python3 plot_quality.py  # Figs. 5-6
python3 stats_equiv.py   # equivalence tests, Holm correction
python3 fit_usl.py; python3 depth_summary.py; python3 microbench_summary.py
python3 perf_summary.py; python3 clock_summary.py   # workstation counters, clock rates
python3 plot_ext.py; python3 plot_ws.py
python3 make_tex.py      # paper/generated/{values,tab_*}.tex
python3 compare_v2.py    # results/rerun_v2/compare.md (values before/after the second rerun)
cd ../paper && latexmk -pdf main.tex
```

In the LaTeX source every experimental number is written as `\V{key}`; an undefined key
prints `??key` in bold, so a stale or missing value cannot go unnoticed.

## Hardware used in the paper

2x Intel Xeon Platinum 8352V (36 cores per socket, 2-way SMT), of which one Slurm allocation
of 8 cores and their SMT siblings on NUMA node 0 was used; Linux 7.0, GCC 15.2.0. The full
record is in `results/env/`.

## License of included files

`paper/acmart.cls` and `paper/ACM-Reference-Format.bst` are from the ACM `acmart` package
(LaTeX Project Public License). All other code is original.
