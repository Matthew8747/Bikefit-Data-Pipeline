# Pipeline - Bike Fitting Dissertation Study

## Overview

The study is a within-subjects crossover design with approximately 51 participants. Each participant completed three sessions:

- **Session 1** -- FTP ramp test only (not analysed in the main notebooks)
- **Session 2** -- 20-minute cycling trial in the participant's own self-selected fit
- **Session 3** -- 20-minute cycling trial in a fitter-adjusted fit

The primary research questions concern whether professional bike fitting produces measurable changes across multiple outcome variables (H1), whether those changes differ by sex (H2), whether sex differences in fitting response are better captured by neuromuscular than kinematic features (H3), and whether change scores are cross-modally correlated with structure that differs between sexes (H4).

The pipeline processes five independent data modalities before combining everything for the gender analysis, ML feature fusion, and final report.

---

## Notebook execution order

```
NB01  demographics    ->  demographics.csv
NB02  borg_rpe        ->  borg_rpe.csv, borg_power_drops.csv
NB03  cosmed          ->  cosmed_summary.csv, cosmed_s{2,3}_timeseries.csv
NB04  mocap           ->  mocap_cycle_means.csv, mocap_metadata.csv
NB05  site_data       ->  emg_summary.csv, imu_summary.csv, moxy_summary.csv, bike_summary.csv,
                          pressure_means.csv, strain_seatpost_summary.csv, strain_handlebar_summary.csv,
                          tidal_flow_summary.csv, data_quality.csv, sanity_checks.csv
NB06  gender_analysis ->  mixed_anova_results.csv, stats_corrected.csv, effect_sizes_summary.csv, ...
NB07  feature_fusion  ->  rf_feature_importances.csv, feature_importance_with_modality.csv, ...
NB08  report          ->  processed/analysis_report.html
```

Run `.\run_notebooks.ps1` to execute all notebooks in order and export the HTML report.

---

## Step 1 -- Demographics (`01_demographics.ipynb`)

**Source:** `demo/session-1-form.xlsx`
**Output:** `processed/demographics.csv`

The intake form contains approximately 38 columns collected via a web form at session 1. Cleaning proceeds in the following order:

1. **Column renaming** -- all ~38 raw field names mapped to consistent snake_case keys via an explicit dictionary (`COL_MAP`). Identifying columns (`Email`, `Name`, `Name (to be deleted)`) are dropped.

2. **Type coercion** -- `participant_id` parsed to integer; all anthropometric fields coerced to float; date-of-birth and form timestamps parsed to datetime.

3. **Free-text cycling hours per week** -- a regex parser handles written ranges ("1-2" -> 1.5 midpoint), zero-words ("none", "no" -> 0.0), and unit variants ("4 hrs", "6 h"). Unresolvable strings are set to NaN and flagged.

4. **Resting heart rate** -- annotation text alongside the number is common ("60 - not working well"). Unreliable readings matching patterns like "not working", "no reading", "monitor cutting" are extracted, the numeric value retained, and a boolean `resting_hr_reliable` flag added.

5. **Shoe size standardisation** -- raw values may be UK, EU, or US sizes. A sex-aware conversion function maps all to EU (UK + 33 males, UK + 32 females). Ambiguous entries flagged.

6. **Derived columns** -- `age_years` from DOB and form completion date; `w_per_kg` from `ftp_w` and `weight_kg`.

7. **Sanity checks** -- missing-value counts printed; implausible ranges flagged (height 140-220 cm, weight 40-130 kg, FTP 50-700 W) without removing data.

The final CSV has one row per participant and is the join key for all downstream notebooks via `participant_id`.

---

## Step 2 -- Borg RPE (`02_borg_rpe.ipynb`)

**Source:** `borg/borg.xlsx`
**Outputs:** `processed/borg_rpe.csv`, `processed/borg_power_drops.csv`

