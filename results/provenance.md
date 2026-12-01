# Provenance of every result in the paper (code version of the selection step)

**Commit X = `ff67f02` (2026-11-28 22:28 +0800).** It changed `select()` in
`src/search/tree.hpp` from two passes (read all child visit counts, then read each reward
sum while computing UCB) to one pass (read visit count and sum of a child together).
Appendix B measures the effect of exactly this change (`results/raw/diag_select`).

Binaries never recorded a git hash (record_env.sh logged compiler, flags and lscpu only), so
the version is established from the evidence listed per row, strongest first:

* **commit** — the raw CSVs were first committed in a commit whose `tree.hpp` has only one
  `select()` variant; a binary cannot be newer than the source that existed when its output
  was committed.
* **feature** — the CSV contains schemes (PACK64, combining) whose code was introduced in
  commit X together with the one-pass `select()` (the combining path passes the thread's
  pending deltas into `select()`, so it cannot exist without the new function).
* **build time** — cluster build `final/build/main_bench`, `main_quality`: mtime
  2026-11-30 13:07:50 +0800, from sources whose search code equals `f32cc08`/`4503669`
  (one-pass; the only difference to HEAD is the analysis-only `depth_profile()`); unchanged
  since, i.e. the executable of the interleaved rerun (first shard 11-30 14:27 +0800) is the
  same file.
* **queue.log** — `results/raw/queue.log` (job-side clock is UTC; add 8 h).
* p = 1 note: with one thread the two read orders read the same values, so decisions and
  values at p = 1 are identical; *timing* at p = 1 is not (Appendix B: 35 % slower).

| Paper location | Data | Code version | Before/after X | Evidence |
|---|---|---|---|---|
| Fig. 2, §5.1 speedups (`rsp`, `riterns`, `rstsp`) | `raw/rerun/scaling` → `summary/rerun_scaling.csv` | cluster build 11-30 13:07 (≡ f32cc08) | after | build time, queue.log 11-30 06:27–12:16 UTC, commit c362b87 |
| Fig. 3 (efficiency), Fig. 11 (retries), §5.2 retries/time per visit, Table 3 | same rerun | same | after | same |
| §5.1 BF16-CAS / PIMC speedup (`sp:…pimc`, `ssp:…pimc`) and Fig. 3 PIMC mention | `raw/scaling` → `summary/scaling.csv` | ≤ b2be13b (two-pass) | **before** | commit (data first committed in b2be13b 11-26 09:38, two-pass only) |
| Table 2 (bytes per node) | `summary/scaling.csv`, `rerun_scaling.csv`, `ext_scaling.csv` | mixed | n/a | node size is a compile-time constant, independent of `select()` |
| §5.2 microbenchmark, Fig. 9 | `raw/rerun/microbench_cluster.csv`, `workstation/microbench_*.csv` | `build-mb/contended_update` (no search code) | n/a | program does not contain `select()` |
| Fig. 10, depth distribution (`dshare`, `dupd`) | `raw/rerun/depth_profile.csv` | `build-mb/depth_profile` 11-30 13:32 (src_mb = one-pass tree.hpp + profile) | after | build time |
| RQ4 USL (Fig. 7, `u…`) | `summary/rerun_scaling.csv` | rerun build | after | derived from rerun |
| §5.3 noise floor, FIX64, FP32, BF16 at p = 1; Fig. 4 left panel (p = 1); reference actions | `raw/quality/p1_*`, `raw/quality/ref_*` | ≤ b2be13b | **before** (p = 1: values unaffected) | commit; to be confirmed bit-for-bit by rerun_v2/check |
| §5.3 TOST (`eq…`) | `raw/quality/p1_*`, `p8_*` | ≤ b2be13b | **before** (p = 8 part affected) | commit |
| §5.3 p = 8 results (Fig. 4 right panel, "Parallel nondeterminism", −3.6 [−6.4, −0.8] root at 1e4) | `raw/quality/p8_*` | ≤ b2be13b | **before** | commit |
| Fig. 4 equal time / §5.3 "Equal time" (70 M rollouts/s, 91.8 %, 87.9 %, 88.3 %, 84.9 %, +3.4 [1.0, 5.9], −1.0 [−2.6, 0.5], +6.4 at 1 ms) | `raw/quality/t*` → `summary/pareto.csv` | ≤ b2be13b | **before** | commit |
| §5.5 "Quality per iteration" (−5.9 [−7.8, −4.0], 1.6, 1.2, −2.4, −3.8, −4.2), Holm p-values | `raw/ext/quality/p8_*` (+ F64_CAS p1 from `raw/quality`) | ext build 11-28 (one-pass, ≠ rerun build) | after | feature (PACK64), queue.log 11-28 14:29 UTC on, commit e8d3315 |
| §5.5 "Equal time" (39 M vs 5.3 M it/s, −0.9 [−2.5, 0.8], 3.5–4.4 points, −10.7 at 1 ms, ≈586 iterations) | `raw/ext/quality/t*` → `summary/ext_pareto.csv` | ext build | after | feature, queue.log |
| §5.5 packing/combining speed (`ratom`, `rratio …PACK64…`) | rerun | rerun build | after | build time |
| Fig. 12 D/B sweep (1.11×, 4.26×, 0.77×; `swsp`, `swagd`) | `raw/ext/sweep` | ext build | after | feature, queue.log |
| Appendix B (`selpct`) | `raw/diag_select/{onepass,twopass}` | both variants by design | both | README in that directory |
| Table 4 match | `raw/match` | ≤ b2be13b | **before** (each search single-threaded; games run in parallel, so values unaffected) | commit; `duplicate_match` gives every agent its own single-threaded tree |
| Fig. 5, Fig. 8, §5.6 workstation scaling, perf | `workstation/raw`, `workstation/perf` | workstation build from local sources 11-30 (one-pass) | after | build time on the workstation, sources rsynced from the post-X tree |
| Table 1 | `results/env` | n/a | n/a | — |

## Decision for the second rerun (`results/rerun_v2/`)

Rerun with the **same executable as Fig. 2** (cluster `build/`, not rebuilt):

1. Equal time (all schemes of Fig. 4 and §5.5 in one interleaved list) — replaces `quality/t*` and `ext/quality/t*`.
2. p = 8 quality, all formats + PACK64 variants + root + PIMC in one list — replaces `quality/p8_*` and `ext/quality/p8_*` (items 2 and 3 of the plan, paired within one process per state).
3. D/B sweep — replaces `ext/sweep` (ext build ≠ Fig. 2 build).
4. BF16-CAS and PIMC scaling with serial and F64-CAS in the same interleaved job — replaces `raw/scaling` for these two schemes.
5. Check: p = 1 quality shard (N = 1e5, 250 states, 3 seeds, 4 formats) to confirm bit-identical decisions and values to `quality/p1_N100000_b0.csv`; if identical, the p = 1 results and the reference stay.
