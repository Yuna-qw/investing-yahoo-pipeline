import pandas as pd
import numpy as np
from pathlib import Path
import os
import re
from datetime import datetime
from dateutil.relativedelta import relativedelta
import Inv_config
import tempfile
import openpyxl
from openpyxl.styles import Border, PatternFill

def score_batch(df, model_idx, dep_name, path_txt):
    """
    df: 输入数据
    model_idx: 模型索引 (1-8)
    dep_name: 目标变量名 (如 TargetUp_1)
    path_txt: pe文件存放路径
    category: 类别 (TSX)
    """
    pe_filename = f"pe_stk_{dep_name}.txt"
    pe_path = os.path.join(path_txt, pe_filename)

    if not os.path.exists(pe_path):
        print(f"Warning: {pe_filename} not found. Skipping.")
        return df

    with open(pe_path, 'r') as f:
        sas_code = f.read()

    # 用正则精准提取 eta = 到 它的分号 之间的内容
    # re.S 让点号 . 可以匹配换行符
    match = re.search(r'eta\s*=\s*(.*?);', sas_code, re.S | re.I)
    if not match:
        print(f"Error: Could not find 'eta =' formula in {pe_filename}")
        return df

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
        print(f"Error scoring {dep_name}: {e}")
        print(f"Failed Formula snapshot: {formula}")
        raise e
    return df



def main_scoring_process(df, end_date, actual_date, portfolio_list):

    print("Step 1: Starting Data Pre-processing...")

    print(f"原始数据量: {len(df)}")

    #  (D_mobs >= 61) & (201306 < date <= &EndDate.) & (YearMon >= Date_abnRet_valid_60)
    mask = (df['D_mobs'] >= 61) & \
           (df['YearMon'] > 201306) & \
           (df['YearMon'] <= end_date)& \
           (df["Directory"] != "Bonds")

    df = df[mask].copy()
    print(f"过滤条件后的数据量: {len(df)}")

    df['i_actual'] = (df['YearMon'] <= actual_date).astype(int)
    df['i_portfolio'] = df['Subcategory'].isin(portfolio_list).astype(int)

    # --- Step 2: 循环执行 8 个模型的变换与打分 ---
    print("Step 2: Starting Transformation and Scoring...")
    scored_results = []

    for i in range(1, 9):
        print(f"Processing Model {i}...")

        # 调用对应的变换函数 (transformation_1 到 transformation_8)
        trans_map = getattr(Inv_config, f"{CATEGORY}_trans_map")
        if i in trans_map:
            df_model = trans_map[i](df.copy())
        else:
            df_model = df.copy()

        dep_name = DEPLIST[i - 1]
        p_col = f"P_{dep_name}"

        # 打分
        df_scored= score_batch(df_model, i, dep_name, PATH_TXT)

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
    df_model[dep_name] = pd.to_numeric(df_model[dep_name], errors="coerce")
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
        df_summary = df_summary.sort_values(by=sort_keys)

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
        df_summary = df_summary.drop(columns=['P_lag'])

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
    out_data_df = out_data_df.sort_values(by=['YearMon','Subcategory'], ascending=[True,True])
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

