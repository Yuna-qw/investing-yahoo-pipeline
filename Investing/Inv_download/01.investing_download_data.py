import argparse
import json
import os
import random
import re
import time
import warnings
from pathlib import Path
from urllib.parse import quote

# 放在所有selenium导入之前，解决国内下载驱动失败
os.environ['SELENIUM_MANAGER_MIRROR_URL'] = 'https://npmmirror.com/mirrors/chrome-for-testing/'

import cloudscraper
import numpy as np
import pandas as pd
import requests
from bs4 import BeautifulSoup
from selenium import webdriver
from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait

from util import aSetting


warnings.filterwarnings("ignore")

START_DATE = "1980-01-01"
END_DATE = aSetting.EndDate_Str_2
BasePath = aSetting.BasePath
MasterSheet = aSetting.MasterSheet
Update = aSetting.Update
RawDataPath = aSetting.RawDataPath
LogPath = aSetting.LogPath
# ========= 删除旧的手动chromedriver路径 =========
ID_CACHE_PATH = Path(LogPath) / f"investing_instrument_id_cache_{Update}.csv"
MAX_DOWNLOAD_ROUNDS = 5
MAX_ID_ROUNDS = 8


def replace_all(text, replacements):
    for old, new in replacements.items():
        text = text.replace(old, new)
    return text


def normalize_investing_url(url):
    replacements = {
        "https%3A//": "https://",
        "%3Fcid%3D": "?cid=",
        "%28": "(",
        "%29": ")",
        "%3E": ">",
        "%26": "&",
        "%3B": ";",
        "&gt;": ">",
    }
    return replace_all(quote(str(url)), replacements)


def load_id_cache():
    if not ID_CACHE_PATH.exists():
        return {}
    try:
        cache = pd.read_csv(ID_CACHE_PATH, dtype=str)
    except Exception:
        return {}
    if "url" not in cache.columns or "instrument_id" not in cache.columns:
        return {}
    cache = cache.dropna(subset=["url", "instrument_id"])
    cache = cache.drop_duplicates(subset=["url"], keep="last")
    return dict(zip(cache["url"], cache["instrument_id"]))


