# Pipeline report — bike fitting dissertation study

## Overview

The study is a within-subjects crossover design with approximately 51 participants. Each participant completed three sessions:

- **Session 1** — FTP ramp test only (not analysed in the main notebooks)
- **Session 2** — 20-minute cycling trial in the participant's own self-selected fit
- **Session 3** — 20-minute cycling trial in a fitter-adjusted fit

The primary research question is whether males and females respond differently to professional bike fitting across kinematic, metabolic, neuromuscular, and pressure-distribution outcomes. The pipeline processes five independent data modalities (demographics/anthropometrics, Borg RPE, COSMED metabolic gas exchange, Theia3D markerless motion capture, and the custom multi-sensor platform) before combining everything for the gender analysis.

---

## Repository structure

```
/
├── site-data/          raw JSON from custom platform (~1.3 GB per file, ~90 files)
├── cosmed/             breath-by-breath .xlsx exports from COSMED metabolic cart
├── demo/               session-1 participant intake form (.xlsx)
├── borg/               manually recorded Borg CR10 RPE scores (.xlsx)
├── mo-cap/             Theia3D pose-matrix JSON + Qualisys timing TSV files
├── processed/          all pipeline outputs (regenerated; excluded from git)
│
├── config.yaml         sensor-to-location mappings (Trigno IDs, Moxy MACs)
├── requirements.txt    pinned Python dependencies
├── run_notebooks.ps1   PowerShell: create venv, install deps, run all notebooks in order
│
└── notebooks/
    ├── 01_demographics.ipynb
    ├── 02_borg_rpe.ipynb
    ├── 03_cosmed.ipynb
    ├── 04_mocap.ipynb
    ├── 05_site_data.ipynb
    ├── 06_gender_analysis.ipynb
    └── 07_feature_fusion_ml.ipynb
```

---

## Step 1 — Demographics (`01_demographics.ipynb`)

**Source:** `demo/session-1-form.xlsx`  
**Output:** `processed/demographics.csv`

The intake form contains approximately 38 columns collected via a web form at session 1. Cleaning proceeds in the following order:

1. **Column renaming** — all ~38 raw field names mapped to consistent snake_case keys via an explicit dictionary (`COL_MAP`). Identifying columns (`Email`, `Name`, and a duplicate `Name (to be deleted)`) are dropped.

2. **Type coercion** — `participant_id` parsed to integer; all anthropometric fields (height, weight, leg length, torso length, arm length) coerced to float; date-of-birth and form timestamps parsed to datetime.

3. **Free-text cycling hours per week** — a regex parser handles written ranges ("1-2" → 1.5 midpoint), zero-words ("none", "no" → 0.0), and unit variants ("4 hrs", "6 h"). Unresolvable strings are set to NaN and flagged.

4. **Resting heart rate** — a separate field often contains annotation text alongside the number ("60 - not working well"). Unreliable readings matching patterns like "not working", "no reading", "monitor cutting" are extracted, the numeric value retained, and a boolean `resting_hr_reliable` flag added.

5. **Shoe size standardisation** — raw values may be UK, EU, or US sizes. A sex-aware conversion function maps all to EU (UK + 33 for males, UK + 32 for females; US conversion handled separately). Ambiguous entries flagged.

6. **Derived columns** — `age_years` computed from date-of-birth and form completion date; `w_per_kg` (functional threshold power per kilogram) derived from the cleaned `ftp_w` and `weight_kg` fields.

7. **Sanity checks** — missing-value counts printed; implausible ranges flagged (height 140–220 cm, weight 40–130 kg, FTP 50–700 W, etc.) without removing data.

The final CSV has one row per participant and is the join key for all downstream notebooks via `participant_id`.

---

## Step 2 — Borg RPE (`02_borg_rpe.ipynb`)

**Source:** `borg/borg.xlsx`  
**Outputs:** `processed/borg_rpe.csv`, `processed/borg_power_drops.csv`

The Excel file has a non-standard layout: rows 0–2 are label rows, the real headers are on row 3, and session 2 and session 3 data are arranged side-by-side. The notebook handles this as follows:

1. **Manual header assignment** — file read with `header=None`; column names assigned from a hard-coded list that encodes the side-by-side structure (`s2_rpe_4m`, `s2_rpe_9m`, `s2_rpe_14m`, `s2_rpe_19m`, …, `s3_rpe_4m`, …).

