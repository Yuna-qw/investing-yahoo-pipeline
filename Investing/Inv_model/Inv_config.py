from pathlib import Path
import json
import numpy as np

INVESTING_ROOT = Path(__file__).resolve().parents[1]
with (INVESTING_ROOT / "pipeline_config.json").open("r", encoding="utf-8") as _f:
    _settings = json.load(_f)
EndDate = str(_settings.get("end_date", "202611"))
OUTPUT_DIR = Path(__file__).resolve().parent / "raw_data" / f"investing.{EndDate}"

PATH_TXT = str(INVESTING_ROOT / "Inv_model" / "ScoreFormula" / "Investing")
TMP_PATH = INVESTING_ROOT / "tmp"

CATEGORY = 'Inv'



#---------------------------------------transformation------------------------------------

def Inv_transformation_1(df):
  df["i_P60_rg_p90_cnt_0"] = (df["P60_Single_range_p90_cnt"] == 0).astype(int)
  df["n_P60_rg_p90_cnt_ge0_fl2"] = (df["P60_Single_range_p90_cnt"] > 0) * (
      df["P60_Single_range_p90_cnt"].clip(lower=2) - 2
  )

  df["P12_low_pct_fl65_cap99"] = df["P12_low_pct"].clip(lower=65, upper=99)

  df["i_EMA_10_pct_le99p99"] = (df["EMA_10_pct"] <= 99.99).astype(int)
  df["i_EMA_10_pct_99p99_100p5"] = (
      (df["EMA_10_pct"] > 99.99) & (df["EMA_10_pct"] <= 100.5)
  ).astype(int)
  df["n_EMA_10_pct_le99p99"] = (df["EMA_10_pct"] <= 99.99) * (
      df["EMA_10_pct"] - 99.99
  )
  df["n_EMA_10_pct_gt100p5"] = (df["EMA_10_pct"] > 100.5) * (
      df["EMA_10_pct"] - 100.5
  )
  df["n_KelL_20_low_pct_le101p5"] = (df["KelLowLine_20_low_pct"] <= 101.5) * (
      df["KelLowLine_20_low_pct"] - 101.5
  )
  df["n_ROC_12_high_lep3"] = (df["ROC_12_high"] <= 0.3) * (
      df["ROC_12_high"] - 0.3
  )
  df["n_ROC_12_high_gtp3_sqrt"] = (df["ROC_12_high"] > 0.3) * np.sqrt(
      (df["ROC_12_high"] - 0.3).clip(lower=0)
  )

  return df


def Inv_transformation_2(df):
  df["n_EMA_20_low_pct_le100"] = (df["EMA_20_low_pct"] <= 100) * (
      df["EMA_20_low_pct"] - 100
  )
  df["n_EMA_20_low_pct_gt100"] = (df["EMA_20_low_pct"] > 100) * (
      df["EMA_20_low_pct"] - 100
  )

  df["n_K_14_low_date_gt5"] = (df["K_14_low_date"] > 5) * (
      df["K_14_low_date"] - 5
  )

  df["i_KelL_20_Dn_cnt_le5"] = (df["KelLowLine_20_Dn_cnt"] <= 5).astype(int)
  df["n_KelUpLineBk_20_cnt_gt11_cap19"] = (
      df["KelUpLineBreak_20_cnt"] > 11
  ) * (df["KelUpLineBreak_20_cnt"].clip(upper=19) - 11)

  df["n_KelUp_20_l_pct_le100"] = (df["KelUpLine_20_low_pct"] <= 100) * (
      df["KelUpLine_20_low_pct"] - 100
  )
  df["n_KelUp_20_l_pct_gt100_fl103"] = (df["KelUpLine_20_low_pct"] > 100) * (
      df["KelUpLine_20_low_pct"].clip(lower=103) - 103
  )

  df["i_P60_S_rg_p90_cnt_gt18"] = (
      df["P60_Single_range_p90_cnt"] > 18
  ).astype(int)
  df["n_P60_S_rg_p90_cnt_le18_fl2"] = (
      df["P60_Single_range_p90_cnt"] <= 18
  ) * (df["P60_Single_range_p90_cnt"] - 18)

  return df


