"""Resolve master FilePath values without requiring Excel formula caches."""
import pandas as pd


def resolve_file_path(row):
    value = row.get("FilePath")
    if pd.notna(value):
        text = str(value).strip()
        if text and text.lower() not in ("nan", "none", "nat") and not text.startswith("="):
            return text.strip("/\\")
    name = row.get("Subcategory")
    if pd.isna(name) or not str(name).strip():
        enabled = any(str(row.get(column, "")).strip().lower() == "yes"
                      for column in ("Choose_to_Download", "Choose_to_DataCombine"))
        if enabled:
            raise ValueError(f"Missing FilePath and Subcategory for master row {row.get('NoSecurity', '')}")
        return None
    parts = []
    for column in ("Directory", "Subdirectory1", "Subdirectory2", "Subcategory"):
        item = row.get(column)
        if pd.notna(item) and str(item).strip():
            parts.append(str(item).strip().strip("/\\"))
    return "/".join(parts)


def fill_file_paths(master):
    master = master.copy()
    master["FilePath"] = master.apply(resolve_file_path, axis=1)
    return master
