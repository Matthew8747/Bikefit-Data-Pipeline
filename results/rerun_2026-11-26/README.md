# Results: dissertation pipeline re-run on corrected data (26 Nov 2026)

**What this is.** The eight original notebooks (`notebooks/01`–`08`), re-run unchanged in method
(copies in `notebooks_rerun/`) on the corrected data set:
- 99 site-data rides rebuilt from the database BSON dump (`pipeline_v2/bson_to_sitejson/`),
- 99 COSMED files (13 rebuilt from the OMNIA XML export, `pipeline_v2/cosmed_xml/`),
- 97 mocap captures (`mo-cap_v2/`; rider 8/18 session-3 mix-up fixed),
- rider 36's two site-data rides relabelled (25 Feb = session 3).

Notebooks 01–03 ran at 09:39 and 04–08 from 13:22 to about 15:36 on 26 Nov 2026 (lab PC), all OK.

**What this is not.** These are *not* the paper's analysis. The windows ("last 5 min"),
the EMG z-scoring and the tests are the dissertation's. The paper analysis (minutes 15–20 on a
common trial clock, mixed models, EMG drift ratio) will be built separately in `pipeline_v2/`.
Use these files to see how the dissertation's numbers move once the data errors are fixed.

## Folders
- `stats/` – 17 group-level tables (no rider rows). File names are the ones the notebooks write,
  so they line up file by file with the dissertation run's `processed/` outputs.
- `figures/` – 40 charts. Two single-rider charts are held back (see below).
- `MANIFEST.csv` – every file with size, row count and SHA-256.

## Held back (rider-level, kept off GitHub)
Per-rider tables (demographics, COSMED, EMG, Moxy, bike, pressure, IMU, strain, mocap cycle
means, metadata), the two single-rider charts (`mocap_angles_p01_s2_overview.png`,
`pressure_maps_p01_s2.png`), the executed notebooks and the pipeline logs are in the private
bundle `bikefit_results_private_2026-11-26.zip` (lab PC `E:\`, and a copy on Matthew's laptop).
Whether any rider-level data can be shared is a decision for the supervisor and the ethics approval.

## Known issues seen when checking the charts (26 Nov)
- `summary_demographics.png`, `anthropometrics_by_sex.png`: at least two riders plot at age 0,
  which looks like a missing or invalid date of birth turned into 0. Not yet traced.
- `site_moxy_positions.csv` and `site_trigno_positions.csv` (private bundle) have 0 rows: the
  BSON-to-JSON converter probably drops the sensor-position fields. Not yet fixed.
- `cosmed_overview.png`: group-mean curves after about minute 20 are noisy because fewer rides
  last that long and recovery is included.
- `effect_size_forest.png` and `multiple_comparison_correction.png` are 7,524 px tall and hard to read.
- Knee angles in the kinematics charts are negative; the angle convention has not been confirmed.
- `mocap_angles_p01_s2_overview.png` (private) shows flat stretches before and after the ride,
  which may be held values rather than tracked frames.
