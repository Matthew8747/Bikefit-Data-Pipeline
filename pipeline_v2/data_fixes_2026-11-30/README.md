# Data-entry fixes (30 Nov - 1 Dec 2026)

Corrected COPIES of the input spreadsheets. Originals in `demo/` and `borg/` are never changed. Neither the spreadsheets nor the change logs are committed (participant data).

| Step | Script | Makes |
|---|---|---|
| 1 | `fix_inputs_2026-11-30.py --repo . --patch notebooks_rerun` | `demo/session-1-form_v2.xlsx`, `borg/borg_v3.xlsx`; points notebooks_rerun 01/02 at them; keeps decimals in drop times |
| 2 | `apply_corrections.py --src demo/session-1-form_v2.xlsx --dst demo/session-1-form_v3.xlsx --corrections <corrections csv> --log <log csv>` | `demo/session-1-form_v3.xlsx` from a per-cell corrections list agreed by Matthew (kept with the data, not in git) |
| 3 | `patch_rerun_2026-12-01.py notebooks_rerun` | notebooks_rerun 01 reads v3; notebook 06 pressure metrics use each location's own grid (5x5 foot/handlebar, 20x20 saddle) |

General rules only, no rider named in code:
- Excel serial numbers in date columns are converted to dates.
- A date of birth implying age under 18 is blanked (all participants were adults); nothing is guessed.
- Cycling volume written as distance is marked "not reported"; agreed hour values are then applied from the corrections list.
- Borg drop-time cells written as a count ("x3") become a note; the drop is kept with unknown timing.

These feed the re-run of the dissertation notebooks only. The paper's outcomes come from the v2 pipeline (runbook Tasks 1-11).