The Excel file has a non-standard layout: session 2 and session 3 data are arranged side-by-side without a header row. The notebook handles this as follows:

1. **Manual header assignment** -- file read with `header=None`; column names assigned from a hard-coded list encoding the side-by-side structure (`s2_rpe_4m`, `s2_rpe_9m`, ..., `s3_rpe_4m`, ...).

2. **Scale validation** -- the scale used is Borg CR10 (0-10, 0.5 steps). Values outside 0-10 are flagged but not removed.

3. **Long-format melt** -- a `melt_session()` helper creates a separate long table for each session then concatenates. Final columns: `participant_id`, `session`, `time_min` (4/9/14/19), `rpe`.

4. **Power drop parsing** -- a `parse_drop_times()` function handles varied formats ("10, 14", "x3", "~12"), producing `drop_times_min` and `drop_amount_w` per session. A boolean `power_drop_before` flag is merged back into the RPE table.

5. **Sex merge** -- `sex_assigned` from `demographics.csv` merged in for stratified visualisation.

---

## Step 3 -- COSMED metabolic gas exchange (`03_cosmed.ipynb`)

**Source:** `cosmed/participant-N-session-N.xlsx` (~90 files)
**Outputs:** `cosmed_s2_timeseries.csv`, `cosmed_s3_timeseries.csv`, `cosmed_summary.csv`, `cosmed_metadata.csv`

COSMED exports are Excel files with a 7-row metadata header block followed by breath-by-breath rows.

1. **Metadata extraction** -- rows 1-7 contain test date, barometric pressure, ambient temperature, humidity, and STPD correction factor, extracted by row index.

2. **Data location** -- the data rows start where column J first contains a `datetime.time` object. A scan loop finds this row index dynamically rather than using a fixed offset, because the header size varies between exports.

3. **Time column conversion** -- COSMED exports time as `datetime.time` or `timedelta`. A `time_to_seconds()` helper converts both to total seconds from test start.

4. **Completeness flag** -- a test is marked complete if `t_max >= 1100 s` (~18.3 min). Incomplete tests are retained but flagged.

5. **Epoch averages** -- per-session means over four 5-minute windows (0-5, 5-10, 10-15, 15-20 min) plus a last-5-min window. Output column format: `epoch1_0_5min_{variable}`, `last5min_{variable}`. Variables include: Rf, VT, VE, VO2, VCO2, RQ, VO2/kg, VE/VO2, VE/VCO2, PetO2, PetCO2, EEkc, Fat, CHO, Cadence.

> **Known issue:** `participant-36-session-2-defo.xlsx` exists alongside a plain version. Confirm canonical file before analysis.

---

## Step 4 -- Motion capture (`04_mocap.ipynb`)

**Source:** `mo-cap/participant-N-session-N.json` (Theia3D), `mo-cap/participant-N-session-N.tsv` (Qualisys timing)
**Outputs:** `mocap_cycle_means.csv`, `mocap_metadata.csv`

The mocap data is markerless (Theia3D) processed at 100 Hz. Each JSON contains a list of body segments with a `pose` array of 16-element flattened 4x4 homogeneous transformation matrices per frame.

**Joint angle computation**
- `_parse_segment_poses()` iterates every segment, forward-fills invalid frames, and reshapes to `(N, 4, 4)` arrays.
- For 18 predefined joint pairs, the relative rotation is computed: `R_relative = inv(R_proximal) @ R_distal`. Euler angles (yaw/pitch/roll in degrees) are extracted via `arctan2` and `arcsin`. This yields 54 columns (18 joints x 3 components).

**Filtering**
Zero-phase 4th-order Butterworth low-pass at 6 Hz. Preserves all physiologically meaningful motion (cadence ~1.5 Hz, harmonics to ~5 Hz) while removing high-frequency noise.

