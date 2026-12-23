from contextlib import contextmanager
from math import isinf
from zipfile import BadZipFile, ZipFile

import pandas as pd
import numpy as np
from pathlib import Path
import os
import re
from datetime import datetime
from dateutil.relativedelta import relativedelta
import Yahoo_config
import tempfile

def score_batch(df, model_idx, dep_name, path_txt, category):
    """
    df: 输入数据
    model_idx: 模型索引 (1-8)
    dep_name: 目标变量名 (如 TargetUp_1)
    path_txt: pe文件存放路径
    category: 类别 (TSX)
    """
    pe_filename = f"pe_{category}_{dep_name}.txt"
    pe_path = os.path.join(path_txt, pe_filename)

    with open(pe_path, 'r') as f:
        sas_code = f.read()

    # 用正则精准提取 eta = 到 它的分号 之间的内容
    # re.S 让点号 . 可以匹配换行符
    match = re.search(r'eta\s*=\s*(.*?);', sas_code, re.S | re.I)
    if not match:
        raise ValueError(f"Could not find 'eta =' formula in {pe_path}")

    formula = match.group(1)

    formula = formula.replace('\n', ' ').replace('\r', ' ').strip()

    # 规范符号：将 ' + - ' 替换为 ' - '，提高 eval 的稳健性
    formula = re.sub(r'\+\s*-', '-', formula)


    try:
        context = {"df": df, **df.to_dict('series'), "exp": np.exp}
        eta = eval(formula, {}, context)

        #  Logistic 变换: P = 1 / (1 + exp(-eta))
        phat_name = f"P_{dep_name}"
        df[phat_name] =1 / (1 + np.exp(-1 * eta))

        print(f" Successfully scored model {model_idx} ({dep_name}).")

    except Exception as e:
        print(f"Error scoring {category} {dep_name} with {pe_path}: {e}")
        print(f"Failed Formula snapshot: {formula}")
        raise
    return df



def main_scoring_process(input_df, end_date, actual_date, portfolio_list):

    print("Step 1: Starting Data Pre-processing...")

    df = input_df.copy()
    print(f"原始数据量: {len(input_df)}")

    #  (D_mobs >= 61) & (201306 < date <= &EndDate.) & (YearMon >= Date_abnRet_valid_60)
    start_yearmon = 201406 if CATEGORY == "China" else 201306
    mask = (df['D_mobs'] >= 61) & \
           (df['YearMon'] > start_yearmon ) & \
           (df['YearMon'] <= end_date) & \
           ((df['YearMon'].values >= df['Date_abnRet_valid_60'].values) | (df['Date_abnRet_valid_60'].isna()))

    df = df[mask].copy()
    print(f"过滤条件后的数据量: {len(df)}")

    df['i_actual'] = (df['YearMon'] <= actual_date).astype(int)
    df['i_portfolio'] = df['SubCategory'].isin(portfolio_list).astype(int)

    # --- Step 2: 循环执行 8 个模型的变换与打分 ---
    print("Step 2: Starting Transformation and Scoring...")
    scored_results = []

    for i in range(1, 9):
        print(f"Processing Model {i}...")

        # 调用对应的变换函数 (transformation_1 到 transformation_8)
        trans_map = getattr(Yahoo_config, f"{CATEGORY}_trans_map")
        if i in trans_map:
            df_model = trans_map[i](df.copy())
        else:
            df_model = df.copy()

        dep_name = DEPLIST[i - 1]
        p_col = f"P_{dep_name}"

        # 打分
        df_scored= score_batch(df_model, i, dep_name, PATH_TXT, CATEGORY)

        current_keep_vars = keepvar_dict.get(i, [])
        cols_to_keep = list(dict.fromkeys(keepvar_gen + [dep_name,p_col] + current_keep_vars))

        final_cols = [c for c in cols_to_keep ]
        df_sub = df_scored[final_cols].copy()

        scored_results.append(df_sub)

        if p_col in df_sub.columns and dep_name in df_sub.columns:
            check_mask = (df_sub['i_actual'] == 1) & (df_sub[p_col].notna())
            check_data = df_sub.loc[check_mask, [p_col, dep_name]]

            if not check_data.empty:
                summary = check_data.agg(['count', 'mean', 'min', 'max', 'sum']).T
                # 计算缺失值数量
                summary['nmiss'] = len(df_sub[df_sub['i_actual'] == 1]) - summary['count']

                print(f"--- Cross-check (Proc Means) for {dep_name} (i_actual=1) ---")
                print(summary[['count', 'nmiss', 'mean', 'min', 'max', 'sum']])
            else:
                print(f"Warning: No data available for cross-check (i_actual=1) in Model {i}")

    print("\n" + "=" * 50)
    print("All individual models processed.")

    return scored_results




