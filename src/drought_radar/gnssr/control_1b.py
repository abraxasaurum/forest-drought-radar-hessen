"""Positivkontrolle: folgt die CYGNSS-Reflektivität der Bodenfeuchte?

Physikalische Erwartung (vorab festgelegt, kein Parameter-Suchen): feuchterer Boden ->
höhere Dielektrizität -> höhere L-Band-Reflektivität. Der Zusammenhang sollte über
offenem Land (Wald < 10 %) deutlich stärker sein als unter Wald (>= 30 %), weil die
Krone das Bodensignal dämpft und streut.

Je 5-km-Zelle: CYGNSS-Γ (3-Monats-Fenster, wie in der Hauptauswertung) gegen ERA5-Land
swvl1 (gleiches 3-Monats-Fenster), beide als Abweichung vom Zell-Kalendermonatsmittel
2019–2023. Korrelation je Zelle, Median über Zellen mit Bootstrap-KI; zusätzlich das
Regionalmittel. Wasserverdächtige Zellen (> 20 % kohärent oder Γ-Basis > 95. Perzentil
der eigenen Gruppe) und Zellen mit < 36 gültigen Monaten werden ausgeschlossen.

  python -m drought_radar.gnssr.control_1b
"""
import geopandas as gpd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from . import DATA_1B, OUT_1B
from .analysis_1b import era5_z

GROUPS = {"Open land (forest < 10 %)": lambda c: c["forest"] < 0.10,
          "Forest (≥ 30 %)": lambda c: c["forest"] >= 0.30}


def _anom(df, v):
    m = df["date"].dt.month
    return df[v] - df.groupby(["point_id", m])[v].transform("mean")


def main():
    cells = gpd.read_file(DATA_1B / "cells_cygnss.gpkg")
    cells["point_id"] = cells["cell_id"].astype(str)
    g = pd.read_parquet(DATA_1B / "cygnss_cells_monthly.parquet")
    g["point_id"] = g["cell_id"].astype(str)
    g = g[g["date"].between("2019-01-01", "2023-12-31")]
    rng = np.random.default_rng(42)
    rows, series, rcell = [], {}, {}
    for name, sel in GROUPS.items():
        c = cells[sel(cells) & cells["G_base"].notna()].copy()
        c = c[(c["coh"] <= 0.2) & (c["G_base"] <= c["G_base"].quantile(0.95))]
        ok = g[g["point_id"].isin(c["point_id"])].groupby("point_id").size()
        c = c[c["point_id"].isin(ok[ok >= 36].index)]
        cen = c.to_crs(4326).geometry.centroid
        e = era5_z(cen.x.values, cen.y.values, c["point_id"].values).sort_values(["point_id", "date"])
        e["swvl1"] = e.groupby("point_id")["swvl1"].transform(lambda s: s.rolling(3, center=True, min_periods=2).mean())
        d = g[["point_id", "date", "GR_dB"]].merge(e[["point_id", "date", "swvl1"]], on=["point_id", "date"]).dropna()
        d["G_a"], d["S_a"] = _anom(d, "GR_dB"), _anom(d, "swvl1")
        r = d.groupby("point_id").apply(lambda x: x["G_a"].corr(x["S_a"])).dropna()
        boot = [np.median(rng.choice(r.values, len(r))) for _ in range(1000)]
        reg = d.groupby("date")[["G_a", "S_a"]].mean()
        rows.append({"group": name, "n_cells": len(r), "median_r": r.median(),
                     "median_r_lo": np.percentile(boot, 2.5), "median_r_hi": np.percentile(boot, 97.5),
                     "share_r_pos": (r > 0).mean(), "regional_r": reg["G_a"].corr(reg["S_a"]), "n_months": len(reg)})
        series[name], rcell[name] = reg, r
    res = pd.DataFrame(rows)
    OUT_1B.mkdir(parents=True, exist_ok=True)
    res.to_csv(OUT_1B / "positive_control.csv", index=False)
    print(res.round(2).to_string(index=False))

    fig, axes = plt.subplots(1, 3, figsize=(16, 4.2), gridspec_kw={"width_ratios": [2, 2, 1.3]})
    for ax, (name, reg) in zip(axes[:2], series.items()):
        z = (reg - reg.mean()) / reg.std()
        ax.plot(z.index, z["S_a"], color="#8c6d31", lw=1.8, label="ERA5-Land soil moisture 0–7 cm")
        ax.plot(z.index, z["G_a"], color="#7b2cbf", lw=1.8, label="CYGNSS reflectivity")
        rr = res.set_index("group").loc[name]
        ax.set_title(f"{name}: regional mean, r = {rr['regional_r']:.2f}", fontsize=10)
        ax.axhline(0, color="grey", lw=0.6)
        ax.set_ylabel("standardised anomaly")
        ax.legend(frameon=False, fontsize=8, loc="upper left")
    ax = axes[2]
    for (name, r), col in zip(rcell.items(), ("#d95f02", "#1b9e77")):
        ax.hist(r, bins=np.linspace(-1, 1, 41), alpha=0.55, color=col, density=True,
                label=f"{name.split(' (')[0]}: median {r.median():.2f}")
    ax.axvline(0, color="k", lw=0.8)
    ax.set_xlabel("per-cell correlation (monthly anomalies)")
    ax.set_title("Per 5 km cell", fontsize=10)
    ax.legend(frameon=False, fontsize=8)
    fig.suptitle("Positive control: CYGNSS reflectivity vs ERA5-Land soil moisture, monthly anomalies 2019–2023; "
                 "weaker under forest canopy", fontsize=10)
    fig.tight_layout()
    fig.savefig(OUT_1B / "fig4b_positive_control.png", dpi=200)
    plt.close(fig)


if __name__ == "__main__":
    main()
