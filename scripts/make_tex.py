#!/usr/bin/env python3
"""results/summary/*.csv + results/env -> paper/generated/*.tex.

Every number quoted in the paper text goes through \\V{key}; a key that does not exist
prints a bold "??key" in the PDF instead of a silent guess. Tables 1-3 are written whole.
"""
import csv
import glob
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
SUMMARY = ROOT / "results" / "summary"
OUT = ROOT / "paper" / "generated"
B = {"10000": "1e4", "100000": "1e5", "1000000": "1e6", "10000000": "1e7"}


def rows(name):
    return list(csv.DictReader(open(SUMMARY / name)))


def f2(x):
    return f"{float(x):.2f}"


def pct(x, d=1):
    return f"{100 * float(x):.{d}f}"


def sci(x):
    """1.5e-4 -> 1.5\\times10^{-4} (math mode)."""
    m, e = f"{float(x):.1e}".split("e")
    return f"\\ensuremath{{{m}\\times10^{{{int(e)}}}}}"


def main():
    v = {}
    for r in rows("scaling.csv"):
        k = f"m{r['playouts']}:b{B[r['budget']]}:p{r['threads']}:{r['series']}"
        v["sp:" + k] = f2(r["speedup_med"])
        v["spq1:" + k] = f2(r["speedup_q1"])
        v["spq3:" + k] = f2(r["speedup_q3"])
        v["ssp:" + k] = f2(r["self_speedup_med"])
        v["eff:" + k] = pct(r["efficiency_med"], 0)
        v["retry:" + k] = f2(r["cas_retries_per_update"])
        v["lockw:" + k] = f2(r["lock_waits_per_update"])
        v["upi:" + k] = f"{float(r['updates_per_iteration']):.1f}"
        v["nspv:" + k] = f"{float(r['ns_per_visit_med']):.1f}"
        v["nodes:" + k] = f"{float(r['nodes_med']):.0f}"
        v["runs:" + k] = r["runs"]
    for r in rows("paired.csv"):
        k = f"m{r['playouts']}:b{B[r['budget']]}:p{r['threads']}:{r['slower']}/{r['faster']}"
        v["ratio:" + k] = f2(r["ratio"])
        v["ratiolo:" + k] = f2(r["ratio_lo"])
        v["ratiohi:" + k] = f2(r["ratio_hi"])
    for r in rows("scaling_by_street.csv"):
        k = f"m{r['playouts']}:b{B[r['budget']]}:{r['series']}:s{r['street']}"
        v["stsp:" + k] = f2(r["speedup_med"])
    for r in rows("serial.csv"):
        v[f"srps:m{r['playouts']}:b{B[r['budget']]}"] = f"{float(r['rollouts_per_s_med']) / 1e6:.1f}"
        v[f"sruns:m{r['playouts']}:b{B[r['budget']]}"] = r["runs"]
        v[f"iterns:m{r['playouts']}:b{B[r['budget']]}"] = (
            f"{1e9 * int(r['playouts']) / float(r['rollouts_per_s_med']):.0f}")
    for r in rows("quality.csv"):
        k = f"p{r['threads']}:b{B[r['budget']]}:{r['series']}"
        v["ag:" + k] = pct(r["agreement"])
        v["aglo:" + k] = pct(r["agree_lo"])
        v["aghi:" + k] = pct(r["agree_hi"])
        v["agd:" + k] = pct(r["agree_minus_f64"])
        v["agdn:" + k] = pct(-float(r["agree_minus_f64"]))  # a loss, as a positive number
        v["agdlo:" + k] = pct(r["diff_lo"])
        v["agdhi:" + k] = pct(r["diff_hi"])
        v["mae:" + k] = sci(r["value_mae"])
        v["maelo:" + k] = sci(r["value_lo"])
        v["maehi:" + k] = sci(r["value_hi"])
        v["qstates:" + k] = r["states"]
        v["qseeds:" + k] = r["seeds"]
    for r in rows("confusion.csv"):
        v[f"conf:b{B[r['budget']]}:{r['series']}:{r['reference']}>{r['chosen']}"] = r["runs"]
    for r in rows("pareto.csv"):
        k = f"t{float(r['seconds']) * 1000:g}ms:m{r['playouts']}:{r['series']}"
        v["pag:" + k] = pct(r["agreement"])
        v["pdr:" + k] = pct(r["minus_root"])
        v["pdrlo:" + k] = pct(r["minus_root_lo"])
        v["pdrhi:" + k] = pct(r["minus_root_hi"])
        v["paglo:" + k] = pct(r["agree_lo"])
        v["paghi:" + k] = pct(r["agree_hi"])
        x = float(r["rollouts_per_s_med"]) / 1e6
        v["prps:" + k] = f"{x:.1f}" if x < 10 else f"{x:.0f}"
    r = rows("reference.csv")[0]
    v["ref:states"], v["ref:seeds"] = r["states"], r["seeds"]
    v["ref:unanimous"] = pct(r["unanimous_frac"])
    for r in rows("match.csv"):
        k = f"{r['agent'].replace(':', '')}:{r['opponent']}"
        v["mbb:" + k] = f"{float(r['mbb_per_hand']):+.0f}"
        v["mbbci:" + k] = f"{float(r['ci95']):.0f}"
        v["pairs"] = r["pairs"]
    for r in rows("model.csv"):
        k = f"m{r['playouts']}:b{B[r['budget']]}:{r['series']}:p{r['target_threads']}"
        v["moderr:" + k] = f"{100 * float(r['rel_error']):+.0f}"
        v["mods:" + k] = f2(r["amdahl_s"])
    fits = [r for r in rows("model.csv") if r["fit_threads"] == "1/2/4"]
    v["modczero"] = str(sum(float(r["contention_s"]) == 0 for r in fits))
    v["modfits"] = str(len(fits))
    v["modsgtone"] = str(sum(float(r["amdahl_s"]) > 1 for r in fits))
    v["modsgtonemle8"] = str(sum(float(r["amdahl_s"]) > 1 for r in fits if r["playouts"] != "64"))
    v["modfitsmle8"] = str(sum(r["playouts"] != "64" for r in fits))
    for r in rows("model_error.csv"):
        k = f"p{r['target_threads']}:{r['group']}"
        v["modmae:" + k] = pct(r["mean_abs_rel_error"], 0)
        v["modmax:" + k] = pct(r["max_abs_rel_error"], 0)
        v["modcases:" + k] = r["cases"]

    if (SUMMARY / "ext_scaling.csv").exists():
        ext_values(v)

    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / "values.tex", "w") as f:
        f.write("% Generated by scripts/make_tex.py from results/summary. Do not edit.\n")
        for k in sorted(v):
            x = v[k]
            if x.startswith("-"):  # a real minus sign, not a hyphen
                x = "\\ensuremath{-}" + x[1:]
            f.write(f"\\expandafter\\def\\csname v@{k}\\endcsname{{{x}}}\n")
    env_table()
    format_table()
    match_table()
    print("values.tex", len(v))


