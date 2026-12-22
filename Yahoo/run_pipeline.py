"""Run the configured Yahoo pipeline, reusing completed monthly stages."""
from calendar import monthrange
from datetime import datetime
from pathlib import Path
import subprocess
import sys
import time
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile, ZipFile

ROOT = Path(__file__).resolve().parent
MODEL = ROOT / "Yahoo_model"
sys.path.insert(0, str(MODEL))
import Yahoo_config

DOWNLOAD = Yahoo_config.DOWNLOAD_ROOT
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


def artifact_is_complete(path):
    try:
        if not path.is_file():
            return False
        size = path.stat().st_size
        if size == 0:
            return False
        if path.suffix in {".xlsx", ".zip"}:
            member = "xl/workbook.xml" if path.suffix == ".xlsx" else f"{path.stem}.xlsx"
            with ZipFile(path) as archive:
                return archive.getinfo(member).file_size > 0
        if path.suffix == ".feather":
            if size <= 12:
                return False
            with path.open("rb") as stream:
                magic = stream.read(6)
                stream.seek(-6, 2)
                return magic == b"ARROW1" and stream.read(6) == magic
        if path.suffix == ".csv":
            with path.open("rb") as stream:
                return bool(stream.readline().strip() and stream.readline().strip())
        return True
    except (OSError, BadZipFile, KeyError):
        return False


def download_counts():
    import pandas as pd

    month = Yahoo_config.EndDate
    end = datetime.strptime(month, "%Y%m")
    end_date = end.replace(day=monthrange(end.year, end.month)[1]).strftime("%Y-%m-%d")
    master = DOWNLOAD / "master_symbol_v1.6_2023.03.xlsx"
    symbols = pd.read_excel(
        master, sheet_name=Yahoo_config.MARKET_DOWNLOAD_NAME, dtype=object, engine="openpyxl"
    )
    active = symbols.loc[
        symbols["currently use"].eq("yes"), "Yahoo_adj_Ticker_symbol"
    ].dropna().unique()
    current = sum(
        Yahoo_config.ticker_csv_is_current(
            Yahoo_config.find_market_data_file(Yahoo_config.CATEGORY, month, f"{ticker}.csv"),
            end_date,
        )
        for ticker in active
    )
    return current, len(active)


def qc_is_complete(report, month):
    if not artifact_is_complete(report):
        return False

    import openpyxl

    try:
        workbook = openpyxl.load_workbook(report, read_only=True, data_only=True)
        try:
            rows = list(workbook["Summary_cnt"].iter_rows(max_row=4, max_col=5, values_only=True))
        finally:
            workbook.close()
    except (BadZipFile, KeyError, OSError, ParseError, ValueError):
        return False

    markets = Yahoo_config.DOWNLOAD_COUNTRY_MARKETS
    if len(rows) != 4 or {row[0] for row in rows[1:]} != set(markets):
        return False
    if any(value is None for row in rows[1:] for value in row):
        return False

    # QC is shared across markets. Rerun it when another market adds data for this month.
    report_time = report.stat().st_mtime_ns
    return all(
        csv_path.stat().st_mtime_ns <= report_time
        for market in markets.values()
        for folder in Yahoo_config.existing_market_data_dirs(market, month)
        for csv_path in folder.glob("*.csv")
    )


def stage_is_complete(name):
    month = Yahoo_config.EndDate
    market = Yahoo_config.CATEGORY
    output = Yahoo_config.RUN_OUTPUT_DIR
    if name == "check downloaded data":
        report = DOWNLOAD / f"QC_report_{month[:4]}.{month[4:]}.xlsx"
        return qc_is_complete(report, month)
    if name == "append raw files":
        paths = [output / f"01_combine_{market}.{ext}" for ext in ("xlsx", "feather")]
    elif name == "import and prepare":
        symbols = getattr(Yahoo_config, f"{market}_NO_OF_SYMBOL_{month}", 0)
        periods = getattr(Yahoo_config, f"{market}_NO_OF_TIME_{month}", 0)
        if symbols <= 0 or periods <= 0:
            return False
        subdir = output / "sc_investing_4_subfolders"
        paths = [output / "sc_investing_4.xlsx"]
        paths.extend(subdir / f"data_{i}.csv" for i in range(1, symbols + 1))
    elif name == "manipulation":
        paths = [output / f"sc.Target_Cat_3.{ext}" for ext in ("feather", "zip")]
    elif name == "score and report":
        paths = [
            output / f"sc_char_all_201306_{month}.xlsx",
            output / f"sc_char_byMon_201306_{month}.xlsx",
            output / f"sc_scored_all_201306_{month}.xlsx",
            output / f"sc_outMon_201306_{month}.xlsx",
            output / f"sc_outYear_201306_{month}.xlsx",
        ]
        reports = ("1", "2a", "2b") if market == "China" else ("1", "2")
        paths.extend(output / f"reporting_{report}_{month}.xlsx" for report in reports)
        subdir = output / "sc.scored_subfolders"
        paths.extend(subdir / f"sc.scored_{month}_{i}.xlsx" for i in range(1, 9))
    else:
        raise ValueError(f"Unknown pipeline stage: {name}")
    return all(artifact_is_complete(path) for path in paths)


def run_or_skip_stage(name, script, cwd):
    month = Yahoo_config.EndDate
    if name == "download":
        present, expected = download_counts()
        if expected and present == expected:
            record(f"SKIP download: {present}/{expected} ticker histories cover {month}")
            return
        record(f"DOWNLOAD needed: {present}/{expected} ticker histories cover {month}")
    elif stage_is_complete(name):
        record(f"SKIP {name}: required outputs already exist for {month}")
        return
    run_stage(name, script, cwd)


if __name__ == "__main__":
    overall = time.perf_counter()
    record(f"PIPELINE market={Yahoo_config.CATEGORY} month={Yahoo_config.EndDate} started")
    run_or_skip_stage("download", DOWNLOAD / "1.yahoo_data_download.py", DOWNLOAD)
    run_or_skip_stage("check downloaded data", DOWNLOAD / "3.check.py", DOWNLOAD)
    run_or_skip_stage("append raw files", MODEL / "00. Yahoo_Append Files.py", MODEL)
    run_or_skip_stage("import and prepare", MODEL / "01.Yahoo_Import data.py", MODEL)
    run_or_skip_stage("manipulation", MODEL / "02.Yahoo_Manipulation.py", MODEL)
    run_or_skip_stage("score and report", MODEL / "03.Yahoo_Score and report.py", MODEL)
    record(f"PIPELINE DONE elapsed={time.perf_counter() - overall:.2f}s")