2. **Scale validation** — the scale used is Borg CR10 (0–10, 0.5 steps), not the more common 6–20 scale. Values outside 0–10 or not on 0.5 increments are flagged but not removed (partial attendance is valid data).

3. **Long-format melt** — a `melt_session()` helper creates a separate long table for each session (rows: participant × timepoint) then concatenates. Final columns: `participant_id`, `session`, `time_min` (4/9/14/19), `rpe`.

4. **Power drop parsing** — a separate column records when the ERG power had to be manually reduced. A `parse_drop_times()` function handles varied formats ("10, 14", "x3", "~12"), producing a `drop_times_min` list and `drop_amount_w` per session per participant. Stored as a separate CSV; a boolean `power_drop_before` flag is merged back into the RPE table.

5. **Sex merge** — `sex_assigned` from `demographics.csv` merged in for stratified visualisation.

---

## Step 3 — COSMED metabolic gas exchange (`03_cosmed.ipynb`)

**Source:** `cosmed/participant-N-session-N.xlsx` (~90 individual files)  
**Outputs:** `cosmed_s2_timeseries.csv`, `cosmed_s3_timeseries.csv`, `cosmed_summary.csv`, `cosmed_metadata.csv`

COSMED exports are Excel files with a 7-row metadata header block followed by breath-by-breath rows. The pipeline must handle both the header and timeseries in a single pass:

1. **Metadata extraction** — rows 1–7 contain test date, barometric pressure, ambient temperature, relative humidity, and STPD correction factor. Extracted by row index into a metadata dict.

2. **Data location** — the data rows start where column J first contains a `datetime.time` object. A scan loop finds this row index dynamically rather than using a fixed offset, because the header size varies slightly between exports.

3. **Time column conversion** — COSMED exports time as `datetime.time` objects or `timedelta`. A `time_to_seconds()` helper converts both to total seconds from test start.

4. **Completeness flag** — a test is marked complete if its `t_max` ≥ 1100 seconds (~18.3 minutes). Incomplete tests are retained but flagged; they contribute data up to their end time.

5. **Epoch averages** — for each participant, per-session means are computed over four five-minute windows (0–5, 5–10, 10–15, 15–20 min) plus a "last 5 minutes" window. Epoch variables include: Rf (respiratory frequency), VT (tidal volume), VE (minute ventilation), VO₂, VCO₂, RQ, VO₂/kg, ventilatory equivalents, end-tidal O₂/CO₂, energy expenditure, substrate use, and cadence from the COSMED ergometer channel.

6. **File parsing** — a `parse_filename()` regex extracts `participant_id` and `session` from the filename stem, then all participants are looped and stacked into per-session timeseries DataFrames.

> **Known issue:** `participant-36-session-2-defo.xlsx` exists alongside a plain version. The canonical file needs manual confirmation before analysis.

---

## Step 4 — Motion capture (`04_mocap.ipynb` + `mocap.py`)

**Source:** `mo-cap/participant-N-session-N.json` (Theia3D), `mo-cap/participant-N-session-N.tsv` (Qualisys timing)  
**Outputs:** `mocap_angles_pN_sN.csv`, `mocap_cycles_pN_sN.npy`, `mocap_cycle_means.csv`, `mocap_metadata.csv`

The mocap data is markerless (Theia3D) processed at 100 Hz. Each JSON contains a list of body segments, each with a `pose` array of 16-element flattened 4×4 homogeneous transformation matrices (one per frame).

### `mocap.py` — joint angle computation

**`load_joint_angles()`**
- Reads the JSON; extracts the segments list and frame rate from `data.subjects[0].segments` and `trial.frame_rate`.
- `_parse_segment_poses()` iterates every segment, checks each pose for validity (exactly 16 elements), forward-fills invalid frames from the last known good pose, and reshapes to `(N, 4, 4)` arrays.
- For each of 18 predefined joint pairs (knee, hip, ankle, toe, elbow, shoulder, wrist, neck, head, spine) the relative rotation is computed: `R_relative = inv(R_proximal) @ R_distal`. Euler angles (yaw/pitch/roll in degrees) are extracted from this relative rotation matrix via `arctan2` and `arcsin`. This yields 54 columns (18 joints × 3 components).

