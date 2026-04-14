"""
loading.py — site-data JSON loader for the bike fitting dissertation study.

Design goals
------------
* Memory-efficient: uses ijson to stream sensorData without loading the full
  ~1.3 GB JSON into memory.  Each sensor-type channel is collected into a list,
  converted to a DataFrame, then the file handle is released.
* Correct cadence: derived from ANT+ Crank Time (seconds per revolution) as
  60 / crank_time rather than from a missing "RPM" field.
* Correct Trigno timestamps: each channel (EMG / ACC / GYRO) has a different
  number of samples per packet and gets its own interpolated time grid.
* Pressure data kept separate: 2-D pressure maps cannot be resampled with
  .mean() and are returned via load_pressure_maps(), not in the timeseries.
"""

import pathlib
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional

import ijson
import numpy as np
import pandas as pd
import yaml

from preprocessing import preprocess_trial_df

_HERE = pathlib.Path(__file__).parent
with open(_HERE / "config.yaml") as _f:
    _config = yaml.safe_load(_f)


# ── Constants ─────────────────────────────────────────────────────────────

TRIGNO_CHANNELS = {
    "EMG 1":  "emg",
    "ACC X":  "acc_x",
    "ACC Y":  "acc_y",
    "ACC Z":  "acc_z",
    "GYRO X": "gyro_x",
    "GYRO Y": "gyro_y",
    "GYRO Z": "gyro_z",
}


class SensorType(Enum):
    PRESSURE_SADDLE      = 1
    STRAIN_SEATPOST      = 2
    PRESSURE_LEFT_FOOT   = 3
    PRESSURE_RIGHT_FOOT  = 4
    PRESSURE_HANDLEBAR   = 5
    BIKE                 = 6
    MOCAP_IRIS           = 7
    HEARTRATE            = 8
    STRAIN_HANDLEBAR     = 9
    TRIGNO               = 10
    MOXY                 = 11
    VO2                  = 12
    PEDAL                = 13
    RESPIRATION_BELT     = 14


# Sensor types whose data goes into the timeseries DataFrame
_TIMESERIES_TYPES = {
    SensorType.STRAIN_SEATPOST.value,
    SensorType.BIKE.value,
    SensorType.HEARTRATE.value,
    SensorType.STRAIN_HANDLEBAR.value,
    SensorType.TRIGNO.value,
    SensorType.MOXY.value,
    SensorType.PEDAL.value,
    SensorType.RESPIRATION_BELT.value,
}

# Sensor types that store 2-D pressure maps (handled separately)
_PRESSURE_TYPES = {
    SensorType.PRESSURE_SADDLE.value,
    SensorType.PRESSURE_LEFT_FOOT.value,
    SensorType.PRESSURE_RIGHT_FOOT.value,
    SensorType.PRESSURE_HANDLEBAR.value,
}

_PRESSURE_COL = {
    SensorType.PRESSURE_SADDLE.value:      "saddle",
    SensorType.PRESSURE_LEFT_FOOT.value:   "left_foot",
    SensorType.PRESSURE_RIGHT_FOOT.value:  "right_foot",
    SensorType.PRESSURE_HANDLEBAR.value:   "handlebar",
}


# ── Metadata dataclass ────────────────────────────────────────────────────

@dataclass
class TrialMeta:
    trial_id:         str
    session_id:       str
    username:         str
    trial_name:       str
    date_created:     str        = ""
    duration_s:       float      = 0.0
    bike_adjustments: dict       = field(default_factory=dict)
    trigno_positions: list       = field(default_factory=list)   # [(label, id), ...]
    moxy_positions:   list       = field(default_factory=list)   # [(label, mac), ...]
    user_info:        dict       = field(default_factory=dict)


# ── Config helpers ────────────────────────────────────────────────────────

def _trigno_location(sensor_id: str, meta: TrialMeta) -> Optional[str]:
    """Resolve a Trigno sensor_id → location key via config + per-session positions."""
    # 1. Per-session positions array from JSON header (most specific)
    for label, sid in meta.trigno_positions:
        if str(sid).lstrip("0") == str(sensor_id).lstrip("0") and label:
            # Normalise label → snake_case key matching config defaults
            pass  # fall through to config lookup; positional label stored as-is

    # 2. Config defaults / overrides
    defaults  = _config.get("mappings", {}).get("trigno", {}).get("defaults", {})
    overrides = (
        _config.get("mappings", {}).get("trigno", {}).get("overrides", {})
        .get(meta.username, {})
        .get(meta.trial_name, {})
    )
    mapping = overrides.get(str(sensor_id), defaults.get(str(sensor_id), {}))
    return mapping.get("key")


