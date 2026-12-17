"""Run Investing download, combination, and model stages from its JSON settings."""
from datetime import datetime
from pathlib import Path
import json
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parent
DOWNLOAD = ROOT / "Inv_download"
MODEL = ROOT / "Inv_model"
with (ROOT / "pipeline_config.json").open(encoding="utf-8") as stream:
    SETTINGS = json.load(stream)
PERIOD = str(SETTINGS["end_date"])
LOG = ROOT / "run.log"


def record(message):
    line = f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {message}"
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as stream:
        stream.write(line + "\n")


def stage(name, script, cwd):
    start = time.perf_counter()
    record(f"START {name}")
    try:
        subprocess.run([sys.executable, str(script)], cwd=cwd, check=True)
    except Exception as exc:
        record(f"FAILED {name} elapsed={time.perf_counter()-start:.2f}s error={exc}")
        raise
    record(f"DONE {name} elapsed={time.perf_counter()-start:.2f}s")


if __name__ == "__main__":
    overall = time.perf_counter()
    record(f"PIPELINE START Investing period={PERIOD}")
    for name in ("01.investing_download_selector.py", "02. investing_clean.py",
                 "03. i_data_manage.py", "04. investing_manipulation.py",
                 "05a. macro_bond.py", "05b. macro_equity.py", "05c. macro_combine.py",
                 "07. QC_masterItem.py"):
        stage(name, DOWNLOAD / name, DOWNLOAD)

    source = ROOT / "Data" / f"data_{PERIOD}" / "FinalData" / f"combine_manipulation_{PERIOD}.xlsx"
    target_dir = MODEL / "raw_data" / f"investing.{PERIOD}"
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / "01_combine_Inv.xlsx"
    if not source.is_file():
        raise FileNotFoundError(f"Expected download output was not generated: {source}")
    shutil.copy2(source, target)
    record(f"COPIED model input: {source} -> {target}")

    for name in ("01.Inv_Import data.py", "02.Inv_Manipulation.py", "03.Inv_Score and report.py"):
        stage(name, MODEL / name, MODEL)
    record(f"PIPELINE DONE elapsed={time.perf_counter()-overall:.2f}s")