**`apply_lowpass_filter()`**  
A zero-phase 4th-order Butterworth filter at 6 Hz is applied to all joint angle columns. The 6 Hz cutoff removes high-frequency noise while preserving all physiologically meaningful motion (cadence ~1.5 Hz, harmonics up to ~5 Hz). Forward- and back-fill are applied before filtering to handle any NaN gaps without filter edge artefacts.

**`estimate_crank_angle_mocap()`**  
TDC (top dead centre, leg fully extended) is identified as minima of the right knee flexion angle using `scipy.signal.find_peaks` with a minimum inter-peak distance corresponding to 150 RPM. Between consecutive TDC events, the crank angle is linearly interpolated from 0° to 360°. Cycles outside 400–1000 ms (60–150 RPM) are discarded.

**`extract_crank_cycles()`**  
The first and last 60 seconds are trimmed (spin-up and cool-down). Each crank cycle is detected from wrap-around crossings in the crank angle signal. Valid cycles are binned into 36 crank-angle bins (10° each) and the mean joint angle per bin per cycle is recorded. The output is a `(n_cycles, 36, n_joints)` array, saved as `.npy`.

### Qualisys TSV files

These are timing-only exports with no marker data (`NO_OF_MARKERS = 0`). Each file contains a frame index and absolute timestamp at 100 Hz. Their only purpose is to anchor the Theia3D JSON (which uses a frame counter starting at zero) to the absolute wall-clock time of the session, so that the mocap can be aligned with the COSMED and site-data timeseries.

> **Note:** The Theia3D JSON files have not yet been generated — notebook 04 is complete but is waiting for those files before it can be run.

---

## Step 5 — Site data / custom platform (`05_site_data.ipynb`)

**Source:** `site-data/participant-N-session-N.json` (~1.3 GB each, ~90 files)  
**Outputs:** `site_metadata.csv`, `emg_summary.csv`, `moxy_summary.csv`, `bike_summary.csv`, `pressure_means.csv`

This is the most technically complex part of the pipeline. The custom platform streams data from fourteen sensor types simultaneously into a single JSON file.

### JSON structure

The file has a flat header with session metadata (trial ID, session ID, username, date, duration, bike adjustments, sensor placement lists) followed by a `sensorData` field. `sensorData` is an array-of-arrays: the outer array groups packets by sensor type, and each inner array holds all packets for that type. Each packet has at minimum a `sensor_type` integer and a `timestamp` in Unix milliseconds.

### Sensor type reference

| Code | Sensor | Key fields |
|------|--------|-----------|
| 1 | Pressure — saddle | `sensor_data` (20×20 matrix) |
| 2 | Strain — seatpost | `strain_0`, `strain_1`, `strain_2` |
| 3 | Pressure — left foot | `sensor_data` (20×20 matrix) |
| 4 | Pressure — right foot | `sensor_data` (20×20 matrix) |
| 5 | Pressure — handlebar | `sensor_data` (20×20 matrix) |
| 6 | Bike (ANT+ ERG) | `Power` (W), `RPM`, `Torque` (cumulative), `Crank Revolutions`, `Crank Time` |
| 8 | Heart rate | `Heart Rate` (bpm) |
| 9 | Strain — handlebar | `strain_0`, `strain_1`, `strain_2` |
| 10 | Trigno EMG+IMU | `data[sensor_id][EMG 1 / ACC X/Y/Z / GYRO X/Y/Z]` @ 1259 Hz |
| 11 | Moxy NIRS | `total_hgb_concentration` (tHb), `current_saturated_hgb_percent` (SmO₂) |
| 13 | Pedal | `Balance` (% left), `Power` (W) |
| 14 | Respiration belt | `sensor_0`, `sensor_1` |

### Streaming approach

The files are approximately 1.3 GB each. Loading with `json.load()` would require ~8 GB RAM per file. The notebook uses `ijson.items(f, 'sensorData.item.item')` to stream packets one at a time, dispatching each to the appropriate collector based on `sensor_type` — **one pass per file** for all sensor types simultaneously. This mirrors the approach used in the collaborator's v2 codebase and is approximately 11× faster than the earlier approach of making a separate pass per sensor type.

### Per-sensor processing