def ext_values(v):
    """Extension runs (PACK64, write combining): the same keys with an x prefix."""
    for r in rows("ext_scaling.csv"):
        k = f"m{r['playouts']}:b{B[r['budget']]}:p{r['threads']}:{r['series']}"
        v["xsp:" + k] = f2(r["speedup_med"])
        v["xspq1:" + k] = f2(r["speedup_q1"])
        v["xspq3:" + k] = f2(r["speedup_q3"])
        v["xssp:" + k] = f2(r["self_speedup_med"])
        v["xatom:" + k] = f"{float(r['atomics_per_iteration']):.1f}"
        v["xretry:" + k] = f2(r["cas_retries_per_update"])
        v["xruns:" + k] = r["runs"]
    for r in rows("ext_paired.csv"):
        k = f"m{r['playouts']}:b{B[r['budget']]}:p{r['threads']}:{r['slower']}/{r['faster']}"
        v["xratio:" + k] = f2(r["ratio"])
        v["xratiolo:" + k] = f2(r["ratio_lo"])
        v["xratiohi:" + k] = f2(r["ratio_hi"])
    for r in rows("ext_sweep_scaling.csv"):
        k = f"m{r['playouts']}:p{r['threads']}:{r['series']}"
        v["swsp:" + k] = f2(r["speedup_med"])
        v["swatom:" + k] = f"{float(r['atomics_per_iteration']):.1f}"
        v["swruns:" + k] = r["runs"]
    for r in rows("ext_sweep_quality.csv"):
        k = f"{r['series']}"
        v["swag:" + k] = pct(r["agreement"])
        v["swagd:" + k] = pct(r["agree_minus_f64"])
        v["swagdlo:" + k] = pct(r["diff_lo"])
        v["swagdhi:" + k] = pct(r["diff_hi"])
    for r in rows("ext_quality.csv"):
        k = f"p{r['threads']}:b{B[r['budget']]}:{r['series']}"
        v["xag:" + k] = pct(r["agreement"])
        v["xagd:" + k] = pct(r["agree_minus_f64"])
        v["xagdn:" + k] = pct(-float(r["agree_minus_f64"]))  # a loss, as a positive number
        v["xagdlo:" + k] = pct(r["diff_lo"])
        v["xagdhi:" + k] = pct(r["diff_hi"])
        v["xmae:" + k] = sci(r["value_mae"])
        v["xqstates:" + k] = r["states"]
        v["xqseeds:" + k] = r["seeds"]
    for r in rows("ext_pareto.csv"):
        k = f"t{float(r['seconds']) * 1000:g}ms:m{r['playouts']}:{r['series']}"
        v["xpag:" + k] = pct(r["agreement"])
        v["xpdr:" + k] = pct(r["minus_root"])
        v["xpdrlo:" + k] = pct(r["minus_root_lo"])
        v["xpdrhi:" + k] = pct(r["minus_root_hi"])
        v["xpdf:" + k] = pct(r["minus_fix"])
        v["xpdfn:" + k] = pct(-float(r["minus_fix"]))
        v["xpdflo:" + k] = pct(r["minus_fix_lo"])
        v["xpdfhi:" + k] = pct(r["minus_fix_hi"])
        x = float(r["rollouts_per_s_med"]) / 1e6
        v["xprps:" + k] = f"{x:.1f}" if x < 10 else f"{x:.0f}"
        # Iterations per thread in the time limit (8 threads, m rollouts per iteration).
        v["xpitp:" + k] = f"{float(r['rollouts_per_s_med']) * float(r['seconds']) / int(r['playouts']) / 8:,.0f}".replace(",", "\\,")