def Inv_transformation_3(df):
    df["i_P60_S_rg_p90_cnt_0"] = (df["P60_Single_range_p90_cnt"] == 0).astype(int)
    df["n_P60_S_rg_p90_cnt_gt0_c18_sqrt"] = (
        df["P60_Single_range_p90_cnt"] > 0
    ) * np.sqrt(df["P60_Single_range_p90_cnt"].clip(upper=18))

    df["n_KelRange_20_low_pct_gt7p5"] = (
        (df["KelRange_20_low_pct"] > 0) & (df["KelRange_20_low_pct"] > 7.5)
    ) * (df["KelRange_20_low_pct"] - 7.5)

    df["n_SMA_10_high_pct_le100"] = (df["SMA_10_high_pct"] <= 100) * (
        df["SMA_10_high_pct"] - 100
    )

    return df


def Inv_transformation_4(df):
    df["n_KelL_20_low_pct_gt85"] = (df["KelLowLine_20_low_pct"] > 85) * (
        df["KelLowLine_20_low_pct"] - 85
    )

    df["n_KelRange_pct_gt17"] = (df["KelRange_pct"] > 17) * (
        df["KelRange_pct"] - 17
    )

    df["P60_S_rg_p90_cnt_cap18"] = df["P60_Single_range_p90_cnt"].clip(upper=18)

    df["n_Volty_30_low_gt8_fl10"] = (df["Volty_30_low"] > 8) * (
        df["Volty_30_low"].clip(lower=10) - 10
    )

    df["n_RSI_14_GE70_cnt_gt4_lg"] = (df["RSI_14_GE70_cnt"] > 4) * (
        np.log(df["RSI_14_GE70_cnt"].clip(lower=4.0001)) - np.log(4)
    )

    return df


def Inv_transformation_5(df):
    df["n_P60_S_rg_p90_cnt_le5_cap3"] = (
        df["P60_Single_range_p90_cnt"] <= 5
    ) * (df["P60_Single_range_p90_cnt"].clip(upper=3) - 3)
    df["n_P60_S_rg_p90_cnt_gt5"] = (df["P60_Single_range_p90_cnt"] > 5) * (
        df["P60_Single_range_p90_cnt"] - 5
    )

    df["n_P60_low_pct_le88"] = (df["P60_low_pct"] <= 88) * (
        df["P60_low_pct"] - 88
    )
    df["n_P12_low_pct_le90"] = (df["P12_low_pct"] <= 90) * (
        df["P12_low_pct"] - 90
    )
    df["P12_S_rg_p90_cnt_sqrt"] = np.sqrt(
        df["P12_Single_range_p90_cnt"].clip(lower=0)
    )

    df["i_SMAdif_20n10_h_pct_le2p5"] = (
        df["SMAdif_20n10_high_pct"] <= 2.5
    ).astype(int)

    df["i_SMA_10_low_pct_le99p8"] = (df["SMA_10_low_pct"] <= 99.8).astype(int)
    df["n_SMA_10_low_pct_le99p8"] = (df["SMA_10_low_pct"] <= 99.8) * (
        df["SMA_10_low_pct"] - 99.8
    )
    df["n_KelL_20_h_pct_gt100"] = (df["KelLowLine_20_high_pct"] > 100) * (
        df["KelLowLine_20_high_pct"] - 100
    )
    df["n_Volty_30_Dn_cnt_le18"] = (df["Volty_30_Dn_cnt"] <= 18) * (
        df["Volty_30_Dn_cnt"] - 18
    )

    return df



def Inv_transformation_6(df):
    df["ATR_14_Up_cnt_fl2"] = np.maximum(2, df["ATR_14_Up_cnt"])

    df["n_KelRg_20_h_pct_gt45"] = (df["KelRange_20_high_pct"] > 45) * (
        df["KelRange_20_high_pct"] - 45
    )
    df["i_KelRg_20_l_pct_le30"] = (df["KelRange_20_low_pct"] <= 30).astype(int)
    df["n_KelRg_20_l_pct_le30_fl17_cap22"] = (
        df["KelRange_20_low_pct"] <= 30
    ) * np.minimum(22, np.maximum(17, df["KelRange_20_low_pct"]))

    df["n_ROC_12_gt15"] = (df["ROC_12"] > 15) * (df["ROC_12"] - 15)

    df["i_RSI14_10T60_cnt_0"] = (df["RSI_14_10TO60_cnt"] == 0).astype(int)
    df["n_RSI14_10T60_cnt_gt0_cap7_sqrt"] = (
        df["RSI_14_10TO60_cnt"] > 0
    ) * np.sqrt(np.minimum(7, df["RSI_14_10TO60_cnt"]))

    df["n_Volty_30_low_fl15"] = np.maximum(15, df["Volty_30_low"])

    return df


