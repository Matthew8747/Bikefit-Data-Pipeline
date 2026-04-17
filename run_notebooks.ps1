#Requires -Version 5.1
<#
.SYNOPSIS
    Set up the Python environment and run all dissertation notebooks in order.

.DESCRIPTION
    1. Creates (or reuses) a .venv virtual environment in the project root.
    2. Installs all packages from requirements.txt.
    3. Registers a Jupyter kernel named "dissdata" so VS Code can find it.
    4. Executes each notebook in sequence, saving outputs in-place.

.PARAMETER Notebooks
    Comma-separated list of notebook numbers to run (e.g. "1,2,3").
    Omit to run all notebooks.

.PARAMETER SkipInstall
    Skip pip install step (use when env is already up to date).

.EXAMPLE
    # Run all notebooks
    .\run_notebooks.ps1

    # Run only notebooks 5 and 6
    .\run_notebooks.ps1 -Notebooks "5,6"

    # Run all, skip pip install
    .\run_notebooks.ps1 -SkipInstall
#>

param(
    [string]$Notebooks = "",
    [switch]$SkipInstall
)

$ErrorActionPreference = "Stop"
$StartTime = Get-Date

# -- Paths --------------------------------------------------------------------
$ROOT      = $PSScriptRoot
$VENV      = Join-Path $ROOT ".venv"
$ACTIVATE  = Join-Path $VENV "Scripts\Activate.ps1"
$NB_DIR    = Join-Path $ROOT "notebooks"
$REQ_FILE  = Join-Path $ROOT "requirements.txt"

# -- All notebooks in execution order -----------------------------------------
# 08_report is handled separately after 01-07 complete (two-step: execute then export)
$ALL_NOTEBOOKS = [ordered]@{
    1 = "01_demographics.ipynb"
    2 = "02_borg_rpe.ipynb"
    3 = "03_cosmed.ipynb"
    4 = "04_mocap.ipynb"
    5 = "05_site_data.ipynb"
    6 = "06_gender_analysis.ipynb"
    7 = "07_feature_fusion_ml.ipynb"
    8 = "08_report.ipynb"
}

# -- Filter to requested notebooks --------------------------------------------
if ($Notebooks -ne "") {
    $wanted = $Notebooks -split "," | ForEach-Object { [int]$_.Trim() }
    $RUN = [ordered]@{}
    foreach ($k in $ALL_NOTEBOOKS.Keys) {
        if ($wanted -contains $k) { $RUN[$k] = $ALL_NOTEBOOKS[$k] }
    }
} else {
    $RUN = $ALL_NOTEBOOKS
}

# -- Helper: coloured output --------------------------------------------------
function Write-Step  { param($msg) Write-Host "`n==> $msg" -ForegroundColor Cyan }
function Write-Ok    { param($msg) Write-Host "    $msg" -ForegroundColor Green }
function Write-Warn  { param($msg) Write-Host "    $msg" -ForegroundColor Yellow }
function Write-Fail  { param($msg) Write-Host "    $msg" -ForegroundColor Red }
function Write-Progress-Spinner { 
    param($msg, $secondsElapsed)
    $spinner = @('⠋', '⠙', '⠹', '⠸', '⠼', '⠴', '⠦', '⠧', '⠇', '⠏')
    $spinIndex = $secondsElapsed % $spinner.Length
    Write-Host "    $($spinner[$spinIndex]) $msg" -ForegroundColor Gray
}

# -- 1. Create virtual environment --------------------------------------------
Write-Step "Virtual environment"
if (-not (Test-Path $VENV)) {
    Write-Host "    Creating .venv ..."
    python -m venv $VENV
    Write-Ok "Created $VENV"
} else {
    Write-Ok "Found existing .venv"
}

# -- 2. Activate --------------------------------------------------------------
Write-Step "Activating .venv"
. $ACTIVATE
Write-Ok "Active Python: $(python --version)"
Write-Ok "Active pip:    $(pip --version)"

