"""Phase-1-Auswertung: Fällt das Radarsignal vor dem optischen ab?

  python -m drought_radar.analysis [--test]

1. Normierung gegen die stabile Kontrollgruppe (gleicher Monat, gleicher Blatttyp):
     z = (x - Median_stabil(t, Blatttyp) - Offset_Punkt) / Std_stabil(t, Blatttyp)
   Offset_Punkt = mittlere Abweichung des Punkts von der Kontrolle in den
   Basisjahren (S1: 2016–2017, S2: 2017). Das entfernt Phänologie, Wetter,
   Sensorwechsel (Ausfall Sentinel-1B 12/2021, S2-Processing-Baseline 2022)
   und pixelfeste Effekte (Gelände, Bestandesstruktur).
2. Superposed Epoch: z relativ zum DLR-Schadmonat (-24 .. +6 Monate).
3. Erst-Detektion je Punkt und Variable: |z| >= Schwelle für n Monate in Folge
   (Radar zweiseitig, optisch nur Abfall). Falschalarmrate an stabilen Punkten
   mit zufälligem Pseudo-Schadmonat.
4. Frühwarnmodell (Random Forest): geschädigt vs. stabil, x Monate vor dem
   Schaden, räumliche Block-Kreuzvalidierung (10-km-Kacheln).

Ergebnisse: outputs/phase1/*.png, *.csv
"""
import argparse

import geopandas as gpd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from .config import AOI_DIR, OUTPUTS, PROCESSED, load_settings
from .points import load_points

OUT = OUTPUTS / "phase1"
RADAR = ["VH_dB", "VV_dB", "VHVV_dB"]
OPTICAL = ["NDMI", "NDVI"]
# Tagesgang: Morgen (06:34, Bahn 66) minus Abend (~18:15, Bahn 15), in dB
DIURNAL = ["VH_dd", "VV_dd"]
SIGNALS = RADAR + DIURNAL + OPTICAL
LABELS = {"VH_dB": "S1 VH", "VV_dB": "S1 VV", "VHVV_dB": "S1 VH/VV",
          "VH_dd": "S1 VH morning−evening", "VV_dd": "S1 VV morning−evening",
          "NDMI": "S2 NDMI", "NDVI": "S2 NDVI"}
COLORS = {"VH_dB": "#1f4e9c", "VV_dB": "#6b8fd6", "VHVV_dB": "#0b1f4d",
          "VH_dd": "#2a9d8f", "VV_dd": "#8ac926",
          "NDMI": "#c2551b", "NDVI": "#e8a33d"}
LEAF_EN = {"Laub": "Broadleaf", "Nadel": "Conifer"}
ONE_SIDED = {"NDMI", "NDVI"}  # optisch: nur Abfall zählt


# --------------------------------------------------------------------------- Daten
def load_panel(test: bool = False) -> tuple[pd.DataFrame, gpd.GeoDataFrame]:
    sfx = "_test" if test else ""
    pts = load_points()
    s2 = pd.read_parquet(PROCESSED / f"ts_s2{sfx}.parquet")
    f1 = PROCESSED / f"ts_s1{sfx}.parquet"
    if f1.exists():
        s1 = pd.read_parquet(f1)
    else:  # Vorab-Auswertung nur optisch
        print("Hinweis: keine Sentinel-1-Daten – nur optische Auswertung")
        s1 = pd.DataFrame({"point_id": s2["point_id"], "date": s2["date"], **{v: np.nan for v in RADAR}})
    for d in (s1, s2):
        d["date"] = pd.to_datetime(d["date"]).dt.to_period("M").dt.to_timestamp()
    # Rechenartefakte (Nenner ~0 an Datenlücken): Indizes außerhalb [-1, 1] verwerfen (~0,08 %)
    for v in OPTICAL:
        s2.loc[s2[v].abs() > 1, v] = np.nan
    s1 = s1.groupby(["point_id", "date"], as_index=False).mean(numeric_only=True)
    s2 = s2.groupby(["point_id", "date"], as_index=False).mean(numeric_only=True)
    panel = s1.merge(s2, on=["point_id", "date"], how="outer")
    f1m = PROCESSED / f"ts_s1m{sfx}.parquet"
    if f1m.exists():  # Morgenbahn -> Tagesgang (Morgen minus Abend, gleicher Monat)
        m = pd.read_parquet(f1m)
        m["date"] = pd.to_datetime(m["date"]).dt.to_period("M").dt.to_timestamp()
        m = m.groupby(["point_id", "date"], as_index=False)[["VH_dB", "VV_dB"]].mean()
        m = m.rename(columns={"VH_dB": "VH_m", "VV_dB": "VV_m"})
        panel = panel.merge(m, on=["point_id", "date"], how="left")
        panel["VH_dd"] = panel["VH_m"] - panel["VH_dB"]
        panel["VV_dd"] = panel["VV_m"] - panel["VV_dB"]
    era = PROCESSED / "era5_points.parquet"
    if era.exists():
        e = pd.read_parquet(era)[["point_id", "date", "swvl2_z", "swvl1_z", "t2m_z", "wb_z"]]
        panel = panel.merge(e, on=["point_id", "date"], how="left")
    meta = pts[["point_id", "cls", "leaf", "loss_month"]]
    panel = panel.merge(meta, on="point_id", how="inner")
    return panel, pts


