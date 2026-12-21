"""Speedup / efficiency benchmarking. CLI: python benchmark.py [ram_gb]"""
import csv, os, sys
from matplotlib.figure import Figure
from shared_engine import SharedEngine

CORES = [1, 2, 4, 8, 16]


def metrics(times):
    """times: {p: Tp}, must include 1. Returns rows of (p, Tp, S, E)."""
    return [(p, t, times[1] / t, times[1] / t / p) for p, t in sorted(times.items())]


def plot(fig, rows):
    fig.clear()
    p, t, s, e = zip(*rows)
    a, b, c = fig.subplots(1, 3)
    a.plot(p, t, "o-"); a.set_title("Execution time (s)")
    b.plot(p, s, "o-", label="measured"); b.plot(p, p, "--", label="ideal")
    b.set_title("Speedup S = T1/Tp"); b.legend()
    c.plot(p, [x * 100 for x in e], "o-"); c.set_title("Efficiency E = S/p (%)")
    for ax in (a, b, c):
        ax.set_xlabel("cores"); ax.set_xticks(p); ax.grid(alpha=.3)
    fig.tight_layout()


def save(rows):
    os.makedirs("results", exist_ok=True)
    with open("results/benchmark.csv", "w", newline="") as f:
        csv.writer(f).writerows([("cores", "time_s", "speedup", "efficiency"), *rows])
    fig = Figure(figsize=(12, 4))
    plot(fig, rows)
    fig.savefig("results/benchmark.png", dpi=150)


if __name__ == "__main__":
    engine = SharedEngine(float(sys.argv[1]) if len(sys.argv) > 1 else 4)
    try:
        times = {}
        for p in CORES:
            times[p] = engine.process(p)
            print("p=%d  T=%.2fs  S=%.2f  E=%.0f%%" % (p, times[p], times[1] / times[p], 100 * times[1] / times[p] / p))
        save(metrics(times))
    finally:
        engine.close()