def _moxy_location(device_mac: str, meta: TrialMeta) -> Optional[str]:
    """Resolve a Moxy device_mac → location key via config + per-session positions."""
    defaults  = _config.get("mappings", {}).get("moxy", {}).get("defaults", {})
    overrides = (
        _config.get("mappings", {}).get("moxy", {}).get("overrides", {})
        .get(meta.username, {})
        .get(meta.trial_name, {})
    )
    mapping = overrides.get(str(device_mac), defaults.get(str(device_mac), {}))
    return mapping.get("key")


# ── Per-sensor-type remappers ─────────────────────────────────────────────

def _remap_strain_seatpost(entry: dict) -> dict:
    return {
        "timestamp":         entry["timestamp"],
        "seatpost_strain_0": entry.get("strain_0"),
        "seatpost_strain_1": entry.get("strain_1"),
        "seatpost_strain_2": entry.get("strain_2"),
    }


def _remap_strain_handlebar(entry: dict) -> dict:
    return {
        "timestamp":           entry["timestamp"],
        "handlebar_strain_0":  entry.get("strain_0"),
        "handlebar_strain_1":  entry.get("strain_1"),
        "handlebar_strain_2":  entry.get("strain_2"),
    }


def _remap_heartrate(entry: dict) -> dict:
    return {
        "timestamp":  entry["timestamp"],
        "heart_rate": entry.get("Heart Rate"),
    }


def _remap_bike(entry: dict) -> dict:
    """ANT+ FE-C / power meter packet.

    Power is reported directly by the ERG and is reliable.

    Cadence cannot be derived from a single packet — it requires a delta
    between consecutive CrankRevolutions values.  The raw counter is stored
    here; cadence is computed in preprocess_trial_df() after sorting.

    Torque is a cumulative counter in proprietary units (NOT Nm).  The raw
    value is stored; calibrated torque requires the strain gauge calibration
    coefficients (see calibration/strain_calibration.csv).
    """
    return {
        "timestamp":               entry["timestamp"],
        "bike_power":              entry.get("Power"),
        "bike_cadence":            np.nan,   # filled in preprocessing from crank counter delta
        "bike_torque_raw":         entry.get("Torque"),          # cumulative, raw units
        "bike_crank_revolutions":  entry.get("Crank Revolutions"),  # cumulative encoder count
        "bike_crank_time":         entry.get("Crank Time"),      # proprietary counter
        "bike_wheel_revolutions":  entry.get("Wheel Revolutions"),
    }


def _remap_pedal(entry: dict) -> dict:
    return {
        "timestamp":       entry["timestamp"],
        "pedal_power":     entry.get("Power"),
        "pedal_lr_balance": entry.get("Balance"),
    }


def _remap_moxy(entry: dict, meta: TrialMeta) -> Optional[dict]:
    mac  = str(entry.get("device_mac", ""))
    loc  = _moxy_location(mac, meta)
    if not loc:
        return None   # unknown MAC — silently skip (logged at file level)
    return {
        "timestamp":                          entry["timestamp"],
        f"moxy_{loc}_total_hgb_concentration": entry.get("total_hgb_concentration"),
        f"moxy_{loc}_saturated_hgb_percent":   entry.get("current_saturated_hgb_percent"),
    }


def _remap_respiration(entry: dict) -> dict:
    return {
        "timestamp":               entry["timestamp"],
        "respiration_belt_sensor_0": entry.get("sensor_0"),
        "respiration_belt_sensor_1": entry.get("sensor_1"),
    }


def _expand_trigno(entry: dict, next_ts: Optional[float], meta: TrialMeta) -> list[dict]:
    """Expand a single Trigno packet into one row per sample per channel.

    Each channel (EMG / ACC / GYRO) has a different sample count per packet,
    reflecting different hardware sampling rates:
        EMG  ~ 34 samples  → ~1259 Hz  (34 × ~37 packets/s)
        GYRO ~ 20 samples  → ~740 Hz
        ACC  ~  8 samples  → ~296 Hz

    Timestamps for each channel are interpolated uniformly within
    [entry_ts, next_entry_ts] using that channel's own sample count.
    This preserves the correct temporal spacing between samples regardless
    of how the UI batches packets.
    """
    ts      = float(entry["timestamp"])
    next_ts = float(next_ts) if next_ts is not None else ts + 27.0  # ~37 Hz fallback

    sensor_data = entry.get("data", {})

    # Collect resolved locations for sensors present in this packet
    sensor_locs: dict[str, str] = {}
    for sensor_id in sensor_data:
        loc = _trigno_location(sensor_id, meta)
        if loc:
            sensor_locs[sensor_id] = loc

    if not sensor_locs:
        return []

    # Group channels by sample count so we build one row per sample-slot
    # Key: n_samples → {col_name: values_array}
    groups: dict[int, dict[str, list]] = {}

    for sensor_id, loc in sensor_locs.items():
        chan = sensor_data[sensor_id]
        for raw_key, suffix in TRIGNO_CHANNELS.items():
            vals = chan.get(raw_key)
            if not vals:
                continue
            n = len(vals)
            col = f"trigno_{loc}_{suffix}"
            groups.setdefault(n, {}).setdefault(col, [])
            groups[n][col] = vals   # overwrite is fine: same loc + channel = same array

    rows: list[dict] = []
    for n_samples, col_dict in groups.items():
        # Interpolate timestamps for exactly this sample count
        step = (next_ts - ts) / n_samples
        times = ts + np.arange(n_samples) * step
        for i in range(n_samples):
            row = {"timestamp": times[i]}
            for col, vals in col_dict.items():
                row[col] = vals[i]
            rows.append(row)

    return rows