def Inv_transformation_7(df):
    df["n_EMA_20_low_pct_le101"] = (df["EMA_20_low_pct"] <= 101) * (
        df["EMA_20_low_pct"] - 101
    )

    df["n_MACD_H_26_h_dt_le16"] = (df["MACD_H_26_high_date"] <= 16) * (
        df["MACD_H_26_high_date"] - 16
    )
    df["n_MACD_H_26_h_dt_gt16_fl19_lg"] = (df["MACD_H_26_high_date"] > 16) * (
        np.log(np.maximum(19, df["MACD_H_26_high_date"])) - np.log(19)
    )

    df["P12_S_rg_p90_cnt_fl1_sqrt"] = np.sqrt(
        np.maximum(1, df["P12_Single_range_p90_cnt"])
    )
    df["Signal_26_pos_cnt_fl7_lg"] = np.log(
        np.maximum(7, df["Signal_26_pos_cnt"])
    )
    df["Volty_30_low_sqrt"] = np.sqrt(df["Volty_30_low"])

    return df

Inv_trans_map = {
    1: Inv_transformation_1,
    2: Inv_transformation_2,
    3: Inv_transformation_3,
    4: Inv_transformation_4,
    5: Inv_transformation_5,
    6: Inv_transformation_6,
    7: Inv_transformation_7,
}
#---------------------------------------transformation------------------------------------


#---------------------------------------char_maps------------------------------------

