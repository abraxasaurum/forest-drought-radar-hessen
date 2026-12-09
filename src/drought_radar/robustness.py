"""Robustheit der Phase-1-Ergebnisse gegenüber den Analyse-Entscheidungen.

Variiert:
  - Detektionsschwelle z:           -1.5 / -2.0 / -2.5
  - Persistenz (Monate in Folge):    1 / 2 / 3
  - S1-Basisjahre:                   2016 / 2017 / 2016–2017
Kennzahl: early_skill = Anteil geschädigter Punkte, die >= 3 Monate vor dem
Kronenverlust erkannt werden, minus Anteil stabiler Punkte mit Fehlalarm im
gleichen Fenster. 95-%-Intervalle per räumlichem Block-Bootstrap (10-km-Blöcke).

  python -m drought_radar.robustness
Ergebnisse: outputs/phase1/robustness.csv, early_skill_ci.csv, fig6_robustness.png
"""
import copy
import itertools

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from .analysis import (LABELS, LEAF_EN, OPTICAL, OUT, RADAR, add_rel_month, control_z,
                       detections, load_panel)
from .config import load_settings

VARS = ["NDMI", "NDVI", "VH_dB", "VV_dB", "VHVV_dB", "VH_dd", "VV_dd"]


def blocks(pts) -> pd.Series:
    xy = pts.to_crs(25832).geometry
    b = (xy.x // 10_000).astype(int).astype(str) + "_" + (xy.y // 10_000).astype(int).astype(str)
    return pd.Series(b.values, index=pts["point_id"])


def early_metrics(d: pd.DataFrame, v: str) -> dict:
    dm = d.loc[d["cls"] == "damaged", v]
    st = d.loc[d["cls"] == "stable", v]
    hit, fa = (dm <= -3).mean(), (st <= -3).mean()
    return {"hit": hit, "false_alarm": fa, "skill": hit - fa}


def bootstrap_skill(d: pd.DataFrame, v: str, blk: pd.Series, seed: int, n: int = 1000):
    rng = np.random.default_rng(seed)
    d = d.assign(block=blk.reindex(d["point_id"]).to_numpy())
    groups = {g: x for g, x in d.groupby("block")}
    keys = np.array(list(groups))
    out = []
    for _ in range(n):
        s = pd.concat([groups[k] for k in rng.choice(keys, len(keys))])
        if (s["cls"] == "damaged").any() and (s["cls"] == "stable").any():
            out.append(early_metrics(s, v)["skill"])
    return np.percentile(out, [2.5, 97.5])


def main():
    base_cfg = load_settings()["phase1"]
    seed = base_cfg["sampling"]["seed"]
    panel, pts = load_panel()
    blk = blocks(pts)

    # --- Variation der Basisjahre (S1) -> z neu berechnen
    rows = []
    for s1_base in ([2016], [2017], [2016, 2017]):
        cfg = copy.deepcopy(base_cfg)
        cfg["sentinel1"]["baseline_years"] = s1_base
        p = add_rel_month(control_z(panel, cfg), seed)
        for thr, pers in itertools.product([-1.5, -2.0, -2.5], [1, 2, 3]):
            a = {**cfg["analysis"], "detection_z": thr, "detection_persistence": pers}
            d = detections(p, a)
            for leaf in ("Nadel", "Laub"):
                dl = d[d["leaf"] == leaf]
                for v in VARS:
                    if v in dl and dl[v].notna().any():
                        rows.append({"s1_baseline": "-".join(map(str, s1_base)), "threshold": thr,
                                     "persistence": pers, "leaf": leaf, "variable": LABELS[v],
                                     **early_metrics(dl, v)})
        if s1_base == [2016, 2017]:
            p_main = p
    rob = pd.DataFrame(rows)
    rob.to_csv(OUT / "robustness.csv", index=False)

    # --- Rangfolge: in wie vielen Varianten hat NDMI den höchsten Skill?
    best = rob.loc[rob.groupby(["s1_baseline", "threshold", "persistence", "leaf"])["skill"].idxmax()]
    print("Bestes Signal je Variante (Anzahl Varianten):")
    print(best.groupby(["leaf", "variable"]).size().to_string())
    print("\nSpannweite early_skill über alle 27 Varianten:")
    print(rob.groupby(["leaf", "variable"])["skill"].agg(["min", "median", "max"]).round(2).to_string())

    # --- Bootstrap-CIs für die Hauptkonfiguration
    a = base_cfg["analysis"]
    d = detections(p_main, a)
    ci_rows = []
    for leaf in ("Nadel", "Laub"):
        dl = d[d["leaf"] == leaf]
        for v in VARS:
            if v in dl and dl[v].notna().any():
                m = early_metrics(dl, v)
                lo, hi = bootstrap_skill(dl, v, blk, seed)
                ci_rows.append({"leaf": leaf, "variable": LABELS[v], **m, "skill_lo": lo, "skill_hi": hi})
    ci = pd.DataFrame(ci_rows)
    ci.to_csv(OUT / "early_skill_ci.csv", index=False)
    print("\nHauptkonfiguration (z <= -2, 2 Monate, S1-Basis 2016–2017), 95-%-Block-Bootstrap:")
    print(ci.round(2).to_string(index=False))

    # --- Abbildung: Skill je Variable über alle Varianten
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2), sharey=True)
    for ax, leaf in zip(axes, ("Nadel", "Laub")):
        sub = rob[rob["leaf"] == leaf]
        order = [LABELS[v] for v in VARS if LABELS[v] in set(sub["variable"])]
        data = [sub.loc[sub["variable"] == o, "skill"].to_numpy() for o in order]
        ax.boxplot(data, widths=0.5, showfliers=True)
        ax.set_xticks(range(1, len(order) + 1), order, rotation=20)
        c = ci[ci["leaf"] == leaf].set_index("variable").reindex(order)
        ax.errorbar(range(1, len(order) + 1), c["skill"], yerr=[c["skill"] - c["skill_lo"], c["skill_hi"] - c["skill"]],
                    fmt="o", color="#c2551b", capsize=3, label="main configuration ± 95 % CI")
        ax.axhline(0, color="grey", lw=0.6)
        ax.set_title(f"{LEAF_EN.get(leaf, leaf)} forest – 27 analysis variants")
    axes[0].set_ylabel("Early-warning skill (hits ≥3 months ahead − false alarms)")
    axes[0].legend(frameon=False, fontsize=8)
    fig.tight_layout()
    fig.savefig(OUT / "fig6_robustness.png", dpi=200)
    plt.close(fig)


if __name__ == "__main__":
    main()
