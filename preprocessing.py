"""
preprocessing.py — sensor preprocessing pipeline for the bike fitting study.

Adapted directly from Hugo's hugos/preprocessing.py with minor additions
(missing-data tolerance, configurable Trigno sampling rate).
"""

import re

import numpy as np
import pandas as pd
from scipy.interpolate import interp1d
from scipy.signal import butter, sosfiltfilt


# ── EMG ───────────────────────────────────────────────────────────────────

TRIGNO_FS_HZ = 1259  # Delsys Trigno native sampling rate


def preprocess_emg_envelope(data: pd.Series, fs: int = TRIGNO_FS_HZ) -> pd.Series:
    """EMG envelope: z-score → high-pass 5 Hz → rectify → low-pass 20 Hz.

    Amplitude is preserved (no per-trial min-max) so cross-session and
    cross-channel recruitment ratios remain comparable.

    Handles columns with all-NaN (returns all-NaN Series) and columns
    that are too short to filter (< filter order).
    """
    clean = data.dropna()
    if len(clean) < 30:
        return data.copy()

    # 1. Z-score: remove DC offset and electrode gain differences
    std = np.std(clean)
    if std == 0:
        return data.copy()
    clean = (clean - np.mean(clean)) / std

    # 2. High-pass at 5 Hz — removes motion artifacts
    sos_hp = butter(4, 5, fs=fs, btype="high", analog=False, output="sos")
    filtered = sosfiltfilt(sos_hp, clean.values)

    # 3. Full-wave rectification
    rectified = np.abs(filtered)

    # 4. Low-pass at 20 Hz — extract smooth envelope
    sos_lp = butter(4, 20, fs=fs, btype="low", analog=False, output="sos")
    envelope = sosfiltfilt(sos_lp, rectified)

    return pd.Series(envelope, index=clean.index).reindex(data.index)


# ── Crank angle estimation ─────────────────────────────────────────────────

def estimate_crank_angles(df: pd.DataFrame) -> pd.DataFrame:
    """Estimate crank angles (0–360°) from the right quad outer IMU.

    Requires: trigno_right_quad_outer_{acc_x, acc_y, acc_z, gyro_z}

    Algorithm (from Hugo):
      1. Pitch angle from accelerometer.
      2. Zero-crossings on gyro_z to find direction reversals.
      3. Confirm TDC (top dead centre) where pitch > mean pitch.
      4. Interpolate 0→360° between consecutive TDC events.
      5. Left crank = (right + 180) % 360.
    """
    data = df.copy()

    acc_x = data["trigno_right_quad_outer_acc_x"]
    acc_y = data["trigno_right_quad_outer_acc_y"]
    acc_z = data["trigno_right_quad_outer_acc_z"]
    data["pitch_rad"] = np.arctan2(acc_x, np.sqrt(acc_y ** 2 + acc_z ** 2))

    gyro_z = data["trigno_right_quad_outer_gyro_z"].values
    zero_crossings = np.where(np.diff(np.sign(gyro_z)) != 0)[0]

    pitch_mean = data["pitch_rad"].mean()
    tdc_indices = [idx for idx in zero_crossings if data["pitch_rad"].iloc[idx] > pitch_mean]

    data["right_crank_angle"] = np.nan
    data.loc[data.index[tdc_indices], "right_crank_angle"] = 0.0

    if pd.api.types.is_datetime64_any_dtype(data.index):
        time_vals = (data.index - data.index[0]).total_seconds().values
    else:
        time_vals = data.index.values

    for i in range(len(tdc_indices) - 1):
        s, e = tdc_indices[i], tdc_indices[i + 1]
        interpolator = interp1d(
            [time_vals[s], time_vals[e]], [0, 360],
            bounds_error=False, fill_value="extrapolate",
        )
        data.loc[data.index[s:e], "right_crank_angle"] = interpolator(time_vals[s:e])

    data["right_crank_angle"] = data["right_crank_angle"].interpolate(method="linear") % 360
    data["left_crank_angle"]  = (data["right_crank_angle"] + 180) % 360
    data.drop(columns=["pitch_rad"], inplace=True)

    return data


# ── Main preprocessing pipeline ────────────────────────────────────────────

_ROW_FILTERS = {
    "bike_power":   lambda x: x if 0 < x < 1500 else None,
    "bike_cadence": lambda x: x if 0 < x < 200  else None,
}

_COLUMN_FILTERS = {
    # Remove instantaneous power spikes (top 0.3%)
    "bike_power": lambda x: x[x.between(x.quantile(0.00), x.quantile(0.997))],
    # Apply EMG envelope to every *_emg column
    re.compile(r"(.+)_emg"): preprocess_emg_envelope,
}


def preprocess_trial_df(df: pd.DataFrame) -> pd.DataFrame:
    """Full preprocessing pipeline for a trial DataFrame.

    Steps:
      1. Parse timestamps (ms → datetime); drop rows before 2000-01-01.
      2. Row-level filters (power, cadence validity).
      3. bike_torque diff (cumulative → instantaneous).
      4. Column-level filters (power quantile clip, EMG envelope).
      5. Resample to 1 ms grid with linear interpolation.
      6. Crank angle estimation (if IMU data available).

    Missing data (NaN gaps from a sensor being absent for part of a run) is
    preserved through interpolation with limit=100 ms — longer gaps remain NaN
    so they are distinguishable from measured zeros.
    """
    df = df.copy()

    # 1. Timestamps
    df["timestamp"] = pd.to_numeric(df["timestamp"], errors="coerce")
    df["datetime"]  = pd.to_datetime(df["timestamp"], unit="ms")

    invalid_count = (df["datetime"] < pd.Timestamp("2000-01-01")).sum()
    if invalid_count > 0:
        print(f"  Dropping {invalid_count} rows with invalid timestamps (< 2000-01-01)")
        df = df[df["datetime"] >= pd.Timestamp("2000-01-01")]

    # 2. Row filters
    for col, fn in _ROW_FILTERS.items():
        if col in df.columns:
            df[col] = df[col].apply(fn)

    # 3. bike_torque: cumulative → diff
    if "bike_torque" in df.columns:
        df["bike_torque"] = df["bike_torque"].diff()

    # 4. Column filters
    for pattern, fn in _COLUMN_FILTERS.items():
        if isinstance(pattern, str):
            if pattern in df.columns:
                df[pattern] = fn(df[pattern])
        else:
            matched = [c for c in df.columns if pattern.match(c)]
            for col in matched:
                df[col] = fn(df[col])

    # 5. Resample to 1 ms (preserves data from partial runs)
    df = (
        df.set_index("datetime")
        .resample("1ms")
        .mean(numeric_only=True)
        .interpolate(method="linear", limit=100)   # limit: don't bridge large sensor gaps
    )

    # 6. Crank angles
    required_imu = [
        "trigno_right_quad_outer_acc_x",
        "trigno_right_quad_outer_acc_y",
        "trigno_right_quad_outer_acc_z",
        "trigno_right_quad_outer_gyro_z",
    ]
    if all(c in df.columns for c in required_imu):
        df = estimate_crank_angles(df)
    else:
        print("  IMU data not available — skipping crank angle estimation.")

    return df
