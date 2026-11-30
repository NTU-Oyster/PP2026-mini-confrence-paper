#!/usr/bin/env python3
"""Workstation scaling (revision): speedup over the workstation's own sequential search,
1..72 threads, for m = 1 and m = 64. Threads 1..36 run on socket 0; 72 spans both sockets
(dashed line: socket boundary). Data: results/summary/ws_scaling.csv."""
import csv

from common import COLOR, MARK, NAME, SUMMARY, save, style

plt = style()
LINES = ["F64_LOCK", "F64_CAS", "FIX64", "PACK64", "PACK64_D4B64", "root"]
rows = list(csv.DictReader(open(SUMMARY / "ws_scaling.csv")))
ms = sorted({r["playouts"] for r in rows}, key=int)
ps_all = sorted({int(r["threads"]) for r in rows})

fig, axes = plt.subplots(1, len(ms), figsize=(7.0, 2.4), sharey=True, squeeze=False)
for ax, m in zip(axes[0], ms):
    ax.set_xscale("log", base=2)
    ax.set_yscale("log", base=2)
    ax.plot(ps_all, ps_all, color="#555555", lw=0.8, ls=":", label="Ideal")
    for s in LINES:
        r = {int(x["threads"]): x for x in rows if x["playouts"] == m and x["series"] == s}
        x = sorted(r)
        if not x:
            continue
        ax.plot(x, [float(r[p]["speedup_med"]) for p in x], color=COLOR[s], marker=MARK[s],
                label=NAME[s])
        ax.fill_between(x, [float(r[p]["speedup_q1"]) for p in x],
                        [float(r[p]["speedup_q3"]) for p in x], color=COLOR[s], alpha=0.12, lw=0)
    ax.axvline(51, color="#888888", lw=0.8, ls="--")  # between 36 and 72 on a log axis
    ax.text(52, 0.3, "2 sockets", fontsize=7, color="#555555")
    ax.set_xticks(ps_all, ps_all)
    ticks = [0.125, 0.25, 0.5, 1, 2, 4, 8, 16, 32, 64]
    ax.set_yticks(ticks, [f"{t:g}" for t in ticks])
    ax.set_ylim(0.2, 80)
    ax.set_xlabel("Threads (1-36: one socket, physical cores)")
    ax.set_title(f"m = {m} rollout{'s' if m != '1' else ''} per leaf")
axes[0][0].set_ylabel("Speedup over sequential")
h, l = axes[0][0].get_legend_handles_labels()
fig.legend(h, l, loc="outside upper center", ncol=7, frameon=False)
save(fig, "fig_ws")