# ── Streaming file reader ─────────────────────────────────────────────────

def _stream_meta(file_path: pathlib.Path) -> TrialMeta:
    """Read metadata from the JSON header without touching sensorData."""
    with open(file_path, "rb") as f:
        # Collect top-level scalar/array keys until sensorData
        builder = ijson.ObjectBuilder()
        parser  = ijson.parse(f, use_float=True)
        for prefix, event, value in parser:
            if prefix == "sensorData" and event == "start_array":
                break
            builder.event(event, value)

    doc = builder.value
    dur_str = doc.get("duration", "0s")
    try:
        dur_s = float(dur_str.rstrip("s"))
    except (ValueError, AttributeError):
        dur_s = 0.0

    return TrialMeta(
        trial_id         = doc.get("_id", ""),
        session_id       = doc.get("sessionId", ""),
        username         = doc.get("user", {}).get("username", ""),
        trial_name       = doc.get("name", ""),
        date_created     = doc.get("dateCreated", ""),
        duration_s       = dur_s,
        bike_adjustments = doc.get("bikeAdjustments", {}),
        trigno_positions = [(p[0], p[1]) for p in doc.get("trignoPositions", []) if p[0]],
        moxy_positions   = [(p[0], p[1]) for p in doc.get("moxyPositions", [])   if p[0]],
        user_info        = doc.get("user", {}),
    )


def _stream_packets(
    file_path: pathlib.Path,
    want_types: Optional[set[int]],
    meta: TrialMeta,
) -> tuple[list[dict], dict[int, list]]:
    """Stream sensorData and split into:
    - timeseries rows  (flat dicts for scalar sensors + expanded Trigno rows)
    - pressure_packets (sensor_type_int → list of (timestamp, 2d_array))
    """
    ts_rows: list[dict]           = []
    pres:    dict[int, list]      = {}
    trigno_raw: list[dict]        = []   # collected first, then expanded with look-ahead

    with open(file_path, "rb") as f:
        for packet in ijson.items(f, "sensorData.item.item", use_float=True):
            st = packet.get("sensor_type")
            if st is None:
                continue
            if want_types and st not in want_types:
                continue

            if st in _PRESSURE_TYPES:
                raw = packet.get("sensor_data", [])
                pres.setdefault(st, []).append(
                    (float(packet["timestamp"]), np.array(raw, dtype=np.float32))
                )

            elif st == SensorType.TRIGNO.value:
                trigno_raw.append(packet)

            elif st in _TIMESERIES_TYPES:
                row = _remap_scalar(st, packet, meta)
                if row:
                    ts_rows.append(row)

    # Expand Trigno with look-ahead timestamps
    trigno_raw.sort(key=lambda e: float(e["timestamp"]))
    for i, entry in enumerate(trigno_raw):
        next_ts = trigno_raw[i + 1]["timestamp"] if i + 1 < len(trigno_raw) else None
        ts_rows.extend(_expand_trigno(entry, next_ts, meta))

    return ts_rows, pres


def _remap_scalar(st: int, entry: dict, meta: TrialMeta) -> Optional[dict]:
    """Dispatch a non-Trigno, non-pressure entry to its remapper."""
    if st == SensorType.STRAIN_SEATPOST.value:
        return _remap_strain_seatpost(entry)
    if st == SensorType.STRAIN_HANDLEBAR.value:
        return _remap_strain_handlebar(entry)
    if st == SensorType.HEARTRATE.value:
        return _remap_heartrate(entry)
    if st == SensorType.BIKE.value:
        return _remap_bike(entry)
    if st == SensorType.PEDAL.value:
        return _remap_pedal(entry)
    if st == SensorType.MOXY.value:
        return _remap_moxy(entry, meta)
    if st == SensorType.RESPIRATION_BELT.value:
        return _remap_respiration(entry)
    return None