**Crank cycle extraction**
TDC (top dead centre) detected as minima of right knee flexion angle using `scipy.signal.find_peaks` with a minimum inter-peak distance corresponding to 150 RPM. Cycles outside 400-1000 ms (60-150 RPM) are discarded. The first and last 60 seconds are trimmed. Valid cycles are binned into 36 crank-angle bins (10 degrees each) and mean joint angle per bin is recorded.

**Qualisys TSV files**
Timing-only exports with no marker data (`NO_OF_MARKERS = 0`). Anchor the Theia3D frame counter to absolute wall-clock time for alignment with other timeseries.

> **Note:** Theia3D JSON files have not yet been generated. NB04 is complete but is waiting for file upload.

---

## Step 5 -- Site data / custom platform (`05_site_data.ipynb`)

**Source:** `site-data/participant-N-session-N.json` (~1-2 GB each, ~90 files)
**Outputs:** `site_metadata.csv`, `emg_summary.csv`, `moxy_summary.csv`, `bike_summary.csv`, `pressure_means.csv`

### JSON structure

The file has a flat header with session metadata followed by a `sensorData` field containing an array-of-arrays. The outer array groups packets by sensor type; each inner array holds all packets for that type. Each packet has a `sensor_type` integer and `timestamp` in Unix milliseconds.

### Streaming approach

Files are approximately 1-2 GB each. Loading with `json.load()` would require ~8 GB RAM per file. The notebook uses `ijson.items(f, 'sensorData.item.item')` to stream packets one at a time, dispatching each to the appropriate collector based on `sensor_type` -- **one pass per file** for all sensor types simultaneously. This avoids multiple file reads and bounds memory use to a rolling 6-minute deque for EMG.

### Per-sensor processing

**Metadata (pass 1)**
A separate fast pass reads only the JSON header to collect session-level metadata: trial ID, duration, `bikeAdjustments`, `trignoPositions`, `moxyPositions`. Stored in `site_metadata.csv`.

**Bike (type 6)**
`Power` filtered to 0-1500 W; `RPM` to 0-200. Last-5-min means saved to `bike_summary.csv`.

**Heart rate (type 8)**
`Heart Rate` filtered to 30-220 bpm. Last-5-min mean included in `bike_summary.csv`.

**Pedal (type 13)**
`Balance` is % left-side power. Asymmetry index = `|Balance - 50| * 2` (0 = perfect symmetry). Last-5-min means in `bike_summary.csv`.

**Moxy (type 11)**
Each packet is identified by device MAC address. The last 4 hex digits are looked up in `config.yaml` to resolve anatomical location. Channels: `total_hgb_concentration` (tHb, g/dL) and `current_saturated_hgb_percent` (SmO2, %). Last-5-min means per location saved to `moxy_summary.csv` as `last5min_{loc}_saturated` and `last5min_{loc}_total_hgb`.

**Trigno EMG + IMU (type 10)**
Each packet carries a `data` dict keyed by sensor ID. All available channels are extracted in the same loop iteration:

| Channel | Rate | Output |
|---|---|---|
| `EMG 1` | ~1259 Hz (~34 samples/packet) | `emg_summary.csv` |
| `ACC X/Y/Z` | ~296 Hz (~8 samples/packet) | `imu_summary.csv` |
| `GYRO X/Y/Z` | ~740 Hz (~20 samples/packet) | `imu_summary.csv` |

Sensor IDs are looked up in `config.yaml` (zero-padding stripped: `"01"` -> `"1"`). A rolling 6-minute deque keeps all channels together. At the end of the pass:

**EMG** -- last-5-min packets concatenated per muscle, then the envelope pipeline:
1. Z-score (removes DC offset and inter-electrode gain differences)
2. 4th-order zero-phase Butterworth high-pass at 5 Hz (pedalling-frequency motion artefact removal)
3. Full-wave rectification
4. 4th-order zero-phase Butterworth low-pass at 20 Hz (smooth linear envelope)

