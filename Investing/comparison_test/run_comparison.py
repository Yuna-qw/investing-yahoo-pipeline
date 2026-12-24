"""Windows live HTTP comparison for the five international v1.5 index downloads."""
import argparse
import csv
import hashlib
import json
import logging
import shutil
import tempfile
from collections import Counter
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from time import perf_counter, sleep

from api_clients import download
from checks import Failure, HERE, RESTRICTED, SELECTOR, load_selector, read_targets, validate_csv

DEFAULT = ("urllib", "requests", "curl_cffi", "httpx")
LOG = logging.getLogger("comparison")


def execute(report, folder, references):
    selector = load_selector()
    symbol = report["symbol"]
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        path = Path(tmp) / f"{symbol}.csv"
        download(selector, report, path.parent)
        report["stage"] = "validate_csv"
        validate_csv(path, selector, report)
        stages = [event["stage"] for event in report["requests"]]
        if stages != ["index_page", "history_api"]:
            raise Failure("incomplete", "Both requests must complete in this run")
        if report["selector_result"]["Rows"] != report["rows"]:
            raise Failure("incomplete", "Selector and CSV row counts differ")
        signature = [(event["actual_url"], event["request_headers"])
                     for event in report["requests"]]
        signature.append((report["instrument_id"], report["sha256"]))
        if report["scheme"] == "urllib":
            references[symbol, "result"] = signature
            report["baseline_comparison"] = "baseline"
        elif (symbol, "result") not in references:
            report["baseline_comparison"] = "unavailable"
        elif references[symbol, "result"] != signature:
            report["baseline_comparison"] = "mismatch"
            raise Failure("mismatch", "Request or resulting CSV differs from urllib")
        else:
            report["baseline_comparison"] = "match"
        report["stage"] = "publish_csv"
        destination = folder / path.name
        # Inherit the output directory's ACL, not the private Windows temp ACL.
        pending = destination.with_suffix(".part")
        shutil.copyfile(path, pending)
        pending.replace(destination)
        report.update(success=True, category="ok", file=str(destination))


def run_scheme(root, scheme, targets, references, config):
    target = root / "api" / scheme
    target.mkdir(parents=True)
    stopped = None
    results = []
    for target_item in targets:
        symbol = target_item.symbol
        started = perf_counter()
        folder = target / symbol
        folder.mkdir()
        report = dict(**asdict(target_item), **config, source="investing.com", group="api",
                      scheme=scheme, requests=[], status=None, protocol=None,
                      headers={}, rows=0, columns=0, first_date=None, last_date=None, file=None,
                      success=False, category=None, error=None, instrument_id=None,
                      stage="load_selector", site=None, error_stage=None)
        if stopped:
            report.update(category="skipped", error=stopped)
        else:
            try:
                execute(report, folder, references)
            except Failure as exc:
                report.update(category=exc.kind, error=str(exc))
            except ImportError as exc:
                report.update(category="dependency", error=str(exc))
            except (ValueError, csv.Error) as exc:
                report.update(category="parse_error", error=str(exc))
            except OSError as exc:
                report.update(category="local_io", error=str(exc))
            except Exception as exc:
                report.update(category="execution_error", error=f"{type(exc).__name__}: {exc}")
            if report["category"] in RESTRICTED | {"dependency"}:
                stopped = f"Stopped after {symbol} at {report['stage']}: {report['category']}"
        if report["success"]:
            report["outcome"] = "successful"
        elif report["category"] == "skipped":
            report["outcome"] = "skipped"
        else:
            report["outcome"] = "failed"
            report["error_stage"] = report["stage"]
        del report["stage"]
        if report["requests"]:
            last = report["requests"][-1]
            report["site"] = last.get("site")
            if report["error_stage"] == last["stage"]:
                last.update(error=report["error"], category=report["category"])
            for key in ("status", "protocol", "headers"):
                report[key] = last[key]
        for phase in ("index_page", "history_api"):
            event = next((e for e in report["requests"] if e["stage"] == phase), None)
            report[phase] = "not_requested" if event is None else event.get("status") or "no_response"
        report["seconds"] = round(perf_counter() - started, 4)
        text = json.dumps(report, ensure_ascii=False, indent=2)
        (folder / "result.json").write_text(text, encoding="utf-8")
        with (target / "run.log").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(report, ensure_ascii=False) + "\n")
        for event in report["requests"]:
            LOG.info("%s %s %s %s %s status=%s protocol=%s bytes=%s %.4fs",
                     scheme, symbol, event["stage"], event.get("site"), event["actual_url"],
                     event["status"], event["protocol"], event.get("bytes"), event["seconds"])
        LOG.info("%s %s %s %.3fs id=%s rows=%s range=%s..%s file=%s error_stage=%s error=%s",
                 scheme, symbol, report["outcome"], report["seconds"], report["instrument_id"],
                 report["rows"], report["first_date"], report["last_date"], report["file"],
                 report["error_stage"], report["error"])
        results.append(report)
        if not stopped and target_item != targets[-1]:
            sleep(config["pause_seconds"])
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--schemes", choices=DEFAULT, nargs="+", default=DEFAULT)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    selector = load_selector()
    targets = read_targets(selector)
    config = dict(master_path=str(selector.MASTER), url_source="RawData.Link_original",
                  start=selector.START_DATE, end=selector.END_DATE, period="Monthly",
                  pause_seconds=selector.SLEEP_SECONDS, selector_path=str(SELECTOR),
                  selector_sha256=hashlib.sha256(SELECTOR.read_bytes()).hexdigest())
    run = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    root = HERE / "output" / "live" / f"{run}-indices"
    root.mkdir(parents=True, exist_ok=False)
    LOG.info("LIVE Investing.com | %s", root)
    manifest = dict(**config, targets=[asdict(item) for item in targets])
    (root / "targets.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    results = []
    references = {}
    for scheme in DEFAULT:
        if scheme not in args.schemes:
            continue
        LOG.info("Starting %s", scheme)
        results.extend(run_scheme(root, scheme, targets, references, config))
        (root / "summary.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    counts = Counter(report["outcome"] for report in results)
    LOG.info("successful=%d skipped=%d failed=%d", counts["successful"], counts["skipped"],
             counts["failed"])
    return int(any(not report["success"] for report in results))


if __name__ == "__main__":
    raise SystemExit(main())