**Metadata (§1–2)**  
A separate fast pass reads only the JSON header (stops before `sensorData`) to collect session-level metadata: trial ID, duration, `bikeAdjustments`, `trignoPositions`, `moxyPositions`, and user fields. Stored in `site_metadata.csv`.

**Bike (type 6)**  
`Power` (W) filtered to 0–1500 W; `RPM` filtered to 0–200 RPM. Last-5-minute means saved to `bike_summary.csv`.

**Heart rate (type 8)**  
`Heart Rate` filtered to 30–220 bpm. Last-5-minute mean included in `bike_summary.csv`.

**Pedal (type 13)**  
`Balance` is % left-side power. Asymmetry index = `|Balance − 50| × 2` (0 = perfect symmetry). Last-5-minute means saved to `bike_summary.csv`.

**Moxy (type 11)**  
Each packet identifies the sensor by a device MAC address. The last 4 hex digits of the MAC are looked up in `config.yaml` → `mappings.moxy.defaults` (with per-participant overrides) to resolve anatomical location. The two output channels are `total_hgb_concentration` (tHb, g/dL) and `current_saturated_hgb_percent` (SmO₂, %). Last-5-minute means per location saved to `moxy_summary.csv` as columns `last5min_{loc}_saturated` and `last5min_{loc}_total_hgb`.

**Trigno EMG (type 10)**  
Each packet carries a `data` dict keyed by sensor ID. Only the `EMG 1` channel is retained during streaming; ACC and GYRO channels are discarded immediately to bound memory. Sensor IDs are looked up in `config.yaml` → `mappings.trigno.defaults` (zero-padding stripped: `"01"` → `"1"`).

A rolling 6-minute deque keeps only the most recent packets; at the end of the pass, packets from the last 5 minutes are concatenated per muscle and processed through the EMG envelope pipeline:
1. Z-score (removes DC offset and inter-electrode gain differences)
2. 4th-order zero-phase Butterworth high-pass at 5 Hz (removes pedalling-frequency motion artefacts)
3. Full-wave rectification
4. 4th-order zero-phase Butterworth low-pass at 20 Hz (smooth linear envelope)

Amplitude is not min-max normalised so cross-session and cross-muscle recruitment ratios remain comparable. Last-5-minute mean envelopes saved to `emg_summary.csv` as columns `last5min_{loc}_emg`.

**Pressure (types 1, 3, 4, 5)**  
Each packet's 20×20 matrix is accumulated into a running mean during the single pass. The time-averaged pressure map (400 values) per location per participant/session is saved to `pressure_means.csv`. A visualisation cell reshapes each row back to 20×20 for heat-map display.

---

## Step 6 — Gender analysis (`06_gender_analysis.ipynb`)

**Source:** all `processed/` CSVs  
**Outputs:** `gender_stats_summary.csv`, `mixed_anova_results.csv`, `cci_anova_results.csv`, `vo2_slope_ge.csv`, `threeway_anova_results.csv`, `effect_sizes_summary.csv`

This notebook loads all processed modality CSVs and performs the full statistical analysis in 33 sections.

### Descriptive statistics (§1–2)

Group characteristics tabulated by sex: age, height, weight, FTP, W/kg, cycling hours/week. Baseline differences tested with Mann-Whitney U (Shapiro-Wilk normality gates the choice between t-test and Mann-Whitney).

### Primary modality analyses (§3–9)

Wilcoxon signed-rank tests (paired, within sex) for the session effect on each modality: RPE across four timepoints, COSMED epoch means (VO₂/kg, VE, RQ), EMG per muscle, Moxy SmO₂ per site, bike power and cadence, and kinematics crank cycle profiles. Cohen's d_z (paired) or d (independent) computed as the effect size for each test. Results accumulated in a `stat_results` list throughout all sections.

### Visualisation sections (§10–23)