def env_table():
    path = sorted(glob.glob(str(ROOT / "results" / "env" / "env_*.txt")))[-1]
    t = open(path).read()

    def grab(pat):
        m = re.search(pat, t, re.M)
        return m.group(1).strip() if m else "??"
    cpu = grab(r"^Model name:\s+(.*)$").replace("(R)", "").replace(" CPU", "")
    rowsx = [
        ("CPU", f"2$\\times$ {cpu}"),
        ("Cores", f"{grab(r'^Core.s. per socket:\s+(.*)$')} per socket, "
                  f"{grab(r'^Thread.s. per core:\s+(.*)$')}-way SMT, "
                  f"{grab(r'^NUMA node.s.:\s+(.*)$')} NUMA nodes"),
        ("Allocation", f"8 cores of NUMA node 0 (CPUs {grab(r'^allowed cpus:\s+(.*)$')})"),
        ("Caches", cache_line(grab)),
        ("Memory", f"{grab(r'^Mem:\s+(\d+)')}\\,GiB"),
        ("OS", f"Linux {grab(r'^kernel: Linux (\S+)').split('-')[0]}"),
        ("Compiler", "GCC " + grab(r"^c\+\+ \(.*\) (\S+)$") +
         ", \\texttt{-O3 -march=native -fopenmp -DNDEBUG}, C++17"),
        ("Threads", "OpenMP, \\texttt{OMP\\_PROC\\_BIND=close}, \\texttt{OMP\\_PLACES=cores}"),
        ("Scheduler", "Slurm, 16-CPU allocation per job (node shared with other jobs)"),
    ]
    with open(OUT / "tab_env.tex", "w") as f:
        f.write("% Generated by scripts/make_tex.py from " + pathlib.Path(path).name + "\n")
        f.write("\\begin{tabular}{@{}l>{\\raggedright\\arraybackslash}p{0.72\\columnwidth}@{}}\n\\toprule\n")
        for a, b in rowsx:
            f.write(f"{a} & {b} \\\\\n")
        f.write("\\bottomrule\n\\end{tabular}\n")