Last-5-min mean envelope saved to `emg_summary.csv` as `last5min_{loc}_emg`. Not min-max normalised -- preserves cross-session recruitment ratios.

**IMU** -- per sensor location, per-axis means and vector RMS from the last 5 minutes saved to `imu_summary.csv`:

| Column | Definition |
|---|---|
| `imu_acc_{x,y,z}_mean` | Mean acceleration per axis |
| `imu_acc_mag_rms` | RMS of `sqrt(x^2+y^2+z^2)` -- ~9.81 at rest, elevated during pedalling |
| `imu_acc_mag_sd` | SD of magnitude -- movement variability / trunk instability proxy |
| `imu_gyro_{x,y,z}_mean` | Mean angular velocity per axis |
| `imu_gyro_mag_rms` | RMS of angular velocity magnitude |

Primary use: `left_lower_back` / `right_lower_back` sensors for trunk stability in NB06 section 35.

**Pressure (types 1, 3, 4, 5)**
Each packet's 20x20 matrix is accumulated into a running mean during the single pass. The time-averaged pressure map (400 values) per location per participant/session is saved to `pressure_means.csv`. Derived metrics (centre of pressure x/y, L/R asymmetry %, contact area) are computed in NB06.

**Strain gauges (types 2 and 9)**
Three-channel strain sensors on the seatpost (type 2) and handlebar stem (type 9). Raw values have an unknown resting baseline that varies between sessions (sensor compression at power-on, temperature drift). Normalisation: the 1st percentile of the full-session signal is subtracted as a resting baseline, so values represent load *above* rest. Spike removal: samples outside +/- 5 * IQR from the median are dropped before last-5-min statistics are computed. Spike counts are recorded in `sanity_checks.csv`. Saved to `strain_seatpost_summary.csv` and `strain_handlebar_summary.csv`.

**Respiration belt / tidal flow (type 14)**
Two-channel resistive belt on the thorax (`sensor_0`, `sensor_1`). Same 1st-percentile normalisation as strain gauges. Last-5-min statistics: mean (sustained breathing effort), RMS (tidal volume proxy), peak-to-peak range (excursion amplitude). Saved to `tidal_flow_summary.csv`.

**Data validity checks**
After all files are processed, NB05 produces `data_quality.csv` with per-session flags:

| Flag | Criterion |
|---|---|
| `duration_ok` | Session timestamp span >= 1000 s |
| `hr_ok` | At least one HR reading in 30-220 bpm range |
| `power_ok` | Last-5-min mean power is not null |
| `power_stable` | Power coefficient of variation <= 0.15 (ERG pacing consistency) |
| `emg_complete` | All 15 expected Trigno channels produced signal |
| `moxy_complete` | All 8 expected Moxy locations produced SmO2 data |
| `has_strain_sp/hb` | Respective strain sensor had packets |
| `has_resp` | Respiration belt had packets |
| `imu_n_locs` | Count of Trigno sensors that produced ACC data |

Sessions failing `duration_ok` or `power_ok` are flagged for exclusion in NB06 section 34. Other flags are informational.

---

## Step 6 -- Gender analysis (`06_gender_analysis.ipynb`)

**Source:** all `processed/` CSVs
**Outputs:** `gender_stats_summary.csv`, `mixed_anova_results.csv`, `stats_corrected.csv`, `effect_sizes_summary.csv`, `bootstrap_cis.csv`, `h1_prepost_overall.csv`, `pressure_summary.csv`, `pressure_stats.csv`, `strain_gauge_stats.csv`, `tidal_flow_stats.csv`, `imu_stats.csv`, `vo2_slope_ge.csv`, plus numerous `.png` figures

This notebook contains all statistical analysis, structured in 33 numbered sections plus three hypothesis-specific sections (H1, H2, H2/H3). All Wilcoxon and Mann-Whitney results are accumulated in a `stat_results` list throughout the notebook and compiled into the summary CSVs at the end.

