# Preprocessing Plan

Updated after reviewing Hugo's processing code (`hugos/`).

---

## 0. Cross-Modality Alignment

| Key | Value |
|---|---|
| Participant ID | Integer 1–51; matches `participant_id` in demographics and filenames |
| **Session 2** | Self-selected bike fit |
| **Session 3** | Bike-fitter adjusted fit |
| Session 1 | FTP determination only — no graphs or analysis output |

All modalities use `participant_id` + `session` as the join key.

**Time alignment:**  
COSMED records absolute clock time. Site-data uses Unix ms timestamps (set to `t=0` at first packet). Borg time points (4/9/14/19 min) are fixed offsets from test start. All should be anchored to test start (when ERG power ramp began).

**Missing / partial data:**  
Short runs, missing sensors, early terminations — include the data that exists, keep NaN for the absent portion. Do **not** exclude participants with incomplete data.

**Output directory:** `processed/`  
**Naming:** `{modality}_{descriptor}.csv` or `.pkl` / `.npy`

---

## 1. Demographics (`notebooks/01_demographics.ipynb`)

**Source:** `demo/session-1-form.xlsx`

### Steps
1. Load Sheet1; map ~38 columns to snake_case names
2. Drop identifying columns (`Email`, `Name`, `Name (to be deleted…)`)
3. Coerce types: `participant_id` → int, anthropometrics → float, `dob`/dates → datetime
4. Parse free-text `cycling_hrs_week`: ranges like "1-2" → midpoint (1.5); "none" → 0
5. Parse `resting_hr_raw`: strip annotation text, flag as unreliable where notes present
6. Parse `shoe_size_raw`: standardise to EU (UK+33); flag ambiguous entries
7. Derive: `age_years` from dob + form completion date; `w_per_kg` = ftp_w / weight_kg
8. **Output:** `processed/demographics.csv`

---

## 2. Borg RPE (`notebooks/02_borg_rpe.ipynb`)

**Source:** `borg/borg.xlsx`  
**Scale:** Borg CR10 (0–10, 0.5 steps) — **not the 6–20 scale**

### Steps
1. Load with `header=None`; skip rows 0–2 (labels); assign column names manually
2. Sessions side-by-side: cols B–E = session 2 RPE at 4/9/14/19 min; cols I–L = session 3
3. Coerce RPE to float; validate 0–10 range and 0.5 step size; flag out-of-range
4. **Keep NaN rows** — partial test attendance is valid data
5. Melt to long format: `participant_id`, `session`, `session_label`, `time_min`, `rpe`
6. Parse power drop times/amounts → separate `borg_power_drops.csv`
7. Merge `power_drop_before` flag back into RPE table
8. Merge `sex_assigned` from demographics for stratified plots
9. **Output:** `processed/borg_rpe.csv`, `processed/borg_power_drops.csv`

---

## 3. COSMED (`notebooks/03_cosmed.ipynb`)

**Source:** `cosmed/participant-N-session-N.xlsx`

### Steps
1. Load with `openpyxl`; rows 1–7 are metadata header block
2. Extract: test date, barometric pressure, ambient temp/RH, STPD
3. Locate data start row (first row where column J is a `datetime.time`)
4. **Convert time column:** `datetime.time` → seconds (`h*3600 + m*60 + s`)
5. Coerce all numeric columns; drop rows with invalid timestamps
6. **Include partial runs** (test_complete flag set False if t_max < 1100 s)
7. Compute epoch averages: 0–5, 5–10, 10–15, 15–20 min + last 5 min
8. Stack all participants → per-session timeseries CSVs
9. **Output:** `cosmed_s2_timeseries.csv`, `cosmed_s3_timeseries.csv`, `cosmed_summary.csv`, `cosmed_metadata.csv`

**Note:** `participant-36-session-2-defo.xlsx` — confirm which is canonical before including.

---

## 4. Motion Capture (`notebooks/04_mocap.ipynb`)

**Source:** `mo-cap/participant-N-session-N.json` (Theia3D pose-matrix JSON)  
**Also:** `mo-cap/participant-N-session-N.tsv` (Qualisys timing only — metadata)

**JSON structure:**
```json
{
  "data":  {"subjects": [{"segments": [{"name": "l_thigh", "pose": [[16 floats], ...]}, ...]}]},
  "trial": {"frame_rate": 100}
}
```
Each pose frame is a 16-element flattened 4×4 homogeneous transform matrix.

### Steps
1. Parse segment poses via `mocap.load_joint_angles()` → 18 joint × 3 Euler angles (yaw/pitch/roll) = 54 columns at 100 Hz
2. Forward-fill invalid pose frames (len ≠ 16)
3. Low-pass Butterworth at **6 Hz** (zero-phase, 4th order)
4. Trim first/last **60 s** (spin-up and cool-down)
5. Estimate crank angle from `right_knee_angle_z` minima (TDC detection)
   - Valid cycle range: 400–1000 ms (60–150 RPM)
6. Bin joint angles into **36 crank-angle bins** (10° each); average per cycle
7. Save: filtered timeseries CSV, cycle array (`.npy`), cycle means CSV
8. **Include partial files** — just fewer cycles extracted
9. **Output:** `mocap_angles_pN_sN.csv`, `mocap_cycles_pN_sN.npy`, `mocap_cycle_means.csv`, `mocap_metadata.csv`

---

## 5. Site Data — Custom Platform (`notebooks/05_site_data.ipynb`)