Inv_char_seg_maps = {
    1: {
        "char_mapping": {
            "char1": "P12_low_pct_fl65_cap99",
            "char2": "i_EMA_10_pct_99p99_100p5",
            "char3": "i_EMA_10_pct_le99p99",
            "char4": "i_P60_rg_p90_cnt_0",
            "char5": "n_EMA_10_pct_gt100p5",
            "char6": "n_EMA_10_pct_le99p99",
            "char7": "n_KelL_20_low_pct_le101p5",
            "char8": "n_P60_rg_p90_cnt_ge0_fl2",
            "char9": "n_ROC_12_high_gtp3_sqrt",
            "char10": "n_ROC_12_high_lep3",
        },
        "wgt_coef": {
            "charWgt1": (-0.0723, "char1"),
            "charWgt2": (-1.2871, "char2"),
            "charWgt3": (-0.4383, "char3"),
            "charWgt4": (0.4412, "char4"),
            "charWgt5": (0.0618, "char5"),
            "charWgt6": (0.0316, "char6"),
            "charWgt7": (-0.027, "char7"),
            "charWgt8": (-0.1121, "char8"),
            "charWgt9": (-0.0696, "char9"),
            "charWgt10": (-0.0376, "char10"),
        },
    },
    2: {
        "char_mapping": {
            "char1": "i_KelL_20_Dn_cnt_le5",
            "char2": "i_P60_S_rg_p90_cnt_gt18",
            "char3": "n_EMA_20_low_pct_gt100",
            "char4": "n_EMA_20_low_pct_le100",
            "char5": "n_K_14_low_date_gt5",
            "char6": "n_KelUpLineBk_20_cnt_gt11_cap19",
            "char7": "n_KelUp_20_l_pct_gt100_fl103",
            "char8": "n_KelUp_20_l_pct_le100",
            "char9": "n_P60_S_rg_p90_cnt_le18_fl2",
        },
        "wgt_coef": {
            "charWgt1": (-1.2046, "char1"),
            "charWgt2": (1.789, "char2"),
            "charWgt3": (-0.1087, "char3"),
            "charWgt4": (-0.1121, "char4"),
            "charWgt5": (0.0551, "char5"),
            "charWgt6": (0.2084, "char6"),
            "charWgt7": (0.0906, "char7"),
            "charWgt8": (0.0833, "char8"),
            "charWgt9": (-0.2217, "char9"),
        },
    },
3: {
        "char_mapping": {
            "char1": "Volty_30",
            "char2": "i_P60_S_rg_p90_cnt_0",
            "char3": "n_KelRange_20_low_pct_gt7p5",
            "char4": "n_P60_S_rg_p90_cnt_gt0_c18_sqrt",
            "char5": "n_SMA_10_high_pct_le100",
        },
        "wgt_coef": {
            "charWgt1": (0.0126, "char1"),
            "charWgt2": (-0.5037, "char2"),
            "charWgt3": (0.0397, "char3"),
            "charWgt4": (-0.6365, "char4"),
            "charWgt5": (-0.0639, "char5"),
        },
    },
    4: {
        "char_mapping": {
            "char1": "P60_S_rg_p90_cnt_cap18",
            "char2": "n_KelL_20_low_pct_gt85",
            "char3": "n_KelRange_pct_gt17",
            "char4": "n_RSI_14_GE70_cnt_gt4_lg",
            "char5": "n_Volty_30_low_gt8_fl10",
        },
        "wgt_coef": {
            "charWgt1": (-0.2335, "char1"),
            "charWgt2": (-0.0155, "char2"),
            "charWgt3": (0.0287, "char3"),
            "charWgt4": (1.8177, "char4"),
            "charWgt5": (0.0427, "char5"),
        },
    },
    5: {
        "char_mapping": {
            "char1": "P12_S_rg_p90_cnt_sqrt",
            "char2": "Volty_30_low",
            "char3": "i_SMA_10_low_pct_le99p8",
            "char4": "i_SMAdif_20n10_h_pct_le2p5",
            "char5": "n_KelL_20_h_pct_gt100",
            "char6": "n_P12_low_pct_le90",
            "char7": "n_P60_S_rg_p90_cnt_gt5",
            "char8": "n_P60_S_rg_p90_cnt_le5_cap3",
            "char9": "n_P60_low_pct_le88",
            "char10": "n_SMA_10_low_pct_le99p8",
            "char11": "n_Volty_30_Dn_cnt_le18",
        },
        "wgt_coef": {
            "charWgt1": (0.7412, "char1"),
            "charWgt2": (0.0363, "char2"),
            "charWgt3": (-0.959, "char3"),
            "charWgt4": (1.0246, "char4"),
            "charWgt5": (0.00303, "char5"),
            "charWgt6": (-0.0352, "char6"),
            "charWgt7": (-0.1245, "char7"),
            "charWgt8": (0.4625, "char8"),
            "charWgt9": (-0.0644, "char9"),
            "charWgt10": (0.0258, "char10"),
            "charWgt11": (0.1165, "char11"),
        },
    },
    6: {
        "char_mapping": {
            "char1": "ATR_14_Up_cnt_fl2",
            "char2": "SMAdif_20n10_Up_cnt",
            "char3": "i_KelRg_20_l_pct_le30",
            "char4": "i_RSI14_10T60_cnt_0",
            "char5": "n_KelRg_20_h_pct_gt45",
            "char6": "n_KelRg_20_l_pct_le30_fl17_cap22",
            "char7": "n_ROC_12_gt15",
            "char8": "n_RSI14_10T60_cnt_gt0_cap7_sqrt",
            "char9": "n_Volty_30_low_fl15",
        },
        "wgt_coef": {
            "charWgt1": (0.4947, "char1"),
            "charWgt2": (-0.5229, "char2"),
            "charWgt3": (-39.116, "char3"),
            "charWgt4": (-3.9958, "char4"),
            "charWgt5": (-0.0693, "char5"),
            "charWgt6": (1.7364, "char6"),
            "charWgt7": (0.0337, "char7"),
            "charWgt8": (-3.1831, "char8"),
            "charWgt9": (0.162, "char9"),
        },
    },
    7: {
        "char_mapping": {
            "char1": "P12_S_rg_p90_cnt_fl1_sqrt",
            "char2": "Signal_26_pos_cnt_fl7_lg",
            "char3": "Volty_30_low_sqrt",
            "char4": "n_EMA_20_low_pct_le101",
            "char5": "n_MACD_H_26_h_dt_gt16_fl19_lg",
            "char6": "n_MACD_H_26_h_dt_le16",
        },
        "wgt_coef": {
            "charWgt1": (1.0807, "char1"),
            "charWgt2": (1.4098, "char2"),
            "charWgt3": (0.8548, "char3"),
            "charWgt4": (-0.0165, "char4"),
            "charWgt5": (5.8673, "char5"),
            "charWgt6": (-0.1611, "char6"),
        },
    },
    8: {
        "char_mapping": {
            "char1": "D_14_GE80_KDdifPos_cnt",
            "char2": "KDdif_14_Up_cnt",
            "char3": "SMA_10_low_pct",
            "char4": "SMAdif_20n10_Dn_cnt",
            "char5": "Volty_30_low",
        },
        "wgt_coef": {
            "charWgt1": (0.6439, "char1"),
            "charWgt2": (1.0628, "char2"),
            "charWgt3": (-0.0794, "char3"),
            "charWgt4": (0.5758, "char4"),
            "charWgt5": (0.0919, "char5"),
        },
    },
}
#---------------------------------------char_maps------------------------------------