def warn_sign(df_model, dep_name, p_col, benchmark):

    # 计算全局排名 R_All_P_
    df_model = df_model.sort_values(by=p_col, ascending=False)
    df_model[f'R_All_{p_col}'] = np.arange(1, len(df_model) + 1)

    #  计算月内排名 R_P_以及明细个股警示
    df_model = df_model.sort_values(by=['YearMon', p_col], ascending=[True, False])
    df_model[f'R_{p_col}'] = df_model.groupby('YearMon').cumcount() + 1

    df_model[f'i_Warn_G_{dep_name}'] = (df_model[p_col] >= 3 * benchmark).astype(int)
    df_model[f'i_Warn_S_{dep_name}'] = (df_model[p_col] >= 6 * benchmark).astype(int)

    # 年度
    df_valid = df_model.copy()

    sum_year = df_valid.groupby('Year').agg(
        bad=(dep_name, 'mean'),
        pred=(p_col, 'mean'),
        cnt=(
            dep_name,'count'
        ),
    ).reset_index().rename(columns={'bad': dep_name, 'pred': p_col, 'cnt': f'no_{dep_name}'})

    # 月度
    sum_mon = df_valid.groupby(['Year', 'Month', 'i_actual']).agg(
        bad=(dep_name, 'mean'),
        pred=(p_col, 'mean'),
        cnt=(
            dep_name,'count'
        ),
    ).reset_index().rename(columns={'bad': dep_name, 'pred': p_col, 'cnt': f'no_{dep_name}'})


    s_mult = 1.0 if benchmark > 0.005 else 2.0
    lag_limit = 1.1 if benchmark > 0.005 else 1.2

    for df_summary in [sum_year, sum_mon]:
        if df_summary.empty:
            continue
        sort_keys = ['Year', 'Month'] if 'Month' in df_summary.columns else ['Year']
        df_summary.sort_values(by=sort_keys, inplace=True)

        df_summary[f'i_Warn_G_{dep_name}'] = (df_summary[p_col] >= 1.5 * benchmark).astype(int)
        df_summary[f'i_Warn_S_{dep_name}'] = (df_summary[p_col] >= s_mult * benchmark).astype(int)

        df_summary['P_lag'] = df_summary[p_col].shift(1)
        df_summary[f'i_Warn_vL1P_{dep_name}'] = (
            (df_summary[p_col] / df_summary['P_lag'] > lag_limit)
            .fillna(False)
            .astype(int)
        )

        # 复合预警
        df_summary[f'i_Warn_{dep_name}'] = (df_summary[f'i_Warn_S_{dep_name}'] + df_summary[f'i_Warn_vL1P_{dep_name}'] == 2).astype(int)
        df_summary.drop(columns=['P_lag'], inplace=True)

    return df_model, sum_year, sum_mon


def warnSign_batch(df_base, deplist, benchmark_list,end_date):
    year_tables_dict = {}
    mon_tables_dict = {}

    out_data_df = df_base[0].copy()

    for i in range(1, 9):
        dep_name = deplist[i - 1]
        benchmark = benchmark_list[i - 1]
        p_col = f"P_{dep_name}"

        df_current_model = df_base[i - 1].copy()
        df_scored, sum_year, sum_mon = warn_sign(df_current_model, dep_name, p_col, benchmark)

        year_tables_dict[dep_name] = sum_year
        mon_tables_dict[dep_name] = sum_mon

        # 追加新算出来的 4 个指标
        extra_added_vars = [f'R_All_{p_col}', f'R_{p_col}', f'i_Warn_G_{dep_name}', f'i_Warn_S_{dep_name}']
        cols_to_keep = list(df_current_model.columns) + extra_added_vars

        df_sub_save = df_scored[[c for c in cols_to_keep if c in df_scored.columns]].copy()
        # df_sub_save=optimize_floats(df_sub_save)

        # 导出子表
        output_dir = Path( pathOut + 'sc.scored_subfolders')
        output_dir.mkdir(parents=True, exist_ok=True)
        df_sub_save.sort_values(by=['Year', 'Month', 'Ticket']).to_excel(output_dir/f"sc.scored_{end_date}_{i}.xlsx", index=False)
        print(f"Sub-table saved: sc.scored_{end_date}_{i}.xlsx")

        if out_data_df is None:
            out_data_df = df_sub_save.copy()
        else:
            unique_cols = ['Year', 'Month', 'Ticket'] + [c for c in df_sub_save.columns if c not in out_data_df.columns]
            out_data_df = pd.merge(out_data_df, df_sub_save[unique_cols], on=['Year', 'Month', 'Ticket'], how='outer')


    p_deplist = [f"P_{d}" for d in deplist]
    r_p_deplist = [f"R_{f'P_{d}'}" for d in deplist]
    r_all_p_deplist = [f"R_All_{f'P_{d}'}" for d in deplist]

    target_array_cols = ['P_TargetUp_1', 'P_TargetUp_2', 'P_TargetUp_6', 'P_TargetUp_7',
                         'P_TargetDn_1', 'P_TargetDn_2', 'P_TargetDn_6', 'P_TargetDn_7']


    out_data_df['max_prob'] = out_data_df[target_array_cols].max(axis=1)
    out_data_df['voting'] = out_data_df[target_array_cols].apply(lambda x: np.argmax(x) + 1, axis=1)

    out_data_df['up1_vs_dn5'] = (out_data_df['P_TargetUp_1'] / out_data_df['P_TargetDn_1'])
    out_data_df['up3_vs_dn5'] = (out_data_df['P_TargetUp_6'] / out_data_df['P_TargetDn_1'])

    left_retain_cols = ['Ticket', 'Year', 'Month', 'D_mobs', 'i_actual', 'i_portfolio', 'Subcategory', 'Adj_Close',
                        'volume']
    middle_calc_cols = deplist + ['voting', 'up1_vs_dn5', 'up3_vs_dn5'] + p_deplist + r_p_deplist + r_all_p_deplist


    all_retained = left_retain_cols + middle_calc_cols
    remaining_features = [c for c in out_data_df.columns if c not in all_retained and c not in ['max_prob']]

    final_data_sequence = left_retain_cols + middle_calc_cols + remaining_features + ['max_prob']
    out_data_df=optimize_floats(out_data_df)
    out_data_df = out_data_df[[c for c in final_data_sequence if c in out_data_df.columns]]
    out_data_df.sort_values(by=['YearMon','SubCategory'], ascending=[True, True], inplace=True)
    out_data_df.to_excel(pathOut + f"sc_scored_all_201306_{end_date}.xlsx", index=False)
    print("outData 导出成功！")


    # outMon
    out_mon_df = None
    for d_name in deplist:
        sub_mon = mon_tables_dict[d_name]
        if out_mon_df is None:
            out_mon_df = sub_mon.copy()
        else:
            merge_cols = ['Year', 'Month', 'i_actual'] + [c for c in sub_mon.columns if c not in out_mon_df.columns]
            out_mon_df = pd.merge(out_mon_df, sub_mon[merge_cols], on=['Year', 'Month', 'i_actual'], how='outer')

    out_mon_df['up1_vs_dn5'] = (out_mon_df['P_TargetUp_1'] / out_mon_df['P_TargetDn_1'])
    out_mon_df['up3_vs_dn5'] = (out_mon_df['P_TargetUp_6'] / out_mon_df['P_TargetDn_1'])

    mon_retain = ['Year', 'Month', 'i_actual', 'up1_vs_dn5', 'up3_vs_dn5']
    other_mon_cols = [c for c in out_mon_df.columns if c not in mon_retain]
    out_mon_df = out_mon_df[mon_retain + other_mon_cols]
    out_mon_df=optimize_floats(out_mon_df)
    out_mon_df.to_excel(pathOut + f"sc_outMon_201306_{end_date}.xlsx", index=False)
    print("outMon 导出成功！")