def save_id_cache(url, instrument_id, name):
    ID_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    row = {
        "url": url,
        "instrument_id": str(instrument_id),
        "name": str(name),
        "updated_at": pd.Timestamp.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    file_exists = ID_CACHE_PATH.exists() and ID_CACHE_PATH.stat().st_size > 0
    pd.DataFrame([row]).to_csv(
        ID_CACHE_PATH,
        mode="a",
        header=not file_exists,
        index=False,
        encoding="utf-8",
    )


def is_blocked_html(html):
    text = BeautifulSoup(html or "", "lxml").get_text(" ", strip=True)
    return text in {"403", "429"} or "Just a moment" in text or "captcha" in text.lower()


def extract_instrument_id(html):
    patterns = [
        r'"instrument_id"\s*:\s*"?(\d+)"?',
        r"&quot;instrument_id&quot;\s*:\s*&quot;?(\d+)&quot;?",
        r'"instrumentId"\s*:\s*"?(\d+)"?',
        r"&quot;instrumentId&quot;\s*:\s*&quot;?(\d+)&quot;?",
        r'"pair_ID"\s*:\s*"?(\d+)"?',
        r"&quot;pair_ID&quot;\s*:\s*&quot;?(\d+)&quot;?",
        r'"pairId"\s*:\s*"?(\d+)"?',
        r"&quot;pairId&quot;\s*:\s*&quot;?(\d+)&quot;?",
        r'"pair_ID"\s*,\s*"value"\s*:\s*"?(\d+)"?',
        r"instrument_id\s*=\s*['\"]?(\d+)",
        r"instrumentId\s*=\s*['\"]?(\d+)",
        r"pair_ID\s*=\s*['\"]?(\d+)",
        r"pairId\s*=\s*['\"]?(\d+)",
    ]
    for pattern in patterns:
        match = re.search(pattern, html or "")
        if match:
            return match.group(1)
    return None


def rates_bond_key(url):
    match = re.search(r"/rates-bonds/([a-z-]+?)-((?:\d+)-(?:month|year))-bond-yield", str(url))
    if not match:
        return None, None
    return match.group(1), match.group(2)


def infer_rates_bond_id(url, id_cache):
    country, term = rates_bond_key(url)
    if not country or not term:
        return None

    term_order = [
        "1-month",
        "3-month",
        "6-month",
        "9-month",
        "1-year",
        "2-year",
        "3-year",
        "4-year",
        "5-year",
        "6-year",
        "7-year",
        "8-year",
        "9-year",
        "10-year",
        "15-year",
        "20-year",
        "30-year",
        "50-year",
    ]
    if term not in term_order:
        return None

    target_index = term_order.index(term)
    for cached_url, cached_id in id_cache.items():
        cached_country, cached_term = rates_bond_key(cached_url)
        if cached_country != country or cached_term not in term_order:
            continue
        try:
            cached_index = term_order.index(cached_term)
            return str(int(cached_id) + target_index - cached_index)
        except Exception:
            continue
    return None


def extract_access_token(html):
    match = re.search(r'"accessToken"\s*:\s*"([^"]+)"', html or "")
    if match:
        return match.group(1)
    return None


def make_driver():
    options = Options()
    options.page_load_strategy = "eager"
    # ============临时注释无头模式！403解决后再打开============
    # options.add_argument("--headless=new")
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_argument("--disable-gpu")
    options.add_argument("--disable-webgpu")
    options.add_argument("--disable-software-rasterizer")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-notifications")
    options.add_argument("--no-first-run")
    options.add_argument("--no-default-browser-check")
    options.add_argument("--window-size=1365,900")
    options.add_experimental_option("excludeSwitches", ["enable-automation", "enable-logging"])
    options.add_experimental_option("useAutomationExtension", False)
    options.add_experimental_option(
        "prefs",
        {
            "profile.default_content_setting_values.notifications": 2,
            "profile.default_content_setting_values.popups": 2,
            "profile.default_content_setting_values.geolocation": 2,
        },
    )
    options.add_argument(
        "--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36"
    )
    # 移除手动service，selenium‑manager自动管理驱动
    driver = webdriver.Chrome(options=options)
    # 隐藏webdriver指纹 核心反403代码
    driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")

    driver.set_page_load_timeout(35)
    driver.set_script_timeout(60)
    try:
        driver.execute_cdp_cmd("Network.enable", {})
        driver.execute_cdp_cmd(
            "Network.setBlockedURLs",
            {
                "urls": [
                    "*://*.securesweep.pro/*",
                    "*://*.doubleclick.net/*",
                    "*://*.googlesyndication.com/*",
                    "*://*.googletagmanager.com/*",
                    "*://*.google-analytics.com/*",
                    "*://*.taboola.com/*",
                    "*://*.outbrain.com/*",
                    "*://*.hotjar.com/*",
                    "*://*.facebook.net/*",
                    "*://*.amazon-adsystem.com/*",
                ]
            },
        )
    except Exception:
        pass
    return driver


def wait_for_page(driver):
    WebDriverWait(driver, 20).until(
        lambda d: d.execute_script("return document.readyState") in ("interactive", "complete")
    )
    time.sleep(1)


def get_html_by_cloudscraper(url):
    headers = {
        "accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "accept-language": "en-US,en;q=0.9,zh-CN;q=0.8,zh;q=0.7",
        "referer": "https://www.investing.com/",
        "user-agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36"
        ),
    }
    try:
        scraper = cloudscraper.create_scraper()
        response = scraper.get(url, headers=headers, timeout=25)
        if response.status_code == 200 and not is_blocked_html(response.text):
            return response.text
        print(f"[warn] cloudscraper status={response.status_code}: {url}")
    except Exception as exc:
        print(f"[warn] cloudscraper failed: {exc.__class__.__name__}: {url}")
    return ""


def get_html_by_driver(driver, url):
    try:
        driver.get(url)
    except TimeoutException:
        try:
            driver.execute_script("window.stop();")
        except Exception:
            pass
    except WebDriverException as exc:
        print(f"[warn] webdriver open failed: {exc.__class__.__name__}: {url}")
        return ""

    try:
        wait_for_page(driver)
        return driver.page_source
    except WebDriverException as exc:
        print(f"[warn] webdriver read failed: {exc.__class__.__name__}: {url}")
        return ""


