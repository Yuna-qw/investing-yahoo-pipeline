"""Validation only. The selector owns JSON transformation, dates and CSV output."""
import csv
import hashlib
import re
import sys
from datetime import date, datetime
from dataclasses import dataclass
from decimal import Decimal
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
INVESTING = HERE.parent
DOWNLOAD = INVESTING / "Inv_download"
SELECTOR = DOWNLOAD / "01.investing_download_selector.py"
# Only the original index names are used to look up links in RawData.
# Historical IDs validate the selector's choices and never supply a request URL.
TARGETS = {
    "10year_US_Treaasury_VIX": ("958107", 148),
    "BUNDF_5XL": ("954117", 54),
    "BUNDF_5XS": ("954120", 54),
    "BUNDF_10XL": ("954118", 54),
    "BUNDF_10XS": ("954121", 54),
}

# Retained for the separate legacy browser and local fixture modules only.
STOCKS = {
    "AAPL": ("https://www.investing.com/equities/apple-computer-inc", "Apple Inc", "NASDAQ"),
    "AA": ("https://www.investing.com/equities/alcoa", "Alcoa Corp", "NYSE"),
}
FIELDS = ["Date", "Price", "Open", "High", "Low", "Vol.", "Change %"]
RESTRICTED = {"http_403", "http_429", "access_denied", "verification"}
NUMBER = re.compile(r"[+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?")


class Failure(Exception):
    """Exceptions intentionally outside the selector's retry and fallback handlers."""

    def __init__(self, kind, message):
        super().__init__(message)
        self.kind = kind


def load_selector():
    spec = spec_from_file_location("comparison_selector", SELECTOR)
    selector = module_from_spec(spec)
    # util.aSetting reads pipeline_config.json using its own __file__.
    sys.path.insert(0, str(DOWNLOAD))
    previous = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec.loader.exec_module(selector)
    finally:
        sys.dont_write_bytecode = previous
        sys.path.pop(0)
    if selector.CSV_HEADER != FIELDS:
        raise Failure("schema", "Selector CSV_HEADER changed")
    return selector


@dataclass(frozen=True)
class Target:
    symbol: str
    master_row: int
    input_url: str
    expected_id: str
    expected_rows: int


def read_targets(selector):
    """Resolve every target once before any request. No workbook updates or fallback links."""
    from openpyxl import load_workbook

    found = {}
    book = load_workbook(selector.MASTER, read_only=True, data_only=True)
    try:
        rows = book["RawData"].values
        columns = next(rows)
        for index, values in enumerate(rows, 2):
            row = dict(zip(columns, values))
            name = row["Subcategory"]
            if name not in TARGETS:
                continue
            if name in found:
                raise Failure("master", f"Duplicate master row for {name}")
            link = str(row["Link_original"] or "").strip()
            parsed = urlsplit(link)
            if (parsed.netloc != "www.investing.com" or parsed.scheme != "https"
                    or not parsed.path.startswith("/indices/") or parsed.query or parsed.fragment):
                raise Failure("master", f"Unexpected index link on row {index}")
            if (str(row["Choose_to_Download"]).strip().lower() != "yes"
                    or str(row["Update_time"]) != str(selector.UPDATE)):
                raise Failure("master", f"Ineligible master row for {name}")
            found[name] = Target(name, index, link, *TARGETS[name])
    finally:
        book.close()
    missing = TARGETS.keys() - found.keys()
    if missing or len({item.input_url for item in found.values()}) != len(TARGETS):
        raise Failure("master", f"Missing or non-unique index links: {sorted(missing)}")
    return [found[name] for name in TARGETS]


def safe_headers(headers):
    hidden = {"set-cookie", "cookie", "authorization", "proxy-authorization", "set-cookie2"}
    return {k.lower(): "[redacted]" if k.lower() in hidden else str(v)
            for k, v in headers.items()}


def verify_stock(symbol, heading, market):
    _, company, exchange = STOCKS[symbol]
    name = re.escape(company) + r"\.?\s*\(\s*" + symbol + r"\s*\)"
    if not re.search(name, heading, re.I) or not re.search(rf"\b{exchange}\b", market, re.I):
        raise Failure("identity", f"Cannot confirm {company} ({symbol}) on {exchange}")


def check_response(status, headers, text):
    if status in (403, 429):
        raise Failure(f"http_{status}", f"HTTP {status}")
    if status in (401, 407, 451):
        raise Failure("access_denied", f"HTTP {status}")
    if headers.get("cf-mitigated", "").lower() == "challenge" or re.search(
        r"just a moment|verify (?:that )?you are human|complete the captcha|checking your browser|"
        r"attention required|^captcha$|verify you are not a robot|human verification|"
        r"security verification|confirm you are human|performing security verification", text, re.I
    ):
        raise Failure("verification", "Verification response")
    if re.search(r"access denied|too many requests|request blocked|sign in to continue|"
                 r"unusual traffic|subscribe to continue|temporarily blocked", text, re.I):
        raise Failure("access_denied", "Access restriction in response")
    if status != 200:
        raise Failure("http_error", f"HTTP {status}")


def number(text, label):
    if not NUMBER.fullmatch(text):
        raise Failure("parse_error", f"{label}: invalid number {text!r}")
    return Decimal(text.replace(",", ""))


def reference_months(symbol):
    """Months actually present in the five 202611 reference CSVs, not a download source."""
    if symbol == "10year_US_Treaasury_VIX":
        return set(range(2008 * 12 + 2, 2020 * 12 + 6))
    return set(range(2015 * 12 + 7, 2020 * 12 + 2)) - {2016 * 12 + 3}


def validate_csv(path, selector, report):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        header = next(reader, [])
        rows = list(reader)
    report.update(rows=len(rows), columns=len(header), fields=header)
    if header != selector.CSV_HEADER:
        raise Failure("schema", f"Unexpected columns {header}")
    if not rows:
        raise Failure("incomplete", "No data rows")

    start = date.fromisoformat(selector.START_DATE)
    end = date.fromisoformat(selector.END_DATE)
    dates = []
    empty_volumes = 0
    for line, row in enumerate(rows, 2):
        if len(row) != len(header):
            raise Failure("schema", f"Wrong column count on line {line}")
        day = datetime.strptime(row[0], "%Y/%m/%d").date()
        if not start <= day <= end:
            raise Failure("incomplete", f"Out-of-range date {day}")
        dates.append(day)
        close, opened, high, low = [number(row[i], header[i]) for i in range(1, 5)]
        if not 0 < low <= min(close, opened) <= max(close, opened) <= high:
            raise Failure("incomplete", f"Invalid OHLC on line {line}")
        volume = row[5].strip()
        if not volume:
            empty_volumes += 1
        elif number(volume[:-1] if volume[-1] in "KMB" else volume, "Vol.") < 0:
            raise Failure("volume_unit", f"Negative volume on line {line}")
        number(row[6].removesuffix("%"), "Change %")

    months = [d.year * 12 + d.month for d in dates]
    expected = reference_months(report["symbol"])
    missing = sorted(expected.difference(months))
    report.update(first_date=min(dates).isoformat(), last_date=max(dates).isoformat(),
                  empty_volumes=empty_volumes, row_delta=len(rows) - report["expected_rows"],
                  missing_months=[f"{(n-1)//12:04}-{(n-1)%12+1:02}" for n in missing],
                  sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    if months != sorted(set(months)) and months != sorted(set(months), reverse=True):
        raise Failure("incomplete", "Duplicate or unordered monthly observations")
    if missing or len(rows) < report["expected_rows"]:
        raise Failure("incomplete", f"Missing {len(missing)} historical reference months")
