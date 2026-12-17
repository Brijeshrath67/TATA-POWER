"""Data loading and cleaning utilities for Tata Power train.xlsx."""

from __future__ import annotations

import hashlib
import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd

NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
DEFAULT_XLSX_PATH = Path(__file__).resolve().parent.parent / "train.xlsx"


def _col_to_idx(col_str: str) -> int:
    idx = 0
    for ch in col_str:
        idx = idx * 26 + (ord(ch) - ord("A") + 1)
    return idx - 1


def read_xlsx_sheet(path: Path | str = DEFAULT_XLSX_PATH) -> pd.DataFrame:
    """Read the first worksheet of an .xlsx file without external Excel dependencies."""
    path = Path(path)
    with zipfile.ZipFile(path) as z:
        strings: list[str] = []
        if "xl/sharedStrings.xml" in z.namelist():
            root = ET.fromstring(z.read("xl/sharedStrings.xml"))
            for si in root.findall(f"{NS}si"):
                texts = [t.text or "" for t in si.iter(f"{NS}t")]
                strings.append("".join(texts))

        s1 = ET.fromstring(z.read("xl/worksheets/sheet1.xml"))
        rows_data: list[list[Optional[str]]] = []
        for r in s1.findall(f".//{NS}row"):
            row_dict: dict[int, Optional[str]] = {}
            for c in r.findall(f"{NS}c"):
                ref = c.attrib.get("r", "")
                m = re.match(r"([A-Z]+)", ref)
                col_idx = _col_to_idx(m.group(1)) if m else len(row_dict)
                t = c.attrib.get("t")
                v = c.find(f"{NS}v")
                val = v.text if v is not None else None
                if t == "s" and val is not None:
                    val = strings[int(val)]
                row_dict[col_idx] = val
            if row_dict:
                max_c = max(row_dict.keys())
                rows_data.append([row_dict.get(i, None) for i in range(max_c + 1)])

    header = [str(h).strip() for h in rows_data[0]]
    return pd.DataFrame(rows_data[1:], columns=header)


def _excel_serial_to_datetime(series: pd.Series) -> pd.Series:
    numeric = pd.to_numeric(series, errors="coerce")
    return pd.to_datetime("1899-12-30") + pd.to_timedelta(numeric, unit="D")


def _extract_kva(equipment_text: str) -> float:
    if not isinstance(equipment_text, str):
        return 250.0
    m = re.search(r"(\d+(?:\.\d+)?)\s*KVA", equipment_text.upper())
    return float(m.group(1)) if m else 250.0


def _extract_zone(location_text: str) -> str:
    if not isinstance(location_text, str):
        return "UNKNOWN"
    parts = location_text.strip().split()
    if len(parts) >= 2:
        return f"{parts[0]} {parts[1]}"
    return parts[0] if parts else "UNKNOWN"


def _make_dtr_code(location: str, idx: int) -> str:
    return f"DTR-{idx + 1:03d}"


def _impute_maint_id(location: str) -> str:
    return hashlib.md5(location.encode("utf-8")).hexdigest()[:12]


def load_and_clean_data(path: Path | str = DEFAULT_XLSX_PATH) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Load train.xlsx, clean dates/text/IDs, and return:
      1. cleaned event-level DataFrame
      2. location-to-DTR-ID mapping DataFrame
    """
    df = read_xlsx_sheet(path).copy()

    for col in ["dt_maint_id", "notification_type", "notification_text", "functional_location_text", "equipment_text", "parts_serviced"]:
        df[col] = df[col].astype("string").str.strip()
        df[col] = df[col].replace({"": pd.NA, "None": pd.NA, "nan": pd.NA})

    df["notif_date_dt"] = _excel_serial_to_datetime(df["notif_date"])
    df["malfunct_start_dt"] = _excel_serial_to_datetime(df["malfunct_start"])
    df["malfunct_end_dt"] = _excel_serial_to_datetime(df["malfunct_end"])

    # Repair duration in days (only where malfunct_end_dt is present and >= malfunct_start_dt)
    duration = (df["malfunct_end_dt"] - df["malfunct_start_dt"]).dt.days
    df["repair_duration_days"] = np.where(duration.notna() & (duration >= 0), duration, np.nan)

    # Notification lag (notif_date - malfunct_start)
    lag = (df["notif_date_dt"] - df["malfunct_start_dt"]).dt.days
    df["notif_lag_days"] = np.where(lag.notna() & (lag >= 0), lag, np.nan)

    # Propagate known dt_maint_id within the same functional_location_text, else deterministic hash
    loc_to_id = (
        df.dropna(subset=["dt_maint_id"])
        .groupby("functional_location_text")["dt_maint_id"]
        .first()
        .to_dict()
    )
    df["canonical_maint_id"] = df.apply(
        lambda r: r["dt_maint_id"]
        if pd.notna(r["dt_maint_id"])
        else loc_to_id.get(r["functional_location_text"], _impute_maint_id(str(r["functional_location_text"]))),
        axis=1,
    )

    # Assign clean readable DTR-001..DTR-233 codes sorted deterministically by location
    unique_locs = sorted(df["functional_location_text"].dropna().unique())
    loc_to_dtr = {loc: _make_dtr_code(loc, i) for i, loc in enumerate(unique_locs)}
    df["transformer_id"] = df["functional_location_text"].map(loc_to_dtr)

    df["kva_rating"] = df["equipment_text"].apply(_extract_kva)
    df["zone"] = df["functional_location_text"].apply(_extract_zone)
    df["parts_serviced_clean"] = df["parts_serviced"].fillna("NONE_RECORDED")

    mapping_df = pd.DataFrame(
        [
            {
                "transformer_id": loc_to_dtr[loc],
                "functional_location_text": loc,
                "canonical_maint_id": loc_to_id.get(loc, _impute_maint_id(loc)),
            }
            for loc in unique_locs
        ]
    )

    return df, mapping_df
