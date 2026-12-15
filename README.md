# Forest Drought Radar Hessen

Forest damage and drought stress in Hessen (Germany), from open satellite data.

- **Phase 1 – Research:** does radar see drought stress before the forest visibly dies?
  → [Key result](#phase-1--key-result)
- **Phase 2 – Map service:** where and when Hessen lost forest canopy, as WMS/WFS with PostGIS,
  GeoServer and a QGIS project (proof of concept)
  → [Go to the map service](#phase-2--forest-damage-map-service-for-hessen-proof-of-concept) ·
  [Kurzanleitung auf Deutsch](docs/Anleitung_Forstamt.md)

![Share of forest lost per square kilometre in Hessen, 2017–2025](docs/figures/phase2/qgis_wms_hessen.png)

*Share of forest lost per km², September 2017 to October 2025, in the QGIS project of Phase 2.
Data: DLR FCCL (CC BY 4.0), © GeoBasis-DE / BKG (dl-de/by-2-0); background © OpenStreetMap
contributors.*

> Status (Dec 2026): Phase 1 is complete on real data (1,747 points), including the
> morning–evening (diurnal) Sentinel-1 comparison; the satellite time series are computed
> server-side with [openEO on the Copernicus Data Space Ecosystem](https://dataspace.copernicus.eu).
> Phase 2 runs as a local proof of concept. A side test,
> [Phase 1b](#phase-1b--cygnss-feasibility-southern-iberia), checks GNSS-R (CYGNSS) in southern
> Iberia; the reference there includes harvest and fire, so it tests the response to major
> disturbances, not drought mortality.

## Phase 1 – Key result

**Does radar see drought stress before the forest visibly dies?**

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

Skill = hit rate − false-alarm rate (Youden-type index); not to be confused with the ROC-AUC of
the random forest below.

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
- Damaged and stable conifer points are partly in different regions (see the map). The
  control is formed per month and leaf type, not per region, so regional weather differences
  can explain part of the deviation. The spatial block cross-validation reduces this, but does
  not remove it.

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

## Phase 1b – CYGNSS feasibility (southern Iberia)

A short side test, done in about a day. Hessen is outside the CYGNSS coverage (±38° latitude),
so I moved the Phase 1 design to southern Iberia (36.0–37.8° N, 7.6–3.0° W), where forest was
disturbed during the 2022–23 drought. Three questions:

1. Does my processing of CYGNSS L1 reflectivity give a physically sensible signal at all?
2. Does that signal separate disturbed from stable forest before the disturbance, compared with
   Sentinel-1 and Sentinel-2 at the same sites?
3. Does it at least see the disturbance afterwards?

Code is in `src/drought_radar/gnssr/`. The Phase 1 analysis functions are imported unchanged,
and the Hessen results above are not affected.

### Results

**1. Sanity check: CYGNSS follows soil moisture.** Wetter soil has a higher dielectric constant
and reflects more L-band signal, and a canopy should weaken that link. I fixed this expectation
before running the test and did not tune anything afterwards. For each 5 km cell I correlated
monthly anomalies of CYGNSS reflectivity with ERA5-Land soil moisture (0–7 cm), 2019–2023:

| Cells | n | Median r per cell [95 % CI] | r of regional mean |
|---|---|---|---|
| Open land (forest < 10 %) | 781 | 0.29 [0.27–0.32] | 0.58 |
| Forest (≥ 30 %) | 190 | 0.16 [0.13–0.21] | 0.42 |

![Positive control: CYGNSS vs soil moisture](docs/figures/phase1b/fig4b_positive_control.png)

The positive correlations are consistent with CYGNSS sensitivity to soil-moisture variability. The
weaker relationship over forest is compatible with vegetation attenuation, but differences in
surface conditions and the coarse ERA5-Land reference prevent attributing it uniquely to the
canopy. Two caveats: CYGNSS is low in
early 2019 in both groups (possibly calibration), and ERA5-Land (~9 km) is a rough reference itself.

**2. Early warning.** No statistically robust early-warning signal was detected under the available
spatial, temporal and sampling conditions (29 damaged / 39 stable cells, CI includes zero). The
CYGNSS skill is 0.07 [−0.13–0.33] (28 % hits at least 3 months ahead, 21 % false alarms). This is
not evidence that GNSS-R cannot provide an early signal in general: few cells have enough data
(see coverage below), and the interval is wide enough to include a moderate skill.

Sentinel-1 is weak again (0.01–0.15). Sentinel-2 NDMI and NDVI drop 4–6 months before
the July reference date (skill 0.42–0.65). Because the reference here is annual, part of that
"lead" is simply disturbance that happened earlier in the year, so only the ranking of sensors
can be compared with Hessen, not the lead times.

![Phase 1b epoch curves](docs/figures/phase1b/fig1b_epoch.png)

| Unit | Signal | Hits / false alarms (≥ 3 months ahead) | Skill [95 % CI] |
|---|---|---|---|
| 5 km cells (29 damaged / 39 stable) | CYGNSS reflectivity | 28 % / 21 % | 0.07 [−0.13–0.33] |
| 5 km cells | ERA5-Land soil moisture | 24 % / 10 % | 0.14 [−0.06–0.36] |
| Conifer points (125 / 125) | S2 NDMI | 74 % / 10 % | 0.65 [0.54–0.76] |
| | S2 NDVI | 70 % / 7 % | 0.62 [0.54–0.72] |
| | S1 VH | 21 % / 6 % | 0.15 [0.07–0.24] |
| | S1 VV | 13 % / 8 % | 0.05 [−0.03–0.14] |
| Broadleaf points (125 / 125) | S2 NDMI | 57 % / 14 % | 0.42 [0.30–0.53] |
| | S2 NDVI | 58 % / 8 % | 0.50 [0.39–0.61] |
| | S1 VH, VV | 10–13 % / 9–10 % | 0.01–0.02 |

| | |
|---|---|
| ![Map](docs/figures/phase1b/fig2b_map.png) | ![Comparison with Hessen](docs/figures/phase1b/fig3b_compare_hessen.png) |

Compared with Hessen, the order is the same: optical first, C-band backscatter barely moving.
One difference: in the open Mediterranean woodland NDVI reacts as early as NDMI, probably
because soil and understorey make up much of the pixel.

**3. After the disturbance: reflectivity rises.** The 2022/23 forest fires, which are large and
abrupt, serve as a positive control for major post-disturbance signal changes. Expectation, set before looking at the data: once the canopy
is gone, less vegetation attenuates the signal, so reflectivity should rise relative to the
control. I compared the mean z-score 1–12 months after the reference date with months −24 to −13:

| Cells | n | Change after − before, minus stable control [95 % CI] |
|---|---|---|
| Burned (≥ 5 % of forest, median 18 %) | 22 | +0.80 z [0.37–1.23] |
| Non-fire disturbance (main analysis) | 29 | +0.76 z [0.39–1.18] |

![Fire control](docs/figures/phase1b/fig5b_fire_control.png)

Reflectivity goes up after fire and after the (mostly harvest) non-fire disturbance alike, while
the stable cells barely change (+0.07 to +0.09 z). The increase is consistent with a response to
major disturbance; contributions of canopy loss and altered soil-surface properties (roughness,
moisture, ash) cannot be separated here.

### Data and processing

| Data | Access | Volume / time |
|---|---|---|
| CYGNSS L1 v3.2 | PO.DAAC, OPeNDAP (DAP4) subsetting: first `sp_lat/sp_lon` every 10th sample, then only the samples over the area | every 2nd day 2019–2023, 7,072 granules, 4.8 GB transferred (full files ≈ 9 GB per day), 160 MB kept, ~70 min; a second pass for 37.8–38.55° N: 3.7 GB, 30 min |
| EFDA v2.1.1 (Viana-Soto & Senf 2024) | Zenodo, `spain.zip` | 5.5 GB, 4 layers used |
| Sentinel-1 GRD, ascending track 74; Sentinel-2 L2A | openEO on CDSE, two jobs per sensor (2020–21, 2022–23) | ~5 MB results, ~3 h server time |
| ERA5-Land monthly, 1991–2023 | CDS | ~5 MB |

- CYGNSS: `reflectivity_peak` from L1 v3.2 (effective reflectivity at the DDM peak, with antenna
  gain, ranges and transmitter power already corrected; Chew & Small 2018). Kept: Γ > 0,
  incidence ≤ 65°, receiver gain ≥ 0 dBi, no instrument or calibration flag set. I did not use an
  SNR threshold because it removed mostly the weak returns over dense canopy (46 % of the
  specular points remain). Linear incidence-angle correction, then the median per 5 km cell over
  a 3-month moving window; single months had too few points with every-second-day sampling.
  The 5-km grid is the aggregation and analysis scale, not the native spatial resolution of
  CYGNSS observations.
- Water: reservoirs give strong coherent reflections. As a provisional mask I dropped cells with more than 20 % coherent returns or a 2019–21 median above
  the 95th percentile of their group.
- Cells: 5 km grid in EPSG:3035, forest ≥ 30 %, CYGNSS values in at least 36 of 60 months.
  Damaged = top 15 % of disturbed share (at least 2.3 % of the forest disturbed in 2022/23);
  stable = less than 0.2 % disturbed and less than 2 % other disturbance 2015–2023.
- Coverage: CYGNSS orbits at 35° inclination. North of about 37.5° N almost all specular points
  are seen at the edge of the receive antenna (gain < 0 dBi: 16 % pass at 37.5–37.8°, 0–2 %
  further north) and are removed. A second download for 37.8–38.55° N therefore added almost
  nothing, and most of the Sierra Morena forest (north of the line on the map) could not be used.
  Of 691 forest cells, about 200 have enough data.
- Points: homogeneous 3 × 3 window at 30 m, at least 300 m apart, inside track 74, leaf type
  purity ≥ 70 % (Copernicus HRL), 125 per class and leaf type.
- Same control-normalised z-scores, epoch curves, first detection (|z| ≥ 2 for 2 months) and
  spatial block bootstrap as in Phase 1. Baseline years 2019–21 for cells, 2020–21 for points.

### Limitations and deviations

- EFDA is annual. The loss month is set to July of the disturbance year, so dates can be off by
  up to six months.
- In this area EFDA labels all 2022/23 disturbances as fire or harvest, none as wind/bark beetle.
  "Damaged" therefore means non-fire disturbance and includes ordinary harvest and salvage
  logging, not only drought mortality.
- Even in damaged cells only about 2 % of the forest is disturbed. A 5 km cell mostly contains
  intact forest, soil and other land cover, and CYGNSS reflectivity over land is dominated by
  soil moisture and roughness.
- Open point: the water mask is heuristic and provisional (it uses the CYGNSS signal itself, no
  external water map); JRC Global Surface Water is planned.
- Every second day only, and usable data only south of about 37.5° N; 29 damaged and 39
  stable cells in the early-warning test.
- A first version of this analysis counted cells without any CYGNSS data as "not detected";
  this is fixed (cells need at least 36 months of data).
- Mediterranean oak and pine woodland is not Central European beech and spruce forest.
- HydroGNSS: I have no data access yet, so it is not part of this test.

### Takeaway

I can process CYGNSS from L1 to a gridded, quality-controlled reflectivity product, and it
behaves plausibly: it correlates with soil moisture, less so over forest, and it rises after major
disturbance. At this sampling and analysis scale I found no robust signal before the disturbance. Separating the
vegetation part of the L-band signal from the soil part, at higher resolution, is what would be
needed, which is the question HydroGNSS and FROND address.

References for this part: Chew, C. & Small, E. (2018), Soil moisture sensing using spaceborne GNSS
reflections: comparison of CYGNSS reflectivity to SMAP soil moisture, *GRL* 45, 4049–4057;
Viana-Soto, A. & Senf, C. (2024), European Forest Disturbance Atlas, doi:10.5281/zenodo.13333034
(CC BY 4.0); CYGNSS Level 1 Science Data Record v3.2, PO.DAAC, doi:10.5067/CYGNS-L1X32.

## Next steps

- SNR-threshold sensitivity of the CYGNSS results (Phase 1b currently uses no threshold)
- Within-region comparison / leave-one-region-out for the conifer control in Hessen (Phase 1)
- JRC Global Surface Water mask instead of the heuristic one
- HydroGNSS over Central Europe, once data access is available

## Phase 2 – Forest damage map service for Hessen (proof of concept)

The DLR canopy-loss data as a map service that opens in a normal GIS: a 10 m raster with the year
of canopy loss, a 1 km heat map of the hardest-hit areas, district statistics in PostGIS, WMS/WFS
from GeoServer and a ready QGIS project.
It runs locally with Docker Compose. It is a proof of concept, not an operational service.

![Damage map in QGIS, served as WMS](docs/figures/phase2/qgis_wms_hessen.png)

*Share of forest lost per 1 km cell, September 2017 to October 2025, with district borders and
district totals. Cells with less than 10 ha of forest are left blank. Zooming in past 1:200,000
switches to the 10 m raster with the year of loss. Data: DLR FCCL (CC BY 4.0), © GeoBasis-DE / BKG (dl-de/by-2-0);
background © OpenStreetMap contributors.*

![Detail view](docs/figures/phase2/qgis_wms_detail.png)

*Zoomed in north of Dillenburg: year of canopy loss at 10 m, light blue (2017) to dark violet
(2025). Darker means later, not worse; only the yellow-to-red colours show the amount of loss.*

### Results

Of 866,100 ha of forest in Hessen, 72,500 ha (8.4 %) show consistent canopy loss between September
2017 and October 2025. The peak was 2020 (22,200 ha); by 2024 it had dropped to 2,000 ha.

| Rank | District | Forest (ha) | Canopy loss (ha) | Share of forest | Peak year |
|---|---|---|---|---|---|
| 1 | Hochtaunuskreis | 24,758 | 3,842 | 15.5 % | 2020 |
| 2 | Hersfeld-Rotenburg | 51,779 | 7,458 | 14.4 % | 2020 |
| 3 | Kassel (district) | 51,313 | 6,904 | 13.5 % | 2019 |
| 4 | Werra-Meißner-Kreis | 45,929 | 5,743 | 12.5 % | 2020 |
| 5 | Lahn-Dill-Kreis | 54,103 | 6,389 | 11.8 % | 2020 |

### Canopy moisture per district (NDMI)

As an add-on, the database holds the Sentinel-2 moisture index NDMI per district for May to
September 2017–2026. It is measured at 40 random points per district in forest without canopy loss
up to October 2025, so clear-cuts do not affect it (1,040 points, openEO, 156 credits).
The figure and the numbers below use June to September only: in May, NDMI mostly reflects how early
the leaves come out (for example the late spring of 2021).

![NDMI per district and year](docs/figures/phase2/ndmi_districts.png)

- **Between districts it is consistent.** Two random halves of the points give similar district
  differences (r = 0.77). Relative to the rest of Hessen, the northern districts became moister
  after 2019, while several Rhine-Main districts became drier.
- **For Hessen as a whole it is not a drought indicator.** The monthly anomaly hardly follows
  rainfall (DWD, June–September, Spearman ρ = 0.15, p = 0.34, 40 months). The dry summers of 2018
  and 2022 do not stand out, and 2025 is higher in every month for a reason I have not
  identified; a sensor or processing effect is possible.
- **Selection effect:** the points are in forest that survived, so the most stressed stands are
  missing by design. Differences are small (mostly within ±0.02 NDMI).

### Components

| Part | File |
|---|---|
| Raster (Cloud Optimized GeoTIFF) and district statistics | `src/drought_radar/phase2/products.py` |
| Heat map, share of forest lost per 1 km cell | `src/drought_radar/phase2/density.py` |
| NDMI per district: sampling, openEO jobs, figure, checks | `src/drought_radar/phase2/ndmi.py` |
| PostGIS schema, data, views (annual loss, trend, ranking) | `deploy/sql/` |
| Example queries: ranking, trend, last 12 months, distance search, NDMI | `deploy/queries.sql` |
| GeoServer layers and styles, published through the REST API | `deploy/geoserver/` |
| QGIS project | `deploy/qgis/waldschaden_hessen.qgz` |
| Short user guide for forestry staff (German) | [`docs/Anleitung_Forstamt.md`](docs/Anleitung_Forstamt.md) |

### Run it

Needs Docker with Compose, and QGIS for the project file. The raster (18 MB) is attached to the
[release](https://github.com/abraxasaurum/forest-drought-radar-hessen/releases/tag/phase2-v1.0).

```bash
git clone https://github.com/abraxasaurum/forest-drought-radar-hessen.git
cd forest-drought-radar-hessen
curl -fL --create-dirs -o outputs/phase2/forest_status_hessen.tif \
  https://github.com/abraxasaurum/forest-drought-radar-hessen/releases/download/phase2-v1.0/forest_status_hessen.tif
cp .env.example .env                 # then set your own passwords in .env
docker compose up -d                 # first start takes a few minutes
docker compose logs publish          # should end with three layers "ok" and 26 districts
docker compose exec -T db sh -c 'psql -U "$POSTGRES_USER" forest' < deploy/queries.sql
```

Then open `deploy/qgis/waldschaden_hessen.qgz` in QGIS, or add the WMS
`http://localhost:8080/geoserver/forest/wms` to any GIS. Database and GeoServer listen on
localhost only. `docker compose down -v` removes everything again.

### Notes and limits

- **Hotspot at the western border:** the dark red block in the north of the Lahn-Dill-Kreis ends at
  the state border because the map is clipped there. In the DLR data the loss continues on the
  other side: within 500 m of the border 44 % of the forest is lost in Hessen and 45 % beyond it.
- **Cause unknown:** canopy loss includes bark beetle, storm, drought and planned harvest.
- **What counts as loss:** only pixels that the DLR mask marks as consistent loss. 2017 and 2025
  are incomplete years.
- **Units:** the statistics use districts (Landkreise) because I found no openly available
  boundaries of the forest offices (Forstämter). The units can be switched to Forstamt boundaries
  by replacing the polygon layer and recomputing the statistics.
- **Other databases:** the SQL is largely portable (window functions, common table expressions).
  For Oracle Spatial it would have to be adapted: geometry type `SDO_GEOMETRY`, spatial functions
  and some PostgreSQL syntax. I have not tested it there.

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
- Monthly rainfall, regional averages: Deutscher Wetterdienst (DWD), Climate Data Center
- VODCA v2: Zotta, R.-M. et al. (2024), *Earth Syst. Sci. Data* 16, 4573–4617;
  data DOI 10.48436/t74ty-tcx62, CC BY 4.0
- Administrative boundaries: © GeoBasis-DE / BKG, dl-de/by-2-0

## Use of AI tools

Code was developed with the assistance of an AI coding assistant (Claude, Anthropic).
Research design, data choices and interpretation were reviewed by the author; all
numbers are reproducible from the scripts in this repository.