**Source:** `site-data/participant-N-session-N.json`  
**Uses:** `loading.py` + `preprocessing.py` at repo root (adapted from Hugo's code)

### Confirmed sensor types

| Code | Sensor | Field names |
|---|---|---|
| 1 | Pressure — saddle | `entry["sensor_data"]` (20×20 or flat array) |
| 2 | Strain — seatpost | `entry["strain_0/1/2"]` |
| 3 | Pressure — left foot | `entry["sensor_data"]` |
| 4 | Pressure — right foot | `entry["sensor_data"]` |
| 5 | Pressure — handlebar | `entry["sensor_data"]` |
| 6 | Bike (ERG) | `Power`, `RPM`, `Torque`, `Wheel/Crank Revolutions` |
| 7 | MOCAP_IRIS | (internal, not used) |
| 8 | Heart rate | `Heart Rate` |
| 9 | Strain — handlebar | `entry["strain_0/1/2"]` |
| 10 | Trigno EMG+IMU | `entry["data"][sensor_id]["EMG 1/ACC X/Y/Z/GYRO X/Y/Z"]` |
| 11 | Moxy | `total_hgb_concentration`, `current_saturated_hgb_percent`, `device_mac` |
| 12 | VO2 | (COSMED link if present) |
| 13 | Pedal | `Balance`, `Power` |
| 14 | Respiration belt | `sensor_0`, `sensor_1` |

### Output column naming (after `loading.py`)

| Sensor | Column pattern |
|---|---|
| Trigno EMG | `trigno_{location}_emg` |
| Trigno IMU | `trigno_{location}_{acc_x\|acc_y\|acc_z\|gyro_x\|gyro_y\|gyro_z}` |
| Moxy | `moxy_{location}_{saturated_hgb_percent\|total_hgb_concentration}` |
| Bike | `bike_{power\|cadence\|torque\|...}` |
| Pressure | `saddle_pressure`, `left_foot_pressure`, `right_foot_pressure`, `handlebar_pressure` |
| Strain | `seatpost_strain_{0\|1\|2}`, `handlebar_strain_{0\|1\|2}` |
| Heart rate | `heart_rate` |
| Pedal | `pedal_power`, `pedal_lr_balance` |
| Respiration | `respiration_belt_sensor_{0\|1}` |

### EMG preprocessing pipeline (from `preprocessing.py`)
1. Z-score per channel (removes DC offset and gain differences)
2. High-pass Butterworth at **5 Hz**, fs=1259 Hz (removes motion artifacts)
3. Full-wave rectification
4. Low-pass Butterworth at **20 Hz** (extracts smooth envelope)
5. **No per-trial min-max normalisation** — amplitude preserved for cross-session comparison

### General preprocessing (applied in `preprocess_trial_df`)
1. Timestamps: Unix ms → pandas datetime; drop rows before 2000-01-01 (invalid sensor packets)
2. Row filters: bike_power ∈ (0, 1500) W; bike_cadence ∈ (0, 200) RPM
3. `bike_torque`: diff to convert cumulative → instantaneous
4. Column filter: bike_power top 0.3% clipped
5. Resample to 1 ms grid; linear interpolation with `limit=100` (preserves large NaN gaps)
6. Crank angle estimation from right quad outer IMU (if available)

### Sensor location mapping
- **Trigno** reported IDs → locations: see `config.yaml`. Add per-participant overrides when a sensor was placed differently.
- **Moxy** MAC → location: `8383`=left_quad_outer, `8386`=right_quad_outer, `9244`=left_glute, etc. Add overrides in `config.yaml`.

### Outputs
- `site_timeseries_pN_sN.pkl` — full preprocessed DataFrame
- `site_metadata.csv` — sensor placements, bike adjustments, packet counts
- `bike_summary.csv`, `emg_summary.csv`, `moxy_summary.csv`, `strain_summary.csv`, `respiration_summary.csv` — epoch averages
- `pressure_{saddle|foot|handlebar}_pN_sN.npy` — time-averaged 2D pressure maps

---

## 6. Gender Analysis (`notebooks/06_gender_analysis.ipynb`)

Loads all `processed/` CSVs and applies:
- Descriptive stats (mean ± SD) by `sex_assigned` × `session`
- **Session effect:** Wilcoxon signed-rank (paired, n small)
- **Sex × session interaction:** Mann–Whitney U per session
- **Effect sizes:** Cohen's d_z (paired), Cohen's d (independent)
- Summary table saved to `processed/gender_stats_summary.csv`

---

## 7. Master Merged Table (to build last)

Once all modalities processed:
```
participant_id, session, session_label, sex_assigned, ftp_w, w_per_kg,
rpe_4m, rpe_9m, rpe_14m, rpe_19m, power_drop_flag,
cosmed_last5_VO2_kg, cosmed_last5_VE, cosmed_last5_RQ,
emg_last5_{muscle}_emg (×N muscles),
moxy_last5_{location}_smo2 (×N sensors),
bike_last5_power, bike_last5_cadence, heart_rate_last5,
mocap_mean_knee_flexion_range, mocap_mean_hip_flexion_range, ...
saddle_pressure_peak, saddle_pressure_contact_area
```

---

## Open Questions

- [ ] Confirm canonical COSMED file for participant 36 session 2 (`-defo` vs plain)
- [ ] Check which participants are missing session 3 entirely
- [ ] Confirm which participants have foot pressure data (noted as unreliable for some)
- [ ] Add per-participant Trigno/Moxy placement overrides to `config.yaml` where sensors moved
- [ ] Strain gauge calibration: obtain offset/gain per sensor → `calibration/strain_calibration.csv`
- [ ] Confirm whether MVC trials were collected for EMG normalisation
- [ ] Theia3D JSON files: upload to `mo-cap/` once Theia processing is complete
- [ ] Cross-check COSMED VO2 against site-data type-12 packets (if VO2 was streamed live)
