"""
loading.py — site-data JSON loader for the bike fitting dissertation study.

Adapted from Hugo's hugos/loading.py.  The sensor entry format and SensorType
enum are identical; the config path is resolved relative to this file so it
works regardless of the working directory.
"""

import json
import pathlib
from dataclasses import dataclass
from enum import Enum

import numpy as np
import pandas as pd
import yaml

from preprocessing import preprocess_trial_df

_HERE = pathlib.Path(__file__).parent
with open(_HERE / "config.yaml") as _f:
    _config = yaml.safe_load(_f)


TRIGNO_KEYS = ["EMG 1", "ACC X", "ACC Y", "ACC Z", "GYRO X", "GYRO Y", "GYRO Z"]
TRIGNO_KEY_COL_SUFFIX = {
    "EMG 1":  "emg",
    "ACC X":  "acc_x",
    "ACC Y":  "acc_y",
    "ACC Z":  "acc_z",
    "GYRO X": "gyro_x",
    "GYRO Y": "gyro_y",
    "GYRO Z": "gyro_z",
}


class SensorType(Enum):
    PRESSURE_SADDLE   = 1
    STRAIN_SEATPOST   = 2
    PRESSURE_LEFT_FOOT  = 3
    PRESSURE_RIGHT_FOOT = 4
    PRESSURE_HANDLEBAR  = 5
    BIKE              = 6
    MOCAP_IRIS        = 7
    HEARTRATE         = 8
    STRAIN_HANDLEBAR  = 9
    TRIGNO            = 10
    MOXY              = 11
    VO2               = 12
    PEDAL             = 13
    RESPIRATION_BELT  = 14


@dataclass
class TrialMeta:
    trial_id:   str
    username:   str
    trial_name: str


def remap_sensor_entry(
    entry: dict,
    raw_type: int,
    trial_meta: TrialMeta,
    next_timestamp=None,
) -> "dict | list[dict]":
    """Convert a raw sensor entry from the MongoDB JSON export into a flat row
    (or list of rows for TRIGNO, which expands packet samples).
    """
    sensor_type = SensorType(raw_type)
    remapped = {
        "timestamp":   entry["timestamp"],
        "sensor_type": sensor_type.name,
    }

    if sensor_type == SensorType.STRAIN_SEATPOST:
        remapped["seatpost_strain_0"] = entry.get("strain_0")
        remapped["seatpost_strain_1"] = entry.get("strain_1")
        remapped["seatpost_strain_2"] = entry.get("strain_2")

    elif sensor_type == SensorType.HEARTRATE:
        remapped["heart_rate"] = entry.get("Heart Rate")

    elif sensor_type == SensorType.BIKE:
        remapped["bike_torque"]             = entry.get("Torque")
        remapped["bike_power"]              = entry.get("Power")
        remapped["bike_cadence"]            = entry.get("RPM")
        remapped["bike_wheel_revolutions"]  = entry.get("Wheel Revolutions")
        remapped["bike_wheel_time"]         = entry.get("Wheel Time")
        remapped["bike_crank_revolutions"]  = entry.get("Crank Revolutions")
        remapped["bike_crank_time"]         = entry.get("Crank Time")

    elif sensor_type == SensorType.PEDAL:
        remapped["pedal_lr_balance"] = entry.get("Balance")
        remapped["pedal_power"]      = entry.get("Power")

    elif sensor_type == SensorType.MOXY:
        try:
            sensor_key = (
                _config["mappings"]["moxy"]["overrides"]
                .get(trial_meta.username, {})
                .get(trial_meta.trial_name, {})
                .get(str(entry["device_mac"]),
                     _config["mappings"]["moxy"]["defaults"]
                     .get(str(entry["device_mac"]), {}))
                .get("key")
            )
            if sensor_key is None:
                raise KeyError(f"Moxy MAC {entry['device_mac']} not in config for "
                               f"{trial_meta.username}/{trial_meta.trial_name}")
            remapped[f"moxy_{sensor_key}_total_hgb_concentration"] = entry.get("total_hgb_concentration")
            remapped[f"moxy_{sensor_key}_saturated_hgb_percent"]   = entry.get("current_saturated_hgb_percent")
        except KeyError as e:
            print(f"WARNING: {e} — skipping Moxy entry")
            return remapped

    elif sensor_type == SensorType.TRIGNO:
        ts      = float(entry["timestamp"])
        next_ts = float(next_timestamp) if next_timestamp is not None else None

        trigno_defaults  = _config["mappings"]["trigno"]["defaults"]
        trigno_overrides = (
            _config["mappings"]["trigno"]["overrides"]
            .get(trial_meta.username, {})
            .get(trial_meta.trial_name, {})
        )

        # Find max sample count across all sensors/channels to size the output
        max_n = 0
        sensor_locations = {}
        for sensor_id, sensor_data in entry.get("data", {}).items():
            location = (
                trigno_overrides.get(sensor_id, trigno_defaults.get(sensor_id, {}))
                .get("key")
            )
            if location is None:
                continue
            sensor_locations[sensor_id] = location
            for key in TRIGNO_KEYS:
                vals = sensor_data.get(key)
                if vals:
                    max_n = max(max_n, len(vals))

        if max_n == 0:
            return remapped

        # Interpolate timestamps uniformly between this entry and the next
        step = (next_ts - ts) / max_n if next_ts is not None else 1.0
        timestamps = ts + np.arange(max_n) * step

        rows = []
        for i in range(max_n):
            row = {"timestamp": timestamps[i], "sensor_type": sensor_type.name}
            for sensor_id, location in sensor_locations.items():
                sensor_data = entry["data"][sensor_id]
                for key in TRIGNO_KEYS:
                    vals = sensor_data.get(key)
                    if vals and i < len(vals):
                        row[f"trigno_{location}_{TRIGNO_KEY_COL_SUFFIX[key]}"] = vals[i]
            rows.append(row)
        return rows

    elif sensor_type == SensorType.PRESSURE_SADDLE:
        # sensor_data is a 2-D list (20×20 or similar) or flat list
        raw = entry.get("sensor_data", [])
        remapped["saddle_pressure"] = np.array(raw)

    elif sensor_type == SensorType.PRESSURE_LEFT_FOOT:
        remapped["left_foot_pressure"] = np.array(entry.get("sensor_data", []))

    elif sensor_type == SensorType.PRESSURE_RIGHT_FOOT:
        remapped["right_foot_pressure"] = np.array(entry.get("sensor_data", []))

    elif sensor_type == SensorType.PRESSURE_HANDLEBAR:
        remapped["handlebar_pressure"] = np.array(entry.get("sensor_data", []))

    elif sensor_type == SensorType.STRAIN_HANDLEBAR:
        remapped["handlebar_strain_0"] = entry.get("strain_0")
        remapped["handlebar_strain_1"] = entry.get("strain_1")
        remapped["handlebar_strain_2"] = entry.get("strain_2")

    elif sensor_type == SensorType.RESPIRATION_BELT:
        remapped["respiration_belt_sensor_0"] = entry.get("sensor_0")
        remapped["respiration_belt_sensor_1"] = entry.get("sensor_1")

    else:
        print(f"WARNING: no remapping for {sensor_type} — raw entry: {entry}")

    return remapped


