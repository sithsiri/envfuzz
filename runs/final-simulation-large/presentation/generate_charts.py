from __future__ import annotations

import csv
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.ticker import FormatStrFormatter

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(__file__).resolve().parent
CSV_PATH = ROOT / "results.csv"
LAYOUTS = ["apartment", "corridor", "open_room"]
METHODS = ["uniform", "stratified", "coverage"]
COLORS = {"uniform": "#277DA1", "stratified": "#F8961E", "coverage": "#7B6DCC"}
LAYOUT_LABELS = {"apartment": "Apartment", "corridor": "Corridor", "open_room": "Open room"}

with CSV_PATH.open(newline="", encoding="utf-8") as stream:
    rows = list(csv.DictReader(stream))


def number(row: dict, name: str) -> float | None:
    try:
        value = float(row[name])
    except (KeyError, TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


def wilson(successes: int, total: int, z: float = 1.959963984540054) -> tuple[float, float]:
    if not total:
        return (float("nan"), float("nan"))
    p = successes / total
    denom = 1 + z * z / total
    center = (p + z * z / (2 * total)) / denom
    half = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denom
    return center - half, center + half


def summarize(group: list[dict]) -> dict:
    total = len(group)
    completed = sum(r["status"] == "completed" for r in group)
    low, high = wilson(completed, total)
    return {"n": total, "completed": completed, "failures": total - completed,
            "completion_rate": completed / total if total else float("nan"),
            "wilson_95_low": low, "wilson_95_high": high}

# Machine-readable summaries for slide notes and follow-up analysis.
summary_rows = []
for group_name, key_fn, key_order in [
    ("room_method", lambda r: (r["layout"], r["method"]), [(l, m) for l in LAYOUTS for m in METHODS]),
    ("clutter_count", lambda r: (r["challenge_clutter_count"],), [(str(n),) for n in (2, 4, 6)]),
    ("room", lambda r: (r["layout"],), [(l,) for l in LAYOUTS]),
    ("method", lambda r: (r["method"],), [(m,) for m in METHODS]),
]:
    groups = defaultdict(list)
    for row in rows:
        groups[key_fn(row)].append(row)
    for key in key_order:
        group = groups.get(key, [])
        item = {"group": group_name, "category": " / ".join(key), **summarize(group)}
        for metric in ("path_to_straightline_ratio", "position_rmse_m", "wall_duration_s", "real_time_factor"):
            vals = [number(r, metric) for r in group if number(r, metric) is not None]
            vals.sort()
            item[f"{metric}_n"] = len(vals)
            item[f"{metric}_median"] = float(np.median(vals)) if vals else ""
            item[f"{metric}_q25"] = float(np.percentile(vals, 25)) if vals else ""
            item[f"{metric}_q75"] = float(np.percentile(vals, 75)) if vals else ""
        summary_rows.append(item)

with (OUT / "summary.csv").open("w", newline="", encoding="utf-8") as stream:
    writer = csv.DictWriter(stream, fieldnames=list(summary_rows[0]))
    writer.writeheader()
    writer.writerows(summary_rows)

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 12,
    "axes.titlesize": 17,
    "axes.labelsize": 12,
    "xtick.labelsize": 11,
    "ytick.labelsize": 11,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "axes.edgecolor": "#667085",
    "axes.labelcolor": "#1D2939",
    "text.color": "#101828",
    "xtick.color": "#344054",
    "ytick.color": "#344054",
    "grid.color": "#EAECF0",
    "savefig.facecolor": "white",
})

# 1. Completion by room and sampling strategy, with Wilson 95% intervals.
fig, ax = plt.subplots(figsize=(11.5, 6.6), constrained_layout=True)
groups = defaultdict(list)
for row in rows:
    groups[(row["layout"], row["method"])].append(row)
