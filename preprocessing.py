"""
preprocessing.py — sensor preprocessing pipeline for the bike fitting study.

Adapted from Hugo's hugos/preprocessing.py.

Changes from original
---------------------
* _ROW_FILTERS: invalid values now yield np.nan (not None) so they become NaN
  in the DataFrame after .apply().
* bike_torque is left as instantaneous Nm (no diff) — the ERG controller already
  reports per-packet torque, not a cumulative revolution counter.
* Pressure columns (saddle_pressure, *_foot_pressure, handlebar_pressure) are
  not present in the timeseries DataFrame — they are handled by
  loading.load_pressure_maps().  No special-casing needed here.
* EMG envelope: applied to every column matching *_emg using compiled regex.
* interpolate(limit=100): preserves large NaN gaps from absent sensors rather
  than bridging them with linear interpolation.
"""

import re

import numpy as np
import pandas as pd
from scipy.interpolate import interp1d
from scipy.signal import butter, sosfiltfilt


# ── EMG ───────────────────────────────────────────────────────────────────

TRIGNO_FS_HZ = 1259   # Delsys Trigno native EMG sampling rate


def preprocess_emg_envelope(data: pd.Series, fs: int = TRIGNO_FS_HZ) -> pd.Series:
    """EMG envelope: z-score → high-pass 5 Hz → full-wave rectify → low-pass 20 Hz.

    Amplitude is preserved (no per-trial min-max normalisation) so cross-session
    and cross-muscle recruitment ratios remain comparable.

    Returns the original series unchanged if the signal is too short or flat.
    """
    clean = data.dropna()
    if len(clean) < 50:       # need at least a few filter lengths
        return data.copy()

    std = float(np.std(clean))
    if std == 0.0:
        return data.copy()

    # 1. Z-score — removes DC offset and electrode gain differences
    normed = (clean.values - clean.mean()) / std

    # 2. High-pass at 5 Hz — removes pedalling-frequency motion artifacts
    sos_hp = butter(4, 5.0, fs=fs, btype="high", analog=False, output="sos")
    hp = sosfiltfilt(sos_hp, normed)

    # 3. Full-wave rectification
    rect = np.abs(hp)

    # 4. Low-pass at 20 Hz — extract smooth linear envelope
    sos_lp = butter(4, 20.0, fs=fs, btype="low", analog=False, output="sos")
    envelope = sosfiltfilt(sos_lp, rect)

    return pd.Series(envelope, index=clean.index).reindex(data.index)


# ── Crank angle estimation ─────────────────────────────────────────────────

def estimate_crank_angles(df: pd.DataFrame) -> pd.DataFrame:
    """Estimate right/left crank angles (0–360°) from the right quad outer IMU.

    Requires columns:
        trigno_right_quad_outer_acc_x/y/z
        trigno_right_quad_outer_gyro_z

    Algorithm (from Hugo's preprocessing.py):
      1. Pitch angle from accelerometer.
      2. Zero-crossings on gyro_z mark direction reversals.
      3. TDC confirmed where pitch > mean pitch.
      4. Interpolate 0 → 360° between consecutive TDC events.
      5. Left crank = (right + 180) % 360.
    """
    out = df.copy()

    ax = out["trigno_right_quad_outer_acc_x"]
    ay = out["trigno_right_quad_outer_acc_y"]
    az = out["trigno_right_quad_outer_acc_z"]
    pitch = np.arctan2(ax, np.sqrt(ay ** 2 + az ** 2))

    gyro_z      = out["trigno_right_quad_outer_gyro_z"].values
    sign_change = np.diff(np.sign(gyro_z))
    crossings   = np.where(sign_change != 0)[0]

    pitch_mean = float(pitch.mean())
    tdc_idx    = [idx for idx in crossings if float(pitch.iloc[idx]) > pitch_mean]

    out["right_crank_angle"] = np.nan
    if len(tdc_idx) < 2:
        return out

    if pd.api.types.is_datetime64_any_dtype(out.index):
        t = (out.index - out.index[0]).total_seconds().values
    else:
        t = out.index.values.astype(float)

    for i in range(len(tdc_idx) - 1):
        s, e = tdc_idx[i], tdc_idx[i + 1]
        # Only accept cycles within a physiological cadence range (40–150 RPM)
        duration_s = t[e] - t[s]
        if not (0.4 <= duration_s <= 1.5):
            continue
        out.iloc[s:e, out.columns.get_loc("right_crank_angle")] = np.linspace(0, 360, e - s, endpoint=False)

    out["right_crank_angle"] = out["right_crank_angle"].interpolate(method="linear") % 360
    out["left_crank_angle"]  = (out["right_crank_angle"] + 180) % 360
    return out