def load_trial(
    file_path: "str | pathlib.Path",
    sensor_types: "list[SensorType] | None" = None,
    preprocess: bool = True,
) -> pd.DataFrame:
    """Load a site-data JSON trial file and return a preprocessed DataFrame.

    Parameters
    ----------
    file_path:
        Path to the JSON file (e.g. site-data/participant-1-session-2.json).
    sensor_types:
        Subset of SensorType values to load.  None = all types.
    preprocess:
        Apply the standard preprocessing pipeline (timestamp validation,
        power/cadence filtering, EMG envelope, crank angle estimation,
        1 ms resample).  Set False to get raw rows.

    Returns
    -------
    DataFrame indexed by datetime (if preprocess=True) or flat (if False).
    """
    with open(file_path, "r") as f:
        data = json.load(f)

    trial_meta = TrialMeta(
        trial_id   = data["_id"],
        username   = data["user"]["username"],
        trial_name = data["name"],
    )

    include_types = (
        {st.value for st in sensor_types} if sensor_types else None
    )

    other_entries  = []
    trigno_entries = []

    for chunk in data["sensorData"]:
        for entry in chunk:
            st = entry.get("sensor_type")
            if include_types and st not in include_types:
                continue
            if st == SensorType.TRIGNO.value:
                trigno_entries.append(entry)
            else:
                other_entries.append(entry)

    # Process non-TRIGNO entries
    rows = []
    for entry in other_entries:
        result = remap_sensor_entry(entry, entry["sensor_type"], trial_meta)
        if isinstance(result, dict):
            rows.append(result)
        else:
            rows.extend(result)

    # Process TRIGNO with look-ahead timestamp interpolation
    trigno_entries.sort(key=lambda e: float(e["timestamp"]))
    for i, entry in enumerate(trigno_entries):
        next_ts = trigno_entries[i + 1]["timestamp"] if i + 1 < len(trigno_entries) else None
        result  = remap_sensor_entry(entry, entry["sensor_type"], trial_meta, next_timestamp=next_ts)
        if isinstance(result, dict):
            rows.append(result)
        else:
            rows.extend(result)

    df = pd.DataFrame(rows)

    if preprocess:
        df = preprocess_trial_df(df)

    return df


def get_trial_meta(file_path: "str | pathlib.Path") -> TrialMeta:
    """Return TrialMeta without loading sensor data (fast)."""
    with open(file_path, "r") as f:
        data = json.load(f)
    return TrialMeta(
        trial_id   = data["_id"],
        username   = data["user"]["username"],
        trial_name = data["name"],
    )
