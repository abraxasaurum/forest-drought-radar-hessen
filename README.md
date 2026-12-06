# Forest Drought Radar Hessen

**Does radar see drought stress before the forest visibly dies?**

Monitoring forest drought stress in Hessen (Germany) with open Copernicus data, computed
server-side with [openEO on the Copernicus Data Space Ecosystem](https://dataspace.copernicus.eu).

> Status: pipeline implemented and validated on synthetic data; real-data results pending.

## Research question (Phase 1)

After the drought years 2018–2020, large parts of Germany's forests lost their canopy.
Optical indices (NDVI, NDMI) typically react only when damage is already visible.
Microwave signals respond to vegetation water content and structure — **do they react
earlier, and by how many months?** Does this differ between broadleaf and coniferous forest?

| | |
|---|---|
| Reference for damage | DLR Forest Canopy Cover Loss (FCCL), monthly, 10 m, 2017-09 – 2025-10 (Thonfeld et al. 2026) |
| Radar | Sentinel-1 GRD, VV / VH / VH-VV ratio, σ⁰, single orbit direction, monthly mean |
| Optical | Sentinel-2 L2A, NDVI / NDMI, SCL cloud mask, monthly median |
| Climate | ERA5-Land soil moisture (0–7, 7–28 cm), temperature, water balance; z-scores vs. 1991–2020 |
| Leaf type | Copernicus HRL Dominant Leaf Type (CLMS VLCC) |
| Sample | ~2 000 points: damaged 2019–2021 vs. stable forest × broadleaf / coniferous, homogeneous 50 m patches, ≥ 300 m spacing |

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
- Administrative boundaries: © GeoBasis-DE / BKG, dl-de/by-2-0
