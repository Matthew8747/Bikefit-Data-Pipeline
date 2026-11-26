# pipeline_v2

New code for the Bikefit paper. The original pipeline (`loading.py`, `mocap.py`,
`preprocessing.py`, `notebooks/`) is kept unchanged.

| Folder / file | What it does |
|---|---|
| `bson_to_sitejson/` | Rebuilds `participant-N-session-S.json` site-data files from the database BSON split, in the layout notebook 05 expects; makes the `notebooks_rerun/` copies and `run_notebooks_rerun.ps1`. |
| `cosmed_xml/` | Decodes the COSMED OMNIA XML export (standard library only) and writes OMNIA-style xlsx files for rides with no xlsx. |
| `export_results.py` | Splits a re-run's outputs into `results/<run>/` (group-level, committed) and a private zip (rider-level, never committed). |
| `strip_notebook_outputs.py` | Clears notebook outputs before committing, only once a byte-identical executed copy has been saved elsewhere. |

## Re-running on another machine
1. `python -m venv .venv` then `.venv\Scripts\pip install -r requirements.txt pymongo`
   (`bson_to_sitejson/requirements_lock_laptop.txt` pins the exact versions used).
2. Put the raw data next to the code: `cosmed/`, `mo-cap_v2/`, `borg/`, `demo/` (none are in git).
3. Convert the site data: `python pipeline_v2/bson_to_sitejson/bson_to_sitejson.py --help`.
4. Make the re-run copies, pointing at your converted site data:
   `python pipeline_v2/bson_to_sitejson/prepare_rerun.py --site-dir <folder>`,
   then apply `patch_rerun_2026-11-24.py`, `patch_rerun_2026-11-26_nb04.py` and `_nb05.py`.
   (The committed `notebooks_rerun/` already contain these patches but point at
   `E:\bikefit_sitejson_v2`; change that one path if you run them directly.)
5. `pwsh -NoProfile -ExecutionPolicy Bypass -File .\run_notebooks_rerun.ps1 -SkipInstall`
   (PowerShell 7; Windows PowerShell 5.1 stops at nbconvert's first status line).

Run logs (`*_log*`) are kept out of git because they hold ride dates and source file names.

**Before switching an existing clone to this branch**, copy `demo/`, `borg/*.xlsx` and
`site-data/` somewhere safe. This branch stops tracking them, and git deletes files from the
working folder when you check out a branch that no longer tracks them.