x = np.arange(len(LAYOUTS))
width = 0.23
for j, method in enumerate(METHODS):
    values, lower, upper, labels = [], [], [], []
    for layout in LAYOUTS:
        stat = summarize(groups[(layout, method)])
        values.append(100 * stat["completion_rate"])
        lower.append(100 * (stat["completion_rate"] - stat["wilson_95_low"]))
        upper.append(100 * (stat["wilson_95_high"] - stat["completion_rate"]))
        labels.append(f"{stat['completed']}/{stat['n']}")
    xpos = x + (j - 1) * width
    ax.errorbar(xpos, values, yerr=[lower, upper], fmt="o", ms=7, color=COLORS[method],
                ecolor="#344054", capsize=3, lw=1.3, label=method.title(), zorder=4)
    for xp, val, label in zip(xpos, values, labels):
        ax.annotate(label, (xp, val), xytext=(0, 8), textcoords="offset points", ha="center", va="bottom", fontsize=9, color="#344054")
ax.set_title("Campaign completion stayed high across room layouts", loc="left", pad=15, weight="bold")
ax.text(0, 1.015, "Completed episodes / total; whiskers show 95% Wilson intervals", transform=ax.transAxes, color="#667085", fontsize=10)
ax.set_ylabel("Completed episodes (%)")
ax.set_xticks(x, [LAYOUT_LABELS[l] for l in LAYOUTS])
ax.set_ylim(94, 101.2)
ax.set_yticks([94, 96, 98, 100])
ax.grid(axis="y", zorder=0)
ax.spines[["top", "right"]].set_visible(False)
ax.legend(frameon=False, ncol=3, loc="lower left")
fig.savefig(OUT / "completion-by-room-method.png", dpi=300, bbox_inches="tight")
fig.savefig(OUT / "completion-by-room-method.pdf", bbox_inches="tight")
plt.close(fig)

# 2. Completion across the generated clutter-count strata.
fig, ax = plt.subplots(figsize=(9.5, 5.8), constrained_layout=True)
clutter_groups = defaultdict(list)
for row in rows:
    clutter_groups[row["challenge_clutter_count"]].append(row)
clutter_values = ["2", "4", "6"]
summary = [summarize(clutter_groups[v]) for v in clutter_values]
ys = [100 * s["completion_rate"] for s in summary]
low = [100 * (s["completion_rate"] - s["wilson_95_low"]) for s in summary]
high = [100 * (s["wilson_95_high"] - s["completion_rate"]) for s in summary]
xx = np.arange(len(clutter_values))
ax.errorbar(xx, ys, yerr=[low, high], fmt="o", ms=9, color="#277DA1",
            ecolor="#344054", capsize=4, lw=1.4, zorder=4)
for xp, val, stat, clutter in zip(xx, ys, summary, clutter_values):
    ax.annotate(f"{stat['completed']}/{stat['n']} completed", (xp, val), xytext=(0, 10), textcoords="offset points", ha="center", fontsize=10, color="#344054")
ax.set_title("No clear completion drop across clutter-count bins", loc="left", pad=15, weight="bold")
ax.text(0, 1.015, "Generated scenarios use 2, 4, or 6 clutter objects; 95% Wilson intervals", transform=ax.transAxes, color="#667085", fontsize=10)
ax.set_ylabel("Completed episodes (%)")
ax.set_xlabel("Clutter objects in generated scenario")
ax.set_xticks(xx, clutter_values)
ax.set_ylim(97, 100.7)
ax.set_yticks([97, 98, 99, 100])
ax.grid(axis="y", zorder=0)
ax.spines[["top", "right"]].set_visible(False)
fig.savefig(OUT / "completion-by-clutter-count.png", dpi=300, bbox_inches="tight")
fig.savefig(OUT / "completion-by-clutter-count.pdf", bbox_inches="tight")
plt.close(fig)

