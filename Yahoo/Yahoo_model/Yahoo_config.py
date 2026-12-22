from pathlib import Path
import csv
import json
import numpy as np

# 所有路径均从 Yahoo 目录计算；可在任意工作目录或 Docker 容器中启动。
YAHOO_ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = YAHOO_ROOT.parent
DOWNLOAD_ROOT = YAHOO_ROOT / "Yahoo_download"
RAW_DATA_ROOT = DOWNLOAD_ROOT / "input" / "raw_data"
MODEL_ROOT = YAHOO_ROOT / "Yahoo_model"
OUTPUT_ROOT = MODEL_ROOT / "output"

# 每月运行参数放在 Yahoo/pipeline_config.json；本文件保留模型代码和模型参数字典。
PIPELINE_CONFIG = YAHOO_ROOT / "pipeline_config.json"
with PIPELINE_CONFIG.open("r", encoding="utf-8") as config_file:
    _pipeline_settings = json.load(config_file)
EndDate = str(_pipeline_settings.get("end_date", "202611"))
CATEGORY = _pipeline_settings.get("market", "SnP")
if CATEGORY not in {"TSX", "SnP", "China"}:
    raise ValueError("pipeline_config.json 的 market 必须是 TSX、SnP 或 China")
MARKET_DOWNLOAD_NAME = {"TSX": "TSX", "SnP": "Snp500_Ru1000", "China": "Shanghai_Shenzhen"}[CATEGORY]
DOWNLOAD_COUNTRY_MARKETS = {
    "Shanghai_Shenzhen": "China",
    "Snp500_Ru1000": "SnP",
    "TSX": "TSX",
}
MARKET_DIR_ALIASES = {"SnP": ("Snp", "SNP"), "TSX": ("Tsx", "tsx"), "China": ("china",)}


def market_data_dir(category, end_date=EndDate):
    """Canonical raw-data directory, preserving the market's required casing."""
    if category not in MARKET_DIR_ALIASES:
        raise ValueError(f"Unknown Yahoo market: {category}")
    return RAW_DATA_ROOT / f"{category}.{end_date}"


def market_data_dir_candidates(category, end_date=EndDate):
    """Canonical directory first, followed by known legacy case variants."""
    canonical = market_data_dir(category, end_date)
    return (canonical, *(RAW_DATA_ROOT / f"{name}.{end_date}" for name in MARKET_DIR_ALIASES[category]))


def existing_market_data_dirs(category, end_date=EndDate):
    """Return existing canonical/legacy directories without moving or deleting data."""
    return tuple(path for path in market_data_dir_candidates(category, end_date) if path.is_dir())


def find_market_data_file(category, end_date, filename):
    """Prefer canonical data, then read a legacy-cased file without rewriting it."""
    for directory in market_data_dir_candidates(category, end_date):
        candidate = directory / filename
        if candidate.is_file():
            return candidate
    return None


def ticker_csv_is_current(path, end_date):
    """Check that the downloaded history ends with a data row for the target date."""
    if path is None:
        return False
    try:
        with path.open(encoding="utf-8-sig", newline="") as stream:
            rows = csv.reader(stream, strict=True)
            header = next(rows, [])
            required = {"Date", "Open", "High", "Low", "Close", "Adj Close", "Volume"}
            if not required.issubset(header) or header[0] != "Date":
                return False
            last_row = next(rows, [])
            for row in rows:
                if row:
                    last_row = row
            return len(last_row) == len(header) and last_row[0] == end_date
    except (OSError, UnicodeError, csv.Error):
        return False


RAW_MARKET_DIR = market_data_dir(CATEGORY, EndDate)
DATA_ROOT = RAW_DATA_ROOT
MARKET_OUTPUT_ROOT = OUTPUT_ROOT / CATEGORY
RUN_OUTPUT_DIR = MARKET_OUTPUT_ROOT / EndDate

TSX_PATH_TXT = str(MODEL_ROOT / "ScoreFormula" / "Investing")
SnP_PATH_TXT = str(MODEL_ROOT / "ScoreFormula" / "Investing")
China_PATH_TXT = str(MODEL_ROOT / "ScoreFormula" / "China")

PATH_sector = str(MODEL_ROOT / "sector.xlsx")

# 用于存放运行过程中的临时内存,选择内存大的磁盘，防止内存溢出（非最终输出路径）
TMP_PATH = YAHOO_ROOT / "tmp"

if CATEGORY == 'China':
    PATH_decision = str(MODEL_ROOT / "decision.xlsx")



#---------------------------------------transformation------------------------------------
def TSX_transformation_1(df):
    df['n_D_14_LE20_cnt_gt4_sq'] = (df['D_14_LE20_cnt'] > 4) * (df['D_14_LE20_cnt'] ** 2 - 4 ** 2)

    df['n_KelRg_20_l_pct_gt150'] = (df['KelRange_20_low_pct'] > 150) * (df['KelRange_20_low_pct'] - 150)

    #  使用 clip 保证 log 分母不为 0
    df['n_P24_h_pct_gt123_log'] = (df['P24_high_pct'] > 123) * (
                np.log(df['P24_high_pct'].clip(lower=0.001)) - np.log(123))

    val_capped = df['P24_low_pct'].clip(lower=36, upper=80)
    base_capped = min(80, max(36, 100))
    df['n_P24_l_pct_le100_fl36_cap80'] = (df['P24_low_pct'] <= 100) * (val_capped - base_capped)

    df["n_P24_S_rg_p10_cnt_fl1"] = df["P24_Single_range_p10_cnt"].clip(lower=1)

    df['n_P24_S_rg_p90_cnt_le4_sqrt'] = (df['P24_Single_range_p90_cnt'] <= 4) * (
                np.sqrt(df['P24_Single_range_p90_cnt']) - np.sqrt(4))
    df['n_P24_S_rg_p90_cnt_le4_sqrt'] = (df['P24_Single_range_p90_cnt'] <= 4) * (
            np.sqrt(df['P24_Single_range_p90_cnt']) - np.sqrt(4))
    df['n_P24_S_rg_p90_cnt_le4_sqrt'] = (df['P24_Single_range_p90_cnt'] <= 4) * (
            np.sqrt(df['P24_Single_range_p90_cnt']) - np.sqrt(4))
    df['n_P24_S_rg_p90_cnt_le4_sqrt'] = (df['P24_Single_range_p90_cnt'] <= 4) * (
            np.sqrt(df['P24_Single_range_p90_cnt']) - np.sqrt(4))

    df['n_P60_S_rg_p90_cnt_le16_log'] = (df['P60_Single_range_p90_cnt'] <= 16) * (
                np.log(df['P60_Single_range_p90_cnt'].clip(lower=0.001)) - np.log(16))

    df['n_SMA_10_pct_gt100'] = (df['SMA_10_pct'] > 100) * (df['SMA_10_pct'] - 100)
    df['n_RSI_gt67'] = (df['RSI'] > 67) * (df['RSI'] - 67)

    df['n_CMF_Dn_Tgt_cnt_le1'] = np.where((df['CMF_Dn_Tgt_cnt'] <= 1) & (df['CMF_Dn_Tgt_cnt'].notna()),
                                          df['CMF_Dn_Tgt_cnt'] - 1, 0)
    df['n_CMF_Dn_Tgt_cnt_gt1'] = np.where((df['CMF_Dn_Tgt_cnt'] > 9) & (df['CMF_Dn_Tgt_cnt'].notna()),
                                          df['CMF_Dn_Tgt_cnt'] - 1, 0)
    df['n_CMF_Dn_Tgt_cnt_gt1'] = np.where((df['CMF_Dn_Tgt_cnt'] > 9) & (df['CMF_Dn_Tgt_cnt'].notna()),
                                          df['CMF_Dn_Tgt_cnt'] - 1, 0)
    # 缺失值填充为 0
    df['n_vAVG_Chg_10_cnt'] = df['vAVG_Chg_10_cnt'].fillna(0)
    df['n_vAVG_Chg_low'] = df['vAVG_Chg_low'].fillna(0)

    return df


def TSX_transformation_2(df):
    df['n_EMAd_20n10_pct_le6p3'] = (df['EMAdiff_20n10_pct'] <= 6.3) * (df['EMAdiff_20n10_pct'] - 6.3)
    df['n_EMAd_20n10_pct_gt6p3_log'] = (df['EMAdiff_20n10_pct'] > 6.3) * (
                np.log(df['EMAdiff_20n10_pct'].clip(lower=0.001)) - np.log(6.3))

    df['n_KelRg_20_l_pct_gt300'] = (df['KelRange_20_low_pct'] > 300) * (df['KelRange_20_low_pct'] - 300)
    df['n_MACD_MH_sUp_cnt_le17'] = (df['MACD_MACDH_sameUp_cnt'] <= 17) * (df['MACD_MACDH_sameUp_cnt'] - 17)
    df['n_P36_l_pct_le70_sq'] = (df['P36_low_pct'] <= 70) * (df['P36_low_pct'] ** 2 - 70 ** 2)

    df['i_P60_S_rg_p90_cnt_gt7'] = (df['P60_Single_range_p90_cnt'] > 7).astype(int)
    df['n_P60_S_rg_p90_cnt_le4'] = (df['P60_Single_range_p90_cnt'] <= 4) * (df['P60_Single_range_p90_cnt'] - 4)
    df['n_Volty_30_l_gt13p5_log'] = (df['Volty_30_low'] > 13.5) * (
                np.log(df['Volty_30_low'].clip(lower=0.001)) - np.log(13.5))

    return df


def TSX_transformation_3(df):
    df['n_AroonDn_h_le60_sq'] = (df['AroonDn_high'] <= 60) * (df['AroonDn_high'] ** 2 - 60 ** 2)
    df['n_EMA_20_h_pct_gt90_log'] = (df['EMA_20_high_pct'] > 90) * (df['EMA_20_high_pct'] - 90)

    # MACD
    df['n_MACD_H_pct_leP55'] = (df['MACD_H_pct'] <= 0.55) * (df['MACD_H_pct'] - 0.55)
    df['n_MACD_pct_gt9P5'] = (df['MACD_pct'] > 9.5) * (df['MACD_pct'] - 9.5)

    df['n_P24_S_rg_p10_cnt_gt0'] = (df['P24_Single_range_p10_cnt'] > 0) * df['P24_Single_range_p10_cnt']
    df['n_P60_S_rg_p90_cnt_le16_sqrt'] = (df['P60_Single_range_p90_cnt'] <= 16) * (df['P60_Single_range_p90_cnt'] - 16)
    df['n_SMA_10_h_pct_le95'] = (df['SMA_10_high_pct'] <= 95) * (df['SMA_10_high_pct'] - 95)
    df['n_Volty_30_log'] = np.log(df['Volty_30'].clip(lower=0.001))
    df['n_SMA_10_Up_cnt_sqrt'] = np.sqrt(df['SMA_10_Up_cnt'])

    return df



def TSX_transformation_4(df):
    df['n_EMAd_20n10_pct_le3P7'] = (df['EMAdiff_20n10_pct'] <= 3.7) * (df['EMAdiff_20n10_pct'] - 3.7)

    df['i_P24_S_rg_p10_cnt_0'] = (df['P24_Single_range_p10_cnt'] == 0).astype(int)
    df['n_P24_S_rg_p10_cnt_gt0'] = (df['P24_Single_range_p10_cnt'] > 0) * df['P24_Single_range_p10_cnt']

    # SAS: log(max(20, Volty_30_low)) - log(max(20, 10))
    # 注意：log(max(20, 10)) 其实是一个常数 log(20)
    df['n_Volty_30_l_gt10_fl20_log'] = (df['Volty_30_low'] > 10) * (np.log(df['Volty_30_low'].clip(lower=20)) - np.log(20))

    df['n_MACD_H_pct_leP25'] = (df['MACD_H_pct'] <= 0.25) * (df['MACD_H_pct'] - 0.25)

    return df