#------------------------------------------------------------------------------------

keepvar_dict = {
    1: ["P60_Single_range_p90_cnt", "P12_low_pct", "EMA_10_pct", "KelLowLine_20_low_pct", "ROC_12_high", "i_P60_rg_p90_cnt_0", "n_P60_rg_p90_cnt_ge0_fl2", "P12_low_pct_fl65_cap99", "i_EMA_10_pct_le99p99", "i_EMA_10_pct_99p99_100p5", "n_EMA_10_pct_le99p99", "n_EMA_10_pct_gt100p5", "n_KelL_20_low_pct_le101p5", "n_ROC_12_high_lep3", "n_ROC_12_high_gtp3_sqrt"],
    2: ["EMA_20_low_pct", "K_14_low_date", "KelLowLine_20_Dn_cnt", "KelUpLineBreak_20_cnt", "KelUpLine_20_low_pct", "P60_Single_range_p90_cnt", "n_EMA_20_low_pct_le100", "n_EMA_20_low_pct_gt100", "n_K_14_low_date_gt5", "i_KelL_20_Dn_cnt_le5", "n_KelUpLineBk_20_cnt_gt11_cap19", "n_KelUp_20_l_pct_le100", "n_KelUp_20_l_pct_gt100_fl103", "i_P60_S_rg_p90_cnt_gt18", "n_P60_S_rg_p90_cnt_le18_fl2"],
    3: ["P60_Single_range_p90_cnt", "KelRange_20_low_pct", "SMA_10_high_pct", "i_P60_S_rg_p90_cnt_0", "n_P60_S_rg_p90_cnt_gt0_c18_sqrt", "n_KelRange_20_low_pct_gt7p5", "Volty_30", "n_SMA_10_high_pct_le100"],
    4: ["KelLowLine_20_low_pct", "KelRange_pct", "P60_Single_range_p90_cnt", "Volty_30_low", "RSI_14_GE70_cnt", "n_KelL_20_low_pct_gt85", "n_KelRange_pct_gt17", "P60_S_rg_p90_cnt_cap18", "n_Volty_30_low_gt8_fl10", "n_RSI_14_GE70_cnt_gt4_lg"],
    5: ["P60_Single_range_p90_cnt", "P60_low_pct", "P12_low_pct", "P12_Single_range_p90_cnt", "SMAdif_20n10_high_pct", "SMA_10_low_pct", "KelLowLine_20_high_pct", "Volty_30_Dn_cnt", "n_P60_S_rg_p90_cnt_le5_cap3", "n_P60_S_rg_p90_cnt_gt5", "n_P60_low_pct_le88", "n_P12_low_pct_le90", "P12_S_rg_p90_cnt_sqrt", "i_SMAdif_20n10_h_pct_le2p5", "i_SMA_10_low_pct_le99p8", "n_SMA_10_low_pct_le99p8", "Volty_30_low", "n_KelL_20_h_pct_gt100", "n_Volty_30_Dn_cnt_le18"],
    6: ["ATR_14_Up_cnt", "KelRange_20_high_pct", "KelRange_20_low_pct", "ROC_12", "RSI_14_10TO60_cnt", "Volty_30_low", "ATR_14_Up_cnt_fl2", "n_KelRg_20_h_pct_gt45", "i_KelRg_20_l_pct_le30", "n_KelRg_20_l_pct_le30_fl17_cap22", "n_ROC_12_gt15", "i_RSI14_10T60_cnt_0", "n_RSI14_10T60_cnt_gt0_cap7_sqrt", "n_Volty_30_low_fl15", "SMAdif_20n10_Up_cnt"],
    7: ["EMA_20_low_pct", "MACD_H_26_high_date", "P12_Single_range_p90_cnt", "Signal_26_pos_cnt", "Volty_30_low", "n_EMA_20_low_pct_le101", "n_MACD_H_26_h_dt_le16", "n_MACD_H_26_h_dt_gt16_fl19_lg", "P12_S_rg_p90_cnt_fl1_sqrt", "Signal_26_pos_cnt_fl7_lg", "Volty_30_low_sqrt"],
    8: ["SMA_10_low_pct", "Volty_30_low", "D_14_GE80_KDdifPos_cnt", "SMAdif_20n10_Dn_cnt", "KDdif_14_Up_cnt"]
}


