# Rerun the v1 notebooks on the new data: lab PC steps

Run these in PowerShell on the lab PC, from the repo root:

    cd C:\Users\HCI\Desktop\Bikefit-Data-Pipeline
    $q = 'C:\Program Files\Qualisys\Qualisys Track Manager\python.exe'

## 1. Freeze the current results (read-only copy, with hashes)

Copies `processed\`, `notebooks\` (with their saved outputs) and the code to
`E:\bikefit_frozen_v1_2026-11-20\`, records the git commit and the uncommitted
diff, writes `SHA256SUMS.csv`, then marks everything read-only. The originals
are not touched.

    $fz='E:\bikefit_frozen_v1_2026-11-20'; $r=(Get-Location).Path
    New-Item -ItemType Directory $fz | Out-Null
    robocopy $r\processed $fz\processed /E /COPY:DT /DCOPY:T /R:1 /W:1 /NP /NFL /NDL
    robocopy $r\notebooks $fz\notebooks /E /COPY:DT /DCOPY:T /NP /NFL /NDL
    robocopy $r $fz\code *.py *.yaml *.ps1 *.md *.txt /COPY:DT /NP /NFL /NDL
    git rev-parse HEAD > $fz\git_head.txt; git status --short > $fz\git_status.txt; git diff > $fz\git_diff_uncommitted.patch
    Get-ChildItem $fz -Recurse -File | Get-FileHash -Algorithm SHA256 | select @{n='path';e={$_.Path.Substring($fz.Length+1)}},Hash | Export-Csv $fz\SHA256SUMS.csv -NoTypeInformation
    attrib +R "$fz\*" /S /D

## 2. COSMED files

Four local copies are byte-identical to the laptop's `DissData\cosmed` (88
`participant-*.xlsx`, same SHA-256 for every file). Copy one into the repo:

    robocopy C:\Users\HCI\Documents\Stats\DissData\cosmed cosmed /E /COPY:DT /NP /NFL /NDL

All copies stop at 27 March 2026 (51 session 2, 36 session 3). The 12 session-3
rides after that have COSMED data only in the XML exports in
`F:\4TB_Drive_T+J_Final_Participants\bikefit study\` (named by initials, not ID).
Notebook 03 reads only the xlsx files.

## 3. Python environment

    & $q -m venv .venv
    .\.venv\Scripts\python -m pip install --upgrade pip
    .\.venv\Scripts\python -m pip install -r requirements.txt pymongo

`pymongo` provides the `bson` module the converter needs. The Qualisys install
itself is not changed.

## 4. Install the scripts

Paste the one-line command from `install_line.ps1`. It writes
`pipeline_v2\bson_to_sitejson\` and prints a hash per file. Expected:

    bson_to_sitejson.py 39b01d5d4d4cd2af
    compare_sitejson.py 66d3629406dce131
    prepare_rerun.py    751e97b96849e280

## 5. Convert one ride and check it against the old file

    $py='.\.venv\Scripts\python'
    & $py pipeline_v2\bson_to_sitejson\bson_to_sitejson.py --split E:\bikefit_genericSensorData_split --dump F:\bikefit-db-backup\bikefit-database --out E:\bikefit_sitejson_v2 --only participant-15_session-3
    & $py pipeline_v2\bson_to_sitejson\compare_sitejson.py site-data\participant-15-session-3.json.gz E:\bikefit_sitejson_v2\participant-15-session-3.json

Expected last line: `RESULT: IDENTICAL PACKETS`. If not, stop.

## 6. Convert all 99 rides (unattended)

    & $py -u pipeline_v2\bson_to_sitejson\bson_to_sitejson.py --split E:\bikefit_genericSensorData_split --dump F:\bikefit-db-backup\bikefit-database --out E:\bikefit_sitejson_v2 2>&1 | Tee-Object E:\bikefit_sitejson_v2\convert_log.txt

Check `E:\bikefit_sitejson_v2\conversion_manifest.csv`: every row `ok`.

## 7. Fix the runner and make the rerun copies

    & $py pipeline_v2\bson_to_sitejson\prepare_rerun.py --site-dir E:\bikefit_sitejson_v2

## 8. Run

    powershell -ExecutionPolicy Bypass -File .\run_notebooks_rerun.ps1 -SkipInstall

`-ExecutionPolicy Bypass` applies to this one process only. Outputs go to
`processed_rerun\`; `processed\` and `notebooks\` are not touched.