def TSX_transformation_5(df):
    # SAS: sqrt(min(45, val)) - sqrt(min(45, 75)) -> 后半部分是 sqrt(45)
    val_capped = df['KelLowLine_20_CurLow_pct'].clip(upper=45)
    df['n_KelL_20_CL_pct_le75_cap45_sqrt'] = (df['KelLowLine_20_CurLow_pct'] <= 75) * (np.sqrt(val_capped) - np.sqrt(45))

    df['i_KelRg_20_l_pct_le50'] = (df['KelRange_20_low_pct'] <= 50).astype(int)
    df['n_KelRg_20_l_pct_gt50'] = (df['KelRange_20_low_pct'] > 50) * (df['KelRange_20_low_pct'] - 50)

    df['n_MACDH_26Up_cnt_gt14'] = (df['MACD_H_26_Up_cnt'] > 14) * (df['MACD_H_26_Up_cnt'] - 14)

    # i_MACD_H_pct_leN7: 小于等于 -7
    df['i_MACD_H_pct_leN7'] = (df['MACD_H_pct'] <= -7).astype(int)
    # n_MACD_H_pct_N7tP55: 在 -7 和 0.55 之间
    mask_range = (df['MACD_H_pct'] > -7) & (df['MACD_H_pct'] <= 0.55)
    df['n_MACD_H_pct_N7tP55'] = mask_range * (df['MACD_H_pct'] - 0.55)

    df['i_SMA_10_pct_le88'] = (df['SMA_10_pct'] <= 88).astype(int)

    df['n_Volty_30_l_cap45'] = df['Volty_30_low'].clip(upper=45)

    # SAS: if (vAVG_Up_cnt eq .) then i_vAVG_Up_cnt = 1;
    df['i_vAVG_Up_cnt'] = df['vAVG_Up_cnt'].isna().astype(int)
    # SAS: if (vAVG_Up_cnt ne .) then n_vAVG_Up_cnt_sqrt = sqrt(vAVG_Up_cnt);
    df['n_vAVG_Up_cnt_sqrt'] = np.sqrt(df['vAVG_Up_cnt'].fillna(0))

    return df




def TSX_transformation_6(df):
    df['i_EMA_5_10_20_dn_cnt_gt13'] = (df['EMA_5_10_20_down_cnt'] > 13).astype(int)
    df['n_KelL_20_h_pct_le135'] = (df['KelLowLine_20_high_pct'] <= 135) * (df['KelLowLine_20_high_pct'] - 135)
    df['n_KelUp_20_h_pct_gt160_log'] = (df['KelUpLine_20_high_pct'] > 160) * (
                np.log(df['KelUpLine_20_high_pct'].clip(lower=0.001)) - np.log(160))
    df['n_P60_S_rg_p90_cnt_gt3'] = (df['P60_Single_range_p90_cnt'] > 3) * (df['P60_Single_range_p90_cnt'] - 3)

    # SAS: min(130, val) - min(130, 86) -> 后者是 86
    val_capped = df['SMA_10_high_pct'].clip(upper=130)
    df['n_SMA_10_h_pct_gt86_cap130'] = (df['SMA_10_high_pct'] > 86) * (val_capped - 86)
    df['n_P60_S_rg_p90_cnt_gt3'] = (df['P60_Single_range_p90_cnt'] > 3) * (df['P60_Single_range_p90_cnt'] - 3)
    df['i_CMF_Up_Tgt_cnt'] = df['CMF_Up_Tgt_cnt'].isna().astype(int)
    df['n_vAVG_Up_cnt'] = df['vAVG_Up_cnt'].fillna(0)

    return df


def TSX_transformation_7(df):
    # SAS: max(12, ATR_date) - max(12, 9) -> 后者是 12
    df['n_ATR_P14_h_dt_gt9_fl12'] = (df['ATR_P14_high_date'] > 9) * (df['ATR_P14_high_date'].clip(lower=12) - 12)

    df['n_KDd_14_h_dt_fl7_cap13_log'] = np.log(df['KDdif_14_high_date'].clip(lower=7, upper=13))

    df['n_KelL_20_h_pct_le135_flN25'] = (df['KelLowLine_20_high_pct'] <= 135) * (
                df['KelLowLine_20_high_pct'].clip(lower=-25) - 135)
    df['n_MACD_26_l_dt_cap11'] = df['MACD_26_low_date'].clip(upper=11)

    df['n_Volty_30_l_log'] = np.log(df['Volty_30_low'].clip(lower=0.001))

    return df


def TSX_transformation_8(df):

    df['i_vAVG_Up_cnt'] = df['vAVG_Up_cnt'].isna().astype(int)
    df['n_vAVG_Up_cnt'] = df['vAVG_Up_cnt'].fillna(0)

    return df

TSX_trans_map = {
    1: TSX_transformation_1,
    2: TSX_transformation_2,
    3: TSX_transformation_3,
    4: TSX_transformation_4,
    5: TSX_transformation_5,
    6: TSX_transformation_6,
    7: TSX_transformation_7,
    8: TSX_transformation_8
}


def SnP_transformation_1(df):
    df["KelRg_20_CurLow_pct_sqrt"] = np.sqrt(df["KelRange_20_CurLow_pct"])
    df["n_P60_S_rg_p90_cnt_le3"] = np.where(
        df["P60_Single_range_p90_cnt"] <= 3,
        df["P60_Single_range_p90_cnt"] - 3,
        0,
    )
    df["n_P60_S_rg_p90_cnt_gt3"] = np.where(
        df["P60_Single_range_p90_cnt"] > 3,
        df["P60_Single_range_p90_cnt"] - 3,
        0,
    )

    df["n_RSI_14_40TO90_cnt_sq"] = df["RSI_14_40TO90_cnt"] ** 2
    df["n_SMA_10_pct_gt95"] = np.where(
        df["SMA_10_pct"] > 95, df["SMA_10_pct"] - 95, 0
    )

    df["n_SMA_5_10_20_down_cnt_sqrt"] = np.sqrt(df["SMA_5_10_20_down_cnt"])
    df["n_Volty_30_CurLow_pct_gt9"] = np.where(
        df["Volty_30_CurLow_pct"] > 9, df["Volty_30_CurLow_pct"] - 9, 0
    )

    df["n_Volty_30_h_le50_log"] = np.where(
        df["Volty_30_high"] <= 50,
        np.log(df["Volty_30_high"]) - np.log(50),
        0,
    )
    df["n_Volty_30_h_gt50_log"] = np.where(
        df["Volty_30_high"] > 50,
        np.log(df["Volty_30_high"]) - np.log(50),
        0,
    )
    df["n_Volty_30_l_log"] = np.log(df["Volty_30_low"])

    return df


def SnP_transformation_2(df):
    df["n_KelLowLine_pct_le1p2"] = np.where(
        df["KelLowLine_pct"] <= 1.2, df["KelLowLine_pct"] - 1.2, 0
    )
    df["n_MACD_H_26_h_pct_gt1p8_log"] = np.where(
        df["MACD_H_26_high_pct"] > 1.8,
        np.log(np.maximum(0.001, df["MACD_H_26_high_pct"])) - np.log(1.8),
        0,
    )
    df["n_P24_low_pct_gt75_cap97"] = np.where(
        df["P24_low_pct"] > 75,
        np.minimum(97, df["P24_low_pct"]) - np.minimum(97, 75),
        0,
    )
    df["n_P60_S_rg_p90_cnt_le10_sqrt"] = np.where(
        df["P60_Single_range_p90_cnt"] <= 10,
        np.sqrt(df["P60_Single_range_p90_cnt"]) - np.sqrt(10),
        0,
    )
    df["n_Signal_26_h_pct_gt8_log"] = np.where(
        df["Signal_26_high_pct"] > 8,
        np.log(np.maximum(0.001, df["Signal_26_high_pct"])) - np.log(8),
        0,
    )
    df["n_SMA_10_l_pct_gt80"] = np.where(
        df["SMA_10_low_pct"] > 80, df["SMA_10_low_pct"] - 80, 0
    )
    df["n_R_gt3"] = np.where(df["R"] > 3, df["R"] - 3, 0)
    df["n_RSI_cap65_log"] = np.log(np.maximum(0.001, np.minimum(65, df["RSI"])))

    return df

def SnP_transformation_3(df):
    df["n_EMAdif_20n10_h_pct_le7_log"] = np.where(
        df["EMAdif_20n10_high_pct"] > 7,
        np.log(np.maximum(0.001, df["EMAdif_20n10_high_pct"])) - np.log(7),
        0,
    )
    df["n_KelLowBk_20_cnt_sqrt"] = np.sqrt(df["KelLowLineBreak_20_cnt"])
    df["n_KelRg_20_l_pct_gt195_fl240"] = np.where(
        df["KelRange_20_low_pct"] > 195,
        np.maximum(240, df["KelRange_20_low_pct"]) - np.maximum(240, 195),
        0,
    )
    df["i_KelUp_20_l_dt_1"] = np.where(df["KelUpLine_20_low_date"] == 1, 1, 0)
    df["n_P12_h_pct_gt113"] = np.where(
        df["P12_high_pct"] > 113, df["P12_high_pct"] - 113, 0
    )

    df["n_P60_S_rg_p90_cnt_le3"] = np.where(
        df["P60_Single_range_p90_cnt"] <= 3,
        df["P60_Single_range_p90_cnt"] - 3,
        0,
    )
    df["n_ROC_12_h_le35"] = np.where(
        df["ROC_12_high"] <= 35, df["ROC_12_high"] - 35, 0
    )
    df["n_Volty_30_gt27_log"] = np.where(
        df["Volty_30"] > 27,
        np.log(np.maximum(0.001, df["Volty_30"])) - np.log(27),
        0,
    )

    return df


def SnP_transformation_4(df):
    df["n_RSI_le80_cap55"] = np.where(
        df["RSI"] <= 80, np.minimum(55, df["RSI"]) - np.minimum(55, 80), 0
    )
    df["n_Signal_26_h_pct_gt7_log"] = np.where(
        df["Signal_26_high_pct"] > 7,
        np.log(np.maximum(0.001, df["Signal_26_high_pct"])) - np.log(7),
        0,
    )

    df["n_SMA_10_h_pct_le100"] = np.where(
        df["SMA_10_high_pct"] <= 100, df["SMA_10_high_pct"] - 100, 0
    )
    df["n_SMA_10_h_pct_gt100_log"] = np.where(
        df["SMA_10_high_pct"] > 100,
        np.log(np.maximum(0.001, df["SMA_10_high_pct"])) - np.log(100),
        0,
    )
    df["n_CMF_lep95"] = np.where(
        (df["CMF"] <= 0.95) & (df["CMF"].notna()), df["CMF"], 0
    )

    return df



def SnP_transformation_5(df):
    df["n_ATR_14_rg_pct_gt15_fl23_log"] = np.where(
        df["ATR_14_range_pct"] > 15,
        np.log(np.maximum(23, df["ATR_14_range_pct"])) - np.log(max(23, 15)),
        0,
    )

    df["n_ROC_12_gt20"] = np.where(df["ROC_12"] > 20, df["ROC_12"] - 20, 0)
    df["n_RSI_le72_log"] = np.where(
        df["RSI"] <= 72, np.log(np.maximum(0.001, df["RSI"])) - np.log(72), 0
    )

    df["n_SMA_10_P20_h_dt_gt9"] = np.where(
        df["SMA_10_P20_high_date"] > 9, df["SMA_10_P20_high_date"] - 9, 0
    )
    df["n_MACD_26_Up_cnt_le21_sq"] = np.where(
        df["MACD_26_Up_cnt"] <= 21, df["MACD_26_Up_cnt"] ** 2 - 21**2, 0
    )
    df["i_P60_S_rg_p10_cnt_0"] = np.where(
        df["P60_Single_range_p10_cnt"] == 0, 1, 0
    )

    df["n_Volty_30_gt25"] = np.where(df["Volty_30"] > 25, df["Volty_30"] - 25, 0)
    df["n_vAVG_Up_cnt_gt2_fl5"] = np.where(
        df["vAVG_Up_cnt"] > 2, np.maximum(5, df["vAVG_Up_cnt"]) + 1, 0
    )

    df["n_CMF_Tgt_P20_h_dt_le19"] = np.where(
        (df["CMF_Tgt_P20_high_date"] <= 19)
        & (df["CMF_Tgt_P20_high_date"].notna()),
        df["CMF_Tgt_P20_high_date"] + 1,
        0,
    )

    return df