varList_dict = {
    1: ["i_P60_rg_p90_cnt_0", "n_P60_rg_p90_cnt_ge0_fl2", "P12_low_pct_fl65_cap99", "i_EMA_10_pct_le99p99", "i_EMA_10_pct_99p99_100p5", "n_EMA_10_pct_le99p99", "n_EMA_10_pct_gt100p5", "n_KelL_20_low_pct_le101p5", "n_ROC_12_high_lep3", "n_ROC_12_high_gtp3_sqrt"],
    2: ["n_EMA_20_low_pct_le100", "n_EMA_20_low_pct_gt100", "n_K_14_low_date_gt5", "i_KelL_20_Dn_cnt_le5", "n_KelUpLineBk_20_cnt_gt11_cap19", "n_KelUp_20_l_pct_le100", "n_KelUp_20_l_pct_gt100_fl103", "i_P60_S_rg_p90_cnt_gt18", "n_P60_S_rg_p90_cnt_le18_fl2"],
    3: ["i_P60_S_rg_p90_cnt_0", "n_P60_S_rg_p90_cnt_gt0_c18_sqrt", "n_KelRange_20_low_pct_gt7p5", "Volty_30", "n_SMA_10_high_pct_le100"],
    4: ["n_KelL_20_low_pct_gt85", "n_KelRange_pct_gt17", "P60_S_rg_p90_cnt_cap18", "n_Volty_30_low_gt8_fl10", "n_RSI_14_GE70_cnt_gt4_lg"],
    5: ["n_P60_S_rg_p90_cnt_le5_cap3", "n_P60_S_rg_p90_cnt_gt5", "n_P60_low_pct_le88", "n_P12_low_pct_le90", "P12_S_rg_p90_cnt_sqrt", "i_SMAdif_20n10_h_pct_le2p5", "i_SMA_10_low_pct_le99p8", "n_SMA_10_low_pct_le99p8", "Volty_30_low", "n_KelL_20_h_pct_gt100", "n_Volty_30_Dn_cnt_le18"],
    6: ["ATR_14_Up_cnt_fl2", "n_KelRg_20_h_pct_gt45", "i_KelRg_20_l_pct_le30", "n_KelRg_20_l_pct_le30_fl17_cap22", "n_ROC_12_gt15", "i_RSI14_10T60_cnt_0", "n_RSI14_10T60_cnt_gt0_cap7_sqrt", "n_Volty_30_low_fl15", "SMAdif_20n10_Up_cnt"],
    7: ["n_EMA_20_low_pct_le101", "n_MACD_H_26_h_dt_le16", "n_MACD_H_26_h_dt_gt16_fl19_lg", "P12_S_rg_p90_cnt_fl1_sqrt", "Signal_26_pos_cnt_fl7_lg", "Volty_30_low_sqrt"],
    8: ["SMA_10_low_pct", "Volty_30_low", "D_14_GE80_KDdifPos_cnt", "SMAdif_20n10_Dn_cnt", "KDdif_14_Up_cnt"]
}

PORTFOLIO_LIST = ['Shanghai', 'S&p_500', 'S&p_tsx']
BENCHMARKS = [0.0499, 0.0103, 0.0168, 0.0027, 0.0110, 0.0010, 0.0036, 0.0004]

#----------------------------------------------------------------------------------------------



#---------------------------------------NO_OF_SYMBOL & TIME------------------------------------

NO_OF_SYMBOL_202407 = 983
NO_OF_TIME_202407 = 535

NO_OF_SYMBOL_202606 = 987
NO_OF_TIME_202606 = 558
NO_OF_SYMBOL_202609 = 986
NO_OF_TIME_202609 = 561
NO_OF_SYMBOL_202610 = 980
NO_OF_TIME_202610 = 562
NO_OF_SYMBOL_202611 = 985
NO_OF_TIME_202611 = 563
NO_OF_SYMBOL_202611 = 985
NO_OF_TIME_202611 = 563