def reporting_batch(outdata_df, outmon_df, deplist, keepvar_dict, oot=1):
    all_summary_list = []
    all_bymon_list = []
    rpt_sc_dict = {}

    if keepvar_dict is None:
        keepvar_dict = {}
    outmon_df.columns = outmon_df.columns.str.strip()

    close_df = pd.read_excel(
        pathOut + f'01_combine_{CATEGORY}.xlsx',
        usecols=["Subcategory", "Date", "Price"]
    )
    close_df.rename(
        columns={'Date': 'YearMon', 'Price': 'Close'}, inplace=True
    )
    close_df = close_df.drop_duplicates(subset=["Subcategory", "YearMon"])

    # outdata_df 左连接一列close
    processed_df = pd.merge(
        outdata_df,
        close_df[["Subcategory", "YearMon", "Close"]],
        on=["Subcategory", "YearMon"],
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

    # 循环 8 个 Segment
    for idx, bad_var in enumerate(deplist, start=1):
        segment_id = idx
        p_bad_var = f"P_{bad_var}"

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
        char_seg_maps = getattr(Inv_config,f"{CATEGORY}_char_seg_maps")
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
        i=12
        for n in range(1, i):
            if f"char{n}" not in score_all.columns:
                score_all[f"char{n}"] = np.nan
            if f"charWgt{n}" not in score_all.columns:
                score_all[f"charWgt{n}"] = np.nan


        if "Subcategory" in score_all.columns:
            score_all["Subcategory"] = score_all["Subcategory"].astype(str).str.strip()
        if "Ticket" in score_all.columns and "YearMon" in score_all.columns:
            score_all = score_all.sort_values(["Ticket", "YearMon"])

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
                score_all = score_all.drop(columns=["lag_up1_vs_dn5"])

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

        char_cols = [f"char{n}" for n in range(1, i)] + [
            f"charWgt{n}" for n in range(1, i)
        ]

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
                    "Subcategory",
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
        )

        for c in expected_cols:
            if c not in score_all.columns:
                score_all[c] = np.nan

        score_all = score_all.reset_index(drop=True)
        rpt_sc_dict[segment_id] = score_all[expected_cols].copy()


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
            mon_report = mon_report.rename(
                columns={bad_var: "bad", p_bad_var: "prediction"})
            mon_report = mon_report.rename(
                columns={c: f"{c}_Mean" for c in char_cols if c in mon_report.columns})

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

            mon_report = mon_report.drop(
                columns=["Year", "Month", "D_mobs", "mobs"],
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

    full_char_mean_cols = []
    for num in range(1, i):
        full_char_mean_cols.append(f"char{num}_Mean")
    for num in range(1, i):
        full_char_mean_cols.append(f"charWgt{num}_Mean")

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

    return char_all_df, char_by_mon_df, rpt_sc_dict

def find_header_row_openpyxl(ws, max_scan_rows=25):
  """自动扫描前 max_scan_rows 行，返回非空纯文本单元格最多那一行的行号 (1-based) 及列名列表"""
  best_row_idx = 1
  max_text_count = -1
  header_names = []

  for r_idx in range(1, min(ws.max_row, max_scan_rows) + 1):
    row_vals = [
        ws.cell(row=r_idx, column=c_idx).value
        for c_idx in range(1, ws.max_column + 1)
    ]
    # 统计纯文本单元格数量（排除 None、空字符串以及纯数字/布尔值）
    text_count = sum(
        1
        for v in row_vals
        if isinstance(v, str)
        and v.strip() != ""
        and not v.strip().replace(".", "", 1).isdigit()
    )
    if text_count > max_text_count:
      max_text_count = text_count
      best_row_idx = r_idx
      header_names = row_vals

  return best_row_idx, header_names


def fill_reporting_template(
    template_dir,
    category,
    report_type,
    data_dict,
    output_path,
    round_rules_map=None,
):
  """读取指定模板文件，自动定位各 Sheet 表头，并将对应 DataFrame 数据填入表头下一行。

  :param template_dir: 模板文件夹路径，例如 r"...\\reporting_template"
  :param category: 市场分类，如 "Investing" 等
  :param report_type: 报告类型，传入 "1", "2"
  :param data_dict: 字典，格式为 {sheet_name: df}，例如 {"warn_yr": warn_year_df,
    "seg_1": seg1_df}
  :param output_path: 最终导出的 Excel 文件路径
  :param round_rules_map: 可选字典，格式为 {sheet_name: {col: decimals}}
    用于独立控制每个 sheet 的保留小数位数
  """
  EMPTY_BORDER = Border()
  EMPTY_FILL = PatternFill(fill_type=None)

  # 动态解析模板文件名
  if category == "China" and str(report_type).lower() in ["2a", "2b"]:
    template_filename = (
        f"{category}_reporting_{str(report_type).lower()}_template.xlsx"
    )
  else:
    template_filename = f"{category}_reporting_{report_type}_template.xlsx"

  template_path = os.path.join(template_dir, template_filename)
  if not os.path.exists(template_path):
    raise FileNotFoundError(f"找不到对应的模板文件: {template_path}")

  print(f"正在加载模板: {template_path} ...")
  wb = openpyxl.load_workbook(template_path)

  for sheet_name, df in data_dict.items():
    if df is None or df.empty:
      print(f"  跳过 {sheet_name} 数据为空")
      continue

    if sheet_name not in wb.sheetnames:
      print(f"  模板中不存在工作表 '{sheet_name}'，已跳过")
      continue

    ws = wb[sheet_name]

    #  自动检索表头行
    header_row_idx, template_headers = find_header_row_openpyxl(ws)
    data_start_row = header_row_idx + 1
    print(
        f"  -> Sheet [{sheet_name}]: 识别到表头在第 {header_row_idx} 行，将从第"
        f" {data_start_row} 行开始填充 ({len(df)} 行数据)"
    )

    # 清理模板中表头下方可能残留的旧数据/示例行
    if ws.max_row >= data_start_row:
      ws.delete_rows(data_start_row, ws.max_row - data_start_row + 1)

    #  建立模板列索引映射 (忽略大小写与首尾空格匹配)
    # col_mapping 存储: {模板中的列索引(1-based): df中对应的真实列名}
    df_col_lookup = {str(c).strip().lower(): c for c in df.columns}
    col_mapping = {}
    for c_idx, h_val in enumerate(template_headers, start=1):
      if h_val is not None:
        h_clean = str(h_val).strip().lower()
        if h_clean in df_col_lookup:
          col_mapping[c_idx] = df_col_lookup[h_clean]

    if not col_mapping:
      print(
          f"  [警告] Sheet [{sheet_name}] 的模板表头与 DataFrame"
          " 列名没有任何匹配项！"
      )
      continue

    #  应用小数位数规则（仅针对匹配到的列，避免全表深拷贝）
    matched_df_cols = list(dict.fromkeys(col_mapping.values()))
    sub_df = df[matched_df_cols].copy()

    if round_rules_map and sheet_name in round_rules_map:
      rules = round_rules_map[sheet_name]
      for col, dec in rules.items():
        if col in sub_df.columns and pd.api.types.is_numeric_dtype(sub_df[col]):
          sub_df[col] = sub_df[col].round(dec)

    # 记录每一列在 itertuples 元组中的位置索引，实现 O(1) 极速取值
    col_pos_in_tuple = {
        col_name: idx for idx, col_name in enumerate(matched_df_cols)
    }
    write_plan = [
        (excel_col_idx, col_pos_in_tuple[df_col_name])
        for excel_col_idx, df_col_name in col_mapping.items()
    ]


    #  逐行写入数据，并去掉数据区原有的横线/填充样式
    current_row = data_start_row
    for row_tuple in sub_df.itertuples(index=False, name=None):
        for excel_col_idx, tuple_idx in write_plan:
            val = row_tuple[tuple_idx]
            if pd.isna(val):
                val = None

            cell = ws.cell(row=current_row, column=excel_col_idx, value=val)
            # 保留表头及以上的样式，数据区横线/底纹清掉
            cell.border = EMPTY_BORDER
            cell.fill = EMPTY_FILL

        current_row += 1

    # 如果模板原本在下方有多余的空白行/横线行，超出当前数据末尾的部分删掉
    last_written_row = current_row - 1
    if ws.max_row > last_written_row:
        ws.delete_rows(last_written_row + 1, ws.max_row - last_written_row)


  # 确保输出目录存在并保存
  os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
  print('正在保存..')
  wb.save(output_path)
  wb.close()

  print(f"导出完成: {output_path}\n")



def export_reports_from_template(
    outyear_df,
    outmon_df,
    char_bymon_df,
    rpt_sc_dict,
    start_seg,
    end_seg,
    template_dir,
    excel_path1,
    excel_path2,
):
  cat =  CATEGORY
  tpl_dir = template_dir

  deplist = [
      "TargetUp_1",
      "TargetUp_2",
      "TargetUp_6",
      "TargetUp_7",
      "TargetDn_1",
      "TargetDn_2",
      "TargetDn_6",
      "TargetDn_7",
  ]

  all_model_cols = []
  for d in deplist:
    all_model_cols.extend([
        f"{d}",
        f"P_{d}",
        f"no_{d}",
        f"i_Warn_G_{d}",
        f"i_Warn_S_{d}",
        f"i_Warn_vL1P_{d}",
        f"i_Warn_{d}",
    ])

  warn_year_df = outyear_df.copy()
  warn_month_df = outmon_df.copy()
  char_mon_df = char_bymon_df.copy()

  for col in all_model_cols:
    if col not in warn_year_df.columns:
      warn_year_df[col] = 0
    if col not in warn_month_df.columns:
      warn_month_df[col] = 0

  # 将表中的 NaN 缺失值洗成 99
  for df in [warn_year_df, warn_month_df, char_mon_df]:
    num_cols = df.select_dtypes(include=["number"]).columns
    df[num_cols] = df[num_cols].fillna(99)


  # 导出 Report 1
  if excel_path1:
    print(f"report1 ({cat}): {excel_path1} ...")
    report1_data = {
        "warn_yr": warn_year_df,
        "warn_mon": warn_month_df,
    }
    report1_rounds = {}

    base_round_rules = {f"{d}": 4 for d in deplist}
    base_round_rules.update({f"P_{d}": 4 for d in deplist})
    base_round_rules.update({"up1_vs_dn5": 2, "up3_vs_dn5": 2})

    report1_rounds["warn_yr"] = base_round_rules
    report1_rounds["warn_mon"] = base_round_rules

    for i in range(start_seg, end_seg + 1):
      seg_data = char_mon_df[char_mon_df["Segment"] == i]
      if not seg_data.empty:
        s_name = f"seg_{i}"
        report1_data[s_name] = seg_data

        seg_rounds = {"Bad_F12M": 4, "bad": 4, "prediction": 4}
        seg_rounds.update(
            {c: 2 for c in seg_data.columns if "char" in c.lower()}
        )
        report1_rounds[s_name] = seg_rounds

    fill_reporting_template(
        template_dir=tpl_dir,
        category=cat,
        report_type="1",
        data_dict=report1_data,
        output_path=excel_path1,
        round_rules_map=report1_rounds,
    )
    print("report1完成")


  # 导出 Report 2
  if excel_path2:
    report2_data = {}
    report2_rounds = {}
    for i in range(start_seg, end_seg + 1):
      detail_df = rpt_sc_dict.get(i)
      if detail_df is None:
        print(f"找不到 Segment {i} 的数据缓存")
        continue

      df_filtered = detail_df[detail_df["Segment"].astype(str) == str(i)]
      if df_filtered.empty:
        print(f"过滤后 Segment {i} 的数据为空，请检查输入源！")
        continue

        # 按 YearMon 和 R_P_TargetUp_1 升序排序
      active_sort_cols = [
          c for c in ["YearMon", "R_P_TargetUp_1"] if c in df_filtered.columns
      ]
      if active_sort_cols:
          df_filtered = df_filtered.sort_values(
              by=active_sort_cols, ascending=True
          )

      s_name = f"data_{i}"
      report2_data[s_name] = df_filtered

      ind_bad = deplist[i - 1] if 1 <= i <= len(deplist) else deplist[0]
      p_cols = [ind_bad] + [c for c in df_filtered.columns if c.startswith("P_")]
      rules = {c: 4 for c in p_cols}
      rules.update({"up1_vs_dn5": 2, "up3_vs_dn5": 2})
      report2_rounds[s_name] = rules


    print(
          f"report2 ({cat}): {excel_path2} (Segment {start_seg}-{end_seg}) ..."
    )
    fill_reporting_template(
        template_dir=tpl_dir,
        category=cat,
        report_type="2",
        data_dict=report2_data,
        output_path=excel_path2,
        round_rules_map=report2_rounds,
    )
    print("report 2 完成")


#
# def pandas_to_excel_local(df, writer, sheet_name, start_cell, columns_to_write, OOT=0):
#     """
#     :param df: 数据源 DataFrame
#     :param writer: pd.ExcelWriter 实例
#     :param sheet_name: 写入的 Sheet 名字
#     :param start_cell: 起始单元格，例如 'A4' 或 'AF13'
#     :param columns_to_write: 需要写入的列名列表
#     """
#     # 过滤出表中确实存在的列
#     valid_cols = [c for c in columns_to_write if c in df.columns]
#     if not valid_cols:
#         return
#
#     sub_df = df[valid_cols].copy()
#     #sub_df = sub_df.fillna(99)
#
#     # 解析 Excel 单元格坐标 (例如 "AF13" -> 13行, AF列)
#     # 提取开头的字母部分
#     col_letters = "".join(filter(str.isalpha, start_cell)).upper()
#     # 提取后面的数字部分
#     row_number = int("".join(filter(str.isdigit, start_cell)))
#
#     # 将 Excel 字母列号转换为从 0 开始的数字索引 (A->0, Z->25, AA->26...)
#     col_index = 0
#     for char in col_letters:
#         col_index = col_index * 26 + (ord(char) - ord("A") + 1)
#     col_index -= 1
#
#     # 转换成 pandas 的 startrow 和 startcol (Pandas 从 0 开始算计数)
#     startrow = row_number - 1
#     startcol = col_index
#
#     if OOT == 1:
#         if sheet_name in writer.sheets:
#             worksheet = writer.sheets[sheet_name]
#         else:
#             workbook = writer.book
#             worksheet = workbook.add_worksheet(sheet_name)
#             writer.sheets[sheet_name] = worksheet
#
#         clean_df = sub_df.astype(object).where(sub_df.notna(), None)
#
#         # 写入表头
#         worksheet.write_row(startrow, startcol, clean_df.columns.tolist())
#         # 逐行流式写入数据
#         current_row = startrow + 1
#         for row in clean_df.itertuples(index=False, name=None):
#             worksheet.write_row(current_row, startcol, row)
#             current_row += 1
#
#     else:
#         sub_df.to_excel(
#             writer,
#             sheet_name=sheet_name,
#             startrow=startrow,
#             startcol=startcol,
#             index=False,
#             header=True,
#         )





# def report_to_excel(
#     outyear_df,
#     outmon_df,
#     char_bymon_df,
#     rpt_sc_dict,
#     start_seg,
#     end_seg,
#     keepvar_dict,
#     excel_path1 ,
#     excel_path2,
# ):
#     deplist = [
#         "TargetUp_1",
#         "TargetUp_2",
#         "TargetUp_6",
#         "TargetUp_7",
#         "TargetDn_1",
#         "TargetDn_2",
#         "TargetDn_6",
#         "TargetDn_7",
#     ]
#
#     block_cols_dict = {}
#     all_model_cols = []
#     for d in deplist:
#         cols = [
#             f"{d}",
#             f"P_{d}",
#             f"no_{d}",
#             f"i_Warn_G_{d}",
#             f"i_Warn_S_{d}",
#             f"i_Warn_vL1P_{d}",
#             f"i_Warn_{d}",
#         ]
#         block_cols_dict[d] = cols
#         all_model_cols.extend(cols)
#
#     warn_year_df = outyear_df.copy()
#     warn_month_df = outmon_df.copy()
#     char_mon_df = char_bymon_df.copy()
#
#     for col in all_model_cols:
#         if col not in warn_year_df.columns:
#             warn_year_df[col] = 0
#         if col not in warn_month_df.columns:
#             warn_month_df[col] = 0
#
#     # 将表中的 NaN 缺失值洗成 99
#     for df in [warn_year_df, warn_month_df, char_mon_df]:
#         num_cols = df.select_dtypes(include=["number"]).columns
#         df[num_cols] = df[num_cols].fillna(99)
#
#
#
#     print(f"report1: {excel_path1} ...")
#     with pd.ExcelWriter(excel_path1, engine="xlsxwriter") as writer1:
#         # round_rules
#         round_rules = {}
#         for d in deplist:
#             round_rules[f"{d}"] = 4
#             round_rules[f"P_{d}"] = 4
#         round_rules.update({"up1_vs_dn5": 2, "up3_vs_dn5": 2})
#
#         yr_cols = list(warn_year_df.columns)
#         pandas_to_excel_local(
#             warn_year_df.round(round_rules),
#             writer1,
#             "warn_yr",
#             "A4",
#             yr_cols,
#         )
#
#         mon_cols = list(warn_month_df.columns)
#         pandas_to_excel_local(
#             warn_month_df.round(round_rules),
#             writer1,
#             "warn_mon",
#             "A4",
#             mon_cols,
#         )
#
#
#         for i in range(start_seg, end_seg + 1):
#             seg_data = char_mon_df[char_mon_df["Segment"] == i]
#             if seg_data.empty:
#                 continue
#             sheet_name = f"seg_{i}"
#
#             round_rules = {"Bad_F12M": 4, "bad": 4, "prediction": 4}
#             round_rules.update(
#                 {c: 2 for c in seg_data.columns if "char" in c.lower()}
#             )
#
#             all_export_cols = list(seg_data.columns)
#             pandas_to_excel_local(
#                 seg_data.round(round_rules), writer1, sheet_name, "A13", all_export_cols
#             )
#     print(f"report1完成")
#
#
#     print(f"report2: {excel_path2} ...")
#     # rpt_sc_dict 调整列顺序导出 report2
#     with pd.ExcelWriter(excel_path2, engine="xlsxwriter", engine_kwargs={
#         'options': {'constant_memory': True}}) as writer2:
#         for i in range(start_seg, end_seg + 1):
#             detail_df = rpt_sc_dict.get(i)
#             if detail_df is None:
#                 print(f"找不到 Segment {i} 的数据缓存")
#                 continue
#
#             detail_df_filtered = detail_df[
#                 detail_df["Segment"].astype(str) == str(i)
#                 ].copy()
#
#             if detail_df_filtered.empty:
#                 print(f"过滤后 Segment {i} 的数据为空，请检查输入源！")
#                 continue
#
#             sheet_name = f"data_{i}"
#             ind_bad = deplist[i - 1]
#
#             # 拼接所有 Block 的列名顺序
#             block1_cols = [
#                 "Segment", "Target", "Ticket", "YearMon", "Year", "Month",
#                 "D_mobs", "i_actual", "i_portfolio", "Subcategory", "Close","Adj_Close",
#                 "volume", "CapFloat", "voting", "i_up", "i_dn", "up1_vs_dn5", "up3_vs_dn5"
#             ]
#
#
#             block3_cols = [ind_bad] + [c for c in detail_df_filtered.columns if c.startswith("P_")]
#             if len(block3_cols) == 1:
#                 block3_cols = [ind_bad] + [f"P_{d}" for d in deplist]
#
#             block4_cols = [c for c in detail_df_filtered.columns if c.startswith("R_P_")] or [f"R_P_{d}" for d in
#                                                                                               deplist]
#             block5_cols = [c for c in detail_df_filtered.columns if c.startswith("R_All_P_")] or [f"R_All_P_{d}" for d
#                                                                                                   in deplist]
#
#             # 包含了所有的 char 和 charWgt 列
#             block6_cols = [
#                 c for c in detail_df_filtered.columns if "char" in c.lower()
#             ]
#
#             current_keepvars = keepvar_dict.get(i, [])
#             block7_cols = [c for c in current_keepvars if c in detail_df_filtered.columns]
#
#             # 合并所有需要导出的列（按顺序）
#             all_export_cols = block1_cols + block3_cols + block4_cols + block5_cols + block6_cols + block7_cols
#
#             all_export_cols = list(dict.fromkeys(all_export_cols))
#             all_export_cols = [c for c in all_export_cols if c in detail_df_filtered.columns]
#
#
#             export_df = detail_df_filtered[all_export_cols].copy()
#             # 对指定列 round(2)
#             detail_round_rules = {"up1_vs_dn5": 2, "up3_vs_dn5": 2}
#             for col, decimals in detail_round_rules.items():
#                 if col in export_df.columns:
#                     export_df[col] = export_df[col].round(decimals)
#
#             # 对 block3 (P_ 列及 ind_bad)  round(4)
#             for col in block3_cols:
#                 if col in export_df.columns and pd.api.types.is_numeric_dtype(export_df[col]):
#                     export_df[col] = export_df[col].round(4)
#
#
#             pandas_to_excel_local(
#                 export_df, writer2, sheet_name, "A13", all_export_cols,OOT=1,
#             )
#
#     print("report 2 完成")





# 基础公共列 (keepvar_gen)
keepvar_gen = [
    'Ticket', 'YearMon', 'Year', 'Month', 'mobs', 'D_mobs', 'i_actual',
    'i_portfolio', 'Subcategory', 'Adj_Close', 'volume', 'R_End_12m', 'R_End_6m','FilePath'
]

DEPLIST = [
    'TargetUp_1', 'TargetUp_2', 'TargetUp_6', 'TargetUp_7',
    'TargetDn_1', 'TargetDn_2', 'TargetDn_6', 'TargetDn_7'
]

# 临时运行内存目录设置，防止内存溢出
TMP_PATH = getattr(Inv_config, f"TMP_PATH")
TMP_PATH.mkdir(parents=True, exist_ok=True)
os.environ["TMPDIR"] = str(TMP_PATH)
os.environ["TEMP"] = str(TMP_PATH)
os.environ["TMP"] = str(TMP_PATH)
tempfile.tempdir = str(TMP_PATH)

EndDate = getattr(Inv_config, f"EndDate")
CATEGORY = getattr(Inv_config, f"CATEGORY")
PATH_TXT = getattr(Inv_config, f"PATH_TXT")

keepvar_dict = getattr(Inv_config,f"keepvar_dict")
varList_dict = getattr(Inv_config,f"varList_dict")

PORTFOLIO_LIST = getattr(Inv_config,f"PORTFOLIO_LIST")
BENCHMARKS = getattr(Inv_config,f"BENCHMARKS")
# 忽略除以0和无效值警告，不影响数据
np.seterr(divide='ignore', invalid='ignore')

if __name__ == "__main__":
    pathOut = str(Inv_config.OUTPUT_DIR) + os.sep
    end_dt = datetime.strptime(EndDate, '%Y%m')
    actual_dt = end_dt - relativedelta(months=12)
    ACTUAL_DATE = max(198001, int(actual_dt.strftime('%Y%m')))
    print(f"EndDate: {EndDate}")
    print(f"计算得出的 ACTUAL_DATE: {ACTUAL_DATE}")

    raw_data = pd.read_feather(pathOut + "sc.Target_2.feather")
    score = main_scoring_process(raw_data, int(EndDate), ACTUAL_DATE, PORTFOLIO_LIST)

    out_data_df,out_mon_df,out_year_df = warnSign_batch(
        df_base=score,
        deplist=DEPLIST,
        benchmark_list=BENCHMARKS,
        end_date=EndDate
    )


    char_all, char_byMon,rpt_sc_dict = reporting_batch(
        outdata_df=out_data_df,
        outmon_df=out_mon_df,
        deplist=DEPLIST,
        keepvar_dict=keepvar_dict,
        oot=1
    )

    # 单独某个导出Segment
    # segment_df = rpt_sc_dict.get(2)
    # if segment_df is not None and not segment_df.empty:
    #     output_path = pathOut + "segment_2_check.xlsx"
    #     segment_df.to_excel(output_path, index=False)
    #     print(f"已导出至: {output_path}")

    # 遍历字典导出所有 Segment 到独立文件
    # for key, segment_df in rpt_sc_dict.items():
    #     if segment_df is not None and not segment_df.empty:
    #         output_path = f"{pathOut}segment_{key}_check.xlsx"
    #         segment_df.to_excel(output_path, index=False)
    #         print(f"已导出至: {output_path}")

    char_all.to_excel(pathOut + f"sc_char_all_201306_{EndDate}.xlsx", index=False)
    char_byMon.to_excel(pathOut + f"sc_char_byMon_201306_{EndDate}.xlsx", index=False)
    print("[char_all] 和 [char_byMon] 已生成！")

    # report_to_excel(
    #     outyear_df=out_year_df,
    #     outmon_df=out_mon_df,
    #     char_bymon_df=char_byMon,
    #     rpt_sc_dict=rpt_sc_dict,
    #     start_seg=1,
    #     end_seg=8,
    #     keepvar_dict=keepvar_dict,
    #     excel_path1 =pathOut + f"reporting_1_{EndDate}.xlsx",
    #     excel_path2=pathOut + f"reporting_2_{EndDate}.xlsx",
    # )
    export_reports_from_template(
        outyear_df=out_year_df,
        outmon_df=out_mon_df,
        char_bymon_df=char_byMon,
        rpt_sc_dict=rpt_sc_dict,
        start_seg=1,
        end_seg=8,
        template_dir=r"reporting_template",
        excel_path1=pathOut + f"reporting_1_{EndDate}.xlsx",
        excel_path2=pathOut + f"reporting_2_{EndDate}.xlsx",
    )

    print("Process Completed.")