def SnP_transformation_6(df):
    df["n_ATR_14_rg_pct_gt16"] = np.where(
        df["ATR_14_range_pct"] <= 16, df["ATR_14_range_pct"] - 16, 0
    )

    df["i_KelLow_pct_gt90"] = np.where(df["KelLowLine_pct"] > 90, 1, 0)
    df["n_KelRg_20_l_pct_le40"] = np.where(
        df["KelRange_20_low_pct"] <= 40, df["KelRange_20_low_pct"] - 40, 0
    )

    df["n_MACD_H_26_h_pct_gt2_log"] = np.where(
        df["MACD_H_26_high_pct"] > 2,
        np.log(np.maximum(0.001, df["MACD_H_26_high_pct"])) - np.log(2),
        0,
    )

    return df


def SnP_transformation_7(df):
    df["n_ATR_14_rg_pct_gt22_cap50_log"] = np.where(
        df["ATR_14_range_pct"] > 22,
        np.log(np.minimum(50, np.maximum(0.001, df["ATR_14_range_pct"])))
        - np.log(min(50, 22)),
        0,
    )

    df["n_MACD_26_Up_cnt_le19_sq"] = np.where(
        df["MACD_26_Up_cnt"] <= 19, df["MACD_26_Up_cnt"] ** 2 - 19**2, 0
    )
    df["n_MACD_H_26_h_pct_gt2_log"] = np.where(
        df["MACD_H_26_high_pct"] > 2,
        np.log(np.maximum(0.001, df["MACD_H_26_high_pct"])) - np.log(2),
        0,
    )

    df["n_MACD_pct_gt5p5"] = np.where(
        df["MACD_pct"] > 5.5, df["MACD_pct"] - 5.5, 0
    )
    df["n_P12_S_rg_p10_cnt_sqrt"] = np.sqrt(df["P12_Single_range_p10_cnt"])
    df["n_P60_S_rg_p10_cnt_le2"] = np.where(
        df["P60_Single_range_p10_cnt"] <= 2,
        df["P60_Single_range_p10_cnt"] - 2,
        0,
    )
    df["n_EMA_20_pct_le87"] = np.where(
        df["EMA_20_pct"] <= 87, df["EMA_20_pct"] - 87, 0
    )
    df["n_vAVG_Up_cnt_gt4"] = np.where(
        (df["vAVG_Up_cnt"] > 4) & (df["vAVG_Up_cnt"].notna()),
        df["vAVG_Up_cnt"] + 1,
        0,
    )

    return df


def SnP_transformation_8(df):
    df["n_CCI_Up_Tgt_cnt_gt11"] = np.where(
        df["CCI_Up_Tgt_cnt"] > 11, df["CCI_Up_Tgt_cnt"] - 11, 0
    )
    df["n_EMAdif_20n10_h_pct_gt7_log"] = np.where(
        df["EMAdif_20n10_high_pct"] > 7,
        np.log(np.maximum(0.001, df["EMAdif_20n10_high_pct"])) - np.log(7),
        0,
    )
    df["n_P_P12_l_dt_le10"] = np.where(
        df["P_P12_low_date"] <= 10, df["P_P12_low_date"] - 10, 0
    )

    return df

SnP_trans_map = {
    1: SnP_transformation_1,
    2: SnP_transformation_2,
    3: SnP_transformation_3,
    4: SnP_transformation_4,
    5: SnP_transformation_5,
    6: SnP_transformation_6,
    7: SnP_transformation_7,
    8: SnP_transformation_8
}



def China_transformation_1(df):
    df["n_CCI_low_gtN110"] = np.where(
        df["CCI_low"].notna() & (df["CCI_low"] > -110), df["CCI_low"] - (-110), 0
    )
    df["n_P12_S_rg_p90_cnt_sqrt"] = np.sqrt(df["P12_Single_range_p90_cnt"])
    df["i_P24_l_pct_gt117"] = (df["P24_low_pct"] > 117).astype(int)

    mask_60_117 = (df["P24_low_pct"] > 60) & (df["P24_low_pct"] <= 117)
    df["n_P24_l_pct_60t117"] = np.where(
        mask_60_117, df["P24_low_pct"] - 60, 0
    )
    df["n_P36_l_pct_le60"] = np.where(
        df["P36_low_pct"] <= 60, df["P36_low_pct"] - 60, 0
    )
    df["n_SMA_20_pct_gt125"] = np.where(
        df["SMA_20_pct"] > 125, df["SMA_20_pct"] - 125, 0
    )
    df["i_S_26_CurLow_pct_100"] = (df["Signal_26_CurLow_pct"] == 100).astype(
        int
    )
    df["n_S_26_CurLow_pct_le50"] = np.where(
        df["Signal_26_CurLow_pct"] <= 50, df["Signal_26_CurLow_pct"] - 50, 0
    )
    df["i_Volty_P30_h_dt_gt26"] = (df["Volty_P30_high_date"] > 26).astype(int)
    mask_3_26 = (df["Volty_P30_high_date"] > 3) & (
        df["Volty_P30_high_date"] <= 26
    )
    capped_val = np.minimum(25, df["Volty_P30_high_date"]) - 3
    df["n_Volty_P30_h_dt_3t26_cap25"] = np.where(mask_3_26, capped_val, 0)

    return df


def China_transformation_2(df):
    df["n_DI_N_l_le24_cap19"] = np.where(
        df["DI_N_low"] <= 24, np.minimum(19, df["DI_N_low"]) - 19, 0
    )
    df["n_MACD_H_pct_leN4P5"] = np.where(
        df["MACD_H_pct"] <= -4.5, df["MACD_H_pct"] - (-4.5), 0
    )
    df["n_MACD_H_pct_gtN4P5"] = np.where(
        df["MACD_H_pct"] > -4.5, df["MACD_H_pct"] - (-4.5), 0
    )
    df["n_P24_l_pct_gt60_cap105"] = np.where(
        df["P24_low_pct"] > 60, np.minimum(105, df["P24_low_pct"]) - 60, 0
    )
    df["n_P36_S_rg_p90_cnt_sqrt"] = np.sqrt(df["P36_Single_range_p90_cnt"])

    df["n_P36_l_pct_le65"] = np.where(
        df["P36_low_pct"] <= 65, df["P36_low_pct"] - 65, 0
    )
    df["i_S_26_CurLow_pct_le52"] = (df["Signal_26_CurLow_pct"] <= 52).astype(
        int
    )
    df["i_Volty_P30_h_dt_gt26"] = (df["Volty_P30_high_date"] > 26).astype(int)
    mask_3_26 = (df["Volty_P30_high_date"] > 3) & (
        df["Volty_P30_high_date"] <= 26
    )
    capped_val = np.minimum(24, df["Volty_P30_high_date"]) - 3
    df["n_Volty_P30_h_dt_3t26_cap24"] = np.where(mask_3_26, capped_val, 0)

    return df


def China_transformation_3(df):
    df["n_EMAd_20n10_l_pct_gtN30"] = np.where(
        df["EMAdif_20n10_low_pct"] > -30, df["EMAdif_20n10_low_pct"] - (-30), 0
    )
    mask_macd = (df["MACD_H_26_low_pct"] > -6.5) & (
        df["MACD_H_26_low_pct"] <= -0.3
    )
    df["n_MACD_H_26_l_pct_N6P5tNP3"] = np.where(
        mask_macd, df["MACD_H_26_low_pct"] - (-6.5), 0
    )

    df["n_P24_l_pct_le60"] = np.where(
        df["P24_low_pct"] <= 60, df["P24_low_pct"] - 60, 0
    )

    df["i_RSI_le38"] = (df["RSI"] <= 38).astype(int)
    mask_85_130 = (df["SMA_20_low_pct"] > 85) & (df["SMA_20_low_pct"] <= 130)
    df["n_SMA_20_low_pct_85t130"] = np.where(
        mask_85_130, df["SMA_20_low_pct"] - 85, 0
    )
    df["n_SMA_20_low_pct_gt130"] = np.where(
        df["SMA_20_low_pct"] > 130, df["SMA_20_low_pct"] - 130, 0
    )
    df["n_SMA_20_pct_gt145"] = np.where(
        df["SMA_20_pct"] > 145, df["SMA_20_pct"] - 145, 0
    )
    df["i_S_26_CL_p_100"] = (df["Signal_26_CurLow_pct"] == 100).astype(int)
    df["n_Volty_P30_l_dt_le25_fl10"] = np.where(
        df["Volty_P30_low_date"] <= 25,
        np.maximum(10, df["Volty_P30_low_date"]) - 25,
        0,
    )
    df["n_StochRSI_14_low"] = np.where(
        df["StochRSI_14_low"].notna(), df["StochRSI_14_low"], 0
    )

    return df




def China_transformation_4(df):
    df["n_CCI_Tgt_P20_h_dt_gt15"] = np.where(
        df["CCI_Tgt_P20_high_date"] > 15, df["CCI_Tgt_P20_high_date"] - 15, 0
    )
    df["n_EMA_10_l_pct_gt108"] = np.where(
        df["EMA_10_low_pct"] > 108, df["EMA_10_low_pct"] - 108, 0
    )
    df["n_MACD_26_h_dt_le7_log"] = np.where(
        df["MACD_26_high_date"] <= 7,
        np.log(np.maximum(0.001, df["MACD_26_high_date"])) - np.log(7),
        0,
    )
    df["n_MACD_26_l_pct_gtN33_cap3"] = np.where(
        df["MACD_26_low_pct"] > -33,
        np.minimum(3, df["MACD_26_low_pct"]) - (-33),
        0,
    )
    df["n_P12_h_pct_gt195"] = np.where(
        df["P12_high_pct"] > 195, df["P12_high_pct"] - 195, 0
    )
    df["n_P24_l_pct_le60"] = np.where(
        df["P24_low_pct"] <= 60, df["P24_low_pct"] - 60, 0
    )
    df["n_P24_l_pct_gt60_cap117"] = np.where(
        df["P24_low_pct"] > 60, np.minimum(117, df["P24_low_pct"]) - 60, 0
    )
    df["i_RSI_14_40TO90_cnt_le5"] = (df["RSI_14_40TO90_cnt"] <= 5).astype(int)
    df["n_SMA_20_l_p_gt130"] = np.where(
        df["SMA_20_low_pct"] > 130, df["SMA_20_low_pct"] - 130, 0
    )
    df["n_Volty_P30_h_dt_gt2"] = np.where(
        df["Volty_P30_high_date"] > 2, df["Volty_P30_high_date"] - 2, 0
    )
    df["n_StochRSI_14_l"] = np.where(
        df["StochRSI_14_low"].notna(), df["StochRSI_14_low"], 0
    )

    return df


def China_transformation_5(df):
    df["n_CCI_l_gtN130"] = np.where(
        df["CCI_low"].notna() & (df["CCI_low"] > -130),
        df["CCI_low"] - (-130),
        0,
    )
    df["n_KelRg_20_l_pct_log"] = np.log(
        np.maximum(0.001, df["KelRange_20_low_pct"])
    )
    df["i_MACD_H_26_pos_cnt_le14"] = (df["MACD_H_26_pos_cnt"] <= 14).astype(int)
    df["n_MACD_MH_sDn_cnt_le12_cap9"] = np.where(
        df["MACD_MACDH_sameDn_cnt"] <= 12,
        np.minimum(9, df["MACD_MACDH_sameDn_cnt"]) - 12,
        0,
    )

    df["n_P24_S_rg_p10_cnt_gt1_sq"] = np.where(
        df["P24_Single_range_p10_cnt"] > 1,
        df["P24_Single_range_p10_cnt"] ** 2 - 1,
        0,
    )
    df["n_P36_S_rg_p10_cnt_le8_sqrt"] = np.where(
        df["P36_Single_range_p10_cnt"] <= 8,
        np.sqrt(df["P36_Single_range_p10_cnt"]) - np.sqrt(8),
        0,
    )

    df["i_ROC_12_gt190"] = (df["ROC_12"] > 190).astype(int)
    df["n_RSI_14_h_gt60"] = np.where(
        df["RSI_14_high"] > 60, df["RSI_14_high"] - 60, 0
    )
    df["n_RSI_P14_h_dt_le7_fl3"] = np.where(
        df["RSI_P14_high_date"] <= 7,
        np.maximum(3, df["RSI_P14_high_date"]) - 7,
        0,
    )
    df["n_S_26_pos_cnt_gt11"] = np.where(
        df["Signal_26_pos_cnt"] > 11, df["Signal_26_pos_cnt"] - 11, 0
    )

    return df