# -- 3. Install requirements --------------------------------------------------
if (-not $SkipInstall) {
    Write-Step "Installing requirements"
    Write-Host "    Upgrading pip..."
    python -m pip install --upgrade pip
    Write-Host "    Installing packages from requirements.txt..." -ForegroundColor Gray
    python -m pip install -r $REQ_FILE
    Write-Ok "Requirements installed"
} else {
    Write-Warn "Skipping install (-SkipInstall flag set)"
}

# -- 4. Register Jupyter kernel for VS Code -----------------------------------
Write-Step "Registering Jupyter kernel"
python -m ipykernel install --user --name "dissdata" --display-name "DissData (venv)"
Write-Ok "Kernel 'dissdata' registered -- select 'DissData (venv)' in VS Code"

# -- 5. Run notebooks ---------------------------------------------------------
Write-Step "Running notebooks"
$results = @()

foreach ($entry in $RUN.GetEnumerator()) {
    $nb_name = $entry.Value
    $nb_path = Join-Path $NB_DIR $nb_name

    if (-not (Test-Path $nb_path)) {
        Write-Warn "Skipping (file not found): $nb_name"
        $results += [pscustomobject]@{ Notebook=$nb_name; Status="SKIPPED"; Duration="-" }
        continue
    }

    Write-Host ""
    Write-Host "------------------------------------------------" -ForegroundColor DarkGray
    Write-Host "  [$($entry.Key)/8] $nb_name" -ForegroundColor White
    Write-Host "------------------------------------------------" -ForegroundColor DarkGray

    $nb_start = Get-Date
    Write-Host "    Starting execution..." -ForegroundColor Gray

    # --ExecutePreprocessor.timeout=-1  disables per-cell timeout
    # (needed for site_data notebook which streams ~90 x 1-2 GB JSON files)
    # Capture output and display progress
    $output_buffer = @()
    $last_output = Get-Date
    
    & {
        jupyter nbconvert `
            --to notebook `
            --execute `
            --inplace `
            --ExecutePreprocessor.timeout=-1 `
            --ExecutePreprocessor.kernel_name="dissdata" `
            "$nb_path" 2>&1
    } | Tee-Object -Variable output_buffer | ForEach-Object {
        Write-Host "    $_" -ForegroundColor Gray
    }

    $nb_elapsed = (Get-Date) - $nb_start
    $nb_time    = "{0:mm\:ss}" -f $nb_elapsed

    if ($LASTEXITCODE -eq 0) {
        Write-Ok "Done in $nb_time -- $nb_name"
        $results += [pscustomobject]@{ Notebook=$nb_name; Status="OK"; Duration=$nb_time }

        # After NB08 executes successfully, export to HTML (no-input = hide code cells)
        if ($nb_name -eq "08_report.ipynb") {
            Write-Host "    Exporting report to HTML ..." -ForegroundColor DarkGray
            jupyter nbconvert `
                --to html `
                --no-input `
                --output "analysis_report" `
                --output-dir (Join-Path $ROOT "processed") `
                "$nb_path" 2>&1 | ForEach-Object { Write-Host "      $_" -ForegroundColor Gray }
            if ($LASTEXITCODE -eq 0) {
                Write-Ok "Report exported --> processed/analysis_report.html"
            } else {
                Write-Warn "HTML export failed (notebook outputs are still saved in-place)"
            }
        }
    } else {
        Write-Fail "FAILED after $nb_time -- $nb_name"
        $results += [pscustomobject]@{ Notebook=$nb_name; Status="FAILED"; Duration=$nb_time }
        Write-Host ""
        Write-Fail "Stopping -- fix errors in $nb_name then re-run:"
        Write-Fail "    .\run_notebooks.ps1 -Notebooks `"$($entry.Key)`""
        break
    }
}

# -- 6. Summary ---------------------------------------------------------------
$total_elapsed = (Get-Date) - $StartTime
Write-Host ""
Write-Host "================================================" -ForegroundColor Cyan
Write-Host "  Results" -ForegroundColor Cyan
Write-Host "================================================" -ForegroundColor Cyan
$results | Format-Table -AutoSize
Write-Host "  Total time: $("{0:hh\:mm\:ss}" -f $total_elapsed)"
Write-Host "================================================" -ForegroundColor Cyan