def control_z(panel: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """z-Werte relativ zur stabilen Kontrolle, mit punktspezifischem Basis-Offset."""
    p = panel.copy()
    base = {v: cfg["sentinel1"]["baseline_years"] for v in RADAR + DIURNAL}
    base.update({v: cfg["sentinel2"]["baseline_years"] for v in OPTICAL})
    stable = p[p["cls"] == "stable"]
    for v in SIGNALS:
        if v not in p:
            continue
        # 1) Abweichung vom Kontroll-Median (gleicher Monat, gleicher Blatttyp)
        c_med = stable.groupby(["date", "leaf"])[v].median().rename("c_med")
        q = p[["point_id", "date", "leaf", "cls", v]].join(c_med, on=["date", "leaf"])
        dev = q[v] - q["c_med"]
        # 2) pixelfester Offset aus den Basisjahren entfernen
        in_base = q["date"].dt.year.isin(base[v])
        offset = dev.where(in_base).groupby(q["point_id"]).transform("mean")
        resid = dev - offset
        # 3) Streuung der offset-bereinigten Kontrolle (sonst bläht der
        #    Pixel-Offset die Std auf und z wird zu klein)
        c_std = resid[q["cls"] == "stable"].groupby([q["date"], q["leaf"]]).std().rename("c_std")
        q = q.join(c_std, on=["date", "leaf"])
        p[f"{v}_z"] = resid / q["c_std"]
    return p


# ------------------------------------------------------------------ Epoch-Analyse
def add_rel_month(p: pd.DataFrame, seed: int) -> pd.DataFrame:
    """Monate relativ zum Schadmonat; stabile Punkte bekommen Pseudo-Schadmonate
    aus der Verteilung der geschädigten Punkte (gleicher Blatttyp)."""
    rng = np.random.default_rng(seed)
    meta = p.drop_duplicates("point_id")[["point_id", "cls", "leaf", "loss_month"]].copy()
    for leaf, g in meta.groupby("leaf"):
        dmg = g.loc[g["cls"] == "damaged", "loss_month"].dropna().to_numpy()
        st = g.index[g["cls"] == "stable"]
        if len(dmg):
            meta.loc[st, "loss_month"] = rng.choice(dmg, len(st))
    meta["ref_month"] = pd.PeriodIndex(meta["loss_month"], freq="M").to_timestamp()
    p = p.drop(columns="loss_month").merge(meta[["point_id", "ref_month"]], on="point_id")
    p["rel"] = ((p["date"].dt.year - p["ref_month"].dt.year) * 12
                + p["date"].dt.month - p["ref_month"].dt.month)
    return p


def epoch_curves(p: pd.DataFrame, window) -> pd.DataFrame:
    w = p[(p["rel"] >= window[0]) & (p["rel"] <= window[1])]
    zc = [f"{v}_z" for v in SIGNALS if f"{v}_z" in p]
    g = w.groupby(["cls", "leaf", "rel"])[zc]
    return pd.concat({"median": g.median(), "q25": g.quantile(0.25),
                      "q75": g.quantile(0.75), "n": g.count()}, axis=1)


def fig_epoch(curves: pd.DataFrame, path):
    leaves = sorted(curves.index.get_level_values("leaf").unique())
    fig, axes = plt.subplots(1, len(leaves), figsize=(6.5 * len(leaves), 4.6), sharey=True)
    axes = np.atleast_1d(axes)
    for ax, leaf in zip(axes, leaves):
        for v in SIGNALS:
            col = f"{v}_z"
            if ("median", col) not in curves:
                continue
            for cls, ls in (("damaged", "-"), ("stable", ":")):
                try:
                    c = curves.loc[(cls, leaf)]
                except KeyError:
                    continue
                ax.plot(c.index, c[("median", col)], ls, color=COLORS[v], lw=2 if cls == "damaged" else 1,
                        label=f"{LABELS[v]}" if cls == "damaged" else None)
                if cls == "damaged":
                    ax.fill_between(c.index, c[("q25", col)], c[("q75", col)], color=COLORS[v], alpha=0.08)
        ax.axvline(0, color="k", lw=1)
        ax.axhline(0, color="grey", lw=0.6)
        ax.axhspan(-2, 2, color="grey", alpha=0.06)
        n_dmg = int(curves.loc[("damaged", leaf)]["n"].max().max())
        ax.set_title(f"{LEAF_EN.get(leaf, leaf)} forest (n damaged = {n_dmg})")
        ax.set_xlabel("Months relative to canopy loss (DLR FCCL)")
    axes[0].set_ylabel("z (deviation from stable control)")
    axes[0].legend(loc="lower left", fontsize=8, frameon=False)
    fig.suptitle("Solid: damaged (median, IQR) · dotted: stable control", fontsize=9)
    fig.tight_layout()
    fig.savefig(path, dpi=200)
    plt.close(fig)


# ----------------------------------------------------------------- Detektion
def first_detection(z: np.ndarray, rel: np.ndarray, thr: float, persist: int, one_sided: bool):
    """Erster Monat (rel), ab dem z für `persist` Monate in Folge die Schwelle überschreitet."""
    hit = (z <= thr) if one_sided else (np.abs(z) >= abs(thr))
    hit = np.where(np.isnan(z), False, hit)
    run = 0
    for i, h in enumerate(hit):
        run = run + 1 if h else 0
        if run >= persist:
            return rel[i - persist + 1]
    return np.nan


def detections(p: pd.DataFrame, a: dict) -> pd.DataFrame:
    w0, w1 = a["epoch_window_months"]
    w = p[(p["rel"] >= w0) & (p["rel"] <= w1)].sort_values(["point_id", "rel"])
    rows = []
    for pid, g in w.groupby("point_id"):
        r = {"point_id": pid, "cls": g["cls"].iat[0], "leaf": g["leaf"].iat[0]}
        for v in SIGNALS:
            col = f"{v}_z"
            if col in g:
                r[v] = first_detection(g[col].to_numpy(), g["rel"].to_numpy(),
                                       a["detection_z"], a["detection_persistence"], v in ONE_SIDED)
        rows.append(r)
    d = pd.DataFrame(rows)
    d["radar_first"] = d[[v for v in RADAR + DIURNAL if v in d]].min(axis=1)
    d["optical_first"] = d[OPTICAL].min(axis=1)
    d["radar_lead_vs_optical"] = d["optical_first"] - d["radar_first"]  # >0: Radar früher
    return d


def summarize_detections(d: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for (leaf, v), _ in pd.MultiIndex.from_product(
            [sorted(d["leaf"].unique()), SIGNALS + ["radar_first", "optical_first"]]).to_frame().iterrows():
        if v not in d:
            continue
        dm = d[(d["cls"] == "damaged") & (d["leaf"] == leaf)][v]
        st = d[(d["cls"] == "stable") & (d["leaf"] == leaf)][v]
        rows.append({
            "leaf": leaf, "variable": LABELS.get(v, v),
            "detection_rate_damaged": dm.notna().mean(),
            "false_alarm_rate_stable": st.notna().mean(),
            # Frühwarnung: Erkennung >= 3 Monate vor dem (Pseudo-)Schadmonat
            "early_hit_rate": (dm <= -3).mean(),
            "early_false_alarm": (st <= -3).mean(),
            "early_skill": (dm <= -3).mean() - (st <= -3).mean(),
            "median_month_rel_to_loss": dm.median(),
            "iqr_low": dm.quantile(0.25), "iqr_high": dm.quantile(0.75),
            "n_damaged": len(dm),
        })
    return pd.DataFrame(rows)


def fig_lead(d: pd.DataFrame, summary: pd.DataFrame, path):
    dm = d[d["cls"] == "damaged"]
    leaves = sorted(dm["leaf"].unique())
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.6))
    # (a) Detektionsmonat je Variable
    ax = axes[0]
    vars_ = [v for v in SIGNALS if v in dm]
    pos = 0
    ticks, labels = [], []
    for v in vars_:
        for j, leaf in enumerate(leaves):
            x = dm.loc[dm["leaf"] == leaf, v].dropna()
            if len(x):
                bp = ax.boxplot(x, positions=[pos], widths=0.6, patch_artist=True, showfliers=False)
                bp["boxes"][0].set(facecolor=COLORS[v], alpha=0.35 if j else 0.8)
            ticks.append(pos)
            labels.append(f"{LABELS[v]}\n{LEAF_EN.get(leaf, leaf)}")
            pos += 1
        pos += 0.6
    ax.set_xticks(ticks, labels, fontsize=7, rotation=45, ha="right")
    ax.axhline(0, color="k", lw=1)
    ax.set_ylabel("First detection (months rel. to canopy loss)")
    ax.set_title("(a) When does each signal respond?")
    # (b) Vorlauf Radar ggü. optisch
    ax = axes[1]
    for j, leaf in enumerate(leaves):
        x = dm.loc[dm["leaf"] == leaf, "radar_lead_vs_optical"].dropna()
        if len(x):
            ax.hist(x, bins=np.arange(-24.5, 25.5, 1), alpha=0.55, label=f"{LEAF_EN.get(leaf, leaf)} (median {x.median():+.0f} months, n={len(x)})")
    ax.axvline(0, color="k", lw=1)
    ax.set_xlabel("Radar lead over optical [months]  (>0: radar earlier)")
    ax.set_ylabel("Points")
    ax.legend(frameon=False, fontsize=8)
    ax.set_title("(b) Lead time radar vs. optical")
    fig.tight_layout()
    fig.savefig(path, dpi=200)
    plt.close(fig)


