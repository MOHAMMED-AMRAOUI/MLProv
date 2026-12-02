"""Recompute the paper's overheads from the individual elapsed times."""

import argparse
import csv
import math
import statistics
from pathlib import Path


HERE = Path(__file__).resolve().parent
CASES = {"heart_failure": "Heart Failure", "diabetes_2000": "Diabetes (2,000 trees)", "amp_parkinson": "AMP Parkinson"}
ENVIRONMENTS = ("workstation", "server")


def check_campaign(path):
    with path.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    expected = {(case, mode) for case in CASES for mode in ("M0", "M1")}
    if len(rows) != len(expected) or {(r["dataset"], r["mode"]) for r in rows} != expected:
        raise ValueError(f"{path}: expected three distinct M0/M1 pairs")
    timings = {}
    for row in rows:
        key = (row["dataset"], row["mode"])
        times = [float(row[f"temps_{i}_s"]) for i in range(1, 11)]
        if int(row["executions"]) != len(times) or not all(math.isfinite(t) and t > 0 for t in times):
            raise ValueError(f"{key}: expected ten positive elapsed times")
        for field, measured in (("temps_moyen_s", statistics.mean(times)), ("ecart_type_s", statistics.stdev(times))):
            if not math.isclose(measured, float(row[field]), rel_tol=1e-10, abs_tol=1e-12):
                raise ValueError(f"{key}: inconsistent {field}")
        timings[key] = times
    for row in rows:
        if row["mode"] == "M1":
            case = row["dataset"]
            m0, m1 = (statistics.mean(timings[case, mode]) for mode in ("M0", "M1"))
            overhead = 100 * (m1 / m0 - 1)
            if not math.isclose(overhead, float(row["surcout_pct"]), abs_tol=1e-9):
                raise ValueError(f"{case}: inconsistent overhead")
            print(f"{path.parent.name:12} {case:15} {m0:7.3f} {m1:7.3f} {m1 - m0:7.3f} {overhead:8.2f}%")
    return timings


def plot(campaigns, destination):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 3, figsize=(7.15, 2.65), layout="constrained")
    for axis, (case, title) in zip(axes, CASES.items()):
        for x, env in enumerate(ENVIRONMENTS):
            for mode, offset, color in (("M0", -.19, "#9dafbd"), ("M1", .19, "#007f88")):
                times = campaigns[env][case, mode]
                center = x + offset
                axis.bar(center, statistics.mean(times), width=.32, color=color, label=mode if x == 0 else None)
                axis.errorbar(center, statistics.mean(times), yerr=statistics.stdev(times), color="#17334a", capsize=3)
                axis.scatter([center + .22 * (i / 9 - .5) for i in range(10)], times, s=6, color="#17334a")
            means = [statistics.mean(campaigns[env][case, mode]) for mode in ("M0", "M1")]
            axis.text(x, .96, f"+{100 * (means[1] / means[0] - 1):.1f}%", ha="center", va="top",
                      transform=axis.get_xaxis_transform(), fontsize=7)
        axis.set_ylim(0, axis.get_ylim()[1] * 1.2)
        axis.set_xticks([0, 1], ["PC / WSL", "Server / Docker"], fontsize=8)
        axis.set_title(title, fontsize=9)
        axis.spines[["top", "right"]].set_visible(False)
    axes[0].set_ylabel("Whole-script time (s)")
    axes[0].legend(fontsize=7)
    fig.savefig(destination)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plot", type=Path, help="Also write a new PDF or PNG (requires matplotlib)")
    args = parser.parse_args()
    print("environment  case               M0(s)   M1(s)  add(s)  overhead")
    campaigns = {env: check_campaign(HERE / env / "timings.csv") for env in ENVIRONMENTS}
    if args.plot:
        plot(campaigns, args.plot)