# outYear
    out_year_df = None
    for d_name in deplist:
        sub_year = year_tables_dict[d_name]
        if out_year_df is None:
            out_year_df = sub_year.copy()
        else:
            merge_cols = ['Year'] + [c for c in sub_year.columns if c not in out_year_df.columns]
            out_year_df = pd.merge(out_year_df, sub_year[merge_cols], on='Year', how='outer')

    out_year_df['up1_vs_dn5'] = (out_year_df['P_TargetUp_1'] / out_year_df['P_TargetDn_1'])
    out_year_df['up3_vs_dn5'] = (out_year_df['P_TargetUp_6'] / out_year_df['P_TargetDn_1'])

    year_retain = ['Year', 'up1_vs_dn5', 'up3_vs_dn5']
    other_year_cols = [c for c in out_year_df.columns if c not in year_retain]
    out_year_df = out_year_df[year_retain + other_year_cols]
    out_year_df=optimize_floats(out_year_df)
    out_year_df.to_excel(pathOut + f"sc_outYear_201306_{end_date}.xlsx", index=False)
    print("outYear 导出成功！")

    return out_data_df,out_mon_df,out_year_df


def optimize_floats(df):
    df_out = df.copy()
    for col in df_out.columns:
        # 只处理数字类型的列（排除 Ticket, YearMon 等文本和整数列）
        if pd.api.types.is_float_dtype(df_out[col]):
            df_out[col] = df_out[col].round(12)

    return df_out



def report_char_columns():
    indices = range(1, 15 if CATEGORY == "TSX" else 13)
    return [f"{prefix}{i}" for prefix in ("char", "charWgt") for i in indices]