| § | Plot |
|---|------|
| 11 | Data completeness heatmap across participants and modalities |
| 12 | Individual trajectory spaghetti plots per modality |
| 13 | Change score violin + strip plots with Mann-Whitney tests on deltas |
| 14 | COSMED five-minute epoch time courses by sex × session |
| 15 | RPE four-timepoint profiles by sex × session |
| 16 | Effect size forest plot (Cohen's d, all tests) |
| 17 | Anthropometric violin plots by sex |
| 18 | Spearman correlation matrix of key outcome variables |
| 19 | Lower limb joint angles across crank cycle by sex × session |
| 20 | Moxy SmO₂/tHb time courses by sex × session |
| 21 | Per-muscle EMG box + strip plots by sex × session |
| 22 | Full formatted statistics table |
| 23 | Six-panel publication-quality summary figure |

### Statistical rigour sections (§24–27)

- **§24** — Shapiro-Wilk normality testing per cell with parametric vs non-parametric decision table
- **§25** — Benjamini-Hochberg FDR correction and Bonferroni correction across the family of tests within each modality, with a p-value scatter plot comparing raw vs corrected thresholds
- **§26** — Percentile bootstrap confidence intervals (n = 2000 resamples, α = 0.05) on the sex difference in change scores for key variables
- **§27** — Full analysis summary table and output file checklist

### Primary ANOVA sections (§28–33)

**§28 — Bike configuration changes**  
Saddle height, fore-aft, reach, and bar height deltas (S3 − S2) reported by sex. Wilcoxon test of each delta against zero. Grouped bar chart.

**§29 — 2×2 mixed ANOVA (primary analysis)**  
`pingouin.mixed_anova()` applied to each key dependent variable. Within-subjects factor = condition (session 2 vs 3); between-subjects factor = sex. The condition × sex interaction is the critical test. Partial η²p reported for every effect.

**§30 — Co-contraction index (Chapman method)**  
For each antagonist pair (quadriceps–hamstrings, tibialis anterior–gastrocnemius):

```
CCI = (2 × min(a, b) / (a + b)) × 100
```

where *a* and *b* are mean EMG RMS amplitudes. Computed per participant per session, tested with a 2×2 mixed ANOVA.

**§31 — VO₂ slow component slope and gross efficiency**  
Linear regression of VO₂ on time over minutes 5–20 as a proxy for the metabolic slow component. Gross efficiency = `(mechanical power × 60) / (net VO₂ × 20.9 kJ/L) × 100`. Both variables tested with 2×2 mixed ANOVA.

**§32 — Three-way ANOVA (condition × sex × experience)**  
Experience (novice / experienced; threshold = 5 cycling hours/week) added as a second between-subjects factor. Implemented via OLS through statsmodels using subject means per condition. Power caveat documented: with ~12–13 participants per cell, the study is underpowered for three-way interactions; effect sizes (η²p) are more informative than p-values.

**§33 — Effect size summary**  
Collates partial η²p from all ANOVA effects and Cohen's d from pairwise comparisons into a single table with magnitude labels (η²p: small ≥ 0.01, medium ≥ 0.06, large ≥ 0.14; d: small ≥ 0.2, medium ≥ 0.5, large ≥ 0.8).

---

## Step 7 — Feature fusion and ML (`07_feature_fusion_ml.ipynb`)

**Source:** all `processed/` CSVs  
**Outputs:** `feature_matrix.csv`, `pca_biplot.png`, `crossmodal_correlations.png`, `crossmodal_spearman.csv`, `xcorr_lag.csv`, `rf_feature_importances.csv`, `rf_feature_importance_comparison.png`

### Feature matrix construction (§2)

One row per participant per session. Summary features assembled from all modalities: COSMED last-5-minute VO₂/kg, VE, RQ; VO₂ slope; RPE at minute 19; per-muscle EMG RMS; per-site SmO₂; mean power and cadence; peak joint angles and ranges. The feature matrix operationalises the multi-modal fusion approach described by Katmah et al. and Wu et al.

### PCA biplot (§3)

Missing values imputed by column mean; features standardised to zero mean and unit variance. Two principal components extracted. Points coloured by sex and shaped by condition (pre-fit vs post-fit). Loading arrows for the top 5 features by PC1 loading show which variables drive the separation. A clean separation of sessions in PC space, or a sex-differentiated separation pattern, provides direct evidence for the multi-modal hypothesis.

### Cross-modal Spearman correlations (§4)

For each participant, delta scores (S3 − S2) are computed for every feature. Spearman correlation is calculated between all pairs of delta scores across participants. This directly tests the Millour et al. claim that single-modality analysis is insufficient: if change in co-contraction reliably correlates with change in VO₂ slope, or change in pelvic tilt correlates with change in saddle pressure distribution, the modalities are measuring inter-related aspects of the same underlying response.

### Cross-correlation analysis (§5)

For each participant and session, the cadence timeseries (biomechanical) and heart rate timeseries (metabolic) are cross-correlated with lags from 0 to 30 seconds. The lag at peak correlation is recorded. This addresses the temporal registration problem raised by Procházka et al.: a naive time-aligned analysis would misattribute the metabolic response to the wrong biomechanical state if there is a systematic multi-second delay. Whether the optimal lag differs by sex or condition is a secondary finding.

### Random forest classifier (§6–7)

A `RandomForestClassifier` (500 trees, class-weight balanced) is trained separately for male and female participants to classify pre-fit vs post-fit condition from the feature vector. Leave-one-out cross-validation is used because of the small per-sex sample size. The classification accuracy is reported but is not the primary outcome — the feature importance rankings are. If the female classifier assigns high importance to gluteal co-contraction and pelvic tilt while the male classifier assigns it to knee angle and power, this constitutes quantitative evidence for the "kinematically invisible" hypothesis: that female responses to bike fitting manifest in neuromuscular co-ordination patterns rather than obvious kinematic changes.

---

## Supporting infrastructure

### `config.yaml`

Maps Trigno sensor IDs (0–18) to anatomical location keys (left/right quad outer, hamstring, glute, calf, lat, quad inner, shin, lower back) and Moxy MAC addresses (last four digits) to locations. Per-participant, per-session overrides can be added when a sensor was moved between sessions. This file is the single source of truth for sensor placement and is loaded once at the top of `05_site_data.ipynb`.

### `.gitignore`

Excludes all raw data directories (`site-data/`, `cosmed/`, `demo/`, `mo-cap/*.json`), all pipeline outputs (`processed/`), Python bytecode, Jupyter checkpoint directories, virtual environments, and `.claude/`. The Qualisys TSV files (`mo-cap/*.tsv`) are explicitly un-ignored because they are small and contain no participant-identifiable data. The repository therefore contains only code and can be safely pushed to GitHub.

### `requirements.txt`

Pins minimum versions for: `numpy`, `pandas`, `scipy`, `pingouin` (Wilcoxon, Mann-Whitney, effect sizes, normality tests), `statsmodels` (OLS, ANOVA, multiple-comparison correction), `scikit-learn` (StandardScaler, PCA, RandomForest, imputation), `matplotlib`, `seaborn`, `openpyxl` (XLSX reading), `lxml` (XML parsing for COSMED), `ijson` (streaming JSON for site-data), `pyyaml` (config.yaml loading), `jupyter`, `ipykernel`, `nbformat`, `nbconvert`.

### `run_notebooks.ps1`

PowerShell script that automates the full pipeline: creates (or reuses) a `.venv` virtual environment, installs `requirements.txt`, registers a Jupyter kernel named `DissData (venv)` so VS Code shows the correct environment, then executes each notebook in order via `jupyter nbconvert --execute --inplace`. Outputs are saved in-place so the notebooks contain results when opened. Accepts `-Notebooks "5,6"` to run a subset and `-SkipInstall` to skip pip when the environment is already current.

---

## Known limitations and open items

| Item | Status |
|------|--------|
| Theia3D JSON files not yet generated | Notebook 04 is ready; awaiting upload to `mo-cap/` |
| Cadence normalisation is empirical (scaled to 90 RPM median) | Needs encoder counts-per-revolution for the specific trainer model |
| Bike torque in proprietary cumulative units | Needs strain gauge calibration coefficients → `calibration/strain_calibration.csv` |
| Co-contraction index column names in §30 | `MUSCLE_MAP` dict uses placeholder names; update to match actual EMG column names once nb05 has run |
| Bike config delta columns in §28 | `BIKE_FIT_PAIRS` dict uses placeholder names; update to match actual demographics CSV columns |
| Participant 36 session 2 COSMED file | Confirm `-defo` vs plain version before analysis |
| MVC trials for EMG normalisation | Not confirmed whether collected; if not, z-score envelope is the normalisation |
| Moxy MAC "1111" seen in participant-15 | Added to `config.yaml` as `left_quad_outer`; verify placement for other participants |