def fig_map(pts: gpd.GeoDataFrame, path):
    kreise = gpd.read_file(AOI_DIR / "hessen.gpkg", layer="kreise")
    fig, ax = plt.subplots(figsize=(6, 7.5))
    kreise.boundary.plot(ax=ax, color="grey", lw=0.5)
    style = {("damaged", "Nadel"): ("#b2182b", "^"), ("damaged", "Laub"): ("#ef8a62", "o"),
             ("stable", "Nadel"): ("#2166ac", "^"), ("stable", "Laub"): ("#67a9cf", "o")}
    for (cls, leaf), g in pts.groupby(["cls", "leaf"]):
        c, m = style.get((cls, leaf), ("k", "."))
        lab = f"{'damaged' if cls == 'damaged' else 'stable'}, {LEAF_EN.get(leaf, leaf).lower()} (n={len(g)})"
        g.to_crs(kreise.crs).plot(ax=ax, color=c, marker=m, markersize=5, alpha=0.7, label=lab)
    ax.legend(loc="lower left", fontsize=7, frameon=False)
    ax.set_axis_off()
    ax.set_title("Sample, Hessen: DLR FCCL canopy loss 2019–2021 vs. stable forest")
    fig.tight_layout()
    fig.savefig(path, dpi=200)
    plt.close(fig)


