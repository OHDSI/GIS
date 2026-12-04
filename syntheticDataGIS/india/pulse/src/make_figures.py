"""Figures for the Place-and-Pulse slides. Usage: make_figures.py OUT_DIR"""
import sys, numpy as np, pandas as pd, wfdb, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
from common import *
from extract_features import analyze
OUTD = sys.argv[1]
SURF, INK, INK2, MUTED, GRID, BASE, BLUE, ORANGE = "#fcfcfb", "#0b0b0b", "#52514e", "#898781", "#e1e0d9", "#c3c2b7", "#2a78d6", "#eb6834"
plt.rcParams.update({"font.family": "DejaVu Sans", "figure.facecolor": SURF, "axes.facecolor": SURF, "savefig.facecolor": SURF, "text.color": INK,
                     "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2})
def clean_axes(ax, left=True):
    for s in ("top", "right") + (() if left else ("left",)): ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(BASE); ax.spines["left"].set_color(BASE); ax.tick_params(length=0)

# ---- 1. same person, cool vs hot season
T = pd.read_csv(KEY / "records_truth.csv")
pairs = []
for pid, g in T[~T.noisy].groupby("person_id"):
    if len(g) == 2 and set(g.period) == {"hot season", "cool season"}:
        h, c = g[g.period == "hot season"].iloc[0], g[g.period == "cool season"].iloc[0]
        pairs.append((h.hot_days_month - c.hot_days_month, h, c))
_, h, c = min(pairs, key=lambda t: abs(t[0] - 12))
fig, axs = plt.subplots(2, 1, figsize=(11, 4.6), sharex=True)
for ax, r, ttl in ((axs[0], c, "Cool season"), (axs[1], h, "Hot season")):
    rec = wfdb.rdrecord(str(WFDB / r.accession)); x = rec.p_signal[:, 0]; f = analyze(x)
    t0 = 60; sl = slice(t0 * FS, (t0 + 15) * FS); tt = np.arange(len(x))[sl] / FS - t0
    ax.plot(tt, x[sl], color=BLUE, lw=1.1)
    pk = f["r_peak_s"]; pk = pk[(pk >= t0) & (pk < t0 + 15)] - t0
    ax.plot(pk, np.interp(pk, tt, x[sl]), "o", color=ORANGE, ms=5, mec=SURF)
    ax.set_ylabel("mV"); clean_axes(ax); ax.set_ylim(-0.7, 1.7)
    ax.set_title(f"{ttl}: {int(r.hot_days_month)} hot days in the month   |   heart rate {f['hr_bpm']:.0f} bpm, RMSSD {f['rmssd_ms']:.0f} ms (5-minute recording, 15 s shown)",
                 loc="left", fontsize=10.5, fontweight="bold")
axs[1].set_xlabel("seconds")
fig.text(0.01, 0.01, f"Synthetic wearable ECG, one person ({c.accession}, {h.accession}). Orange dots: detected R peaks.", fontsize=8, color=MUTED)
fig.tight_layout(rect=(0, 0.03, 1, 1)); fig.savefig(f"{OUTD}/pulse_signals.png", dpi=200); plt.close(fig)

# ---- 2. estimates
E = pd.read_csv(DATA / "estimates.csv")
fig, axs = plt.subplots(1, 2, figsize=(11, 3.9))
panels = [("Heart rate (bpm)", "Heart rate: change in bpm", "per hot day", "per 10 ug/m3 PM2.5"), ("RMSSD (% change)", "RMSSD: percent change", "per hot day", "per 10 ug/m3 PM2.5")]
rows = [("per hot day", "crude", "Heat, crude"), ("per hot day", "within person", "Heat, within person"),
        ("per 10 ug/m3 PM2.5", "crude", "PM2.5, crude"), ("per 10 ug/m3 PM2.5", "adjusted for heat", "PM2.5, adjusted for heat")]
for ax, (oc, ttl, *_ ) in zip(axs, panels):
    for i, (ex, md, lab) in enumerate(rows[::-1]):
        r = E[(E.outcome == oc) & (E.exposure == ex) & (E.model == md)].iloc[0]
        ax.plot([r.lo95, r.hi95], [i, i], color=BLUE, lw=2.2, solid_capstyle="round"); ax.plot(r.estimate, i, "o", color=BLUE, ms=8, mec=SURF, mew=1.5)
        ax.plot([r.truth] * 2, [i - 0.3, i + 0.3], color=ORANGE, lw=2.5)
    ax.axvline(0, color=BASE, lw=1, zorder=0); ax.set_yticks(range(4)); ax.set_yticklabels([r[2] for r in rows[::-1]], fontsize=9)
    ax.set_title(ttl, loc="left", fontsize=12, fontweight="bold"); ax.grid(axis="x", color=GRID, lw=0.8); ax.set_axisbelow(True); clean_axes(ax, left=False)
from matplotlib.lines import Line2D
fig.legend(handles=[Line2D([], [], color=ORANGE, lw=2.5, label="true effect (answer key)"), Line2D([], [], color=BLUE, marker="o", lw=2, label="estimate, 95% CI")],
           loc="lower center", ncol=2, frameon=False, fontsize=9, labelcolor=INK2)
fig.tight_layout(rect=(0, 0.08, 1, 1)); fig.savefig(f"{OUTD}/pulse_estimates.png", dpi=200); plt.close(fig)

# ---- 3. Place and Pulse diagram
fig, ax = plt.subplots(figsize=(11, 4.2)); ax.set_xlim(0, 11); ax.set_ylim(0, 4.2); ax.axis("off")
def box(x, y, w, h, title, sub, ec):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.08", fc=SURF, ec=ec, lw=1.5))
    ax.text(x + w / 2, y + h * 0.65, title, ha="center", va="center", fontsize=10, fontweight="bold"); ax.text(x + w / 2, y + h * 0.27, sub, ha="center", va="center", fontsize=8, color=INK2)
def arrow(a, b, c, d): ax.annotate("", xy=(c, d), xytext=(a, b), arrowprops=dict(arrowstyle="-|>", color=INK2, lw=1.5))
ax.text(0.1, 4.05, "PLACE (GIS extension)", fontsize=10, fontweight="bold", color=BLUE); ax.text(0.1, 1.95, "PULSE (Waveform extension)", fontsize=10, fontweight="bold", color=BLUE)
box(0.1, 2.75, 2.4, 1.0, "District + monthly exposure", "geoBoundaries, ACAG PM2.5,\nERA5-Land hot days", BLUE); box(3.1, 2.75, 2.4, 1.0, "gaiaDB join", "person location x month\n-> external_exposure", BLUE)
box(0.1, 0.55, 2.4, 1.0, "Wearable ECG (WFDB)", "5 min, lead II, 600 recordings", BLUE); box(3.1, 0.55, 2.4, 1.0, "Waveform extension", "occurrence, registry,\nchannel metadata", BLUE)
box(6.0, 0.55, 2.0, 1.0, "waveform_feature", "HR, SDNN, RMSSD with\nalgorithm + quality flag", BLUE)
box(8.5, 1.65, 2.4, 1.0, "One analytic table", "person_id + recording date\nlinks heat to heart rhythm", ORANGE)
arrow(2.5, 3.25, 3.1, 3.25); arrow(2.5, 1.05, 3.1, 1.05); arrow(5.5, 1.05, 6.0, 1.05); arrow(5.5, 3.25, 8.8, 2.65); arrow(8.0, 1.05, 8.8, 1.7)
ax.text(8.5, 3.05, "known truth:\n+0.6 bpm and -3% RMSSD\nper hot day", fontsize=8.5, color=INK2, va="bottom"); 
fig.tight_layout(); fig.savefig(f"{OUTD}/place_and_pulse.png", dpi=200); plt.close(fig)

# ---- 4. vocabulary gaps
G = pd.read_csv(INDIA / "vocabulary_gaps.csv")
fig, ax = plt.subplots(figsize=(11, 6.2)); ax.axis("off"); ax.set_xlim(0, 11); ax.set_ylim(0, 6.2)
ax.text(0.05, 5.95, "Where the vocabulary stops: placeholders we had to use", fontsize=13, fontweight="bold", va="center")
y = 5.45; xs = [0.05, 1.0, 4.3, 7.9]
for x, hdr in zip(xs, ["Extension", "What the example needed", "Placeholder used today", "Next step"]): ax.text(x, y, hdr, fontsize=9, fontweight="bold", color=INK2)
ax.plot([0.05, 10.95], [y - 0.14, y - 0.14], color=BASE, lw=1)
for k, r in G.iterrows():
    y -= 0.42
    ax.text(xs[0], y, r.extension, fontsize=8.5, color=BLUE, fontweight="bold"); ax.text(xs[1], y, r.needed, fontsize=8.5)
    ax.text(xs[2], y, r.placeholder, fontsize=8.5, color=INK2); ax.text(xs[3], y, r.next_step, fontsize=8.5, color=INK2)
y = 0.55
steps = ["Harvest variables\nfrom the inventory", "Diff against\nthe vocabulary", "Draft concepts\n(LLM-assisted)", "Human review", "Build and release\n(CustomVocabularyBuilder)"]
for i, s in enumerate(steps):
    x = 0.05 + i * 2.17
    ax.add_patch(FancyBboxPatch((x, y - 0.28), 1.95, 0.7, boxstyle="round,pad=0.02,rounding_size=0.06", fc=SURF, ec=ORANGE if i == 3 else BLUE, lw=1.5))
    ax.text(x + 0.975, y + 0.07, s, ha="center", va="center", fontsize=8.5)
    if i < 4: ax.annotate("", xy=(x + 2.15, y + 0.07), xytext=(x + 1.97, y + 0.07), arrowprops=dict(arrowstyle="-|>", color=INK2, lw=1.3))
fig.tight_layout(); fig.savefig(f"{OUTD}/vocabulary_gaps.png", dpi=200); plt.close(fig)
print("pulse figures written")