# 3. Localization and runtime distributions by room; show median and IQR.
fig, axes = plt.subplots(1, 2, figsize=(12, 5.8), constrained_layout=True)
metric_specs = [
    ("position_rmse_m", "Position RMSE", "m", "#7B6DCC"),
    ("wall_duration_s", "Episode wall time", "s", "#F8961E"),
]
for ax, (metric, title, unit, color) in zip(axes, metric_specs):
    data = []
    for layout in LAYOUTS:
        values = [number(r, metric) for r in rows if r["layout"] == layout and r["status"] == "completed"]
        data.append([v for v in values if v is not None])
    bp = ax.boxplot(data, labels=[LAYOUT_LABELS[l] for l in LAYOUTS], showfliers=False,
                    patch_artist=True, widths=0.55, medianprops={"color": "#101828", "linewidth": 2},
                    whiskerprops={"color": "#667085"}, capprops={"color": "#667085"})
    for box in bp["boxes"]:
        box.set_facecolor(color)
        box.set_alpha(0.76)
        box.set_linewidth(0.8)
        box.set_edgecolor("#475467")
    ax.set_title(title, loc="left", weight="bold", pad=12)
    ax.set_ylabel(unit)
    ax.grid(axis="y", zorder=0)
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(axis="x", labelrotation=0)
fig.suptitle("Corridor position error was higher; wall time was similar", x=0.01, ha="left", fontsize=17, weight="bold")
fig.text(0.01, 0.94, "Completed episodes only; boxes show median and interquartile range", color="#667085", fontsize=10)
fig.savefig(OUT / "behavior-metrics-by-room.png", dpi=300, bbox_inches="tight")
fig.savefig(OUT / "behavior-metrics-by-room.pdf", bbox_inches="tight")
plt.close(fig)

# Mission wall time excludes the campaign's simulator startup/teardown overhead.
# For the scatter plot, distinguish the three generated route-distance bins.
completed = [r for r in rows if r["status"] == "completed" and number(r, "mission_wall_duration_s") is not None]
distance_labels = {"0": "2.5 m route", "1": "4 m route", "2": "6 m route"}
distance_colors = {"0": "#277DA1", "1": "#F8961E", "2": "#7B6DCC"}
rng = np.random.default_rng(42)
fig, ax = plt.subplots(figsize=(10.5, 6.2), constrained_layout=True)
for distance_bin in ("0", "1", "2"):
    group = [r for r in completed if r["challenge_goal_distance_bin"] == distance_bin]
    x_values, y_values = [], []
    for clutter in (2, 4, 6):
        values = [number(r, "mission_wall_duration_s") for r in group
                  if number(r, "challenge_clutter_count") == clutter]
        values = [v for v in values if v is not None]
        x_values.append(clutter)
        y_values.append(float(np.mean(values)))
    points = [r for r in group if number(r, "challenge_clutter_count") is not None]
    jitter = rng.uniform(-0.13, 0.13, len(points))
    ax.scatter([number(r, "challenge_clutter_count") + j for r, j in zip(points, jitter)],
               [number(r, "mission_wall_duration_s") for r in points],
               s=15, alpha=0.16, color=distance_colors[distance_bin], linewidths=0,
               label=distance_labels[distance_bin], zorder=2)
    ax.plot(x_values, y_values, marker="o", markersize=6, lw=2,
            color=distance_colors[distance_bin], zorder=4)
ax.set_title("Mission time rises with clutter within route-distance groups", loc="left", pad=15, weight="bold")
ax.text(0, 1.015, "Completed episodes only; points are individual runs, lines connect group means", transform=ax.transAxes, color="#667085", fontsize=10)
ax.set_xlabel("Clutter objects")
ax.set_ylabel("Mission completion time (s; log scale)")
ax.set_xticks([2, 4, 6])
ax.set_yscale("log")
ax.set_ylim(4.5, 40)
ax.set_yticks([5, 7, 10, 15, 20, 30, 40])
ax.yaxis.set_major_formatter(FormatStrFormatter("%.0f"))
ax.grid(axis="y", zorder=0)
ax.spines[["top", "right"]].set_visible(False)
ax.legend(frameon=False, ncol=3, loc="upper left")
fig.savefig(OUT / "completion-time-scatter.png", dpi=300, bbox_inches="tight")
fig.savefig(OUT / "completion-time-scatter.pdf", bbox_inches="tight")
plt.close(fig)