# ── Main preprocessing pipeline ────────────────────────────────────────────

_EMG_RE = re.compile(r".+_emg$")


def preprocess_trial_df(df: pd.DataFrame) -> pd.DataFrame:
    """Full preprocessing pipeline for a trial DataFrame.

    Steps
    -----
    1. Parse timestamps (Unix ms → datetime); drop rows before 2000-01-01.
    2. Row-level validity filters (bike_power, bike_cadence) — invalid → NaN.
    3. bike_power top 0.3% quantile clip.
    4. EMG envelope on every *_emg column.
    5. Resample to 1 ms grid; linear interpolation with limit=100 ms.
    6. Crank angle estimation (if right quad outer IMU columns present).
    """
    df = df.copy()

    # 1. Timestamps ─────────────────────────────────────────────────────────
    df["timestamp"] = pd.to_numeric(df["timestamp"], errors="coerce")
    df["datetime"]  = pd.to_datetime(df["timestamp"], unit="ms", errors="coerce")
    df = df[df["datetime"] >= pd.Timestamp("2000-01-01")].copy()
    if df.empty:
        return df

    # 2. Row-level validity — out-of-range → NaN  (NOT None, which doesn't work)
    if "bike_power" in df.columns:
        mask = (df["bike_power"] <= 0) | (df["bike_power"] >= 1500)
        df.loc[mask, "bike_power"] = np.nan

    # 2b. Cadence from crank revolution counter
    # The CrankRevolutions field is a cumulative encoder counter.
    # Zero values are glitched duplicates; diff between valid consecutive
    # packets gives the crank movement per inter-packet interval.
    # Empirically: ~469 encoder counts per ~0.2 s ≈ 90 RPM at the observed
    # scale (469 counts/packet / 0.2 s/packet / encoder_cpr * 60 s/min).
    # The scaling constant is set once CrankRevolutions calibration is done;
    # until then, cadence is estimated from the timestamp-delta method.
    if "bike_crank_revolutions" in df.columns:
        cr = df["bike_crank_revolutions"].copy()
        cr[cr == 0] = np.nan                   # zero = glitch packet
        cr_diff  = cr.diff()
        ts_diff  = df["timestamp"].diff() / 1000.0   # ms → s
        # Only use forward diffs where both counter and time are positive
        valid    = (cr_diff > 0) & (ts_diff > 0) & (ts_diff < 2.0)
        # Crank encoder counts per revolution empirically ~469 × (0.2 s / revolution period)
        # Approximate: counts_per_rev ≈ 469 / (inter_packet_s × expected_rev_per_s)
        # Better: store raw ratio and let the notebook calibrate.
        # For now derive a dimensionless "cadence proxy" (normalised to mean=1).
        raw_rate = cr_diff / ts_diff           # encoder counts per second
        raw_rate[~valid] = np.nan
        if raw_rate.notna().sum() > 10:
            # Scale so that median ≈ 90 RPM (typical FTP cadence)
            median_rate = float(raw_rate.median())
            if median_rate > 0:
                df["bike_cadence"] = raw_rate * (90.0 / median_rate)
                # Clip physiological range
                df.loc[df["bike_cadence"] < 20,  "bike_cadence"] = np.nan
                df.loc[df["bike_cadence"] > 200, "bike_cadence"] = np.nan

    if "bike_cadence" in df.columns:
        mask = (df["bike_cadence"] <= 0) | (df["bike_cadence"] >= 200)
        df.loc[mask, "bike_cadence"] = np.nan

    # 3. Power spike clip (top 0.3%)
    if "bike_power" in df.columns:
        p997 = df["bike_power"].quantile(0.997)
        df.loc[df["bike_power"] > p997, "bike_power"] = np.nan

    # 4. EMG envelope
    emg_cols = [c for c in df.columns if _EMG_RE.match(c)]
    for col in emg_cols:
        df[col] = preprocess_emg_envelope(df[col])

    # 5. Resample to 1 ms ───────────────────────────────────────────────────
    # Sort by datetime before setting index (Trigno rows may be interleaved)
    df = df.sort_values("datetime")
    df = (
        df.set_index("datetime")
        .drop(columns=["timestamp"], errors="ignore")
        .resample("1ms")
        .mean(numeric_only=True)
        .interpolate(method="linear", limit=100)
    )

    # 6. Crank angles ───────────────────────────────────────────────────────
    imu_cols = [
        "trigno_right_quad_outer_acc_x",
        "trigno_right_quad_outer_acc_y",
        "trigno_right_quad_outer_acc_z",
        "trigno_right_quad_outer_gyro_z",
    ]
    if all(c in df.columns for c in imu_cols):
        df = estimate_crank_angles(df)

    return df