# ------------------------------------------------------------- Frühwarnmodell
def auc_rank(y: np.ndarray, score: np.ndarray) -> float:
    """ROC-AUC über Mann-Whitney-U (Rang-Formel, Bindungen gemittelt)."""
    from scipy.stats import rankdata

    r = rankdata(score)
    n1 = int(y.sum())
    n0 = len(y) - n1
    return float((r[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


def block_bootstrap_auc(y, score, groups, seed, n_boot: int = 1000) -> tuple[float, float]:
    """95-%-Intervall der AUC: räumliche 10-km-Blöcke werden mit Zurücklegen gezogen
    (berücksichtigt die räumliche Abhängigkeit benachbarter Punkte)."""
    rng = np.random.default_rng(seed)
    ub = np.unique(groups)
    idx_by = {g: np.flatnonzero(groups == g) for g in ub}
    aucs = []
    for _ in range(n_boot):
        idx = np.concatenate([idx_by[g] for g in rng.choice(ub, len(ub))])
        if 0 < y[idx].sum() < len(idx):
            aucs.append(auc_rank(y[idx], score[idx]))
    return tuple(np.percentile(aucs, [2.5, 97.5]))


def early_warning(p: pd.DataFrame, pts: gpd.GeoDataFrame, leads, seed) -> pd.DataFrame:
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.model_selection import GroupKFold

    xy = pts.to_crs(25832).geometry
    block = (xy.x // 10_000).astype(int).astype(str) + "_" + (xy.y // 10_000).astype(int).astype(str)
    block = pd.Series(block.values, index=pts["point_id"])
    sets = {
        "Radar": [f"{v}_z" for v in RADAR],
        "Optical": [f"{v}_z" for v in OPTICAL],
        "Diurnal": [f"{v}_z" for v in DIURNAL],
        "Climate": ["swvl2_z", "swvl1_z", "t2m_z", "wb_z"],
    }
    sets["Radar+Climate"] = sets["Radar"] + sets["Climate"]
    sets["All"] = sets["Radar"] + sets["Diurnal"] + sets["Optical"] + sets["Climate"]
    rows = []
    for lead in leads:
        # Merkmale: Mittel der 3 Monate bis (Schaden - lead), plus 12-Monats-Klima
        win = p[(p["rel"] <= -lead) & (p["rel"] > -lead - 3)]
        feat = win.groupby("point_id")[[c for s in sets.values() for c in s if c in p]].mean()
        clim = p[(p["rel"] <= -lead) & (p["rel"] > -lead - 12)].groupby("point_id")[
            [c for c in sets["Climate"] if c in p]].mean().add_suffix("_12m")
        feat = feat.join(clim)
        meta = p.drop_duplicates("point_id").set_index("point_id")[["cls", "leaf"]]
        feat = feat.join(meta)
        feat["is_conifer"] = (feat["leaf"] == "Nadel").astype(int)
        y = (feat["cls"] == "damaged").astype(int).to_numpy()
        groups = block.reindex(feat.index).to_numpy()
        n_splits = min(5, len(np.unique(groups)))
        if n_splits < 2 or len(np.unique(y)) < 2:
            continue
        for name, cols in sets.items():
            cols = [c for c in cols if c in feat] + [f"{c}_12m" for c in cols if f"{c}_12m" in feat]
            cols = cols + ["is_conifer"]
            X = feat[cols].to_numpy(dtype=float)
            if np.all(np.isnan(X[:, :-1])):
                continue
            proba = np.full(len(y), np.nan)
            for tr, te in GroupKFold(n_splits=n_splits).split(X, y, groups):
                rf = RandomForestClassifier(n_estimators=400, min_samples_leaf=5,
                                            random_state=seed, n_jobs=-1)
                rf.fit(X[tr], y[tr])
                proba[te] = rf.predict_proba(X[te])[:, 1]
            ok = ~np.isnan(proba)
            lo, hi = block_bootstrap_auc(y[ok], proba[ok], groups[ok], seed)
            rows.append({"lead_months": lead, "features": name,
                         "auc": auc_rank(y[ok], proba[ok]), "auc_lo": lo, "auc_hi": hi,
                         "n": int(ok.sum())})
    return pd.DataFrame(rows)


def fig_rf(res: pd.DataFrame, path):
    fig, ax = plt.subplots(figsize=(6.5, 4.2))
    for name, g in res.groupby("features"):
        ax.plot(g["lead_months"], g["auc"], "o-", label=name)
    ax.axhline(0.5, color="grey", ls=":", lw=1)
    ax.set_xlabel("Prediction x months before canopy loss")
    ax.set_ylabel("ROC-AUC (spatial block CV)")
    ax.set_ylim(0.4, 1.0)
    ax.invert_xaxis()
    ax.legend(frameon=False, fontsize=8)
    ax.set_title("Early-warning model: damaged vs. stable")
    fig.tight_layout()
    fig.savefig(path, dpi=200)
    plt.close(fig)


# ---------------------------------------------------------------------- main
def main(test: bool = False):
    cfg = load_settings()["phase1"]
    a = cfg["analysis"]
    OUT.mkdir(parents=True, exist_ok=True)
    panel, pts = load_panel(test)
    print(f"Panel: {panel['point_id'].nunique()} Punkte, {panel['date'].min():%Y-%m}..{panel['date'].max():%Y-%m}")

    p = add_rel_month(control_z(panel, cfg), cfg["sampling"]["seed"])
    p.to_parquet(PROCESSED / "panel_z.parquet")

    curves = epoch_curves(p, a["epoch_window_months"])
    curves.to_csv(OUT / "epoch_curves.csv")
    fig_epoch(curves, OUT / "fig1_epoch_curves.png")

    d = detections(p, a)
    d.to_csv(OUT / "detections_per_point.csv", index=False)
    summary = summarize_detections(d)
    summary.to_csv(OUT / "detection_summary.csv", index=False)
    print(summary.round(2).to_string(index=False))
    fig_lead(d, summary, OUT / "fig2_lead_time.png")

    fig_map(pts[pts["point_id"].isin(panel["point_id"])], OUT / "fig3_map.png")

    rf = early_warning(p, pts, a["rf_lead_months"], cfg["sampling"]["seed"])
    if len(rf):
        rf.to_csv(OUT / "early_warning_auc.csv", index=False)
        print(rf.round(3).to_string(index=False))
        fig_rf(rf, OUT / "fig4_early_warning.png")
    print(f"Ergebnisse in {OUT}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--test", action="store_true", help="Testdaten (ts_*_test.parquet)")
    main(ap.parse_args().test)
