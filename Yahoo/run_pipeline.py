"""Run the configured Yahoo download and modeling pipeline with stage timing."""
from datetime import datetime
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parent
MODEL = ROOT / "Yahoo_model"
sys.path.insert(0, str(MODEL))
import Yahoo_config

LOG = ROOT / "run.log"


def record(message):
    line = f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {message}"
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as stream:
        stream.write(line + "\n")


def run_stage(name, script, cwd):
    started = time.perf_counter()
    record(f"START {name}")
    try:
        subprocess.run([sys.executable, str(script)], cwd=cwd, check=True)
    except Exception as exc:
        record(f"FAILED {name} after {time.perf_counter() - started:.2f}s: {exc}")
        raise
    record(f"DONE {name} elapsed={time.perf_counter() - started:.2f}s")


if __name__ == "__main__":
    overall = time.perf_counter()
    record(f"PIPELINE market={Yahoo_config.CATEGORY} month={Yahoo_config.EndDate} started")
    run_stage("download", ROOT / "Yahoo_download" / "1.yahoo_data_download.py", ROOT / "Yahoo_download")
    run_stage("check downloaded data", ROOT / "Yahoo_download" / "3.check.py", ROOT / "Yahoo_download")
    run_stage("append raw files", MODEL / "00. Yahoo_Append Files.py", MODEL)
    run_stage("import and prepare", MODEL / "01.Yahoo_Import data.py", MODEL)
    run_stage("manipulation", MODEL / "02.Yahoo_Manipulation.py", MODEL)
    run_stage("score and report", MODEL / "03.Yahoo_Score and report.py", MODEL)
    record(f"PIPELINE DONE elapsed={time.perf_counter() - overall:.2f}s")