# Use the historical 5-run empty control at the same 4 m route length as a
# reference. The denominator is the mean control mission wall duration.
control_root = ROOT.parent / "archive" / "keepout-pilot-repeats-20261111"
control_times = []
for metric_path in sorted(control_root.glob("control-*/metrics.json")):
    metrics = json.loads(metric_path.read_text(encoding="utf-8"))
    value = metrics.get("mission_wall_duration_s")
    if isinstance(value, (int, float)) and math.isfinite(value):
        control_times.append(float(value))
if not control_times:
    raise ValueError(f"No empty-room control mission times found under {control_root}")
control_mean = float(np.mean(control_times))
four_meter = [r for r in completed if r["challenge_goal_distance_bin"] == "1"]
ratio_groups = {clutter: [number(r, "mission_wall_duration_s")
                          for r in four_meter
                          if number(r, "challenge_clutter_count") == clutter]
                for clutter in (2, 4, 6)}
ratio_summary = []
boot_rng = np.random.default_rng(2026)
fig, ax = plt.subplots(figsize=(9, 5.2))
fig.suptitle("4 m missions took longer than the empty-room reference", x=0.14, y=0.975,
             ha="left", fontsize=15, weight="bold")
fig.text(0.14, 0.91,
         "4 m route only; ratio = mission time ÷ 9.03 s mean of 5 empty controls.\n"
         "Controls used AMCL; campaign used SLAM Toolbox. Whiskers: bootstrap 95% intervals.",
         color="#667085", fontsize=8.5, va="top")
fig.subplots_adjust(left=0.16, right=0.98, bottom=0.16, top=0.80)
for index, clutter in enumerate((2, 4, 6)):
    raw_values = np.asarray(ratio_groups[clutter], dtype=float)
    values = raw_values / control_mean
    jitter = rng.uniform(-0.16, 0.16, len(values))
    ax.scatter(np.full(len(values), index) + jitter, values, s=9, alpha=0.12,
               color="#277DA1", linewidths=0, zorder=2)
    mean_ratio = float(np.mean(values))
    boot = np.empty(3000)
    for b in range(len(boot)):
        sampled_values = boot_rng.choice(raw_values, size=len(raw_values), replace=True)
        sampled_control = boot_rng.choice(control_times, size=len(control_times), replace=True)
        boot[b] = float(np.mean(sampled_values)) / float(np.mean(sampled_control))
    low, high = np.percentile(boot, [2.5, 97.5])
    ax.errorbar(index, mean_ratio, yerr=[[mean_ratio - low], [high - mean_ratio]],
                fmt="D", ms=7, color="#F8961E", ecolor="#344054", capsize=4,
                lw=1.4, zorder=5)
    ax.annotate(f"{mean_ratio:.2f}×  (n={len(values)})", (index, mean_ratio),
                xytext=(0, 10), textcoords="offset points", ha="center", fontsize=9,
                color="#344054")
    ratio_summary.append({"clutter_objects": clutter, "n_completed_4m": len(values),
                          "mean_time_ratio": mean_ratio, "bootstrap_95_low": float(low),
                          "bootstrap_95_high": float(high), "empty_control_mean_s": control_mean,
                          "empty_control_n": len(control_times)})
ax.axhline(1.0, color="#667085", lw=1.2, linestyle=(0, (4, 3)), zorder=1)
ax.text(0.02, 0.97, "Empty-room reference = 1.00×", transform=ax.transAxes,
        ha="left", va="top", color="#667085", fontsize=10)