def China_transformation_6(df):
    df["n_KelUpBk_20_cnt_gt1_log"] = np.where(
        df["KelUpLineBreak_20_cnt"] > 1,
        np.log(np.maximum(0.001, df["KelUpLineBreak_20_cnt"])) - np.log(1),
        0,
    )
    df["n_P24_S_rg_p90_cnt_sqrt"] = np.sqrt(df["P24_Single_range_p90_cnt"])
    df["n_RSI_P14_h_dt_le8"] = np.where(
        df["RSI_P14_high_date"] <= 8, df["RSI_P14_high_date"] - 8, 0
    )
    df["n_SMA_20_pct_cap125"] = np.minimum(125, df["SMA_20_pct"])
    df["n_SMAd_20n10_l_pct_le1_flN20"] = np.where(
        df["SMAdif_20n10_low_pct"] <= 1,
        np.maximum(-20, df["SMAdif_20n10_low_pct"]) - 1,
        0,
    )

    df["n_S_26_h_pct_le15_flN10"] = np.where(
        df["Signal_26_high_pct"] <= 15,
        np.maximum(-10, df["Signal_26_high_pct"]) - 15,
        0,
    )
    df["n_S_26_pos_cnt_gt11"] = np.where(
        df["Signal_26_pos_cnt"] > 11, df["Signal_26_pos_cnt"] - 11, 0
    )

    return df



def China_transformation_7(df):
    df["n_EMA_10_l_pct_le95"] = np.where(
        df["EMA_10_low_pct"] <= 95, df["EMA_10_low_pct"] - 95, 0
    )
    df["i_EMA_10_pct_le100"] = (df["EMA_10_pct"] <= 100).astype(int)
    df["n_KelRg_20_l_pct_log"] = np.log(
        np.maximum(0.001, df["KelRange_20_low_pct"])
    )
    mask_macd_h = (df["MACD_H_pct"] > -10) & (df["MACD_H_pct"] <= 0)
    df["n_MACD_H_pct_N10t0"] = np.where(mask_macd_h, df["MACD_H_pct"], 0)

    df["n_MACD_H_26_l_pct_leN2_flN10"] = np.where(
        df["MACD_H_26_low_pct"] <= -2,
        np.maximum(-10, df["MACD_H_26_low_pct"]) - (-2),
        0,
    )

    df["i_RSI_P14_h_dt_le3"] = (df["RSI_P14_high_date"] <= 3).astype(int)
    df["n_S_26_pos_cnt_le15_sqrt"] = np.where(
        df["Signal_26_pos_cnt"] <= 15,
        np.sqrt(df["Signal_26_pos_cnt"]) - np.sqrt(15),
        0,
    )
    df["n_S_26_pos_cnt_gt15"] = np.where(
        df["Signal_26_pos_cnt"] > 15, df["Signal_26_pos_cnt"] - 15, 0
    )
    df["n_Volty_30_CurLow_pct"] = np.where(
        df["Volty_30_CurLow_pct"].notna(), df["Volty_30_CurLow_pct"], 0
    )

    return df


def China_transformation_8(df):
    df["n_RSI_P14_h_dt_le12"] = np.where(
        df["RSI_P14_high_date"] <= 12, df["RSI_P14_high_date"] - 12, 0
    )
    df["n_S_26_pos_cnt_gt13"] = np.where(
        df["Signal_26_pos_cnt"] > 13, df["Signal_26_pos_cnt"] - 13, 0
    )
    df["n_Volty_30_le38_cap33"] = np.where(
        df["Volty_30"] <= 38, np.minimum(33, df["Volty_30"]) - 33, 0
    )
    df["n_Volty_30_gt38"] = np.where(
        df["Volty_30"] > 38, df["Volty_30"] - 38, 0
    )

    return df

China_trans_map = {
    1: China_transformation_1,
    2: China_transformation_2,
    3: China_transformation_3,
    4: China_transformation_4,
    5: China_transformation_5,
    6: China_transformation_6,
    7: China_transformation_7,
    8: China_transformation_8
}

#---------------------------------------transformation------------------------------------


#---------------------------------------char_maps------------------------------------

TSX_char_seg_maps = {
        1: {
            "char_mapping": {
                "char1": "n_CMF_Dn_Tgt_cnt_gt1",
                "char2": "n_CMF_Dn_Tgt_cnt_le1",
                "char3": "n_D_14_LE20_cnt_gt4_sq",
                "char4": "n_KelRg_20_l_pct_gt150",
                "char5": "n_P24_h_pct_gt123_log",
                "char6": "n_P24_l_pct_le100_fl36_cap80",
                "char7": "n_P24_S_rg_p10_cnt_fl1",
                "char8": "n_P24_S_rg_p90_cnt_le4_sqrt",
                "char9": "n_P60_S_rg_p90_cnt_le16_log",
                "char10": "n_RSI_gt67",
                "char11": "n_SMA_10_pct_gt100",
                "char12": "n_vAVG_Chg_10_cnt",
                "char13": "n_vAVG_Chg_low",
                "char14": "SMA_10_Up_cnt",
            },
            "wgt_coef": {
                "charWgt1": (-0.0293, "char1"),
                "charWgt2": (0.564, "char2"),
                "charWgt3": (-0.00414, "char3"),
                "charWgt4": (0.00143, "char4"),
                "charWgt5": (1.0831, "char5"),
                "charWgt6": (-0.027, "char6"),
                "charWgt7": (0.0693, "char7"),
                "charWgt8": (-0.3496, "char8"),
                "charWgt9": (-0.1072, "char9"),
                "charWgt10": (0.0315, "char10"),
                "charWgt11": (0.0134, "char11"),
                "charWgt12": (0.0758, "char12"),
                "charWgt13": (-0.00975, "char13"),
                "charWgt14": (-0.0903, "char14"),
            },
        },
        2: {
            "char_mapping": {
                "char1": "n_EMAd_20n10_pct_gt6p3_log",
                "char2": "n_EMAd_20n10_pct_le6p3",
                "char3": "n_KelRg_20_l_pct_gt300",
                "char4": "n_MACD_MH_sUp_cnt_le17",
                "char5": "n_P36_l_pct_le70_sq",
                "char6": "i_P60_S_rg_p90_cnt_gt7",
                "char7": "n_P60_S_rg_p90_cnt_le4",
                "char8": "n_Volty_30_l_gt13p5_log",
            },
            "wgt_coef": {
                "charWgt1": (1.2707, "char1"),
                "charWgt2": (-0.0434, "char2"),
                "charWgt3": (0.0016, "char3"),
                "charWgt4": (-0.0844, "char4"),
                "charWgt5": (-0.00014, "char5"),
                "charWgt6": (-1.1209, "char6"),
                "charWgt7": (-0.3636, "char7"),
                "charWgt8": (1.3916, "char8"),
            },
        },
        3: {
            "char_mapping": {
                "char1": "n_AroonDn_h_le60_sq",
                "char2": "n_EMA_20_h_pct_gt90_log",
                "char3": "n_MACD_H_pct_leP55",
                "char4": "n_MACD_pct_gt9P5",
                "char5": "n_P24_S_rg_p10_cnt_gt0",
                "char6": "n_P60_S_rg_p90_cnt_le16_sqrt",
                "char7": "n_SMA_10_h_pct_le95",
                "char8": "n_SMA_10_Up_cnt_sqrt",
                "char9": "n_Volty_30_log",
            },
            "wgt_coef": {
                "charWgt1": (0.00015, "char1"),
                "charWgt2": (0.00375, "char2"),
                "charWgt3": (-0.0572, "char3"),
                "charWgt4": (0.1411, "char4"),
                "charWgt5": (0.0719, "char5"),
                "charWgt6": (-0.1334, "char6"),
                "charWgt7": (-0.0175, "char7"),
                "charWgt8": (-0.2146, "char8"),
                "charWgt9": (1.5076, "char9"),
            },
        },
        4: {
            "char_mapping": {
                "char1": "n_EMAd_20n10_pct_le3P7",
                "char2": "n_MACD_H_pct_leP25",
                "char3": "i_P24_S_rg_p10_cnt_0",
                "char4": "n_P24_S_rg_p10_cnt_gt0",
                "char5": "n_Volty_30_l_gt10_fl20_log",
                "char6": "P60_Single_range_p90_cnt",
                "char7": "ROC_12_low",
            },
            "wgt_coef": {
                "charWgt1": (-0.0299, "char1"),
                "charWgt2": (-0.0376, "char2"),
                "charWgt3": (1.078, "char3"),
                "charWgt4": (0.1858, "char4"),
                "charWgt5": (2.519, "char5"),
                "charWgt6": (-0.184, "char6"),
                "charWgt7": (-0.0133, "char7"),
            },
        },
        5: {
            "char_mapping": {
                "char1": "n_KelL_20_CL_pct_le75_cap45_sqrt",
                "char2": "i_KelRg_20_l_pct_le50",
                "char3": "n_KelRg_20_l_pct_gt50",
                "char4": "i_MACD_H_pct_leN7",
                "char5": "n_MACD_H_pct_N7tP55",
                "char6": "n_MACDH_26Up_cnt_gt14",
                "char7": "i_SMA_10_pct_le88",
                "char8": "i_vAVG_Up_cnt",
                "char9": "n_vAVG_Up_cnt_sqrt",
                "char10": "n_Volty_30_l_cap45",
                "char11": "P24_Single_range_p90_cnt",
            },
            "wgt_coef": {
                "charWgt1": (-0.1625, "char1"),
                "charWgt2": (0.5814, "char2"),
                "charWgt3": (-0.00994, "char3"),
                "charWgt4": (1.3059, "char4"),
                "charWgt5": (-0.2003, "char5"),
                "charWgt6": (0.1231, "char6"),
                "charWgt7": (-0.6085, "char7"),
                "charWgt8": (2.1853, "char8"),
                "charWgt9": (0.8211, "char9"),
                "charWgt10": (0.0545, "char10"),
                "charWgt11": (0.1137, "char11"),
            },
        },
        6: {
            "char_mapping": {
                "char1": "i_CMF_Up_Tgt_cnt",
                "char2": "i_EMA_5_10_20_dn_cnt_gt13",
                "char3": "n_KelL_20_h_pct_le135",
                "char4": "n_KelUp_20_h_pct_gt160_log",
                "char5": "n_P60_S_rg_p90_cnt_gt3",
                "char6": "n_SMA_10_h_pct_gt86_cap130",
                "char7": "n_vAVG_Up_cnt",
                "char8": "Volty_30_low",
            },
            "wgt_coef": {
                "charWgt1": (3.6323, "char1"),
                "charWgt2": (1.1952, "char2"),
                "charWgt3": (0.0207, "char3"),
                "charWgt4": (-3.4235, "char4"),
                "charWgt5": (0.0727, "char5"),
                "charWgt6": (0.0305, "char6"),
                "charWgt7": (0.3726, "char7"),
                "charWgt8": (0.03, "char8"),
            },
        },
        7: {
            "char_mapping": {
                "char1": "n_ATR_P14_h_dt_gt9_fl12",
                "char2": "n_KDd_14_h_dt_fl7_cap13_log",
                "char3": "n_KelL_20_h_pct_le135_flN25",
                "char4": "n_MACD_26_l_dt_cap11",
                "char5": "n_Volty_30_l_log",
                "char6": "P24_Single_range_p90_cnt",
            },
            "wgt_coef": {
                "charWgt1": (-0.39, "char1"),
                "charWgt2": (-1.9783, "char2"),
                "charWgt3": (0.023, "char3"),
                "charWgt4": (-0.0631, "char4"),
                "charWgt5": (1.3934, "char5"),
                "charWgt6": (0.0979, "char6"),
            },
        },
        8: {
            "char_mapping": {
                "char1": "i_vAVG_Up_cnt",
                "char2": "n_vAVG_Up_cnt",
                "char3": "P36_low_pct",
                "char4": "RSI",
            },
            "wgt_coef": {
                "charWgt1": (4.0768, "char1"),
                "charWgt2": (0.3885, "char2"),
                "charWgt3": (-0.0308, "char3"),
                "charWgt4": (-0.1202, "char4"),
            },
        },
    }