def report_segments(outdata_df, sector_df, deplist, keepvar_dict, segment_ids):
    char_cols = report_char_columns()
    sector_df.columns = sector_df.columns.str.strip()
    if CATEGORY == "China":
        decision = pd.read_excel(Yahoo_config.PATH_decision, na_filter=False)
    sector_clean = (
        sector_df.drop_duplicates(subset=["Yahoo_adj_Ticker_symbol"]).copy()
        if "Yahoo_adj_Ticker_symbol" in sector_df.columns
        else sector_df.copy()
    )

    close_df = pd.read_feather(
        pathOut + f'01_combine_{CATEGORY}.feather',
        columns=["SubCategory", "Date", "Close"]
    )
    close_df['YearMon'] = (close_df['Date'].str[:4] + close_df['Date'].str[5:7]).astype(int)
    # outdata_df 左连接一列close
    processed_df = pd.merge(
        outdata_df,
        close_df[["SubCategory", "YearMon", "Close"]],
        on=["SubCategory", "YearMon"],
        how="left",
    )
    # 把 Close 放在 Adj_Close 前面
    if "Adj_Close" in processed_df.columns:
        cols = list(processed_df.columns)
        cols.remove("Close")
        adj_idx = cols.index("Adj_Close")
        cols.insert(adj_idx, "Close")
        processed_df = processed_df[cols]

    if "Segment" not in processed_df.columns:
        processed_df["Segment"] = 1

    for segment_id in segment_ids:
        bad_var = deplist[segment_id - 1]

        if processed_df["Segment"].nunique() > 1:
            seg_mask = processed_df["Segment"].astype(str) == str(segment_id)
            score_all = processed_df[seg_mask].copy()
        else:
            score_all = processed_df.copy()

        if score_all.empty:
            continue

        score_all["Segment"] = str(segment_id)
        score_all["Target"] = bad_var


        if "Close" in score_all.columns and "volume" in score_all.columns:
            score_all["CapFloat"] = (
                score_all["Close"] * score_all["volume"] / 1000000
            )

        # 映射 char 原值与其权重
        char_seg_maps = getattr(Yahoo_config,f"{CATEGORY}_char_seg_maps")
        current_map = char_seg_maps.get(
            segment_id, {"char_mapping": {}, "wgt_coef": {}}
        )
        for char_name, orig_col in current_map["char_mapping"].items():
            score_all[char_name] = (
                score_all[orig_col] if orig_col in score_all.columns else np.nan
            )
        for wgt_name, (coef, char_src) in current_map["wgt_coef"].items():
            if char_src in score_all.columns:
                score_all[wgt_name] = coef * score_all[char_src]
            else:
                score_all[wgt_name] = np.nan


        for col in char_cols:
            if col not in score_all.columns:
                score_all[col] = np.nan


        if "SubCategory" in score_all.columns:
            score_all["SubCategory"] = score_all["SubCategory"].astype(str).str.strip()
        if "Yahoo_adj_Ticker_symbol" in sector_clean.columns:
            sector_clean["Yahoo_adj_Ticker_symbol"] = sector_clean["Yahoo_adj_Ticker_symbol"].astype(str).str.strip()

            target_sector_cols = [
                c
                for c in ["Yahoo_adj_Ticker_symbol","yahoo_Sector",
                "yahoo_Industry","Investment_Style","Economic_Moat_adj","Trend","Beta",]
                if c in sector_clean.columns
            ]

            score_all = pd.merge(
                score_all,
                sector_clean[target_sector_cols],
                left_on="SubCategory",
                right_on="Yahoo_adj_Ticker_symbol",
                how="left",
            ).drop(columns=["Yahoo_adj_Ticker_symbol"], errors="ignore")
            if "Ticket" in score_all.columns and "YearMon" in score_all.columns:
                score_all = score_all.sort_values(["Ticket", "YearMon"])

        if CATEGORY == 'China':
            score_all["Code"] = pd.to_numeric(
                score_all["SubCategory"].astype(str).str.slice(0, 6), errors="coerce"
            )
            decision_cols_to_pull = [
                "Code",
                "Year",
                "PE",
                "PB",
                "PS",
                "EIBook",
                "EISale",
                "SaleAsset",
                "AssetBook",
                "ROE",
                "Growth",
                "Profit Growth",
                "Revenue Growth"
            ]

            target_decision_cols = [
                c for c in decision_cols_to_pull if c in decision.columns
            ]

            # 连接decision
            score_all = pd.merge(
                score_all, decision[target_decision_cols], on=["Code", "Year"], how="left"
            ).drop(columns=["Code"], errors="ignore")

            if "Ticket" in score_all.columns and "YearMon" in score_all.columns:
                score_all = score_all.sort_values(["Ticket", "YearMon"])
                # 缺失值填充上一年数据,除了Growth
                cols_to_ffill = [c for c in target_decision_cols if c not in ["Code", "Year","Growth"]]
                score_all[cols_to_ffill] = score_all.groupby("Ticket")[cols_to_ffill].ffill()

        if "up1_vs_dn5" in score_all.columns:
            score_all["lag_up1_vs_dn5"] = score_all.groupby("Ticket")[
                "up1_vs_dn5"
            ].shift(1)

            score_all["i_up"] = 0
            score_all["i_dn"] = 0

            valid_lag = (
                score_all["lag_up1_vs_dn5"].notna()
                & (score_all["lag_up1_vs_dn5"] != 0)
            )
            ratio = np.where(
                valid_lag,
                score_all["up1_vs_dn5"] / score_all["lag_up1_vs_dn5"],
                np.nan,
            )

            # 计算 i_up
            mask_up2 = (score_all["up1_vs_dn5"] > 10) & (ratio > 2) & valid_lag
            mask_up1 = (
                (score_all["up1_vs_dn5"] > 10)
                & (ratio > 1)
                & valid_lag
                & ~mask_up2
            )
            score_all.loc[mask_up2, "i_up"] = 2
            score_all.loc[mask_up1, "i_up"] = 1

            # 计算 i_dn
            score_all.loc[
                (score_all["up1_vs_dn5"] < 0.5) & (ratio < 1) & valid_lag,
                "i_dn",
            ] = 4
            score_all.loc[
                (score_all["i_dn"] == 0)
                & (score_all["up1_vs_dn5"] < 1)
                & (score_all.get("up3_vs_dn5", 0) < 1)
                & (ratio < 1)
                & valid_lag,
                "i_dn",
            ] = 3
            score_all.loc[
                (score_all["i_dn"] == 0)
                & (score_all["up1_vs_dn5"] > 1)
                & (score_all.get("up3_vs_dn5", 0) < 1)
                & (ratio < 0.6)
                & valid_lag,
                "i_dn",
            ] = 2
            score_all.loc[
                (
                    (score_all["up1_vs_dn5"] > 1)
                    & (score_all["up1_vs_dn5"] < 5)
                    & (ratio < 0.6)
                    & valid_lag
                ),
                "i_dn",
            ] = 1

            is_first_ticket = ~score_all["Ticket"].duplicated()
            score_all.loc[is_first_ticket, ["i_up", "i_dn"]] = 99
            score_all.drop(columns=["lag_up1_vs_dn5"], inplace=True)

        keepvar_seg_cols = keepvar_dict.get(segment_id, [])

        actual_cols_lower = {c.lower(): c for c in score_all.columns}

        def match_sas_prefix(prefix_str):
            return [
                actual_cols_lower[c]
                for c in actual_cols_lower
                if c.startswith(prefix_str.lower())
            ]

        p_target_cols = match_sas_prefix("P_TargetUp_") + match_sas_prefix(
            "P_TargetDn_"
        )
        r_p_target_cols = match_sas_prefix("R_P_TargetUp_") + match_sas_prefix(
            "R_P_TargetDn_"
        )
        r_all_p_cols = match_sas_prefix("R_ALL_P_TargetUp_") + match_sas_prefix(
            "R_ALL_P_TargetDn_"
        )

        if CATEGORY == 'China':
            expected_cols = (
                    [
                        "Segment",
                        "Target",
                        "Ticket",
                        "YearMon",
                        "Year",
                        "Month",
                        "D_mobs",
                        "i_actual",
                        "i_portfolio",
                        "SubCategory",
                        "Close",
                        "Adj_Close",
                        "volume",
                        "CapFloat",
                        "voting",
                        "i_up",
                        "i_dn",
                        "up1_vs_dn5",
                        "up3_vs_dn5",
                        bad_var,
                    ]
                    + p_target_cols
                    + r_p_target_cols
                    + r_all_p_cols
                    + char_cols
                    + keepvar_seg_cols
                    + [
                        "yahoo_Sector",
                        "yahoo_Industry",
                        "Investment_Style",
                        "Economic_Moat_adj",
                        "Trend",
                        "Beta",
                    ]+[
                        "PE",
                        "PB",
                        "PS",
                        "EIBook",
                        "EISale",
                        "SaleAsset",
                        "AssetBook",
                        "ROE",
                        "Growth",
                        "Profit Growth",
                        "Revenue Growth"
                    ]
            )
        else:
            expected_cols = (
                    [
                        "Segment",
                        "Target",
                        "Ticket",
                        "YearMon",
                        "Year",
                        "Month",
                        "D_mobs",
                        "i_actual",
                        "i_portfolio",
                        "SubCategory",
                        "Close",
                        "Adj_Close",
                        "volume",
                        "CapFloat",
                        "voting",
                        "i_up",
                        "i_dn",
                        "up1_vs_dn5",
                        "up3_vs_dn5",
                        bad_var,
                    ]
                    + p_target_cols
                    + r_p_target_cols
                    + r_all_p_cols
                    + char_cols
                    + keepvar_seg_cols
                    + [
                        "yahoo_Sector",
                        "yahoo_Industry",
                        "Investment_Style",
                        "Economic_Moat_adj",
                        "Trend",
                        "Beta",
                    ]
            )

        for c in expected_cols:
            if c not in score_all.columns:
                score_all[c] = np.nan

        yield segment_id, score_all[expected_cols]