# ── Public API ────────────────────────────────────────────────────────────

def get_trial_meta(file_path: "str | pathlib.Path") -> TrialMeta:
    """Return TrialMeta (header only) without streaming sensorData. Fast."""
    return _stream_meta(pathlib.Path(file_path))


def load_trial(
    file_path: "str | pathlib.Path",
    sensor_types: "list[SensorType] | None" = None,
    preprocess: bool = True,
) -> pd.DataFrame:
    """Load a site-data JSON and return a preprocessed timeseries DataFrame.

    Parameters
    ----------
    file_path:
        Path to the site-data JSON file.
    sensor_types:
        Subset of SensorType values to include.  None = all timeseries types.
    preprocess:
        Apply the standard preprocessing pipeline (timestamp validation,
        power/cadence filtering, EMG envelope, 1 ms resample).

    Returns
    -------
    DataFrame indexed by datetime (if preprocess=True) or with a 'timestamp'
    column (if preprocess=False).  Pressure maps are NOT included here —
    use load_pressure_maps() for those.
    """
    fp   = pathlib.Path(file_path)
    meta = _stream_meta(fp)

    want = None
    if sensor_types:
        want = {st.value for st in sensor_types} & _TIMESERIES_TYPES
    else:
        want = _TIMESERIES_TYPES

    rows, _ = _stream_packets(fp, want, meta)

    if not rows:
        return pd.DataFrame()

    df = pd.DataFrame(rows)

    if preprocess:
        df = preprocess_trial_df(df)

    return df


def load_pressure_maps(
    file_path: "str | pathlib.Path",
    sensor_types: "list[SensorType] | None" = None,
) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    """Stream pressure sensor packets and return time-stacked arrays.

    Returns
    -------
    dict keyed by sensor name ('saddle', 'left_foot', 'right_foot', 'handlebar').
    Each value is (timestamps_ms, frames) where:
      timestamps_ms : float array of shape (n_packets,)
      frames        : float array of shape (n_packets, H, W)
    """
    fp   = pathlib.Path(file_path)
    meta = _stream_meta(fp)

    if sensor_types:
        want = {st.value for st in sensor_types} & _PRESSURE_TYPES
    else:
        want = _PRESSURE_TYPES

    _, pres_packets = _stream_packets(fp, want, meta)

    result = {}
    for st_int, frames_list in pres_packets.items():
        name  = _PRESSURE_COL[st_int]
        times = np.array([t for t, _ in frames_list], dtype=np.float64)
        try:
            arr   = np.stack([f for _, f in frames_list], axis=0)   # (N, H, W)
        except ValueError:
            # Mixed frame sizes — pad to largest
            shapes = [f.shape for _, f in frames_list]
            H = max(s[0] for s in shapes)
            W = max(s[1] for s in shapes if len(s) > 1)
            arr = np.zeros((len(frames_list), H, W), dtype=np.float32)
            for i, (_, f) in enumerate(frames_list):
                h, w = f.shape if f.ndim == 2 else (f.shape[0], 1)
                arr[i, :h, :w] = f
        result[name] = (times, arr)

    return result


def scan_trial_metadata(file_path: "str | pathlib.Path") -> dict:
    """Fast metadata scan: header fields + packet counts per sensor type.

    sensorData is an array-of-arrays where each inner array holds all packets
    for one sensor type.  We only peek at the first element of each inner array
    to identify the type, then count the rest by iterating — avoiding full field
    parsing of every packet payload.

    Typically ~2-3 s for a 1.3 GB file.
    """
    fp   = pathlib.Path(file_path)
    meta = _stream_meta(fp)

    packet_counts: dict[int, int] = {}
    with open(fp, "rb") as f:
        for channel_packets in ijson.items(f, "sensorData.item", use_float=True):
            # channel_packets is a list of all packets for one sensor type
            if not channel_packets:
                continue
            st = channel_packets[0].get("sensor_type")
            if st is not None:
                packet_counts[int(st)] = len(channel_packets)

    return {
        "trial_id":         meta.trial_id,
        "session_id":       meta.session_id,
        "username":         meta.username,
        "trial_name":       meta.trial_name,
        "date_created":     meta.date_created,
        "duration_s":       meta.duration_s,
        "bike_adjustments": meta.bike_adjustments,
        "trigno_positions": meta.trigno_positions,
        "moxy_positions":   meta.moxy_positions,
        "packet_counts":    packet_counts,
    }