SnP_char_seg_maps = {
        1: {
            "char_mapping": {
                "char1": "KelRg_20_CurLow_pct_sqrt",
                "char2": "n_P60_S_rg_p90_cnt_gt3",
                "char3": "n_P60_S_rg_p90_cnt_le3",
                "char4": "n_RSI_14_40TO90_cnt_sq",
                "char5": "n_SMA_10_pct_gt95",
                "char6": "n_SMA_5_10_20_down_cnt_sqrt",
                "char7": "n_Volty_30_CurLow_pct_gt9",
                "char8": "n_Volty_30_h_gt50_log",
                "char9": "n_Volty_30_h_le50_log",
                "char10": "n_Volty_30_l_log",
            },
            "wgt_coef": {
                "charWgt1": (-0.0605, "char1"),
                "charWgt2": (-0.0634, "char2"),
                "charWgt3": (-0.306, "char3"),
                "charWgt4": (-0.00428, "char4"),
                "charWgt5": (0.0135, "char5"),
                "charWgt6": (0.1741, "char6"),
                "charWgt7": (0.00538, "char7"),
                "charWgt8": (0.4018, "char8"),
                "charWgt9": (1.8973, "char9"),
                "charWgt10": (0.4796, "char10"),
            },
        },
        2: {
            "char_mapping": {
                "char1": "n_KelLowLine_pct_le1p2",
                "char2": "n_MACD_H_26_h_pct_gt1p8_log",
                "char3": "n_P24_low_pct_gt75_cap97",
                "char4": "n_P60_S_rg_p90_cnt_le10_sqrt",
                "char5": "n_R_gt3",
                "char6": "n_RSI_cap65_log",
                "char7": "n_Signal_26_h_pct_gt8_log",
                "char8": "n_SMA_10_l_pct_gt80",
                "char9": "P12_Single_range_p10_cnt",
                "char10": "RSI_14_10TO60_cnt",
            },
            "wgt_coef": {
                "charWgt1": (-0.00228, "char1"),
                "charWgt2": (0.3891, "char2"),
                "charWgt3": (-0.0474, "char3"),
                "charWgt4": (-0.7374, "char4"),
                "charWgt5": (0.0236, "char5"),
                "charWgt6": (-2.445, "char6"),
                "charWgt7": (0.8171, "char7"),
                "charWgt8": (0.0119, "char8"),
                "charWgt9": (0.1936, "char9"),
                "charWgt10": (0.0505, "char10"),
            },
        },

        3: {
            "char_mapping": {
                "char1": "i_KelUp_20_l_dt_1",
                "char2": "i_P60_low",
                "char3": "n_EMAdif_20n10_h_pct_le7_log",
                "char4": "n_KelLowBk_20_cnt_sqrt",
                "char5": "n_KelRg_20_l_pct_gt195_fl240",
                "char6": "n_P12_h_pct_gt113",
                "char7": "n_P60_S_rg_p90_cnt_le3",
                "char8": "n_ROC_12_h_le35",
                "char9": "n_Volty_30_gt27_log",
            },
            "wgt_coef": {
                "charWgt1": (0.5623, "char1"),
                "charWgt2": (0.9306, "char2"),
                "charWgt3": (0.247, "char3"),
                "charWgt4": (0.1477, "char4"),
                "charWgt5": (0.000698, "char5"),
                "charWgt6": (0.00339, "char6"),
                "charWgt7": (-0.466, "char7"),
                "charWgt8": (-0.00772, "char8"),
                "charWgt9": (2.1099, "char9"),
            },
        },
        4: {
            "char_mapping": {
                "char1": "i_trendup_60",
                "char2": "n_CMF_lep95",
                "char3": "n_RSI_le80_cap55",
                "char4": "n_Signal_26_h_pct_gt7_log",
                "char5": "n_SMA_10_h_pct_gt100_log",
                "char6": "n_SMA_10_h_pct_le100",
                "char7": "P12_Single_range_p10_cnt",
                "char8": "P60_Single_range_p90_cnt",
                "char9": "Volty_30_low",
            },
            "wgt_coef": {
                "charWgt1": (-1.0792, "char1"),
                "charWgt2": (0.0427, "char2"),
                "charWgt3": (-0.0838, "char3"),
                "charWgt4": (0.4731, "char4"),
                "charWgt5": (1.2664, "char5"),
                "charWgt6": (-0.0756, "char6"),
                "charWgt7": (0.1497, "char7"),
                "charWgt8": (-0.0903, "char8"),
                "charWgt9": (0.0303, "char9"),
            },
        },
        5: {
            "char_mapping": {
                "char1": "i_P60_S_rg_p10_cnt_0",
                "char2": "n_ATR_14_rg_pct_gt15_fl23_log",
                "char3": "n_CMF_Tgt_P20_h_dt_le19",
                "char4": "n_MACD_26_Up_cnt_le21_sq",
                "char5": "n_ROC_12_gt20",
                "char6": "n_RSI_le72_log",
                "char7": "n_SMA_10_P20_h_dt_gt9",
                "char8": "n_vAVG_Up_cnt_gt2_fl5",
                "char9": "n_Volty_30_gt25",
                "char10": "P12_low_cnt",
                "char11": "P12_Single_range_p90_cnt",
            },
            "wgt_coef": {
                "charWgt1": (-0.5689, "char1"),
                "charWgt2": (-2.918, "char2"),
                "charWgt3": (0.0604, "char3"),
                "charWgt4": (-0.00257, "char4"),
                "charWgt5": (0.00734, "char5"),
                "charWgt6": (-1.1018, "char6"),
                "charWgt7": (-0.1319, "char7"),
                "charWgt8": (0.1088, "char8"),
                "charWgt9": (0.0176, "char9"),
                "charWgt10": (0.1554, "char10"),
                "charWgt11": (0.2244, "char11"),
            },
        },
        6: {
            "char_mapping": {
                "char1": "i_KelLow_pct_gt90",
                "char2": "n_ATR_14_rg_pct_gt16",
                "char3": "n_KelRg_20_l_pct_le40",
                "char4": "n_MACD_H_26_h_pct_gt2_log",
                "char5": "P12_low_cnt",
                "char6": "P12_Single_range_p90_cnt",
            },
            "wgt_coef": {
                "charWgt1": (0.7453, "char1"),
                "charWgt2": (0.1142, "char2"),
                "charWgt3": (-0.0888, "char3"),
                "charWgt4": (0.4746, "char4"),
                "charWgt5": (0.3439, "char5"),
                "charWgt6": (0.2694, "char6"),
            },
        },
        7: {
            "char_mapping": {
                "char1": "P12_Single_range_p90_cnt",
                "char2": "P12_low_cnt",
                "char3": "Volty_30_CurLow_pct",
                "char4": "Volty_30_low",
                "char5": "n_ATR_14_rg_pct_gt22_cap50_log",
                "char6": "n_EMA_20_pct_le87",
                "char7": "n_MACD_26_Up_cnt_le19_sq",
                "char8": "n_MACD_H_26_h_pct_gt2_log",
                "char9": "n_MACD_pct_gt5p5",
                "char10": "n_P12_S_rg_p10_cnt_sqrt",
                "char11": "n_P60_S_rg_p10_cnt_le2",
                "char12": "n_vAVG_Up_cnt_gt4",
            },
            "wgt_coef": {
                "charWgt1": (0.2117, "char1"),
                "charWgt2": (0.2807, "char2"),
                "charWgt3": (0.00835, "char3"),
                "charWgt4": (0.0294, "char4"),
                "charWgt5": (-3.1171, "char5"),
                "charWgt6": (-0.0474, "char6"),
                "charWgt7": (-0.00376, "char7"),
                "charWgt8": (0.3357, "char8"),
                "charWgt9": (0.0814, "char9"),
                "charWgt10": (-1.003, "char10"),
                "charWgt11": (0.3916, "char11"),
                "charWgt12": (0.0701, "char12"),
            },
        },
        8: {
            "char_mapping": {
                "char1": "n_CCI_Up_Tgt_cnt_gt11",
                "char2": "n_EMAdif_20n10_h_pct_gt7_log",
                "char3": "n_P_P12_l_dt_le10",
                "char4": "P12_Single_range_p90_cnt",
                "char5": "ROC_12_Neg15_cnt",
                "char6": "RSI_14_LE30_cnt",
            },
            "wgt_coef": {
                "charWgt1": (0.3862, "char1"),
                "charWgt2": (0.5136, "char2"),
                "charWgt3": (-0.1997, "char3"),
                "charWgt4": (0.2638, "char4"),
                "charWgt5": (0.1298, "char5"),
                "charWgt6": (0.2103, "char6"),
            },
        },
    }