def get_instrument_id(driver, url, name, id_cache):
    normalized_url = normalize_investing_url(url)
    if normalized_url in id_cache:
        instrument_id = id_cache[normalized_url]
        print(f"[cache-id] {name}: {instrument_id}")
        return instrument_id, None

    html = get_html_by_cloudscraper(normalized_url)
    instrument_id = extract_instrument_id(html)
    access_token = extract_access_token(html)

    if not instrument_id:
        html = get_html_by_driver(driver, normalized_url)
        if is_blocked_html(html):
            print(f"[warn] page blocked by Investing/Cloudflare: {name}")
            return None, None
        instrument_id = extract_instrument_id(html)
        access_token = extract_access_token(html)

    if instrument_id:
        save_id_cache(normalized_url, instrument_id, name)
        id_cache[normalized_url] = instrument_id
        print(f"[id] {name}: {instrument_id}")
        return instrument_id, access_token

    inferred_id = infer_rates_bond_id(normalized_url, id_cache)
    if inferred_id:
        save_id_cache(normalized_url, inferred_id, name)
        id_cache[normalized_url] = inferred_id
        print(f"[infer-id] {name}: {inferred_id}")
        return inferred_id, access_token

    print(f"[fail-id] {name}: instrument id not found")
    return None, access_token


def historical_json_to_frame(payload):
    data = payload.get("data") if isinstance(payload, dict) else None
    if isinstance(data, dict):
        data = data.get("data", data.get("rows", []))
    if not isinstance(data, list):
        data = []

    df = pd.DataFrame(data)
    if df.empty:
        return df

    column_map = {
        "rowDate": "Date",
        "last_close": "Price",
        "last_open": "Open",
        "last_max": "High",
        "last_min": "Low",
        "volume": "Vol.",
        "change_precent": "Change %",
        "change_percent": "Change %",
    }
    available = [col for col in column_map if col in df.columns]
    df = df[available].rename(columns=column_map)
    if "Date" in df.columns:
        try:
            parsed_date = pd.to_datetime(df["Date"], errors="coerce", format="mixed")
        except TypeError:
            parsed_date = pd.to_datetime(df["Date"], errors="coerce")
        df["Date"] = parsed_date.dt.strftime("%m/%d/%Y")
    return df


def fetch_historical_json_by_driver(driver, instrument_id):
    try:
        if not driver.current_url.startswith("https://www.investing.com/"):
            driver.get("https://www.investing.com/robots.txt")
            wait_for_page(driver)
    except Exception:
        pass

    js = """
    const instrumentId = arguments[0];
    const startDate = arguments[1];
    const endDate = arguments[2];
    const done = arguments[3];
    const apiUrl = `https://api.investing.com/api/financialdata/historical/${instrumentId}?start-date=${startDate}&end-date=${endDate}&time-frame=Monthly&add-missing-rows=false`;
    fetch(apiUrl, {
      headers: {
        "accept": "application/json, text/plain, */*",
        "domain-id": "www",
        "origin": "https://www.investing.com",
        "referer": "https://www.investing.com/"
      },
      method: "GET",
      credentials: "include"
    })
      .then(async (res) => {
        const text = await res.text();
        try {
          done({ok: res.ok, status: res.status, data: JSON.parse(text), text: text});
        } catch (err) {
          done({ok: res.ok, status: res.status, data: null, text: text});
        }
      })
      .catch((err) => done({ok: false, status: 0, text: String(err)}));
    """
    try:
        return driver.execute_async_script(js, str(instrument_id), START_DATE, END_DATE)
    except Exception as exc:
        return {"ok": False, "status": 0, "text": str(exc)}


def fetch_historical_json_by_requests(driver, instrument_id, referer, access_token=None):
    api_url = (
        f"https://api.investing.com/api/financialdata/historical/{instrument_id}"
        f"?start-date={START_DATE}&end-date={END_DATE}"
        "&time-frame=Monthly&add-missing-rows=false"
    )
    session = requests.Session()
    try:
        for cookie in driver.get_cookies():
            session.cookies.set(cookie["name"], cookie["value"], domain=cookie.get("domain"))
    except Exception:
        pass

    headers = {
        "accept": "application/json, text/plain, */*",
        "accept-language": "en-US,en;q=0.9,zh-CN;q=0.8,zh;q=0.7",
        "domain-id": "www",
        "origin": "https://www.investing.com",
        "referer": referer,
        "user-agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36"
        ),
    }
    if access_token:
        headers["authorization"] = f"Bearer {access_token}"

    try:
        response = session.get(api_url, headers=headers, timeout=30)
        try:
            data = response.json()
        except ValueError:
            data = None
        return {
            "ok": response.ok,
            "status": response.status_code,
            "data": data,
            "text": response.text,
        }
    except Exception as exc:
        return {"ok": False, "status": 0, "data": None, "text": str(exc)}


