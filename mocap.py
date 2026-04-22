"""
mocap.py -- motion capture loading and joint angle computation.

Adapted directly from Hugo's hugos/mocap.py.
Mocap data is stored as JSON files (Theia3D output) with 4x4 homogeneous
pose matrices per segment, one file per participant/session.
"""

import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.signal import butter, sosfiltfilt

# -- Joint definitions ------------------------------------------------------
# Each entry: (proximal_segment, distal_segment)
JOINT_ANGLE_COMPONENTS = {
    "left_knee_angle":      ("l_thigh",  "l_shank"),
    "right_knee_angle":     ("r_thigh",  "r_shank"),
    "left_hip_angle":       ("pelvis",   "l_thigh"),
    "right_hip_angle":      ("pelvis",   "r_thigh"),
    "left_ankle_angle":     ("l_shank",  "l_foot"),
    "right_ankle_angle":    ("r_shank",  "r_foot"),
    "left_toe_angle":       ("l_toes",   "l_foot"),
    "right_toe_angle":      ("r_toes",   "r_foot"),
    "left_elbow_angle":     ("l_uarm",   "l_larm"),
    "right_elbow_angle":    ("r_uarm",   "r_larm"),
    "left_shoulder_angle":  ("thorax",   "l_uarm"),
    "right_shoulder_angle": ("thorax",   "r_uarm"),
    "left_wrist_angle":     ("l_larm",   "l_hand"),
    "right_wrist_angle":    ("r_larm",   "r_hand"),
    "neck_angle":           ("thorax",   "neck"),
    "head_angle":           ("neck",     "head"),
    "abdomen_angle":        ("pelvis",   "abdomen"),
    "thorax_angle":         ("abdomen",  "thorax"),
}

# Crank reference column for cycle detection (right knee sagittal plane)
CRANK_REF_COL  = "right_knee_angle_z"
FS_MOCAP       = 100          # Theia export frame rate (Hz)
FILTER_CUTOFF  = 6            # Low-pass cutoff for joint angles (Hz)
TRIM_SECONDS   = 60           # Trim this many seconds from start/end
N_CRANK_BINS   = 36           # 10 deg per bin
MIN_CYCLE_MS   = 400          # Minimum pedal cycle duration (ms) -> 150 RPM
MAX_CYCLE_MS   = 1000         # Maximum pedal cycle duration (ms) -> 60 RPM


# -- Core angle computation -------------------------------------------------

def compute_euler_angles(
    pose_matrices_a: np.ndarray,
    pose_matrices_b: np.ndarray,
) -> np.ndarray:
    """Relative Euler angles (yaw, pitch, roll) between two pose series.

    Parameters
    ----------
    pose_matrices_a, pose_matrices_b : (N, 4, 4) arrays
        Homogeneous pose matrices for the proximal and distal segments.

    Returns
    -------
    (N, 3) array of [yaw, pitch, roll] in degrees.
    """
    relative = np.linalg.inv(pose_matrices_a) @ pose_matrices_b
    R     = relative[:, :3, :3]
    yaw   = np.arctan2(R[:, 1, 0], R[:, 0, 0])
    pitch = np.arcsin(np.clip(-R[:, 2, 0], -1, 1))
    roll  = np.arctan2(R[:, 2, 1], R[:, 2, 2])
    return np.degrees(np.column_stack([yaw, pitch, roll]))


def _parse_segment_poses(segments: list) -> dict:
    """Parse raw segment list into {name: (N, 4, 4) pose array}.

    Invalid poses (len != 16) are replaced by forward-fill or identity.
    """
    pose_dict = {}
    for seg in segments:
        frames = []
        last_valid = None
        for p in seg["pose"]:
            if len(p) != 16:
                frames.append(last_valid if last_valid is not None else np.eye(4).ravel().tolist())
            else:
                frames.append(p)
                last_valid = p
        pose_dict[seg["name"]] = np.array(frames).reshape(-1, 4, 4)
    return pose_dict


def _build_joint_angle_df(joint_angles: dict, frame_rate: float) -> pd.DataFrame:
    """Build DataFrame: timestamp (s) + {joint}_x/y/z columns."""
    first_key  = next(iter(joint_angles))
    num_frames = joint_angles[first_key].shape[0]

    data = {"timestamp": np.arange(num_frames) / frame_rate}
    for joint_name, angles in joint_angles.items():
        for j, dim in enumerate(["x", "y", "z"]):
            data[f"{joint_name}_{dim}"] = angles[:, j]

    return pd.DataFrame(data)


# -- File loading -----------------------------------------------------------