China_char_seg_maps = {
    1: {
        "char_mapping": {
            "char1": "DI_P_CurLow_pct",
            "char2": "n_CCI_low_gtN110",
            "char3": "n_P12_S_rg_p90_cnt_sqrt",
            "char4": "P12_Single_range_p10_cnt",
            "char5": "i_P24_l_pct_gt117",
            "char6": "n_P24_l_pct_60t117",
            "char7": "n_P36_l_pct_le60",
            "char8": "i_S_26_CurLow_pct_100",
            "char9": "n_S_26_CurLow_pct_le50",
            "char10": "n_SMA_20_pct_gt125",
            "char11": "i_Volty_P30_h_dt_gt26",
            "char12": "n_Volty_P30_h_dt_3t26_cap25",
        },
        "wgt_coef": {
            "charWgt1": (0.00966, "char1"),
            "charWgt2": (-0.00678, "char2"),
            "charWgt3": (-0.6011, "char3"),
            "charWgt4": (0.1515, "char4"),
            "charWgt5": (-1.187, "char5"),
            "charWgt6": (-0.0288, "char6"),
            "charWgt7": (0.0384, "char7"),
            "charWgt8": (0.4706, "char8"),
            "charWgt9": (0.0217, "char9"),
            "charWgt10": (0.0235, "char10"),
            "charWgt11": (-1.0414, "char11"),
            "charWgt12": (-0.0466, "char12"),
        },
    },
    2: {
        "char_mapping": {
            "char1": "DI_P_CurLow_pct",
            "char2": "K_14_Up_cnt",
            "char3": "n_DI_N_l_le24_cap19",
            "char4": "n_MACD_H_pct_gtN4P5",
            "char5": "n_MACD_H_pct_leN4P5",
            "char6": "P12_Single_range_p10_cnt",
            "char7": "n_P24_l_pct_gt60_cap105",
            "char8": "n_P36_l_pct_le65",
            "char9": "n_P36_S_rg_p90_cnt_sqrt",
            "char10": "i_S_26_CurLow_pct_le52",
            "char11": "i_Volty_P30_h_dt_gt26",
            "char12": "n_Volty_P30_h_dt_3t26_cap24",
        },
        "wgt_coef": {
            "charWgt1": (0.0108, "char1"),
            "charWgt2": (-0.112, "char2"),
            "charWgt3": (0.0452, "char3"),
            "charWgt4": (0.1393, "char4"),
            "charWgt5": (-0.2142, "char5"),
            "charWgt6": (0.0901, "char6"),
            "charWgt7": (-0.023, "char7"),
            "charWgt8": (0.0441, "char8"),
            "charWgt9": (-0.6833, "char9"),
            "charWgt10": (-0.5702, "char10"),
            "charWgt11": (-1.0789, "char11"),
            "charWgt12": (-0.0444, "char12"),
        },
    },
    3: {
        "char_mapping": {
            "char1": "DI_P_Up_cnt",
            "char2": "n_EMAd_20n10_l_pct_gtN30",
            "char3": "n_MACD_H_26_l_pct_N6P5tNP3",
            "char4": "n_P24_l_pct_le60",
            "char5": "P60_Single_range_p90_cnt",
            "char6": "i_RSI_le38",
            "char7": "i_S_26_CL_p_100",
            "char8": "n_SMA_20_low_pct_85t130",
            "char9": "n_SMA_20_low_pct_gt130",
            "char10": "n_SMA_20_pct_gt145",
            "char11": "n_StochRSI_14_low",
            "char12": "n_Volty_P30_l_dt_le25_fl10",
        },
        "wgt_coef": {
            "charWgt1": (0.1372, "char1"),
            "charWgt2": (-0.0606, "char2"),
            "charWgt3": (0.098, "char3"),
            "charWgt4": (0.0275, "char4"),
            "charWgt5": (-0.1121, "char5"),
            "charWgt6": (-1.0503, "char6"),
            "charWgt7": (0.4892, "char7"),
            "charWgt8": (-0.0195, "char8"),
            "charWgt9": (-0.0327, "char9"),
            "charWgt10": (0.0348, "char10"),
            "charWgt11": (0.015, "char11"),
            "charWgt12": (0.0444, "char12"),
        },
    },
    4: {
        "char_mapping": {
            "char1": "n_CCI_Tgt_P20_h_dt_gt15",
            "char2": "n_EMA_10_l_pct_gt108",
            "char3": "n_MACD_26_h_dt_le7_log",
            "char4": "n_MACD_26_l_pct_gtN33_cap3",
            "char5": "n_P12_h_pct_gt195",
            "char6": "n_P24_l_pct_gt60_cap117",
            "char7": "n_P24_l_pct_le60",
            "char8": "P60_Single_range_p90_cnt",
            "char9": "i_RSI_14_40TO90_cnt_le5",
            "char10": "n_SMA_20_l_p_gt130",
            "char11": "n_StochRSI_14_l",
            "char12": "n_Volty_P30_h_dt_gt2",
        },
        "wgt_coef": {
            "charWgt1": (0.179, "char1"),
            "charWgt2": (0.0135, "char2"),
            "charWgt3": (-0.5329, "char3"),
            "charWgt4": (-0.0469, "char4"),
            "charWgt5": (0.0102, "char5"),
            "charWgt6": (-0.0215, "char6"),
            "charWgt7": (0.042, "char7"),
            "charWgt8": (-0.2018, "char8"),
            "charWgt9": (-1.0307, "char9"),
            "charWgt10": (-0.0226, "char10"),
            "charWgt11": (0.0178, "char11"),
            "charWgt12": (-0.0265, "char12"),
        },
    },
    5: {
        "char_mapping": {
            "char1": "i_ROC_12_gt190",
            "char2": "n_CCI_l_gtN130",
            "char3": "n_KelRg_20_l_pct_log",
            "char4": "i_MACD_H_26_pos_cnt_le14",
            "char5": "n_MACD_MH_sDn_cnt_le12_cap9",
            "char6": "P12_Single_range_p90_cnt",
            "char7": "n_P24_S_rg_p10_cnt_gt1_sq",
            "char8": "n_P36_S_rg_p10_cnt_le8_sqrt",
            "char9": "n_RSI_14_h_gt60",
            "char10": "n_RSI_P14_h_dt_le7_fl3",
            "char11": "n_S_26_pos_cnt_gt11",
        },
        "wgt_coef": {
            "charWgt1": (0.7284, "char1"),
            "charWgt2": (0.00764, "char2"),
            "charWgt3": (-0.712, "char3"),
            "charWgt4": (0.5248, "char4"),
            "charWgt5": (-0.0801, "char5"),
            "charWgt6": (0.2025, "char6"),
            "charWgt7": (-0.0311, "char7"),
            "charWgt8": (0.3472, "char8"),
            "charWgt9": (0.0356, "char9"),
            "charWgt10": (0.3284, "char10"),
            "charWgt11": (-0.1045, "char11"),
        },
    },
    6: {
        "char_mapping": {
            "char1": "n_KelUpBk_20_cnt_gt1_log",
            "char2": "P12_low_pct",
            "char3": "n_P24_S_rg_p90_cnt_sqrt",
            "char4": "n_RSI_P14_h_dt_le8",
            "char5": "n_S_26_h_pct_le15_flN10",
            "char6": "n_S_26_pos_cnt_gt11",
            "char7": "n_SMA_20_pct_cap125",
            "char8": "n_SMAd_20n10_l_pct_le1_flN20",
        },
        "wgt_coef": {
            "charWgt1": (0.6847, "char1"),
            "charWgt2": (-0.0241, "char2"),
            "charWgt3": (0.38, "char3"),
            "charWgt4": (0.4033, "char4"),
            "charWgt5": (0.1752, "char5"),
            "charWgt6": (-0.1546, "char6"),
            "charWgt7": (-0.0314, "char7"),
            "charWgt8": (0.0883, "char8"),
        },
    },
    7: {
        "char_mapping": {
            "char1": "i_EMA_10_pct_le100",
            "char2": "n_EMA_10_l_pct_le95",
            "char3": "n_KelRg_20_l_pct_log",
            "char4": "n_MACD_H_26_l_pct_leN2_flN10",
            "char5": "n_MACD_H_pct_N10t0",
            "char6": "P24_Single_range_p90_cnt",
            "char7": "i_RSI_P14_h_dt_le3",
            "char8": "n_S_26_pos_cnt_gt15",
            "char9": "n_S_26_pos_cnt_le15_sqrt",
            "char10": "n_Volty_30_CurLow_pct",
        },
        "wgt_coef": {
            "charWgt1": (-0.8181, "char1"),
            "charWgt2": (-0.0345, "char2"),
            "charWgt3": (-0.6479, "char3"),
            "charWgt4": (0.0739, "char4"),
            "charWgt5": (-0.1905, "char5"),
            "charWgt6": (0.122, "char6"),
            "charWgt7": (-0.9758, "char7"),
            "charWgt8": (-0.1112, "char8"),
            "charWgt9": (0.5344, "char9"),
            "charWgt10": (0.0119, "char10"),
        },
    },
    8: {
        "char_mapping": {
            "char1": "KelRange_20_Up_cnt",
            "char2": "MACD_H_26_low_pct",
            "char3": "P24_Single_range_p90_cnt",
            "char4": "n_RSI_P14_h_dt_le12",
            "char5": "n_S_26_pos_cnt_gt13",
            "char6": "n_Volty_30_gt38",
            "char7": "n_Volty_30_le38_cap33",
        },
        "wgt_coef": {
            "charWgt1": (0.2457, "char1"),
            "charWgt2": (0.2999, "char2"),
            "charWgt3": (0.2919, "char3"),
            "charWgt4": (0.3199, "char4"),
            "charWgt5": (-0.076, "char5"),
            "charWgt6": (0.048, "char6"),
            "charWgt7": (-0.1868, "char7"),
        },
    },
}

#---------------------------------------char_maps------------------------------------


#---------------------------------------keepvar_dict------------------------------------

# 每个模型特定的target保留列 (keepvar_1 到 keepvar_8)
TSX_keepvar_dict = {
    1: ['D_14_LE20_cnt', 'KelRange_20_low_pct', 'P24_high_pct', 'P24_low_pct', 'P24_Single_range_p10_cnt', 'P24_Single_range_p90_cnt', 'P60_Single_range_p90_cnt', 'SMA_10_pct', 'RSI', 'CMF_Dn_Tgt_cnt', 'vAVG_Chg_10_cnt', 'vAVG_Chg_low', 'n_D_14_LE20_cnt_gt4_sq', 'n_KelRg_20_l_pct_gt150', 'n_P24_h_pct_gt123_log', 'n_P24_l_pct_le100_fl36_cap80', 'n_P24_S_rg_p10_cnt_fl1', 'n_P24_S_rg_p90_cnt_le4_sqrt', 'n_P60_S_rg_p90_cnt_le16_log', 'n_SMA_10_pct_gt100', 'SMA_10_Up_cnt', 'n_RSI_gt67', 'n_CMF_Dn_Tgt_cnt_le1', 'n_CMF_Dn_Tgt_cnt_gt1', 'n_vAVG_Chg_10_cnt', 'n_vAVG_Chg_low'],
    2: ['EMAdiff_20n10_pct', 'KelRange_20_low_pct', 'MACD_MACDH_sameUp_cnt', 'P36_low_pct', 'P60_Single_range_p90_cnt', 'Volty_30_low', 'n_EMAd_20n10_pct_le6p3', 'n_EMAd_20n10_pct_gt6p3_log', 'n_KelRg_20_l_pct_gt300', 'n_MACD_MH_sUp_cnt_le17', 'n_P36_l_pct_le70_sq', 'i_P60_S_rg_p90_cnt_gt7', 'n_P60_S_rg_p90_cnt_le4', 'n_Volty_30_l_gt13p5_log'],
    3: ['AroonDn_high', 'EMA_20_high_pct', 'MACD_H_pct', 'MACD_pct', 'P24_Single_range_p10_cnt', 'P60_Single_range_p90_cnt', 'SMA_10_high_pct', 'Volty_30', 'SMA_10_Up_cnt', 'n_AroonDn_h_le60_sq', 'n_EMA_20_h_pct_gt90_log', 'n_MACD_H_pct_leP55', 'n_MACD_pct_gt9P5', 'n_P24_S_rg_p10_cnt_gt0', 'n_P60_S_rg_p90_cnt_le16_sqrt', 'n_SMA_10_h_pct_le95', 'n_Volty_30_log', 'n_SMA_10_Up_cnt_sqrt'],
    4: ['EMAdiff_20n10_pct', 'P24_Single_range_p10_cnt', 'Volty_30_low', 'MACD_H_pct', 'n_EMAd_20n10_pct_le3P7', 'i_P24_S_rg_p10_cnt_0', 'n_P24_S_rg_p10_cnt_gt0', 'n_Volty_30_l_gt10_fl20_log', 'P60_Single_range_p90_cnt', 'ROC_12_low', 'n_MACD_H_pct_leP25'],
    5: ['KelLowLine_20_CurLow_pct', 'KelRange_20_low_pct', 'MACD_H_26_Up_cnt', 'MACD_H_pct', 'SMA_10_pct', 'Volty_30_low', 'vAVG_Up_cnt', 'n_KelL_20_CL_pct_le75_cap45_sqrt', 'i_KelRg_20_l_pct_le50', 'n_KelRg_20_l_pct_gt50', 'n_MACDH_26Up_cnt_gt14', 'i_MACD_H_pct_leN7', 'n_MACD_H_pct_N7tP55', 'i_SMA_10_pct_le88', 'n_Volty_30_l_cap45', 'P24_Single_range_p90_cnt', 'i_vAVG_Up_cnt', 'n_vAVG_Up_cnt_sqrt'],
    6: ['EMA_5_10_20_down_cnt', 'KelLowLine_20_high_pct', 'KelUpLine_20_high_pct', 'P60_Single_range_p90_cnt', 'SMA_10_high_pct', 'CMF_Up_Tgt_cnt', 'vAVG_Up_cnt', 'i_EMA_5_10_20_dn_cnt_gt13', 'n_KelL_20_h_pct_le135', 'n_KelUp_20_h_pct_gt160_log', 'n_P60_S_rg_p90_cnt_gt3', 'n_SMA_10_h_pct_gt86_cap130', 'Volty_30_low', 'i_CMF_Up_Tgt_cnt', 'n_vAVG_Up_cnt'],
    7: ['ATR_P14_high_date', 'KDdif_14_high_date', 'KelLowLine_20_high_pct', 'MACD_26_low_date', 'Volty_30_low', 'n_ATR_P14_h_dt_gt9_fl12', 'n_KDd_14_h_dt_fl7_cap13_log', 'n_KelL_20_h_pct_le135_flN25', 'n_MACD_26_l_dt_cap11', 'n_Volty_30_l_log', 'P24_Single_range_p90_cnt'],
    8: ['vAVG_Up_cnt', 'P36_low_pct', 'RSI', 'i_vAVG_Up_cnt', 'n_vAVG_Up_cnt']
}