def api_download(driver, instrument_id, filename, name, referer, access_token=None):
    payload = fetch_historical_json_by_driver(driver, instrument_id)
    if not payload.get("ok"):
        payload = fetch_historical_json_by_requests(driver, instrument_id, referer, access_token)

    if not payload.get("ok"):
        print(f"[fail-api] {name}: status={payload.get('status')} {str(payload.get('text'))[:120]}")
        return False

    df = historical_json_to_frame(payload.get("data", {}))
    if df.empty:
        print(f"[fail-api] {name}: empty data")
        return False

    Path(filename).parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(filename, index=False, encoding="utf-8")
    print(f"[ok] {name}: {len(df)} rows -> {filename}")
    return True


def download_one_item(driver, row, id_cache):
    file_path = row["FilePath"]
    name = row["Subcategory"]
    url = row["Link_original"]
    filename = RawDataPath + file_path + ".csv"

    if os.path.exists(filename) and os.stat(filename).st_size > 50:
        print(f"[skip] {name}: exists")
        # 命中本地文件时不需要访问 Investing，也不需要等待。
        return True, ""

    instrument_id, access_token = get_instrument_id(driver, url, name, id_cache)
    if not instrument_id:
        return False, "id not found"

    ok = api_download(driver, instrument_id, filename, name, normalize_investing_url(url), access_token)
    # ============关键！下载完一条强制随机休眠，解决连续请求触发403===========
    time.sleep(random.uniform(3.0, 6.0))
    if not ok:
        return False, "api failed"
    return True, ""


def restart_driver(driver):
    try:
        driver.quit()
    except Exception:
        pass
    time.sleep(10)
    driver = make_driver()
    try:
        driver.get("https://www.investing.com/robots.txt")
    except Exception:
        pass
    return driver


def download(driver):
    master = pd.read_excel(MasterSheet, sheet_name="RawData", engine="openpyxl")
    rows = master[
        [
            "Subcategory",
            "Choose_to_Download",
            "Update_time",
            "Link_original",
            "Directory",
            "Subdirectory1",
            "Subdirectory2",
            "FilePath",
        ]
    ]
    id_cache = load_id_cache()
    mask = (
        rows["Choose_to_Download"].astype(str).str.lower().eq("yes")
        & rows["Update_time"].eq(Update)
    )
    pending_rows = rows.loc[mask].copy()
    # 先在本地批量筛掉已下载文件，避免进入逐条下载逻辑。
    pending_rows["_filename"] = pending_rows["FilePath"].map(
        lambda file_path: RawDataPath + file_path + ".csv"
    )
    file_exists = pending_rows["_filename"].map(
        lambda filename: os.path.exists(filename) and os.stat(filename).st_size > 50
    )
    skipped_count = int(file_exists.sum())
    if skipped_count:
        print(f"[skip] local files already exist: {skipped_count}")
    pending_rows = pending_rows.loc[~file_exists].drop(columns="_filename")
    failed_items = []
    print("start downloading data")

    for round_no in range(1, MAX_DOWNLOAD_ROUNDS + 1):
        if pending_rows.empty:
            break
        print(f"[round] {round_no}/{MAX_DOWNLOAD_ROUNDS}, pending={len(pending_rows)}")
        round_failed = []

        for _, row in pending_rows.iterrows():
            ok, reason = download_one_item(driver, row, id_cache)
            if not ok:
                round_failed.append(
                    {
                        "Subcategory": row["Subcategory"],
                        "Link_original": row["Link_original"],
                        "FilePath": row["FilePath"],
                        "Reason": reason,
                    }
                )

        if not round_failed:
            failed_items = []
            break

        failed_items = round_failed
        if round_no < MAX_DOWNLOAD_ROUNDS:
            print(f"[round] failed={len(round_failed)}, restart Chrome and retry failed items")
            driver = restart_driver(driver)
            id_cache = load_id_cache()
            pending_rows = pd.DataFrame(round_failed)
        else:
            pending_rows = pd.DataFrame(round_failed)

    if failed_items:
        Path(LogPath).mkdir(parents=True, exist_ok=True)
        failed_path = Path(LogPath) / f"download_failed_{Update}.xlsx"
        pd.DataFrame(failed_items).to_excel(failed_path, index=False)
        print(f"[failed-list] {failed_path}")

    return driver


