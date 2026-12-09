# Forest Drought Radar Hessen

**Does radar see drought stress before the forest visibly dies?**

Monitoring forest drought stress in Hessen (Germany) with open Copernicus data, computed
server-side with [openEO on the Copernicus Data Space Ecosystem](https://dataspace.copernicus.eu).

> Status (Dec 2026): Phase 1 complete on real data (1,747 points), including the
> morning–evening (diurnal) Sentinel-1 comparison. Phase 2 (district maps, PostGIS) in preparation.

## Key result

**No — C-band radar does not see drought stress earlier than optical data.** Sentinel-1
backscatter reacts *together with* canopy loss (structural change), not before it. The
Sentinel-2 moisture index **NDMI** departs from the stable control a median of
**8 months (conifers) / 6 months (broadleaf) before** canopy loss; NDVI and radar react
in the loss month itself.

![Superposed epoch curves](docs/figures/fig1_epoch_curves.png)

Early detection (≥ 3 months before canopy loss) vs. false alarms on stable control
points; 95 % CI from a spatial block bootstrap (10 km blocks):

| Signal | Conifer: hit / false alarm | Skill [95 % CI] | Broadleaf: hit / false alarm | Skill [95 % CI] |
|---|---|---|---|---|
| S2 NDMI | 68 % / 8 % | **0.60** [0.55–0.65] | 51 % / 10 % | **0.42** [0.29–0.52] |
| S2 NDVI | 20 % / 5 % | 0.15 [0.11–0.20] | 32 % / 5 % | 0.27 [0.17–0.36] |
| S1 VH | 19 % / 9 % | 0.11 [0.05–0.16] | 21 % / 5 % | 0.15 [0.09–0.22] |
| S1 VV | 18 % / 9 % | 0.10 [0.05–0.15] | 22 % / 7 % | 0.15 [0.09–0.22] |
| S1 VH/VV | 5 % / 5 % | 0.00 [−0.03–0.03] | 10 % / 4 % | 0.06 [0.02–0.09] |
| S1 VH morning−evening | 19 % / 6 % | 0.13 [0.08–0.17] | 17 % / 5 % | 0.12 [0.06–0.18] |
| S1 VV morning−evening | 19 % / 7 % | 0.11 [0.07–0.15] | 19 % / 6 % | 0.13 [0.07–0.19] |

The ranking is **robust**: NDMI has the highest skill in all 27 analysis variants
(threshold z = −1.5/−2/−2.5 × persistence 1/2/3 months × S1 baseline 2016/2017/2016–17;
`python -m drought_radar.robustness`, Fig. 6).

Early-warning random forest (damaged vs. stable, spatial block CV), ROC-AUC [95 % CI]:

| Features | 3 months ahead | 6 months | 12 months |
|---|---|---|---|
| All | **0.86** [0.83–0.88] | 0.82 [0.79–0.84] | 0.73 [0.70–0.76] |
| Optical | 0.83 [0.80–0.85] | 0.77 [0.74–0.80] | 0.64 [0.60–0.67] |
| Radar + climate | 0.71 [0.68–0.74] | 0.67 [0.64–0.69] | 0.65 [0.62–0.68] |
| Climate (ERA5-Land) | 0.67 [0.63–0.70] | 0.67 [0.64–0.71] | 0.67 [0.63–0.70] |
| Radar | 0.64 [0.61–0.67] | 0.58 [0.54–0.61] | 0.54 [0.50–0.57] |
| Diurnal (morning−evening) | 0.64 [0.61–0.67] | 0.57 [0.53–0.60] | 0.57 [0.53–0.60] |

**Diurnal (morning–evening) backscatter.** Trees refill their water storage overnight;
under drought stress this refilling becomes incomplete, which has been proposed as an
early radar indicator (van Emmerik et al. 2015; Konings et al. 2017). We compared the
descending morning orbit 66 (≈ 06:30 local time, 100 % of points) with the ascending
evening orbit 15, as monthly means 2017 – 06/2022. **The morning−evening difference shows no
systematic departure before canopy loss** (Fig. 1, green); its early-warning skill
(0.11–0.13) is on par with single-pass C-band and far below NDMI. Caveats: the two passes
are days apart and averaged per month, morning dew raises backscatter, and the two
geometries differ — so this does not rule out a diurnal signal, but C-band monthly
composites do not resolve it.

**L-band context (VODCA v2, SMOS+SMAP, 0.25°).** During the 2018 drought, L-band VOD over
Hessen *rose* while ERA5-Land soil moisture dropped to z ≈ −3 — most likely soil-moisture /
VOD crosstalk in the retrieval. A sustained VOD decline appears only in 2019–2021, and at
the 25 km cell level VOD anomalies are unrelated to the share of canopy loss
(Spearman ρ = 0.00, 44 cells).

### What this means

1. C-band (5.6 cm) is dominated by the upper canopy and mostly sees **structure** — it
   misses the loss of vegetation water before the trees die, in single passes as well as
   in the morning–evening difference.
2. Optical SWIR indices **do** see the stress early, but only under clear skies (winter
   months: 8–60 % valid observations) and only in the top of the canopy.
3. L-band is physically the right signal, but today's radiometers are too coarse
   (25 km) and mix soil and vegetation water.
4. → Monitoring vegetation water stress needs **L-band at higher spatial resolution and
   independent of clouds** — the promise of GNSS reflectometry (e.g. ESA HydroGNSS).

| | |
|---|---|
| ![Lead time](docs/figures/fig2_lead_time.png) | ![Early warning](docs/figures/fig4_early_warning.png) |
| ![Robustness](docs/figures/fig6_robustness.png) | ![L-band](docs/figures/fig5_lband_timeseries.png) |

![Sample](docs/figures/fig3_map.png)

## Research question (Phase 1)

After the drought years 2018–2020, large parts of Germany's forests lost their canopy.
Optical indices (NDVI, NDMI) typically react only when damage is already visible.
Microwave signals respond to vegetation water content and structure — **do they react
earlier, and by how many months?** Does this differ between broadleaf and coniferous forest?

| | |
|---|---|
| Reference for damage | DLR Forest Canopy Cover Loss (FCCL), monthly, 10 m, 2017-09 – 2025-10 (Thonfeld et al. 2026) |
| Radar | Sentinel-1 GRD, VV / VH / VH-VV ratio, σ⁰ (ellipsoid), ascending relative orbit 15 (≈18:15 local time, constant incidence angle, 97.5 % of points), monthly mean, 2016 – 06/2022; plus descending orbit 66 (≈06:30) 2017 – 06/2022 for the morning–evening difference |
| Optical | Sentinel-2 L2A, NDVI / NDMI, SCL cloud mask, monthly median |
| Climate | ERA5-Land soil moisture (0–7, 7–28 cm), temperature, water balance; z-scores vs. 1991–2020 |
| Leaf type | Copernicus HRL Dominant Leaf Type (CLMS VLCC) |
| Sample | 1,747 points: damaged 2019–2021 (conifer 500, broadleaf 247 — damaged broadleaf is rare, ≈ 3 % of loss area) vs. stable (500 each), homogeneous 50 m patches, ≥ 300 m spacing, leaf-type purity ≥ 70 % |
| L-band | VODCA v2 L-band VOD (TU Wien), 0.25°, 2010–2021 |

### Method

1. **Control-normalised anomalies.** Each signal is expressed as a z-score relative to stable
   forest of the same leaf type in the same month, after removing a per-pixel offset from
   the baseline years (S1: 2016–2017, S2: 2017). This removes phenology, common weather,
   sensor changes (Sentinel-1B loss 12/2021, S2 processing baseline 2022) and
   pixel-constant terrain effects.
2. **Superposed epoch analysis.** Time series aligned to each point's month of canopy loss
   (−24 … +6 months).
3. **First detection & lead time.** First month with |z| ≥ 2 for two consecutive months;
   false-alarm rate estimated on stable points with pseudo loss dates.
4. **Early-warning model.** Random forest (damaged vs. stable) 3, 6 and 12 months before
   canopy loss with radar, optical, climate and combined features; spatial block
   cross-validation (10 km tiles) to avoid spatial leakage.

### Known limitations (and why they matter)

- **Optical reference.** The DLR FCCL loss date is itself derived from optical data
  (Sentinel-2/Landsat). NDVI firing in the loss month is therefore partly built in; the
  NDMI lead of 6–8 months is not, but the comparison is not fully independent.
- Monthly averages of single orbits (evening 15, morning 66) — sub-monthly dynamics and
  same-day morning/evening pairs are not captured.
- S2 baseline is a single year (2017); broadleaf damaged sample is small (n = 247);
  2.5 % of points lie outside orbit 15 and have no radar data.

- **C-band vs. L-band.** Sentinel-1 (5.6 cm) interacts mostly with the upper canopy and
  is sensitive to leaf/needle moisture *and* structure; it cannot separate the two cleanly.
  L-band and GNSS reflectometry (e.g. HydroGNSS) penetrate deeper and are more directly
  linked to vegetation water content — which is exactly the gap this pilot points to.
- Rain/dew and frozen conditions affect backscatter; monthly averaging and the stable
  control reduce, but do not remove this.
- Optical gaps in winter delay optical detection — the lead time is therefore also
  reported relative to the independent DLR loss date.
- FCCL includes salvage/sanitary logging; the "loss month" can lag the physiological
  death of trees.

## Phase 2 – Practical maps for forest management

Monthly NDMI/NDVI maps and statistics per district (Landkreis), 2017–2026, later served
from PostGIS (`drought_radar.s2_openeo zonal|raster`).

## Usage

```bash
conda activate drought-radar
python -m drought_radar.aoi                 # Hessen boundaries (BKG VG250)
python -m drought_radar.openeo_common       # one-time openEO login (device code)
bash scripts/run_phase1.sh test             # small test run, few credits
bash scripts/run_phase1.sh full             # full Phase 1
python -m drought_radar.robustness          # sensitivity analysis + bootstrap CIs
```

Docker (reproducible environment, verified to reproduce all results exactly; credentials are mounted, never baked into the image):

```bash
docker build -t drought-radar .
docker run --rm -u "$(id -u):$(id -g)" -v "$PWD/data:/app/data" -v "$PWD/outputs:/app/outputs" drought-radar
```

Synthetic end-to-end test (no downloads), with a known built-in signal
(radar −6 months, optical −2 months):

```bash
DR_DATA_DIR=/tmp/syn/data DR_OUTPUT_DIR=/tmp/syn/out python scripts/make_synthetic.py
DR_DATA_DIR=/tmp/syn/data DR_OUTPUT_DIR=/tmp/syn/out python -m drought_radar.analysis
```

## Data sources & licences

- DLR FCCL: Thonfeld, F. et al. (2026), *Int. J. Appl. Earth Obs. Geoinf.* 146, 105157;
  data DOI 10.15489/ef9wwc5sff75, CC BY 4.0
- Copernicus Sentinel-1/-2 data, Copernicus Land Monitoring Service, ERA5-Land (C3S)
- VODCA v2: Zotta, R.-M. et al. (2024), *Earth Syst. Sci. Data* 16, 4573–4617;
  data DOI 10.48436/t74ty-tcx62, CC BY 4.0
- Administrative boundaries: © GeoBasis-DE / BKG, dl-de/by-2-0

## Use of AI tools

Code was developed with the assistance of an AI coding assistant (Claude, Anthropic).
Research design, data choices and interpretation were reviewed by the author; all
numbers are reproducible from the scripts in this repository.