def reporting_batch(outdata_df, outmon_df, sector_df, deplist, keepvar_dict, oot=1):
    all_summary_list = []
    all_bymon_list = []
    char_cols = report_char_columns()
    outmon_df.columns = outmon_df.columns.str.strip()

    for segment_id, score_all in report_segments(
        outdata_df, sector_df, deplist, keepvar_dict, range(1, len(deplist) + 1)
    ):
        bad_var = deplist[segment_id - 1]
        p_bad_var = f"P_{bad_var}"
        if bad_var in score_all.columns and p_bad_var in score_all.columns:
            active_char_cols = [c for c in char_cols if c in score_all.columns]
            global_mean = score_all[
                [bad_var, p_bad_var] + active_char_cols
            ].mean()
            summary_row = {
                "Segment": segment_id,
                "Target": bad_var,
                "bad": global_mean[bad_var],
                "prediction": global_mean[p_bad_var],
            }
            for c in char_cols:
                summary_row[f"{c}_Mean"] = (
                    global_mean[c] if c in global_mean else np.nan
                )
            all_summary_list.append(summary_row)

            #  分月
            mon_grp = score_all.groupby("YearMon")
            mon_mean = (
                mon_grp[[bad_var, p_bad_var] + active_char_cols]
                .mean()
                .reset_index()
            )
            mon_counts = (
                mon_grp[bad_var]
                .agg(
                    ttlNo=lambda x: x.count() + x.isna().sum(),
                    BadNo=lambda x: x.sum(),
                )
                .reset_index()
            )
            mon_report = pd.merge(mon_mean, mon_counts, on="YearMon").sort_values(
                "YearMon"
            )

            total_rows = len(mon_report)
            mon_report["D_mobs"] = np.arange(1, total_rows + 1)
            mon_report["mobs"] = np.arange(total_rows, 0, -1)

            mon_report["ttlNo_F12M"] = (
                mon_report["ttlNo"]
                .rolling(window=12, min_periods=12)
                .sum()
                .shift(-11)
            )

            mon_report["BadNo_F12M"] = (
                mon_report["BadNo"]
                .rolling(window=12, min_periods=12)
                .sum()
                .shift(-11)
            )
            mon_report["Bad_F12M"] = (
                mon_report["BadNo_F12M"] / mon_report["ttlNo_F12M"]
            )

            if oot == 1:
                oot_mask = (mon_report["D_mobs"] < 12) | (mon_report["mobs"] <= 6)
                mon_report.loc[
                    oot_mask, ["ttlNo_F12M", "BadNo_F12M", "Bad_F12M"]
                ] = np.nan
            else:
                oot_mask = mon_report["D_mobs"] < 12
                mon_report.loc[
                    oot_mask, ["ttlNo_F12M", "BadNo_F12M", "Bad_F12M"]
                ] = np.nan

            mon_report["Segment"] = segment_id
            mon_report["Target"] = bad_var
            mon_report.rename(
                columns={bad_var: "bad", p_bad_var: "prediction"}, inplace=True
            )
            mon_report.rename(
                columns={c: f"{c}_Mean" for c in char_cols if c in mon_report.columns},
                inplace=True,
            )

            # warn
            mon_report["Year"] = (mon_report["YearMon"] // 100).astype(int)
            mon_report["Month"] = (mon_report["YearMon"] % 100).astype(int)

            warn_cols = ["Year", "Month"]
            warn_rename = {}
            for suffix in ["G", "S", "vL1P", ""]:
                sas_col = (
                    f"i_Warn_{suffix}_{bad_var}"
                    if suffix
                    else f"i_Warn_{bad_var}"
                )
                py_col = f"i_Warn_{suffix}" if suffix else "i_Warn"
                if sas_col in outmon_df.columns:
                    warn_cols.append(sas_col)
                    warn_rename[sas_col] = py_col

            if len(warn_cols) > 2:
                sub_warn = outmon_df[warn_cols].copy()
                sub_warn["Year"] = sub_warn["Year"].astype(int)
                sub_warn["Month"] = sub_warn["Month"].astype(int)

                mon_report = pd.merge(
                    mon_report,
                    sub_warn.rename(columns=warn_rename),
                    on=["Year", "Month"],
                    how="left",
                )

            mon_report.drop(
                columns=["Year", "Month", "D_mobs", "mobs"],
                inplace=True,
                errors="ignore",
            )
            all_bymon_list.append(mon_report)


    char_all_df = (
        pd.DataFrame(all_summary_list) if all_summary_list else pd.DataFrame()
    )
    char_by_mon_df = (
        pd.concat(all_bymon_list, ignore_index=True)
        if all_bymon_list
        else pd.DataFrame()
    )

    full_char_mean_cols = [f"{col}_Mean" for col in char_cols]

    for col in full_char_mean_cols:
        if not char_by_mon_df.empty and col not in char_by_mon_df.columns:
            char_by_mon_df[col] = np.nan
        if not char_all_df.empty and col not in char_all_df.columns:
            char_all_df[col] = np.nan

    base_bymon_order = [
        "Segment",
        "Target",
        "YearMon",
        "i_Warn_G",
        "i_Warn_S",
        "i_Warn_vL1P",
        "i_Warn",
        "ttlNo_F12M",
        "BadNo_F12M",
        "Bad_F12M",
        "bad",
        "prediction",
    ]
    if not char_by_mon_df.empty:
        final_bymon_cols = [
            c for c in base_bymon_order if c in char_by_mon_df.columns
        ] + full_char_mean_cols
        char_by_mon_df = char_by_mon_df[final_bymon_cols]

    if not char_all_df.empty:
        final_all_cols = ["Segment", "Target", "bad", "prediction"] + full_char_mean_cols
        char_all_df = char_all_df[final_all_cols]

    return char_all_df, char_by_mon_df


def workbook_is_complete(path):
    try:
        with ZipFile(path) as workbook:
            return workbook.getinfo("xl/workbook.xml").file_size > 0
    except (OSError, BadZipFile, KeyError):
        return False


@contextmanager
def report_writer(path, **options):
    # Publish only a closed workbook. A killed export leaves the target ready for retry.
    with tempfile.TemporaryDirectory(dir=path.parent) as staging_dir:
        staging_path = Path(staging_dir) / path.name
        with pd.ExcelWriter(
            staging_path, engine="xlsxwriter", engine_kwargs={"options": options}
        ) as writer:
            yield writer
        staging_path.replace(path)


def write_report1(excel_path, outyear_df, outmon_df, char_bymon_df, deplist):
    print(f"report1: {excel_path} ...", flush=True)
    model_cols = [
        f"{prefix}{dep}"
        for dep in deplist
        for prefix in ("", "P_", "no_", "i_Warn_G_", "i_Warn_S_", "i_Warn_vL1P_", "i_Warn_")
    ]
    round_rules = {col: 4 for dep in deplist for col in (dep, f"P_{dep}")}
    round_rules.update({"up1_vs_dn5": 2, "up3_vs_dn5": 2})

    with report_writer(excel_path) as writer:
        for name, data in (("warn_yr", outyear_df), ("warn_mon", outmon_df)):
            data = data.copy()
            for col in model_cols:
                if col not in data.columns:
                    data[col] = 0
            numeric = data.select_dtypes(include="number").columns
            data[numeric] = data[numeric].fillna(99)
            data.round(round_rules).to_excel(writer, sheet_name=name, startrow=3, index=False)

        if not char_bymon_df.empty:
            for segment_id in range(1, len(deplist) + 1):
                data = char_bymon_df.loc[char_bymon_df["Segment"] == segment_id].copy()
                if data.empty:
                    continue
                numeric = data.select_dtypes(include="number").columns
                data[numeric] = data[numeric].fillna(99)
                round_rules = {"Bad_F12M": 4, "bad": 4, "prediction": 4}
                round_rules.update({col: 2 for col in data.columns if "char" in col.lower()})
                data.round(round_rules).to_excel(
                    writer, sheet_name=f"seg_{segment_id}", startrow=12, index=False
                )
    print("report1完成", flush=True)


def report2_columns(detail_df, ind_bad, keepvars):
    columns = [
        "Segment", "Target", "Ticket", "YearMon", "Year", "Month",
        "D_mobs", "i_actual", "i_portfolio", "SubCategory", "Close", "Adj_Close",
        "volume", "CapFloat", "voting", "i_up", "i_dn", "up1_vs_dn5", "up3_vs_dn5",
        "yahoo_Sector", "yahoo_Industry", "Investment_Style", "Economic_Moat_adj", "Trend", "Beta",
    ]
    if CATEGORY == "China":
        columns.extend([
            "PE", "PB", "PS", "EIBook", "EISale", "SaleAsset", "AssetBook",
            "ROE", "Growth", "Profit Growth", "Revenue Growth",
        ])
    probability_cols = [ind_bad] + [col for col in detail_df.columns if col.startswith("P_")]
    columns.extend(probability_cols)
    for prefix in ("R_P_", "R_All_P_"):
        columns.extend(col for col in detail_df.columns if col.startswith(prefix))
    columns.extend(col for col in detail_df.columns if "char" in col.lower())
    columns.extend(keepvars)
    return [col for col in dict.fromkeys(columns) if col in detail_df.columns], probability_cols


def write_report2(excel_path, outdata_df, sector_df, deplist, keepvar_dict, segment_ids):
    print(f"report2: {excel_path} ...", flush=True)
    with report_writer(
        excel_path, constant_memory=True, tmpdir=str(TMP_PATH), use_zip64=True
    ) as writer:
        header_format = None
        if CATEGORY != "China":
            header_format = writer.book.add_format({
                "bold": True, "text_wrap": True, "valign": "top", "border": 1,
            })
        for segment_id, detail_df in report_segments(
            outdata_df, sector_df, deplist, keepvar_dict, segment_ids
        ):
            columns, probability_cols = report2_columns(
                detail_df, deplist[segment_id - 1], keepvar_dict.get(segment_id, [])
            )
            decimals = {"up1_vs_dn5": 2, "up3_vs_dn5": 2}
            decimals.update({col: 4 for col in probability_cols})
            worksheet = writer.book.add_worksheet(f"data_{segment_id}")
            worksheet.write_row(12, 0, columns, header_format)
            row_number = 13
            # Convert only a batch of rows at a time, then write in worksheet order.
            for start in range(0, len(detail_df), 2048):
                batch = detail_df.iloc[start:start + 2048][columns].round(decimals)
                batch = batch.astype(object).where(batch.notna(), None)
                for row in batch.itertuples(index=False, name=None):
                    cells = (
                        str(value) if isinstance(value, float) and isinf(value) else value
                        for value in row
                    )
                    worksheet.write_row(row_number, 0, cells)
                    row_number += 1
            print(f"{excel_path.name}: data_{segment_id} 完成", flush=True)
    print(f"{excel_path.name} 完成", flush=True)


# 基础公共列 (keepvar_gen)
keepvar_gen = [
    'Ticket', 'YearMon', 'Year', 'Month', 'mobs', 'D_mobs', 'i_actual',
    'i_portfolio', 'SubCategory', 'Adj_Close', 'volume', 'vAVG_Chg', 'R_End_12m', 'R_End_6m'
]

DEPLIST = [
    'TargetUp_1', 'TargetUp_2', 'TargetUp_6', 'TargetUp_7',
    'TargetDn_1', 'TargetDn_2', 'TargetDn_6', 'TargetDn_7'
]

# 临时运行内存目录设置，防止内存溢出
TMP_PATH = getattr(Yahoo_config, f"TMP_PATH")
TMP_PATH.mkdir(parents=True, exist_ok=True)
os.environ["TMPDIR"] = str(TMP_PATH)
os.environ["TEMP"] = str(TMP_PATH)
os.environ["TMP"] = str(TMP_PATH)
tempfile.tempdir = str(TMP_PATH)

EndDate = getattr(Yahoo_config, f"EndDate")
CATEGORY = getattr(Yahoo_config, f"CATEGORY")
PATH_TXT = getattr(Yahoo_config, f"{CATEGORY}_PATH_TXT")
sector_df = pd.read_excel(getattr(Yahoo_config, f"PATH_sector"),na_filter=False)

keepvar_dict = getattr(Yahoo_config,f"{CATEGORY}_keepvar_dict")
varList_dict = getattr(Yahoo_config,f"{CATEGORY}_varList_dict")

PORTFOLIO_LIST = getattr(Yahoo_config,f"{CATEGORY}_PORTFOLIO_LIST")
BENCHMARKS = getattr(Yahoo_config,f"{CATEGORY}_BENCHMARKS")
# 忽略除以0和无效值警告，不影响数据
np.seterr(divide='ignore', invalid='ignore')

def main():
    global pathOut

    output = Yahoo_config.RUN_OUTPUT_DIR
    pathOut = str(output) + "/"
    market_country = {"TSX": "Canada", "SnP": "US", "China": "China"}
    market_sector = sector_df.loc[sector_df["Country"] == market_country[CATEGORY]].copy()
    scored_file = output / f"sc_scored_all_201306_{EndDate}.xlsx"
    monthly_file = output / f"sc_outMon_201306_{EndDate}.xlsx"
    yearly_file = output / f"sc_outYear_201306_{EndDate}.xlsx"
    scored_outputs = [scored_file, monthly_file, yearly_file]
    scored_outputs.extend(
        output / "sc.scored_subfolders" / f"sc.scored_{EndDate}_{i}.xlsx"
        for i in range(1, len(DEPLIST) + 1)
    )

    char_all_file = output / f"sc_char_all_201306_{EndDate}.xlsx"
    char_month_file = output / f"sc_char_byMon_201306_{EndDate}.xlsx"
    report1_file = output / f"reporting_1_{EndDate}.xlsx"
    detail_parts = [("2a", range(1, 5)), ("2b", range(5, 9))] if CATEGORY == "China" else [
        ("2", range(1, 9))
    ]
    missing_details = [
        (output / f"reporting_{part}_{EndDate}.xlsx", segment_ids)
        for part, segment_ids in detail_parts
        if not workbook_is_complete(output / f"reporting_{part}_{EndDate}.xlsx")
    ]
    needs_char_all = not workbook_is_complete(char_all_file)
    needs_char_month = not workbook_is_complete(char_month_file)
    needs_report1 = not workbook_is_complete(report1_file)

    if all(workbook_is_complete(file) for file in scored_outputs):
        print(f"使用 {CATEGORY} {EndDate} 已有评分产物，跳过模型评分", flush=True)
        if not (needs_char_all or needs_char_month or needs_report1 or missing_details):
            return
        out_data_df = (
            pd.read_excel(scored_file, dtype={"SubCategory": str}, keep_default_na=False, na_values=[""])
            if needs_char_all or needs_char_month or missing_details else None
        )
        out_mon_df = pd.read_excel(monthly_file)
        out_year_df = pd.read_excel(yearly_file) if needs_report1 else None
    else:
        end_dt = datetime.strptime(EndDate, "%Y%m")
        actual_dt = end_dt - relativedelta(months=12)
        actual_date = max(198001, int(actual_dt.strftime("%Y%m")))
        print(f"EndDate: {EndDate}")
        print(f"计算得出的 ACTUAL_DATE: {actual_date}")
        raw_data = pd.read_feather(output / "sc.Target_Cat_3.feather")
        score = main_scoring_process(raw_data, int(EndDate), actual_date, PORTFOLIO_LIST)
        del raw_data
        out_data_df, out_mon_df, out_year_df = warnSign_batch(score, DEPLIST, BENCHMARKS, EndDate)
        del score

    if needs_char_all or needs_char_month:
        char_all, char_by_month = reporting_batch(
            out_data_df, out_mon_df, market_sector, DEPLIST, keepvar_dict, oot=1
        )
        for needed, file, frame in (
            (needs_char_all, char_all_file, char_all),
            (needs_char_month, char_month_file, char_by_month),
        ):
            if needed:
                with report_writer(file) as writer:
                    frame.to_excel(writer, index=False)
        print("[char_all] 和 [char_byMon] 已生成！", flush=True)
    elif needs_report1:
        char_by_month = pd.read_excel(char_month_file)

    if needs_report1:
        write_report1(report1_file, out_year_df, out_mon_df, char_by_month, DEPLIST)
    for path, segment_ids in missing_details:
        write_report2(path, out_data_df, market_sector, DEPLIST, keepvar_dict, segment_ids)
    print("Process Completed.", flush=True)


if __name__ == "__main__":
    main()