SnP_keepvar_dict = {
    1: ['KelRange_20_CurLow_pct', 'P60_Single_range_p90_cnt', 'RSI_14_40TO90_cnt', 'SMA_10_pct', 'SMA_5_10_20_down_cnt', 'Volty_30_CurLow_pct', 'Volty_30_high', 'Volty_30_low', 'KelRg_20_CurLow_pct_sqrt', 'n_P60_S_rg_p90_cnt_le3', 'n_P60_S_rg_p90_cnt_gt3', 'n_RSI_14_40TO90_cnt_sq', 'n_SMA_10_pct_gt95', 'n_SMA_5_10_20_down_cnt_sqrt', 'n_Volty_30_CurLow_pct_gt9', 'n_Volty_30_h_le50_log', 'n_Volty_30_h_gt50_log', 'n_Volty_30_l_log'],
    2: ['KelLowLine_pct', 'MACD_H_26_high_pct', 'P24_low_pct', 'P60_Single_range_p90_cnt', 'Signal_26_high_pct', 'SMA_10_low_pct', 'R', 'RSI', 'n_KelLowLine_pct_le1p2', 'n_MACD_H_26_h_pct_gt1p8_log', 'P12_Single_range_p10_cnt', 'n_P24_low_pct_gt75_cap97', 'n_P60_S_rg_p90_cnt_le10_sqrt', 'n_Signal_26_h_pct_gt8_log', 'n_SMA_10_l_pct_gt80', 'n_R_gt3', 'n_RSI_cap65_log', 'RSI_14_10TO60_cnt'],
    3: ['EMAdif_20n10_high_pct', 'KelLowLineBreak_20_cnt', 'KelRange_20_low_pct', 'KelUpLine_20_low_date', 'P12_high_pct', 'P60_Single_range_p90_cnt', 'ROC_12_high', 'Volty_30', 'n_EMAdif_20n10_h_pct_le7_log', 'i_P60_low', 'n_KelLowBk_20_cnt_sqrt', 'n_KelRg_20_l_pct_gt195_fl240', 'i_KelUp_20_l_dt_1', 'n_P12_h_pct_gt113', 'n_P60_S_rg_p90_cnt_le3', 'n_ROC_12_h_le35', 'n_Volty_30_gt27_log'],
    4: ['RSI', 'Signal_26_high_pct', 'SMA_10_high_pct', 'CMF', 'i_trendup_60', 'P12_Single_range_p10_cnt', 'P60_Single_range_p90_cnt', 'n_RSI_le80_cap55', 'n_Signal_26_h_pct_gt7_log', 'n_SMA_10_h_pct_le100', 'n_SMA_10_h_pct_gt100_log', 'Volty_30_low', 'n_CMF_lep95'],
    5: ['ATR_14_range_pct', 'ROC_12', 'RSI', 'SMA_10_P20_high_date', 'MACD_26_Up_cnt', 'P60_Single_range_p10_cnt', 'Volty_30', 'vAVG_Up_cnt', 'CMF_Tgt_P20_high_date', 'n_ATR_14_rg_pct_gt15_fl23_log', 'P12_low_cnt', 'P12_Single_range_p90_cnt', 'n_ROC_12_gt20', 'n_RSI_le72_log', 'n_SMA_10_P20_h_dt_gt9', 'n_MACD_26_Up_cnt_le21_sq', 'i_P60_S_rg_p10_cnt_0', 'n_Volty_30_gt25', 'n_vAVG_Up_cnt_gt2_fl5', 'n_CMF_Tgt_P20_h_dt_le19'],
    6: ['ATR_14_range_pct', 'KelLowLine_pct', 'KelRange_20_low_pct', 'MACD_H_26_high_pct', 'n_ATR_14_rg_pct_gt16', 'i_KelLow_pct_gt90', 'n_KelRg_20_l_pct_le40', 'n_MACD_H_26_h_pct_gt2_log', 'P12_low_cnt', 'P12_Single_range_p90_cnt'],
    7: ['ATR_14_range_pct', 'MACD_26_Up_cnt', 'MACD_H_26_high_pct', 'MACD_pct', 'P12_Single_range_p10_cnt', 'P60_Single_range_p10_cnt', 'EMA_20_pct', 'vAVG_Up_cnt', 'n_ATR_14_rg_pct_gt22_cap50_log', 'n_MACD_26_Up_cnt_le19_sq', 'n_MACD_H_26_h_pct_gt2_log', 'n_MACD_pct_gt5p5', 'P12_low_cnt', 'n_P12_S_rg_p10_cnt_sqrt', 'P12_Single_range_p90_cnt', 'n_P60_S_rg_p10_cnt_le2', 'n_EMA_20_pct_le87', 'Volty_30_CurLow_pct', 'Volty_30_low', 'n_vAVG_Up_cnt_gt4'],
    8: ['CCI_Up_Tgt_cnt', 'EMAdif_20n10_high_pct', 'P_P12_low_date', 'n_CCI_Up_Tgt_cnt_gt11', 'n_EMAdif_20n10_h_pct_gt7_log', 'P12_Single_range_p90_cnt', 'RSI_14_LE30_cnt', 'n_P_P12_l_dt_le10', 'ROC_12_Neg15_cnt']
}

China_keepvar_dict = {
    1: ["CCI_low", "P12_Single_range_p90_cnt", "P24_low_pct", "P36_low_pct", "SMA_20_pct", "Signal_26_CurLow_pct", "Volty_P30_high_date", "n_CCI_low_gtN110", "n_P12_S_rg_p90_cnt_sqrt", "i_P24_l_pct_gt117", "n_P24_l_pct_60t117", "n_P36_l_pct_le60", "n_SMA_20_pct_gt125", "i_S_26_CurLow_pct_100", "n_S_26_CurLow_pct_le50", "i_Volty_P30_h_dt_gt26", "n_Volty_P30_h_dt_3t26_cap25", "DI_P_CurLow_pct", "P12_Single_range_p10_cnt"],
    2: ["DI_N_low", "MACD_H_pct", "P24_low_pct", "P36_Single_range_p90_cnt", "P36_low_pct", "Signal_26_CurLow_pct", "Volty_P30_high_date", "n_DI_N_l_le24_cap19", "n_MACD_H_pct_leN4P5", "n_MACD_H_pct_gtN4P5", "n_P24_l_pct_gt60_cap105", "n_P36_S_rg_p90_cnt_sqrt", "n_P36_l_pct_le65", "i_S_26_CurLow_pct_le52", "i_Volty_P30_h_dt_gt26", "n_Volty_P30_h_dt_3t26_cap24", "DI_P_CurLow_pct", "K_14_Up_cnt", "P12_Single_range_p10_cnt"],
    3: ["EMAdif_20n10_low_pct", "MACD_H_26_low_pct", "P24_low_pct", "RSI", "SMA_20_low_pct", "SMA_20_pct", "Signal_26_CurLow_pct", "Volty_P30_low_date", "StochRSI_14_low", "n_EMAd_20n10_l_pct_gtN30", "n_MACD_H_26_l_pct_N6P5tNP3", "n_P24_l_pct_le60", "i_RSI_le38", "n_SMA_20_low_pct_85t130", "n_SMA_20_low_pct_gt130", "n_SMA_20_pct_gt145", "i_S_26_CL_p_100", "n_Volty_P30_l_dt_le25_fl10", "n_StochRSI_14_low", "DI_P_Up_cnt", "P60_Single_range_p90_cnt"],
    4: ["CCI_Tgt_P20_high_date", "EMA_10_low_pct", "MACD_26_high_date", "MACD_26_low_pct", "P12_high_pct", "P24_low_pct", "RSI_14_40TO90_cnt", "SMA_20_low_pct", "Volty_P30_high_date", "StochRSI_14_low", "n_CCI_Tgt_P20_h_dt_gt15", "n_EMA_10_l_pct_gt108", "n_MACD_26_h_dt_le7_log", "n_MACD_26_l_pct_gtN33_cap3", "n_P12_h_pct_gt195", "n_P24_l_pct_le60", "n_P24_l_pct_gt60_cap117", "i_RSI_14_40TO90_cnt_le5", "n_SMA_20_l_p_gt130", "n_Volty_P30_h_dt_gt2", "P60_Single_range_p90_cnt", "n_StochRSI_14_l"],
    5: ["CCI_low", "KelRange_20_low_pct", "MACD_H_26_pos_cnt", "MACD_MACDH_sameDn_cnt", "P24_Single_range_p10_cnt", "P36_Single_range_p10_cnt", "ROC_12", "RSI_14_high", "RSI_P14_high_date", "Signal_26_pos_cnt", "n_CCI_l_gtN130", "n_KelRg_20_l_pct_log", "i_MACD_H_26_pos_cnt_le14", "n_MACD_MH_sDn_cnt_le12_cap9", "n_P24_S_rg_p10_cnt_gt1_sq", "n_P36_S_rg_p10_cnt_le8_sqrt", "i_ROC_12_gt190", "n_RSI_14_h_gt60", "n_RSI_P14_h_dt_le7_fl3", "n_S_26_pos_cnt_gt11", "P12_Single_range_p90_cnt"],
    6: ["KelUpLineBreak_20_cnt", "P24_Single_range_p90_cnt", "RSI_P14_high_date", "SMA_20_pct", "SMAdif_20n10_low_pct", "Signal_26_high_pct", "Signal_26_pos_cnt", "n_KelUpBk_20_cnt_gt1_log", "n_P24_S_rg_p90_cnt_sqrt", "n_RSI_P14_h_dt_le8", "n_SMA_20_pct_cap125", "n_SMAd_20n10_l_pct_le1_flN20", "n_S_26_h_pct_le15_flN10", "n_S_26_pos_cnt_gt11", "P12_low_pct"],
    7: ["EMA_10_low_pct", "EMA_10_pct", "KelRange_20_low_pct", "MACD_H_pct", "MACD_H_26_low_pct", "RSI_P14_high_date", "Signal_26_pos_cnt", "Volty_30_CurLow_pct", "n_EMA_10_l_pct_le95", "i_EMA_10_pct_le100", "n_KelRg_20_l_pct_log", "n_MACD_H_pct_N10t0", "n_MACD_H_26_l_pct_leN2_flN10", "i_RSI_P14_h_dt_le3", "n_S_26_pos_cnt_le15_sqrt", "n_S_26_pos_cnt_gt15", "P24_Single_range_p90_cnt", "n_Volty_30_CurLow_pct"],
    8: ["RSI_P14_high_date", "Signal_26_pos_cnt", "Volty_30", "n_RSI_P14_h_dt_le12", "n_S_26_pos_cnt_gt13", "n_Volty_30_le38_cap33", "n_Volty_30_gt38", "KelRange_20_Up_cnt", "MACD_H_26_low_pct", "P24_Single_range_p90_cnt"]
}

#---------------------------------------keepvar_dict------------------------------------



#---------------------------------------varList_dict------------------------------------