ax.set_xlabel("Clutter objects in the generated scenario")
ax.set_ylabel("Completion-time ratio (× empty-room reference; log scale)")
ax.set_xticks(range(3), ["2", "4", "6"])
ax.set_yscale("log")
ax.set_ylim(0.95, 2.85)
ax.set_yticks([1.0, 1.1, 1.25, 1.5, 2.0, 2.5])
ax.yaxis.set_major_formatter(FormatStrFormatter("%.2f"))
ax.grid(axis="y", zorder=0)
ax.spines[["top", "right"]].set_visible(False)
fig.savefig(OUT / "completion-time-ratio-by-clutter.png", dpi=300, bbox_inches="tight")
fig.savefig(OUT / "completion-time-ratio-by-clutter.pdf", bbox_inches="tight")
plt.close(fig)
with (OUT / "completion-time-ratio.csv").open("w", newline="", encoding="utf-8") as stream:
    writer = csv.DictWriter(stream, fieldnames=list(ratio_summary[0]))
    writer.writeheader()
    writer.writerows(ratio_summary)

# OLS: mission time explained by clutter count, route length, layout, and sampler.
def adjusted_clutter_slope(group: list[dict]) -> tuple[float, float, float]:
    y = np.asarray([number(r, "mission_wall_duration_s") for r in group], dtype=float)
    columns = [np.ones(len(group)),
               np.asarray([number(r, "challenge_clutter_count") for r in group], dtype=float),
               np.asarray([number(r, "scenario_route_straightline_m") for r in group], dtype=float)]
    for column in ("layout", "method"):
        levels = sorted({r[column] for r in group})
        columns.extend(np.asarray([r[column] == level for r in group], dtype=float)
                       for level in levels[1:])
    design = np.column_stack(columns)
    coefficients = np.linalg.lstsq(design, y, rcond=None)[0]
    residuals = y - design @ coefficients
    dof = len(y) - design.shape[1]
    variance = float(residuals @ residuals) / dof
    covariance = variance * np.linalg.inv(design.T @ design)
    standard_error = math.sqrt(float(covariance[1, 1]))
    return float(coefficients[1]), standard_error, float(len(y))

all_slope, all_se, all_n = adjusted_clutter_slope(completed)
four_slope, four_se, four_n = adjusted_clutter_slope(four_meter)

# Report exact counts and context for presentation notes.
status_counts = Counter(r["status"] for r in rows)
class_counts = Counter(r["classification"] for r in rows)
reason_counts = Counter(r["reason"] for r in rows if r["reason"])
all_stat = summarize(rows)
room_stats = {layout: summarize([r for r in rows if r["layout"] == layout]) for layout in LAYOUTS}
method_stats = {method: summarize([r for r in rows if r["method"] == method]) for method in METHODS}
clutter_stats = {c: summarize(clutter_groups[c]) for c in clutter_values}

pilot = ROOT.parent / "pilot-20261130" / "results.csv"
pilot_note = "No clutter-free pilot results file was found."
if pilot.exists():
    with pilot.open(newline="", encoding="utf-8") as stream:
        pilot_rows = list(csv.DictReader(stream))
    pilot_counts = Counter(r.get("challenge_clutter_count", "") for r in pilot_rows)
    pilot_note = (f"The separate pilot has {len(pilot_rows)} row(s) and challenge clutter_count "
                  f"distribution {dict(pilot_counts)}; it is not a zero-clutter control.")