def collect_ids(driver, max_rounds=MAX_ID_ROUNDS):
    master = pd.read_excel(MasterSheet, sheet_name="RawData", engine="openpyxl")
    rows = master[
        [
            "Subcategory",
            "Choose_to_Download",
            "Update_time",
            "Link_original",
            "FilePath",
        ]
    ]
    mask = (
        rows["Choose_to_Download"].astype(str).str.lower().eq("yes")
        & rows["Update_time"].eq(Update)
    )
    pending_rows = rows.loc[mask].copy()
    failed_items = []

    print("start collecting instrument ids")
    for round_no in range(1, max_rounds + 1):
        id_cache = load_id_cache()
        pending_rows = pending_rows[
            ~pending_rows["Link_original"].map(normalize_investing_url).isin(id_cache.keys())
        ].copy()

        if pending_rows.empty:
            failed_items = []
            print("[collect-ids] all ids collected")
            break

        print(f"[collect-ids-round] {round_no}/{max_rounds}, pending={len(pending_rows)}")
        round_failed = []
        for _, row in pending_rows.iterrows():
            name = row["Subcategory"]
            url = row["Link_original"]
            instrument_id, _ = get_instrument_id(driver, url, name, id_cache)
            # 收集ID阶段每条之后延时
            time.sleep(random.uniform(2.5,5.0))
            if not instrument_id:
                inferred_id = infer_rates_bond_id(normalize_investing_url(url), id_cache)
                if inferred_id:
                    save_id_cache(normalize_investing_url(url), inferred_id, name)
                    id_cache[normalize_investing_url(url)] = inferred_id
                    print(f"[infer-id] {name}: {inferred_id}")
                    continue
                round_failed.append(
                    {
                        "Subcategory": name,
                        "Link_original": url,
                        "FilePath": row["FilePath"],
                        "Reason": "id not found",
                    }
                )

        failed_items = round_failed
        if round_no < max_rounds and failed_items:
            print(f"[collect-ids-round] failed={len(failed_items)}, restart Chrome and retry")
            driver = restart_driver(driver)
            pending_rows = pd.DataFrame(failed_items)

    if failed_items:
        Path(LogPath).mkdir(parents=True, exist_ok=True)
        failed_path = Path(LogPath) / f"collect_id_failed_{Update}.xlsx"
        pd.DataFrame(failed_path).to_excel(failed_path, index=False)
        print(f"[collect-id-failed-list] {failed_path}")

    cache_count = len(load_id_cache())
    print(f"[collect-ids] cached ids: {cache_count}")
    return driver


def QC():
    master = pd.read_excel(MasterSheet, sheet_name="RawData", engine="openpyxl")
    column_list = np.append(master.columns.values, ["QC_download"])
    master = master.reindex(columns=column_list)
    names = master[
        [
            "Subcategory",
            "Choose_to_Download",
            "Update_time",
            "Link_original",
            "Directory",
            "Subdirectory1",
            "Subdirectory2",
            "FilePath",
        ]
    ]
    for item_no in range(len(names)):
        row = names[item_no : item_no + 1]
        download_condition = row["Choose_to_Download"] == "yes"
        update_condition = row["Update_time"] == Update
        if len(row[download_condition & update_condition]) == 1:
            file_path = row["FilePath"].values[0]
            name = row["Subcategory"].values[0]
            filename = RawDataPath + file_path + ".csv"
            mask = (master["FilePath"] == file_path) & (master["Choose_to_Download"] == "yes")
            if os.path.exists(filename) and os.stat(filename).st_size > 50:
                master.loc[mask, "QC_download"] = "successful"
                print(name, "download successful")
            else:
                master.loc[mask, "QC_download"] = "fail"
                print(name, "download failed")

    Path(BasePath).mkdir(parents=True, exist_ok=True)
    Path(LogPath).mkdir(parents=True, exist_ok=True)
    qc_path = Path(LogPath) / f"QC_{Update}.xlsx"
    master.to_excel(qc_path, sheet_name="QcDownload", index=False)

    to_download = master["Choose_to_Download"].astype(str).str.lower() == "yes"
    need_count = to_download.sum()
    successful = master["QC_download"].astype(str).str.lower() == "successful"
    success_count = (to_download & successful).sum()

    print(f"[qc] saved: {qc_path}")
    print("no of need_to_be_Downloaded: %i" % need_count)
    print("no of successfully downloaded: %i" % success_count)
    if need_count == success_count:
        print("continue to proceed to next step!")
    else:
        print("Error! need to go back to check unsuccessfully downloaded")


if __name__ == "__main__":
    start_time = time.time()
    driver = make_driver()
    try:
        driver.get("https://www.investing.com/robots.txt")
        driver = download(driver)
    finally:
        driver.quit()
    QC()
    print(str(time.time() - start_time) + "s")