def load_joint_angles(filename: "str | Path") -> "tuple[pd.DataFrame, dict]":
    """Load a Theia3D mocap JSON and return (joint_angle_df, metadata).

    Expected JSON structure::

        {
          "data":  {"subjects": [{"segments": [...]}]},
          "trial": {"frame_rate": 100}
        }

    Returns
    -------
    df : DataFrame with columns timestamp, {joint}_{x|y|z}  (54 angle columns)
    meta : dict with frame_rate, num_frames, duration (s)
    """
    with open(filename) as f:
        data = json.load(f)

    segments   = data["data"]["subjects"][0]["segments"]
    frame_rate = data["trial"]["frame_rate"]

    pose_dict    = _parse_segment_poses(segments)
    joint_angles = {
        name: compute_euler_angles(pose_dict[seg_a], pose_dict[seg_b])
        for name, (seg_a, seg_b) in JOINT_ANGLE_COMPONENTS.items()
        if seg_a in pose_dict and seg_b in pose_dict
    }

    df = _build_joint_angle_df(joint_angles, frame_rate)
    meta = {
        "frame_rate": frame_rate,
        "num_frames": len(df),
        "duration":   len(df) / frame_rate,
    }
    return df, meta


# -- Filtering --------------------------------------------------------------

def apply_lowpass_filter(
    df: pd.DataFrame,
    joint_cols: "list[str] | None" = None,
    cutoff_hz: float = FILTER_CUTOFF,
    fs: int = FS_MOCAP,
    order: int = 4,
) -> pd.DataFrame:
    """Zero-phase low-pass Butterworth filter on joint angle columns."""
    df = df.copy()
    if joint_cols is None:
        joint_cols = [c for c in df.columns if c != "timestamp"]

    sos = butter(order, cutoff_hz, fs=fs, btype="low", output="sos")
    for col in joint_cols:
        if col in df.columns:
            filled = df[col].ffill().bfill()
            df[col] = sosfiltfilt(sos, filled.values)

    return df


# -- Crank cycle extraction -------------------------------------------------

def estimate_crank_angle_mocap(df: pd.DataFrame, ref_col: str = CRANK_REF_COL) -> pd.DataFrame:
    """Estimate crank angle (0-360 deg) from knee flexion minima (TDC).

    Uses the filtered `right_knee_angle_z` column as proxy for crank position.
    TDC (top dead centre, leg most extended) = minima of knee flexion.
    """
    from scipy.signal import find_peaks

    df   = df.copy()
    knee = df[ref_col].values

    # TDC = minimum knee flexion
    min_dist = int((MIN_CYCLE_MS / 1000) * FS_MOCAP)
    max_dist = int((MAX_CYCLE_MS / 1000) * FS_MOCAP)
    troughs, _  = find_peaks(-knee, distance=min_dist)

    if len(troughs) < 2:
        df["crank_angle"] = np.nan
        return df

    time_vals = df["timestamp"].values
    crank     = np.full(len(df), np.nan)

    for i in range(len(troughs) - 1):
        s, e = troughs[i], troughs[i + 1]
        n    = e - s
        if n < 1:
            continue
        crank[s:e] = np.linspace(0, 360, n, endpoint=False)

    df["crank_angle"] = crank
    df["crank_angle"] = df["crank_angle"].interpolate(method="linear") % 360
    return df


def extract_crank_cycles(
    df: pd.DataFrame,
    joint_cols: "list[str] | None" = None,
    n_bins: int = N_CRANK_BINS,
    trim_seconds: float = TRIM_SECONDS,
) -> np.ndarray:
    """Bin joint angles by crank position and average across cycles.

    Returns
    -------
    (n_cycles, n_bins, n_features) array.
    """
    if joint_cols is None:
        joint_cols = [c for c in df.columns if c not in ("timestamp", "crank_angle")]

    # Trim start/end to remove spin-up and cool-down
    t_max = df["timestamp"].max()
    df = df[(df["timestamp"] >= trim_seconds) & (df["timestamp"] <= t_max - trim_seconds)]

    if "crank_angle" not in df.columns:
        df = estimate_crank_angle_mocap(df)

    # Detect individual cycles from TDC crossings in crank_angle
    angles = df["crank_angle"].values
    cycles = []
    start  = None

    for i in range(1, len(angles)):
        if np.isnan(angles[i]):
            start = None
            continue
        if angles[i] < angles[i - 1] - 180:  # wrap-around: completed a cycle
            if start is not None:
                duration_ms = (i - start) * (1000 / FS_MOCAP)
                if MIN_CYCLE_MS <= duration_ms <= MAX_CYCLE_MS:
                    cycles.append((start, i))
            start = i
        if start is None:
            start = i

    if not cycles:
        return np.empty((0, n_bins, len(joint_cols)))

    bin_edges  = np.linspace(0, 360, n_bins + 1)
    all_cycles = []

    for s, e in cycles:
        seg    = df.iloc[s:e]
        binned = np.full((n_bins, len(joint_cols)), np.nan)
        for b in range(n_bins):
            lo, hi = bin_edges[b], bin_edges[b + 1]
            mask   = (seg["crank_angle"] >= lo) & (seg["crank_angle"] < hi)
            window = seg.loc[mask, joint_cols]
            if len(window):
                binned[b] = window.mean().values
        all_cycles.append(binned)

    return np.array(all_cycles)  # (n_cycles, n_bins, n_features)