def cache_line(grab):
    """Per-core L1d/L2 and total L3 from lscpu's totals and instance counts."""
    def per(level):
        m = re.match(r"([\d.]+) (KiB|MiB) \((\d+) instances\)", grab(rf"^{level} cache:\s+(.*)$"))
        kib = float(m.group(1)) * (1024 if m.group(2) == "MiB" else 1) / int(m.group(3))
        return f"{kib:.0f}\\,KiB" if kib < 1024 else f"{kib / 1024:.2f}\\,MiB"
    l3 = re.match(r"([\d.]+) MiB", grab(r"^L3 cache:\s+(.*)$")).group(1)
    return f"L1d {per('L1d')}, L2 {per('L2')} per core; L3 {l3}\\,MiB total"


MACRO = {"F64_LOCK": "\\Flock", "F64_CAS": "\\Fcas", "F32_CAS": "\\Fthirtytwo",
         "FIX64": "\\Fix", "BF16_CAS": "\\Fbf"}


def format_table():
    size = {}
    for r in rows("scaling.csv"):
        size[r["series"]] = r["bytes_per_node"]
    spec = [
        ("F64_LOCK", "\\texttt{double}", "spinlock", "$2^{-53}$ relative"),
        ("F64_CAS", "\\texttt{double}", "CAS loop", "$2^{-53}$ relative"),
        ("F32_CAS", "\\texttt{float}", "CAS loop", "$2^{-24}$ relative"),
        ("FIX64", "\\texttt{int64}, $2^{20}$", "\\texttt{fetch\\_add}", "$2^{-21}$ absolute"),
        ("BF16_CAS", "\\texttt{uint16} (bf16)", "16-bit CAS", "$2^{-8}$ relative"),
    ]
    with open(OUT / "tab_formats.tex", "w") as f:
        f.write("% Generated by scripts/make_tex.py (node size from results/summary/scaling.csv)\n")
        f.write("\\begin{tabular}{@{}llllr@{}}\n\\toprule\n"
                "Format & Reward sum & Update & Rounding & Node \\\\\n\\midrule\n")
        for s, a, b, c in spec:
            f.write(f"{MACRO[s]} & {a} & {b} & {c} & "
                    f"{size[s]}\\,B \\\\\n")
        if (SUMMARY / "ext_scaling.csv").exists():
            pk = {r["series"]: r["bytes_per_node"] for r in rows("ext_scaling.csv")}["PACK64"]
            f.write("\\midrule\n\\Fpack & \\texttt{uint64}, fused & \\texttt{fetch\\_add} "
                    f"& exact & {pk}\\,B \\\\\n")
        f.write("\\bottomrule\n\\end{tabular}\n")


def match_table():
    name = {"random": "Random", "call": "Always-call", "rule": "Rule-based"}
    data = {}
    for r in rows("match.csv"):
        a, n = r["agent"].split(":")
        data[a, n, r["opponent"]] = (float(r["mbb_per_hand"]), float(r["ci95"]))
    agents = [("ismcts", "10000"), ("ismcts", "100000"), ("pimc", "10000"), ("pimc", "100000")]
    with open(OUT / "tab_match.tex", "w") as f:
        f.write("% Generated by scripts/make_tex.py from results/summary/match.csv\n")
        f.write("\\begin{tabular}{@{}lrrrr@{}}\n\\toprule\n"
                " & \\multicolumn{2}{c}{ISMCTS} & \\multicolumn{2}{c}{PIMC} \\\\\n"
                "\\cmidrule(lr){2-3}\\cmidrule(l){4-5}\n"
                "Opponent & $10^4$ & $10^5$ & $10^4$ & $10^5$ \\\\\n\\midrule\n")
        for o in ("random", "call", "rule"):
            cells = [f"${data[a, n, o][0]:+.0f} \\pm {data[a, n, o][1]:.0f}$" for a, n in agents]
            f.write(f"{name[o]} & " + " & ".join(cells) + " \\\\\n")
        f.write("\\bottomrule\n\\end{tabular}\n")


if __name__ == "__main__":
    main()