### Sections 1-2: Descriptive statistics

Group characteristics tabulated by sex: age, height, weight, FTP, W/kg, cycling hours/week. Baseline sex differences tested with Mann-Whitney U.

### Sections 3-9: Primary modality analyses

Wilcoxon signed-rank tests (paired, within sex) for the session effect on each modality:

| Section | Modality |
|---|---|
| 3 | Borg RPE across four timepoints |
| 4 | COSMED epoch means (VO2/kg, VE, RQ, etc.) |
| 5 | EMG per muscle (last-5-min RMS) |
| 6 | Moxy SmO2 and tHb per site |
| 7 | Bike power and cadence |
| 7b | Pedal L/R power asymmetry |
| 8 | Kinematics -- crank cycle joint angle profiles |
| 9 | Full summary statistics table |

Cohen's dz (paired) or d (independent) computed as the effect size for each test.

### Sections 10-23: Visualisations

| Section | Figure |
|---|---|
| 10 | Multi-panel gender summary (all modalities) |
| 11 | Data completeness heatmap |
| 12 | Spaghetti plots (individual S2->S3 trajectories) |
| 13 | Change score violin + strip plots with sex delta tests |
| 14 | COSMED 5-min epoch time courses by sex x session |
| 15 | RPE 4-timepoint profiles by sex x session |
| 16 | Effect size forest plot (Cohen's d, all tests) |
| 17 | Anthropometric violin plots by sex |
| 18 | Spearman correlation matrix of key outcome variables |
| 19 | Lower limb joint angles across crank cycle by sex x session |
| 20 | Moxy SmO2/tHb time courses by sex x session |
| 21 | Per-muscle EMG box + strip plots by sex x session |
| 22 | Full formatted statistics table |
| 23 | Six-panel publication-quality summary figure |

### Sections 24-27: Statistical rigour

- **24** -- Shapiro-Wilk normality testing per cell with parametric vs non-parametric decision table
- **25** -- Benjamini-Hochberg FDR correction and Bonferroni correction across the test family, with p-value scatter plot
- **26** -- Percentile bootstrap 95% CIs (n = 2000 resamples) on sex difference in change scores for key variables
- **27** -- Full analysis summary table and output file checklist

### Sections 28-33: ANOVA and advanced analyses

- **28** -- Baseline bike fit parameters compared by sex (Mann-Whitney U on saddle height, fore-aft, reach, bar height, crank length) -- bar charts showing self-selected fit differences
- **29** -- 2x2 mixed ANOVA (primary analysis): `pingouin.mixed_anova()` on each key dependent variable. Within-subjects factor = condition (S2 vs S3); between-subjects factor = sex. The condition x sex interaction is the critical test. Partial eta-squared reported for all effects.
- **30** -- EMG co-contraction index (Chapman method): `CCI = (2 * min(a,b) / (a+b)) * 100` for antagonist pairs (quads-hamstrings, tibialis-gastrocnemius). Tested with 2x2 mixed ANOVA.
- **31** -- VO2 slow component (linear regression of VO2 on time, minutes 5-20) and gross efficiency (`(mechanical power * 60) / (net VO2 * 20.9 kJ/L) * 100`). Tested with 2x2 mixed ANOVA.
- **32** -- Three-way ANOVA (condition x sex x experience): experience (novice/experienced; threshold = 5 hrs/week) as a second between-subjects factor. Implemented via OLS. Note: ~12-13 participants per cell; study is underpowered for three-way interactions; effect sizes are more informative than p-values.
- **33** -- Effect size summary: partial eta-squared from all ANOVAs and Cohen's d from pairwise comparisons with magnitude labels.

### H1, H2, H2/H3 hypothesis-specific sections

These sections are appended after section 33 and directly address the four hypotheses:

**H1 -- Overall pre-to-post session effect**
`paired_prepost()` helper function runs Wilcoxon S2 vs S3 for all modalities simultaneously, applies FDR correction across the full test family, and produces a forest plot. Saves `h1_prepost_overall.csv` and `h1_prepost_forest.png`.

**H2 -- Saddle pressure analysis**
Loads `pressure_means.csv`, computes saddle metrics via `pressure_metrics()` (total pressure, centre of pressure x/y, asymmetry %, contact area), runs Wilcoxon within each sex and Mann-Whitney U between sexes, and produces a 2x2 heatmap grid. Saves `pressure_summary.csv` and `saddle_pressure_maps.png`.

**H2/H3 -- Gluteal activation by sex x session**
Filters `emg_summary.csv` for columns containing 'glute', runs within-sex Wilcoxon and between-sex Mann-Whitney U, produces a bar chart. Saves `gluteal_activation.png`.

---

## Step 7 -- Feature fusion and ML (`07_feature_fusion_ml.ipynb`)

**Source:** all `processed/` CSVs
**Outputs:** `feature_matrix.csv`, `pca_biplot.png`, `crossmodal_correlations.png`, `crossmodal_spearman.csv`, `xcorr_lag.csv`, `rf_feature_importances.csv`, `feature_importance_with_modality.csv`

### Section 2: Feature matrix construction

One row per participant per session. Summary features assembled from all modalities: COSMED last-5-min VO2/kg, VE, RQ; VO2 slope; RPE at minute 19; per-muscle EMG RMS; per-site SmO2; mean power and cadence; peak joint angles and ranges.

### Section 3: PCA biplot

Missing values imputed by column mean; features standardised (zero mean, unit variance). Two principal components extracted. Points coloured by sex, shaped by condition. Loading arrows for the top 5 features by PC1 loading. Separation of sessions in PC space, or sex-differentiated separation, provides direct evidence for the multi-modal hypothesis.

### Section 4: Cross-modal Spearman correlations

Delta scores (S3 - S2) computed for every feature. Spearman correlation calculated between all pairs of delta scores across participants. Tests whether single-modality analysis is insufficient: if change in co-contraction reliably correlates with change in VO2 slope, the modalities are measuring inter-related aspects of the same underlying response.

### Section 5: Cross-correlation analysis

For each participant and session, the cadence timeseries (biomechanical) and heart rate timeseries (metabolic) are cross-correlated with lags from 0 to 30 seconds. The lag at peak correlation is recorded. Addresses temporal registration: a naive time-aligned analysis would misattribute metabolic response to the wrong biomechanical state if there is a systematic delay.

### Sections 6-7: Random forest classifier

`RandomForestClassifier` (500 trees, balanced class weight) trained separately for male and female participants to classify pre-fit vs post-fit condition. Leave-one-out cross-validation (small per-sex sample). Feature importance rankings are the primary outcome -- if female classifier assigns high importance to gluteal co-contraction while male classifier assigns it to knee angle and power, this quantifies the "kinematically invisible" hypothesis.

### H3: Feature importance by modality group

Each feature is assigned a modality group (subjective, metabolic, neuromuscular, kinematic, mechanical) by keyword matching on column names. Mean importance per modality is computed for male and female models separately. Mann-Whitney U tests whether neuromuscular importance is greater than kinematic importance (one-sided). Saves `h3_modality_importance.png` and `feature_importance_with_modality.csv`.

---

## Step 8 -- Analysis report (`08_report.ipynb`)

**Source:** all `processed/` CSVs and `.png` figures
**Output:** `processed/analysis_report.html`

This notebook collates all outputs from NB01-NB07 into a single, self-contained HTML report. It does not run any statistical tests -- it only loads, formats, and displays results. Every section has a coloured hypothesis badge (H1 blue, H2 green, H3 purple, H4 orange) and a source note listing which notebooks and files produced each result.

Missing processed files are shown as yellow warning boxes rather than silently failing, making it easy to identify which upstream notebooks need re-running.

### Report structure

| Part | Sections | Contents |
|---|---|---|
| A | A1-A5 | Descriptive: study overview, completeness, anthropometrics, bike fit, normality |
| B | B1-B5 | H1: pre-post results table, RPE, power drops, COSMED, trajectories |
| C | C1-C5 | H2: mixed ANOVA, sex x session figures, saddle pressure, gluteal activation, full stats table |
| D | D1-D3 | H3: feature importance table, modality grouping, per-muscle EMG |
| E | E1-E3 | H4: correlation matrices, cross-modal correlations, bootstrap CIs |
| F | F1-F6 | Stats quality: FDR correction, effect sizes, publication figure, VO2, Moxy, kinematics |

### Export

The notebook is first executed in-place by `run_notebooks.ps1` (`nbconvert --execute --inplace`), then exported to HTML with `nbconvert --to html --no-input`. The HTML export hides all code cells so the report contains only text, tables, and figures.

---

## Supporting infrastructure

### `config.yaml`

Maps Trigno sensor IDs (0-18) to anatomical location keys (left/right quad outer, hamstring, glute, calf, lat, quad inner, shin, lower back) and Moxy MAC addresses (last four digits) to locations. Per-participant, per-session overrides can be added under the `overrides` key. Loaded once at the top of `05_site_data.ipynb` and referenced in `06_gender_analysis.ipynb` for column name construction.

### `requirements.txt`

Pins minimum versions for: `numpy`, `pandas`, `scipy`, `pingouin` (Wilcoxon, Mann-Whitney, effect sizes, normality tests), `statsmodels` (OLS, ANOVA, multiple-comparison correction), `scikit-learn` (StandardScaler, PCA, RandomForest, imputation), `matplotlib`, `seaborn`, `openpyxl` (XLSX reading), `lxml` (XML parsing for COSMED), `ijson` (streaming JSON for site-data), `pyyaml` (config.yaml loading), `ipython` (display utilities in NB08), `jupyter`, `ipykernel`, `nbformat`, `nbconvert`.

### `run_notebooks.ps1`

PowerShell script that automates the full pipeline:
1. Creates (or reuses) a `.venv` virtual environment
2. Installs `requirements.txt` (skippable with `-SkipInstall`)
3. Registers a Jupyter kernel named `DissData (venv)` for VS Code
4. Executes notebooks 1-8 in order via `nbconvert --execute --inplace` (timeout disabled for NB05)
5. After NB08 completes, automatically runs `nbconvert --to html --no-input` to export `processed/analysis_report.html`

Accepts `-Notebooks "5,6"` to run a subset (useful when iterating on analysis notebooks without re-running the slow site-data pass).

### `.gitignore`

Excludes all raw data directories (`site-data/`, `cosmed/`, `demo/`, `mo-cap/*.json`), all pipeline outputs (`processed/`), Python bytecode, Jupyter checkpoint directories and virtual environments. The Qualisys TSV files (`mo-cap/*.tsv`) are explicitly un-ignored because they are small and contain no participant-identifiable data. The repository therefore contains only code and can be safely pushed to GitHub.

---

## Known limitations and open items

| Item | Status |
|---|---|
| Theia3D JSON files not yet generated | NB04 is ready; awaiting upload to `mo-cap/` |
| Bike torque in proprietary cumulative units | Needs strain gauge calibration coefficients |
| Participant 36 session 2 COSMED file | Confirm `-defo` vs plain version before analysis |
| MVC trials for EMG normalisation | Not confirmed whether collected; z-score envelope is the normalisation if not |
| Moxy MAC `1111` seen in participant-15 | Added to `config.yaml` as `left_quad_outer`; verify placement for other participants |
| Three-way ANOVA (NB06 section 32) | ~12-13 participants per cell; underpowered for three-way interactions; interpret effect sizes, not p-values |