# transformation输出的列表 (varList_1 到 varList_8)
TSX_varList_dict = {
    1: ['n_D_14_LE20_cnt_gt4_sq', 'n_KelRg_20_l_pct_gt150', 'n_P24_h_pct_gt123_log', 'n_P24_l_pct_le100_fl36_cap80', 'n_P24_S_rg_p10_cnt_fl1', 'n_P24_S_rg_p90_cnt_le4_sqrt', 'n_P60_S_rg_p90_cnt_le16_log', 'n_SMA_10_pct_gt100', 'SMA_10_Up_cnt', 'n_RSI_gt67', 'n_CMF_Dn_Tgt_cnt_le1', 'n_CMF_Dn_Tgt_cnt_gt1', 'n_vAVG_Chg_10_cnt', 'n_vAVG_Chg_low'],
    2: ['n_EMAd_20n10_pct_le6p3', 'n_EMAd_20n10_pct_gt6p3_log', 'n_KelRg_20_l_pct_gt300', 'n_MACD_MH_sUp_cnt_le17', 'n_P36_l_pct_le70_sq', 'i_P60_S_rg_p90_cnt_gt7', 'n_P60_S_rg_p90_cnt_le4', 'n_Volty_30_l_gt13p5_log'],
    3: ['n_AroonDn_h_le60_sq', 'n_EMA_20_h_pct_gt90_log', 'n_MACD_H_pct_leP55', 'n_MACD_pct_gt9P5', 'n_P24_S_rg_p10_cnt_gt0', 'n_P60_S_rg_p90_cnt_le16_sqrt', 'n_SMA_10_h_pct_le95', 'n_Volty_30_log', 'n_SMA_10_Up_cnt_sqrt'],
    4: ['n_EMAd_20n10_pct_le3P7', 'i_P24_S_rg_p10_cnt_0', 'n_P24_S_rg_p10_cnt_gt0', 'n_Volty_30_l_gt10_fl20_log', 'P60_Single_range_p90_cnt', 'ROC_12_low', 'n_MACD_H_pct_leP25'],
    5: ['n_KelL_20_CL_pct_le75_cap45_sqrt', 'i_KelRg_20_l_pct_le50', 'n_KelRg_20_l_pct_gt50', 'n_MACDH_26Up_cnt_gt14', 'i_MACD_H_pct_leN7', 'n_MACD_H_pct_N7tP55', 'i_SMA_10_pct_le88', 'n_Volty_30_l_cap45', 'P24_Single_range_p90_cnt', 'i_vAVG_Up_cnt', 'n_vAVG_Up_cnt_sqrt'],
    6: ['i_EMA_5_10_20_dn_cnt_gt13', 'n_KelL_20_h_pct_le135', 'n_KelUp_20_h_pct_gt160_log', 'n_P60_S_rg_p90_cnt_gt3', 'n_SMA_10_h_pct_gt86_cap130', 'Volty_30_low', 'i_CMF_Up_Tgt_cnt', 'n_vAVG_Up_cnt'],
    7: ['n_ATR_P14_h_dt_gt9_fl12', 'n_KDd_14_h_dt_fl7_cap13_log', 'n_KelL_20_h_pct_le135_flN25', 'n_MACD_26_l_dt_cap11', 'n_Volty_30_l_log', 'P24_Single_range_p90_cnt'],
    8: ['P36_low_pct', 'RSI', 'i_vAVG_Up_cnt', 'n_vAVG_Up_cnt']
}

SnP_varList_dict = {
    1: ['KelRg_20_CurLow_pct_sqrt', 'n_P60_S_rg_p90_cnt_le3', 'n_P60_S_rg_p90_cnt_gt3', 'n_RSI_14_40TO90_cnt_sq', 'n_SMA_10_pct_gt95', 'n_SMA_5_10_20_down_cnt_sqrt', 'n_Volty_30_CurLow_pct_gt9', 'n_Volty_30_h_le50_log', 'n_Volty_30_h_gt50_log', 'n_Volty_30_l_log'],
    2: ['n_KelLowLine_pct_le1p2', 'n_MACD_H_26_high_pct_gt1p8_log', 'P12_Single_range_p10_cnt', 'n_P24_low_pct_gt75_cap97', 'n_P60_S_rg_p90_cnt_le10_sqrt', 'n_Signal_26_h_pct_gt8_log', 'n_SMA_10_l_pct_gt80', 'n_R_gt3', 'n_RSI_cap65_log', 'RSI_14_10TO60_cnt'],
    3: ['n_EMAdif_20n10_h_pct_le7_log', 'i_P60_low', 'n_KelLowBk_20_cnt_sqrt', 'n_KelRg_20_l_pct_gt195_fl240', 'i_KelUp_20_l_dt_1', 'n_P12_h_pct_gt113', 'n_P60_S_rg_p90_cnt_le3', 'n_ROC_12_h_le35', 'n_Volty_30_gt27_log'],
    4: ['i_trendup_60', 'P12_Single_range_p10_cnt', 'P60_Single_range_p90_cnt', 'n_RSI_le80_cap55', 'n_Signal_26_h_pct_gt7_log', 'n_SMA_10_h_pct_le100', 'n_SMA_10_h_pct_gt100_log', 'Volty_30_low', 'n_CMF_lep95'],
    5: ['n_ATR_14_rg_pct_gt15_fl23_log', 'P12_low_cnt', 'P12_Single_range_p90_cnt', 'n_ROC_12_gt20', 'n_RSI_le72_log', 'n_SMA_10_P20_h_dt_gt9', 'n_MACD_26_Up_cnt_le21_sq', 'i_P60_S_rg_p10_cnt_0', 'n_Volty_30_gt25', 'n_vAVG_Up_cnt_gt2_fl5', 'n_CMF_Tgt_P20_h_dt_le19'],
    6: ['n_ATR_14_rg_pct_gt16', 'i_KelLow_pct_gt90', 'n_KelRg_20_l_pct_le40', 'n_MACD_H_26_h_pct_gt2_log', 'P12_low_cnt', 'P12_Single_range_p90_cnt'],
    7: ['n_ATR_14_rg_pct_gt22_cap50_log', 'n_MACD_26_Up_cnt_le19_sq', 'n_MACD_H_26_h_pct_gt2_log', 'n_MACD_pct_gt5p5', 'P12_low_cnt', 'n_P12_S_rg_p10_cnt_sqrt', 'P12_Single_range_p90_cnt', 'n_P60_S_rg_p10_cnt_le2', 'n_EMA_20_pct_le87', 'Volty_30_CurLow_pct', 'Volty_30_low', 'n_vAVG_Up_cnt_gt4'],
    8: ['n_CCI_Up_Tgt_cnt_gt11', 'n_EMAdif_20n10_h_pct_gt7_log', 'P12_Single_range_p90_cnt', 'RSI_14_LE30_cnt', 'n_P_P12_l_dt_le10', 'ROC_12_Neg15_cnt']
}

China_varList_dict = {
    1: ["n_CCI_low_gtN110", "n_P12_S_rg_p90_cnt_sqrt", "i_P24_l_pct_gt117", "n_P24_l_pct_60t117", "n_P36_l_pct_le60", "n_SMA_20_pct_gt125", "i_S_26_CurLow_pct_100", "n_S_26_CurLow_pct_le50", "i_Volty_P30_h_dt_gt26", "n_Volty_P30_h_dt_3t26_cap25", "DI_P_CurLow_pct", "P12_Single_range_p10_cnt"],
    2: ["n_DI_N_l_le24_cap19", "n_MACD_H_pct_leN4P5", "n_MACD_H_pct_gtN4P5", "n_P24_l_pct_gt60_cap105", "n_P36_S_rg_p90_cnt_sqrt", "n_P36_l_pct_le65", "i_S_26_CurLow_pct_le52", "i_Volty_P30_h_dt_gt26", "n_Volty_P30_h_dt_3t26_cap24", "DI_P_CurLow_pct", "K_14_Up_cnt", "P12_Single_range_p10_cnt"],
    3: ["n_EMAd_20n10_l_pct_gtN30", "n_MACD_H_26_l_pct_N6P5tNP3", "n_P24_l_pct_le60", "i_RSI_le38", "n_SMA_20_low_pct_85t130", "n_SMA_20_low_pct_gt130", "n_SMA_20_pct_gt145", "i_S_26_CL_p_100", "n_Volty_P30_l_dt_le25_fl10", "n_StochRSI_14_low", "DI_P_Up_cnt", "P60_Single_range_p90_cnt"],
    4: ["n_CCI_Tgt_P20_h_dt_gt15", "n_EMA_10_l_pct_gt108", "n_MACD_26_h_dt_le7_log", "n_MACD_26_l_pct_gtN33_cap3", "n_P12_h_pct_gt195", "n_P24_l_pct_le60", "n_P24_l_pct_gt60_cap117", "i_RSI_14_40TO90_cnt_le5", "n_SMA_20_l_p_gt130", "n_Volty_P30_h_dt_gt2", "P60_Single_range_p90_cnt", "n_StochRSI_14_l"],
    5: ["n_CCI_l_gtN130", "n_KelRg_20_l_pct_log", "i_MACD_H_26_pos_cnt_le14", "n_MACD_MH_sDn_cnt_le12_cap9", "n_P24_S_rg_p10_cnt_gt1_sq", "n_P36_S_rg_p10_cnt_le8_sqrt", "i_ROC_12_gt190", "n_RSI_14_h_gt60", "n_RSI_P14_h_dt_le7_fl3", "n_S_26_pos_cnt_gt11", "P12_Single_range_p90_cnt"],
    6: ["n_KelUpBk_20_cnt_gt1_log", "n_P24_S_rg_p90_cnt_sqrt", "n_RSI_P14_h_dt_le8", "n_SMA_20_pct_cap125", "n_SMAd_20n10_l_pct_le1_flN20", "n_S_26_h_pct_le15_flN10", "n_S_26_pos_cnt_gt11", "P12_low_pct"]
}

#---------------------------------------varList_dict------------------------------------




#---------------------------------------PORTFOLIO_LIST------------------------------------

TSX_PORTFOLIO_LIST = [
        'ABX.TO', 'CVE.TO', 'CWB.TO', 'ECA.TO',
        'ENB.TO', 'PKI.TO', 'SU.TO', 'TD.TO'
    ]
SnP_PORTFOLIO_LIST = ['BABA', 'BAC', 'RIO', 'TEVA', 'VALE']

China_PORTFOLIO_LIST = ["600000.SS", "600016.SS", "600036.SS", "601009.SS", "601166.SS", "601318.SS", "600859.SS",
                        "600398.SS", "600123.SS", "600028.SS", "600380.SS", "600708.SS", "600750.SS", "601668.SS"]

#---------------------------------------PORTFOLIO_LIST------------------------------------



#---------------------------------------BENCHMARKS------------------------------------

TSX_BENCHMARKS = [0.0375, 0.0077, 0.0122, 0.0022, 0.0103, 0.0007, 0.0033, 0.0003]
SnP_BENCHMARKS = [0.1552, 0.0302, 0.0486, 0.0063, 0.0297, 0.0073, 0.0115, 0.0022]
China_BENCHMARKS = [0.3492, 0.1804, 0.1930, 0.0659, 0.0784, 0.0140, 0.0285, 0.0019]

#---------------------------------------BENCHMARKS------------------------------------



#---------------------------------------NO_OF_SYMBOL & TIME------------------------------------

TSX_NO_OF_SYMBOL_202606 = 222
TSX_NO_OF_TIME_202606 = 556
SnP_NO_OF_SYMBOL_202606 = 1023
SnP_NO_OF_TIME_202606 = 677
SnP_NO_OF_SYMBOL_202407 = 1109
SnP_NO_OF_TIME_202407 = 654
TSX_NO_OF_SYMBOL_202407 = 247
TSX_NO_OF_TIME_202407 = 533
China_NO_OF_SYMBOL_202407 = 1482
China_NO_OF_TIME_202407 = 404
China_NO_OF_SYMBOL_202407 = 1482
China_NO_OF_TIME_202407 = 404
China_NO_OF_SYMBOL_202606 = 1442
China_NO_OF_TIME_202606 = 427
China_NO_OF_SYMBOL_202606 = 1442
China_NO_OF_TIME_202606 = 427
China_NO_OF_SYMBOL_202606 = 1442
China_NO_OF_TIME_202606 = 427
TSX_NO_OF_SYMBOL_202606 = 222
TSX_NO_OF_TIME_202606 = 556
SnP_NO_OF_SYMBOL_202606 = 1023
SnP_NO_OF_TIME_202606 = 677
SnP_NO_OF_SYMBOL_202609 = 1007
SnP_NO_OF_TIME_202609 = 680
China_NO_OF_SYMBOL_202609 = 1436
China_NO_OF_TIME_202609 = 430
China_NO_OF_SYMBOL_202611 = 1433
China_NO_OF_TIME_202611 = 432
TSX_NO_OF_SYMBOL_202611 = 216
TSX_NO_OF_TIME_202611 = 561
SnP_NO_OF_SYMBOL_202611 = 1007
SnP_NO_OF_TIME_202611 = 682