lines = [
    "# Final simulation campaign: presentation analysis",
    "",
    f"Source: `{CSV_PATH.relative_to(ROOT.parent)}` ({len(rows):,} campaign cases).",
    "",
    "## Main findings",
    "",
    f"- {all_stat['completed']:,}/{all_stat['n']:,} episodes completed ({100*all_stat['completion_rate']:.2f}%; 95% Wilson CI {100*all_stat['wilson_95_low']:.2f}–{100*all_stat['wilson_95_high']:.2f}%).",
    f"- Status counts: {', '.join(f'{key}={value}' for key, value in sorted(status_counts.items()))}. Classification counts: {', '.join(f'{key}={value}' for key, value in sorted(class_counts.items()))}.",
    f"- {sum(status_counts.values())-status_counts.get('completed',0)} cases ended as mission failures. The recorded failure reason(s): " + ("; ".join(f"{count}× {reason}" for reason, count in reason_counts.items()) if reason_counts else "none") + ".",
    "- Completion by room: " + "; ".join(f"{LAYOUT_LABELS[l]} {s['completed']}/{s['n']} ({100*s['completion_rate']:.2f}%)" for l,s in room_stats.items()) + ".",
    "- Completion by sampler: " + "; ".join(f"{m.title()} {s['completed']}/{s['n']} ({100*s['completion_rate']:.2f}%)" for m,s in method_stats.items()) + ".",
    "- All campaign rows are unscored because no baseline/oracle was attached; these figures describe mission completion and runtime behavior, not oracle-based safety scores.",
    "- Completion-time measure: `mission_wall_duration_s` (mission runtime, excluding simulator startup/teardown); 11 failed episodes are excluded because they have no completion time.",
    f"- Across completed episodes, an OLS model adjusting for straight-line route length, room layout, and sampler estimates {all_slope:.3f} seconds longer per added clutter object (95% model-based interval {all_slope-1.96*all_se:.3f} to {all_slope+1.96*all_se:.3f}; n={int(all_n)}). This is an association in the seed-42 sample, not a causal effect.",
    "",
    "## Clutter-free control check",
    "",
    f"{pilot_note}",
    "The main campaign contains only 2-, 4-, and 6-object clutter strata. It therefore cannot isolate a zero-clutter room/environment effect. Treat the clutter-stratified chart as descriptive, not causal; a matched zero-clutter control is needed for that comparison.",
    f"A historical empty-room control is available: {len(control_times)} zero-object runs with a 4 m route, mean mission time {control_mean:.3f} s. For the ratio chart, only the campaign's 4 m route group is used. However, the historical control used AMCL while the large campaign used SLAM Toolbox, and its room geometry is not matched to each benchmark layout; treat ratios as provisional reference comparisons.",
    f"Within the 4 m campaign subset (n={int(four_n)}), the adjusted clutter slope is {four_slope:.3f} s/object (95% model-based interval {four_slope-1.96*four_se:.3f} to {four_slope+1.96*four_se:.3f}). The mean time ratios for 2, 4, and 6 clutter objects are " + ", ".join(f"{r['mean_time_ratio']:.3f}×" for r in ratio_summary) + ".",
    "",
    "## Scope and caveats",
    "",
    "- The campaign uses seed 42 and 200 cases for each of 3 layouts × 3 sampling methods. The Wilson intervals describe episode-level proportions and do not account for dependence induced by a shared seed.",
    "- The reported 11 failures are behavior-classified mission failures, not launch/infrastructure errors.",
    "- The extra pilot is not pooled with campaign rates because it has only one observation and is not a clean-room case.",
    "",
    "## Figures",
    "",
    "- `completion-by-room-method.png`: completion proportions by layout and sampler with 95% Wilson intervals; labels are completed / total.",
    "- `completion-by-clutter-count.png`: completion proportions across generated clutter counts.",
    "- `behavior-metrics-by-room.png`: position RMSE and episode wall time distributions among completed cases.",
    "- `completion-time-scatter.png`: individual mission times by clutter count, colored by route-distance group; log y-axis.",
    "- `completion-time-ratio-by-clutter.png`: 4 m mission times divided by the mean empty-room control time; log y-axis. This is a reference ratio, not a matched causal estimate.",
    "- Matching PDF files are vector exports for slide editing. `summary.csv` contains the underlying grouped statistics.",
]
(OUT / "analysis.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
print(f"Wrote figures and summary for {len(rows)} rows to {OUT}")
print("status", dict(status_counts), "classification", dict(class_counts))
print("room", {k: (v['completed'], v['n']) for k,v in room_stats.items()})
print("method", {k: (v['completed'], v['n']) for k,v in method_stats.items()})
print("clutter", {k: (v['completed'], v['n']) for k,v in clutter_stats.items()})
print("pilot", pilot_note)
print("empty control", len(control_times), control_mean)
print("adjusted slopes", all_slope, all_se, four_slope, four_se)
