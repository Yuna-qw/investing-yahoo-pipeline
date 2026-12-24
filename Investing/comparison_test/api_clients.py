"""Run the production selector in isolation, observing its HTTP boundary."""
import io
import re
from html import unescape
from http.client import HTTPException, IncompleteRead
from time import perf_counter
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

from checks import Failure, check_response, safe_headers


def http_version(code):
    return {10: "HTTP/1.0", 11: "HTTP/1.1", 20: "HTTP/2"}.get(code)


def get(scheme, request, url, timeout, original_open, event):
    headers = dict(request.header_items())
    if scheme == "urllib":
        try:
            response = original_open(request, timeout=timeout)
        except HTTPError as error:
            response = error
        with response:
            version = getattr(response, "version", None) or getattr(response.fp, "version", None)
            status = response.getcode()
            event.update(status=status, protocol=http_version(version),
                         headers=safe_headers(response.headers), final_url=response.geturl())
            try:
                content = response.read()
            except (HTTPException, OSError) as exc:
                event["read_error"] = str(exc)
                if isinstance(exc, IncompleteRead):
                    event["partial_bytes"] = len(exc.partial)
                check_response(status, event["headers"], "")
                raise
            return status, http_version(version), response.headers, response.geturl(), content

    if scheme == "curl_cffi":
        from curl_cffi import CurlHttpVersion, requests
        versions = {CurlHttpVersion.V1_0: "HTTP/1.0", CurlHttpVersion.V1_1: "HTTP/1.1",
                    CurlHttpVersion.V2_0: "HTTP/2", CurlHttpVersion.V3: "HTTP/3"}
        with requests.Session() as client:
            result = client.get(url, headers=headers, timeout=timeout, allow_redirects=False)
            protocol = versions.get(result.http_version)
    elif scheme == "httpx":
        import httpx
        with httpx.Client(http2=True, timeout=timeout) as client:
            result = client.get(url, headers=headers)
            protocol = result.http_version
    elif scheme == "requests":
        import requests
        with requests.Session() as client:
            result = client.get(url, headers=headers, timeout=timeout, allow_redirects=False)
            protocol = http_version(result.raw.version)
    else:
        raise ValueError(scheme)
    return result.status_code, protocol, result.headers, str(result.url), result.content


def visible(html):
    html = re.sub(r"<(script|style)\b.*?</\1>", " ", html, flags=re.I | re.S)
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", html)).split())


def response_site(url, request_headers):
    host = urlsplit(url).hostname
    if host == "api.investing.com":
        domain = request_headers.get("domain-id")
        return {"cn": "chinese", "www": "international"}.get(domain, "unknown")
    return {"cn.investing.com": "chinese", "www.investing.com": "international"}.get(host, "unknown")


def check_history_request(selector, report, parts, headers):
    # The selector has already parsed the ID and constructed the request.
    prefix = "/api/financialdata/historical/"
    if (parts.scheme != "https" or parts.netloc != "api.investing.com"
            or parts.path != prefix + report["expected_id"]):
        raise Failure("identity", "Page-derived ID differs from the confirmed international ID")
    expected = {"start-date": [selector.START_DATE], "end-date": [selector.END_DATE],
                "time-frame": ["Monthly"], "add-missing-rows": ["false"]}
    if (parse_qs(parts.query, keep_blank_values=True) != expected
            or headers.get("domain-id") != "www"
            or headers.get("referer") != report["input_url"]
            or headers.get("origin") != "https://www.investing.com"):
        raise Failure("mismatch", "Unexpected selector history parameters or site")
    report["instrument_id"] = parts.path.removeprefix(prefix)


def download(selector, report, folder):
    """Leave all seven v1.5 functions intact. Intercept only the private module's urlopen."""
    page = report["input_url"]
    selector.RAW_DATA_PATH = folder.resolve()
    selector.REQUEST_ATTEMPTS = 1
    selector.MAX_CANDIDATES = 1
    original_open = selector.urlopen

    def observed_open(request, timeout):
        url = request.full_url
        page_request = not report["requests"]
        report["stage"] = "index_page" if page_request else "history_api"
        headers = safe_headers(dict(request.header_items()))
        if page_request:
            if url != page:
                raise Failure("identity", "Selector page differs from Master")
        else:
            check_history_request(selector, report, urlsplit(url), headers)
        event = dict(stage=report["stage"], actual_url=url, final_url=None,
                     site=response_site(url, headers), instrument_id=report["instrument_id"],
                     request_headers=headers, status=None, protocol=None, headers={}, bytes=None)
        report["requests"].append(event)
        started = perf_counter()
        try:
            status, protocol, response_headers, final, content = get(
                report["scheme"], request, url, timeout, original_open, event
            )
        except (ImportError, Failure):
            raise
        except (OSError, HTTPException) as exc:
            raise Failure("network_error", str(exc)) from exc
        except Exception as exc:
            if type(exc).__module__.startswith(("httpx", "curl_cffi", "requests")):
                raise Failure("network_error", str(exc)) from exc
            raise
        finally:
            event["seconds"] = round(perf_counter() - started, 4)

        event.update(status=status, protocol=protocol, headers=safe_headers(response_headers),
                     final_url=final, site=response_site(final, headers), bytes=len(content))
        event["content_length"] = event["headers"].get("content-length")
        text = content.decode("utf-8", errors="replace")
        title = re.search(r"<title\b[^>]*>(.*?)</title>", text, re.I | re.S)
        if title:
            event["title"] = visible(title[1])
        sample = visible(text)[:1200] if text.lstrip().startswith("<") else text[:1200]
        check_response(status, event["headers"], sample)
        if final != url or event["site"] != "international":
            raise Failure("identity", "Unexpected site or redirect")
        if page_request:
            report["stage"] = "extract_ids"
        else:
            report["stage"] = "parse_history"
            if "application/json" not in event["headers"].get("content-type", "").lower():
                raise Failure("parse_error", "Unexpected history media type")
        response = io.BytesIO(content)
        response.status = status
        return response

    selector.urlopen = observed_open
    symbol = report["symbol"]
    row = {"Link_original": page, "Subcategory": symbol, "FilePath": symbol, "NoSecurity": symbol}
    report["stage"] = "download_one"
    result = selector.download_one(row, ["international"])
    report["selector_result"] = result
    if result["Result"] == "skipped":
        raise Failure("skipped", "v1.5 skipped an existing file")
    if result["Result"] != "successful":
        raise Failure("parse_error", result.get("Reason", "Selector failed"))
    if result["Source"] != "international" or result["Instrument_ID"] != report["instrument_id"]:
        raise Failure("identity", "Selector returned a different site or ID")
