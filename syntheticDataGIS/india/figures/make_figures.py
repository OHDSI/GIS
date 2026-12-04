"""Talk figures for the India example. Usage: make_figures.py BOUNDARY_GEOJSON DATA_DIR OUT_DIR (run in docker: geopandas, matplotlib)."""
import sys, numpy as np, pandas as pd, geopandas as gpd, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patheffects as pe
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import FancyBboxPatch
GEO, DATA, OUT = sys.argv[1:4]
SURF, INK, INK2, MUTED, GRID, BASE = "#fcfcfb", "#0b0b0b", "#52514e", "#898781", "#e1e0d9", "#c3c2b7"
BLUE, ORANGE = "#2a78d6", "#eb6834"
SEQ = LinearSegmentedColormap.from_list("blue", ["#cde2fb", "#9ec5f4", "#6da7ec", "#3987e5", "#256abf", "#184f95", "#0d366b"])
plt.rcParams.update({"font.family": "DejaVu Sans", "figure.facecolor": SURF, "axes.facecolor": SURF, "savefig.facecolor": SURF,
                     "text.color": INK, "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2})

ex = pd.read_csv(f"{DATA}/exposure_district_month_south.csv")
g = gpd.read_file(GEO); g = g[g.shapeID.isin(ex.shapeID)].copy()
g["geometry"] = g.geometry.simplify(0.01)
states = gpd.read_file(GEO.replace("ADM2", "ADM1")) if False else None

CAPS = [("Chennai", 80.27, 13.08, 6, 5), ("Bengaluru", 77.59, 12.97, -6, 6), ("Thiruvananthapuram", 76.94, 8.52, 6, -9),
        ("Hyderabad", 78.49, 17.39, -6, 6), ("Amaravati", 80.52, 16.51, 6, -9), ("Puducherry", 79.81, 11.94, 6, -9)]
def caps(ax):
    for n, x, y, dx, dy in CAPS:
        ax.plot(x, y, marker="*" if n == "Chennai" else "o", ms=13 if n == "Chennai" else 6, color=ORANGE if n == "Chennai" else INK, mec=SURF, mew=1, zorder=5)
        ax.annotate(n, (x, y), xytext=(dx, dy), textcoords="offset points", ha="left" if dx > 0 else "right", fontsize=8, color=INK, zorder=6,
                    path_effects=[pe.withStroke(linewidth=2.5, foreground=SURF)])

# ---- maps: mean PM2.5, and days per year at or above 40 C (fixed threshold)
per = ex.groupby("shapeID").agg(pm25=("pm25", "mean"), d40=("hot_days_40", "sum"), tmax_amj=("tmax_mean", "mean")).reset_index()
per["d40"] = per.d40 / 6.0
m = g.merge(per, on="shapeID")
fig, axs = plt.subplots(1, 2, figsize=(11, 6.2))
for ax, col, title, lab in ((axs[0], "pm25", "Mean PM2.5, 2018-2023", "ug/m3 (monthly means averaged over 6 years)"),
                            (axs[1], "d40", "Days per year at 40 C or above", "days per year (daily maximum, mean of 2018-2023)")):
    m.plot(column=col, cmap=SEQ, ax=ax, edgecolor=SURF, linewidth=0.3, legend=True,
           legend_kwds={"shrink": 0.6, "label": lab, "orientation": "horizontal", "pad": 0.02, "aspect": 30})
    caps(ax); ax.set_title(title, loc="left", fontsize=13, fontweight="bold", color=INK); ax.set_axis_off()
fig.text(0.01, 0.005, "129 southern districts (geoBoundaries ADM2). PM2.5: ACAG V6.GL.03. Temperature: ERA5-Land. Daily maximum = max of 05-12 UTC hours.\nCapital locations approximate. Chennai (star) is the venue.", fontsize=8, color=MUTED)
fig.tight_layout(rect=(0, 0.05, 1, 1)); fig.savefig(f"{OUT}/maps_exposure.png", dpi=200); plt.close(fig)

# ---- season: monthly regional means (PM2.5 and hot days per district-month), one axis each
mm = ex.groupby("month").agg(pm25=("pm25", "mean"), hot=("hot_days_p95", "mean")).reset_index()
fig, axs = plt.subplots(1, 2, figsize=(11, 3.4), sharex=True)
names = "J F M A M J J A S O N D".split()
for ax, col, title, unit in ((axs[0], "pm25", "PM2.5 peaks in winter", "ug/m3"), (axs[1], "hot", "Hot days peak before the monsoon", "days per month (above own 95th pct.)")):
    ax.bar(mm.month, mm[col], color=BLUE, width=0.7)
    ax.set_xticks(range(1, 13)); ax.set_xticklabels(names); ax.set_title(title, loc="left", fontsize=12, fontweight="bold")
    ax.set_ylabel(unit, fontsize=9); ax.grid(axis="y", color=GRID, lw=0.8); ax.set_axisbelow(True)
    for s in ("top", "right", "left"): ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(BASE); ax.tick_params(length=0)
fig.tight_layout(); fig.savefig(f"{OUT}/seasonality.png", dpi=200); plt.close(fig)

# ---- forest plot: truth vs estimate
E = pd.read_csv(f"{OUT}/../out/estimates.csv")
rows = {"PM2.5": ["COPD exacerbation", "Asthma exacerbation", "Heat illness", "Acute kidney injury", "Appendicitis (negative control)"],
        "hot": ["Heat illness", "Acute kidney injury", "COPD exacerbation", "Asthma exacerbation", "Appendicitis (negative control)"]}
fig, axs = plt.subplots(1, 2, figsize=(11, 4.4), sharey=False)
for ax, key, expo, ttl in ((axs[0], "PM2.5", "OR per 10 ug/m3 PM2.5", "Odds ratio per 10 ug/m3 PM2.5"), (axs[1], "hot", "OR per hot day", "Odds ratio per hot day")):
    outs = rows[key][::-1]
    for i, o in enumerate(outs):
        a = E[(E.outcome == o) & (E.exposure == expo) & (E.model == "adjusted")].iloc[0]
        c = E[(E.outcome == o) & (E.exposure == expo) & (E.model == "crude")].iloc[0]
        ax.plot([c.lo95, c.hi95], [i + 0.18] * 2, color=MUTED, lw=1.5, solid_capstyle="round")
        ax.plot(c.est_or, i + 0.18, "o", mfc=SURF, mec=MUTED, ms=7, mew=1.5)
        ax.plot([a.lo95, a.hi95], [i - 0.12] * 2, color=BLUE, lw=2, solid_capstyle="round")
        ax.plot(a.est_or, i - 0.12, "o", color=BLUE, ms=8, mec=SURF, mew=1.5)
        ax.plot([a.true_or] * 2, [i - 0.4, i + 0.4], color=ORANGE, lw=2.5)
    ax.axvline(1, color=BASE, lw=1, zorder=0)
    ax.set_yticks(range(len(outs))); ax.set_yticklabels([o.replace(" (negative control)", "\n(negative control)") for o in outs], fontsize=9)
    ax.set_title(ttl, loc="left", fontsize=12, fontweight="bold"); ax.set_xscale("log")
    lo = min(E[E.exposure == expo].lo95.min(), 0.95) * 0.99; hi = max(E[E.exposure == expo].hi95.max(), 1.0) * 1.01
    ax.set_xlim(lo, hi)
    ticks = [t for t in ([0.95, 1, 1.05, 1.1, 1.15, 1.2] if key == "hot" else [0.9, 1, 1.1, 1.2, 1.3, 1.4]) if lo <= t <= hi]
    ax.set_xticks(ticks); ax.set_xticklabels([f"{t:g}" for t in ticks]); ax.minorticks_off()
    ax.grid(axis="x", color=GRID, lw=0.8); ax.set_axisbelow(True)
    for s in ("top", "right", "left"): ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(BASE); ax.tick_params(axis="y", length=0)
from matplotlib.lines import Line2D
fig.legend(handles=[Line2D([], [], color=ORANGE, lw=2.5, label="true effect (answer key)"),
                    Line2D([], [], color=BLUE, marker="o", lw=2, label="adjusted estimate, 95% CI"),
                    Line2D([], [], color=MUTED, marker="o", mfc=SURF, lw=1.5, label="crude estimate, 95% CI")],
           loc="lower center", ncol=3, frameon=False, fontsize=9, labelcolor=INK2)
fig.tight_layout(rect=(0, 0.07, 1, 1)); fig.savefig(f"{OUT}/forest_plot.png", dpi=200); plt.close(fig)

# ---- pipeline diagram
fig, ax = plt.subplots(figsize=(11, 3.6)); ax.set_xlim(0, 11); ax.set_ylim(0, 3.6); ax.axis("off")
def box(x, y, w, h, title, sub, fc=SURF, ec=BASE, tc=INK):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.08", fc=fc, ec=ec, lw=1.5))
    ax.text(x + w / 2, y + h * 0.64, title, ha="center", va="center", fontsize=10, fontweight="bold", color=tc)
    ax.text(x + w / 2, y + h * 0.26, sub, ha="center", va="center", fontsize=8, color=INK2)
def arrow(x1, y1, x2, y2): ax.annotate("", xy=(x2, y2), xytext=(x1, y1), arrowprops=dict(arrowstyle="-|>", color=INK2, lw=1.5))
box(0.1, 2.3, 2.3, 1.0, "Real exposure", "ACAG PM2.5, ERA5-Land\nheat, WorldPop", ec=BLUE)
box(0.1, 0.3, 2.3, 1.0, "Real districts", "geoBoundaries ADM2\n129 southern districts", ec=BLUE)
box(3.1, 1.3, 2.3, 1.0, "gaiaCatalog entries", "district polygons +\nmonthly district series", ec=BLUE)
box(5.9, 1.3, 2.2, 1.0, "gaiaDB join", "person location x month\n-> external_exposure", ec=BLUE)
box(8.6, 2.3, 2.3, 1.0, "OMOP CDM + extension", "50,000 synthetic persons\nlocation_history, outcomes", ec=ORANGE)
box(8.6, 0.3, 2.3, 1.0, "Effect estimation", "known truth, negative\ncontrol, confounding", ec=ORANGE)
arrow(2.4, 2.8, 3.1, 2.0); arrow(2.4, 0.8, 3.1, 1.6); arrow(5.4, 1.8, 5.9, 1.8); arrow(8.1, 2.0, 8.6, 2.7); arrow(9.75, 2.3, 9.75, 1.3)
ax.text(0.1, 3.5, "Blue: real data and tools.  Orange: synthetic persons and outcomes.", fontsize=9, color=INK2, va="top")
fig.tight_layout(); fig.savefig(f"{OUT}/pipeline.png", dpi=200); plt.close(fig)
print("figures written")
