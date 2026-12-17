import io
import zipfile
import pandas as pd
import numpy as np
from pathlib import Path
import Inv_config
import os
import pyarrow as pa
import pyarrow.feather as feather
import tempfile



def history(df, symbol_id, no_of_time):
    df = df.sort_values('Date', ascending=False).reset_index(drop=True)

    # 只取前 no_of_time 行
    df = df.head(no_of_time).copy()

    df['Ticket'] = str(symbol_id)
    df['mobs'] = df['TimeNo'] if 'TimeNo' in df.columns else np.nan

    df['YearMon'] = df['Date']

    if 'Subdirectory1' in df.columns and (df['Subdirectory1'] == 'World govern bonds').all():
        df['Adj_High'] = df['Adj_Close']
        df['Adj_Low'] = df['Adj_Close']
    else:
        # SAS: if abs(High/Close)>1.5 or High = . then Adj_High = Adj_Close;
        high_check = (abs(df['High'] / df['Close']) > 1.5) | (df['High'].isna())
        df['Adj_High'] = np.where(high_check,
                                  df['Adj_Close'],
                                  (df['High'] / df['Close']) * df['Adj_Close'])

        # 处理 Adj_Low
        # SAS: if abs(Close/Low)>1.5 or Low = . then Adj_Low = Adj_Close;
        low_check = (abs(df['Close'] / df['Low']) > 1.5) | (df['Low'].isna())
        df['Adj_Low'] = np.where(low_check,
                                 df['Adj_Close'],
                                 (df['Low'] / df['Close']) * df['Adj_Close'])

    return df



def targets(df, target_obs=12):
    df = df.sort_values('Date', ascending=True).reset_index(drop=True)

    # 提取未来窗口 (1 到 12 个月)
    # shift(-i) 在升序序列中代表向未来位移
    f_close_cols = {f'f_c_{i}': df['Adj_Close'].shift(-i) for i in range(1, 13)}
    f_low_cols = {f'f_l_{i}': df['Adj_Low'].shift(-i) for i in range(1, 13)}

    f_close_df = pd.DataFrame(f_close_cols)
    f_low_df = pd.DataFrame(f_low_cols)


    # 未来价格极值
    df['F_high_12m'] = f_close_df.max(axis=1) # 未来12个月最高收盘价
    df['F_high_6m']  = f_close_df.iloc[:, 0:6].max(axis=1)
    df['F_low_12m']  = f_low_df.min(axis=1)   # 未来12个月最低复权低价
    df['F_low_6m']   = f_low_df.iloc[:, 0:6].min(axis=1)


    # 记录最高点、最低点出现在未来第几个月
    df['F_high_12m_date'] = f_close_df.apply(
        lambda row: row.idxmax() if row.notna().any() else np.nan, axis=1
    ).str.extract(r'(\d+)')[0].astype(float)

    df['F_low_12m_date'] = f_low_df.apply(
        lambda row: row.idxmin() if row.notna().any() else np.nan, axis=1
    ).str.extract(r'(\d+)')[0].astype(float)

    df['F_high_6m_date'] = f_close_df.iloc[:, 0:6].apply(
        lambda row: row.idxmax() if row.notna().any() else np.nan, axis=1
    ).str.extract(r'(\d+)')[0].astype(float)

    df['F_low_6m_date'] = f_low_df.iloc[:, 0:6].apply(
        lambda row: row.idxmin() if row.notna().any() else np.nan, axis=1
    ).str.extract(r'(\d+)')[0].astype(float)


    df['R_high_12m'] = df['F_high_12m'] / df['Adj_Close'] - 1
    df['R_high_6m']  = df['F_high_6m'] / df['Adj_Close'] - 1
    df['R_low_12m']  = df['F_low_12m'] / df['Adj_Close'] - 1
    df['R_low_6m']   = df['F_low_6m'] / df['Adj_Close'] - 1

    # 期末收益率
    df['R_End_12m'] = df['Adj_Close'].shift(-12) / df['Adj_Close'] - 1
    df['R_End_6m']  = df['Adj_Close'].shift(-6) / df['Adj_Close'] - 1
    df['R_End']     = df['Adj_Close'].shift(-target_obs) / df['Adj_Close'] - 1

    for suffix, thres in [('1', 0.5), ('2', 1.0), ('6', 0.5), ('7', 1.0)]:
        df[f'TargetUp_{suffix}'] = np.where(df[f'R_high_{"12m" if suffix in "12" else "6m"}'].isna(), np.nan,
                                           (df[f'R_high_{"12m" if suffix in "12" else "6m"}'] >= thres).astype(float))

    for suffix, thres in [('1', -0.5), ('2', -0.7), ('6', -0.5), ('7', -0.7)]:
        df[f'TargetDn_{suffix}'] = np.where(df[f'R_low_{"12m" if suffix in "12" else "6m"}'].isna(), np.nan,
                                           (df[f'R_low_{"12m" if suffix in "12" else "6m"}'] <= thres).astype(float))


    return df


def PastHistory(df, past_date=120):
    df = df.sort_values('Date', ascending=True).reset_index(drop=True)
    df['D_mobs'] = df.index + 1

    new_cols_dict = {}
    for i in range(1, past_date + 1):
        lag_steps = i - 1
        new_cols_dict[f'P_AdjClose_{i}'] = df['Adj_Close'].shift(lag_steps)
        new_cols_dict[f'P_AdjHigh_{i}'] = df['Adj_High'].shift(lag_steps)
        new_cols_dict[f'P_AdjLow_{i}'] = df['Adj_Low'].shift(lag_steps)

        if 'i_range_LePct10' in df.columns:
            new_cols_dict[f'P_Range_P10_{i}'] = df['i_range_LePct10'].shift(lag_steps)
        if 'i_range_GePct90' in df.columns:
            new_cols_dict[f'P_Range_P90_{i}'] = df['i_range_GePct90'].shift(lag_steps)

    new_cols_df = pd.DataFrame(new_cols_dict)
    df = pd.concat([df, new_cols_df], axis=1)

    for p in [120, 60, 36, 24, 12]:
        col_name = f'P_AdjClose_{p}'
        df[f'i_trendup_{p}'] = np.where(
            (df['D_mobs'] >= p) & (df[col_name] > 0),
            (df['Adj_Close'] / df[col_name] > 1).astype(float),
            np.nan
        )

    cols = ["Terms", "Macro_Bond", "Macro_Equity", "Country"]
    df[cols] = df[cols].astype(str).replace({"nan": "", "None": ""})
    columns = [
        'NoCombine', 'Subcategory', 'Ticket', 'YearMon', 'mobs', 'D_mobs',
        'Adj_Close', 'Adj_High', 'Adj_Low', 'volume', 'TargetUp_1', 'TargetUp_2',
        'TargetUp_6', 'TargetUp_7', 'TargetDn_1', 'TargetDn_2', 'TargetDn_6',
        'TargetDn_7', 'Futures', 'Country', 'Terms_year', 'Terms', 'Macro_Bond',
        'Macro_Equity', 'Name_investing', 'Directory', 'Subdirectory1', 'FilePath',
        'Yield_price', 'Yield', 'i_data', 'i_event', 'i_extremeValue',
        'i_yield_price', 'i_missing', 'i_dup', 'Year', 'Month', 'Price', 'Date', 'Range', 'Range_Max', 'Range_Mean', 'Range_Min',
        'Range_P1', 'Range_P5', 'Range_P10', 'Range_P90', 'Range_P95', 'Range_P99',
        'Range_StdDev', 'i_range_LePct5', 'i_range_LePct10', 'i_range_GePct90',
        'i_range_GePct95', 'i_range_GePct99', 'F_high_12m', 'F_high_6m',
        'F_low_12m', 'F_low_6m', 'F_high_12m_date', 'F_low_12m_date',
        'F_high_6m_date', 'F_low_6m_date', 'R_high_12m', 'R_high_6m',
        'R_low_12m', 'R_low_6m', 'R_End_12m', 'R_End_6m', 'R_End','i_trendup_120', 'i_trendup_60', 'i_trendup_36',
        'i_trendup_24', 'i_trendup_12'
    ]
    df = df[[c for c in columns if c in df.columns]]

    return df




def high_low(df):
    df = df.sort_values('Date').reset_index(drop=True)
    df['D_mobs'] = df.index + 1

    periods = [120, 60, 36, 24, 12]

    for p in periods:
        df[f'P{p}_high'] = df['Adj_High'].rolling(window=p, min_periods=p).max()
        df[f'P{p}_low'] = df['Adj_Low'].rolling(window=p, min_periods=p).min()
        df[f'P{p}_Range'] = df[f'P{p}_high'] - df[f'P{p}_low']

        if 'i_range_LePct10' in df.columns:
            df[f'P{p}_Single_range_p10_cnt'] = df['i_range_LePct10'].rolling(window=p, min_periods=p).sum()
        if 'i_range_GePct90' in df.columns:
            df[f'P{p}_Single_range_p90_cnt'] = df['i_range_GePct90'].rolling(window=p, min_periods=p).sum()

        df[f'P{p}_CurLow_pct'] = ((df['Adj_Close'] - df[f'P{p}_low']) * 100 /
                                  (df[f'P{p}_high'] - df[f'P{p}_low']).replace(0, np.nan))


        df[f'i_P{p}_high'] = (df[f'P{p}_high'] == df['Adj_High']).astype(float)
        df[f'i_P{p}_low'] = (df[f'P{p}_low'] == df['Adj_Low']).astype(float)
        mask_missing = df[f'P{p}_high'].isna()
        df.loc[mask_missing, [f'i_P{p}_high', f'i_P{p}_low']] = np.nan

        df[f'P{p}_high_pct'] = (df[f'P{p}_high'] * 100 / df['Adj_Close'])
        df[f'P{p}_low_pct'] = (df[f'P{p}_low'] * 100 / df['Adj_Close'])

        #只有特定周期 (120, 36, 12) 才计算的 Date 和 Cnt 指标
        if p in [120, 36, 12]:
            # 1 代表本月，p 代表 p 个月前
            df[f'P_P{p}_high_date'] = df['Adj_High'].rolling(window=p, min_periods=p).apply(
                lambda x: p - np.where(x == np.max(x))[0][0], raw=True).fillna(0)
            df[f'P_P{p}_low_date'] = df['Adj_Low'].rolling(window=p, min_periods=p).apply(
                lambda x: p - np.where(x == np.min(x))[0][0], raw=True).fillna(0)

            # 计算 Cnt (触及极值的累积次数)
            # 只有当 D_mobs >= p + p - 1 时才有值，否则为 NaN
            cnt_threshold = p + p - 1
            raw_high_cnt = df[f'i_P{p}_high'].rolling(window=p, min_periods=p).sum()
            raw_low_cnt = df[f'i_P{p}_low'].rolling(window=p, min_periods=p).sum()

            df[f'P{p}_high_cnt'] = np.where(df['D_mobs'] >= cnt_threshold, raw_high_cnt, np.nan)
            df[f'P{p}_low_cnt'] = np.where(df['D_mobs'] >= cnt_threshold, raw_low_cnt, np.nan)

    return df


def aroon(df, past_date=25, aroon_past_date=10, up_thresh=80, dn_thresh=80):
    df = df.sort_values('Date').reset_index(drop=True).copy()

    threshold_mobs = past_date + aroon_past_date - 1
    d_mobs = pd.Series(df.index + 1, index=df.index, name='D_mobs')

    rolling_h = df['Adj_High'].rolling(
        window=past_date, min_periods=past_date
    )
    rolling_l = df['Adj_Low'].rolling(
        window=past_date, min_periods=past_date
    )

    # 找到最旧的索引
    def get_sas_date(x, mode='max'):
        clean = np.round(x, 10)
        val = np.max(clean) if mode == 'max' else np.min(clean)
        idxs = np.where(clean == val)[0]
        return past_date - idxs[0]

    high_date = rolling_h.apply(
        lambda x: get_sas_date(x, 'max'), raw=True
    )
    low_date = rolling_l.apply(
        lambda x: get_sas_date(x, 'min'), raw=True
    )

    aroon_up = (past_date - high_date) / past_date * 100
    aroon_dn = (past_date - low_date) / past_date * 100


    # Aroon 过去区间最高值和最低值
    aroon_up_high = aroon_up.rolling(
        window=aroon_past_date,
        min_periods=aroon_past_date
    ).max()

    aroon_up_low = aroon_up.rolling(
        window=aroon_past_date,
        min_periods=aroon_past_date
    ).min()

    aroon_dn_high = aroon_dn.rolling(
        window=aroon_past_date,
        min_periods=aroon_past_date
    ).max()

    aroon_dn_low = aroon_dn.rolling(
        window=aroon_past_date,
        min_periods=aroon_past_date
    ).min()


    #  Tgt_cnt & Tgt_high_date
    def get_tgt_metrics(window, high_val, thresh):
        if np.isnan(window).any() or pd.isna(high_val):
            return (np.nan, np.nan)

        cnt = 0
        tgt_date = 0.0

        for i_sas in range(aroon_past_date, 0, -1):
            val = window[aroon_past_date - i_sas]

            if val >= thresh:
                cnt += 1

                if val >= high_val:
                    tgt_date = float(i_sas)

        return (float(cnt), tgt_date)

    def calculate_tgt_metrics(aroon_values, rolling_high, thresh):
        results = []

        for i in range(len(df)):
            start = max(0, i - aroon_past_date + 1)

            window = aroon_values.iloc[start:i + 1].to_numpy()
            high_val = rolling_high.iloc[i]

            results.append(
                get_tgt_metrics(window, high_val, thresh)
            )

        return pd.DataFrame(
            results,
            index=df.index,
            columns=['cnt', 'date']
        )

    res_up = calculate_tgt_metrics(
        aroon_up, aroon_up_high, up_thresh
    )

    res_dn = calculate_tgt_metrics(
        aroon_dn, aroon_dn_high, dn_thresh
    )


    # CurLow_pct
    mask_calc = d_mobs >= threshold_mobs

    diff_up = aroon_up_high - aroon_up_low
    diff_dn = aroon_dn_high - aroon_dn_low

    up_cur_low_pct = pd.Series(
        np.nan, index=df.index, dtype=float
    )

    dn_cur_low_pct = pd.Series(
        np.nan, index=df.index, dtype=float
    )

    up_cur_low_pct.loc[mask_calc] = np.where(
        diff_up.loc[mask_calc] > 0,
        (
            (aroon_up.loc[mask_calc] - aroon_up_low.loc[mask_calc])
            * 100 / diff_up.loc[mask_calc]
        ),
        99999
    )

    dn_cur_low_pct.loc[mask_calc] = np.where(
        diff_dn.loc[mask_calc] > 0,
        (
            (aroon_dn.loc[mask_calc] - aroon_dn_low.loc[mask_calc])
            * 100 / diff_dn.loc[mask_calc]
        ),
        99999
    )


    # 过去区间最高价和最低价
    past_high = df['Adj_High'].rolling(
        window=past_date, min_periods=past_date
    ).max()

    past_low = df['Adj_Low'].rolling(
        window=past_date, min_periods=past_date
    ).min()


    new_cols = pd.DataFrame({
        f'P{past_date}_high': past_high,
        f'P{past_date}_low': past_low,
        f'P{past_date}_high_date': high_date,
        f'P{past_date}_low_date': low_date,

        'AroonUp': aroon_up,
        'AroonDn': aroon_dn,

        'AroonUp_high': aroon_up_high,
        'AroonUp_low': aroon_up_low,
        'AroonDn_high': aroon_dn_high,
        'AroonDn_low': aroon_dn_low,

        'AroonUp_Tgt_cnt': res_up['cnt'],
        'AroonDn_Tgt_cnt': res_dn['cnt'],

        f'AroonUp_Tgt_P{aroon_past_date}_high_date': res_up['date'],
        f'AroonDn_Tgt_P{aroon_past_date}_high_date': res_dn['date'],

        'AroonUp_CurLow_pct': up_cur_low_pct,
        'AroonDn_CurLow_pct': dn_cur_low_pct
    }, index=df.index)


    target_columns = new_cols.columns.tolist()
    df = df.drop(
        columns=[c for c in target_columns if c in df.columns]
    )
    df = pd.concat([df, new_cols], axis=1)

    return df



def atr(df, tr_p=10, atr_p=10):
    original_cols = df.columns.tolist()
    df = df.sort_values('Date').reset_index(drop=True).copy()
    mobs = (df.index + 1).values
    adj_close = df['Adj_Close'].values
    adj_high = df['Adj_High'].values
    adj_low = df['Adj_Low'].values

    tr_col = f'TR_{tr_p}'
    tr_rp_col = f'TR_{tr_p}_range_pct'
    atr_col = f'ATR_{atr_p}'
    atr_rp_col = f'ATR_{atr_p}_range_pct'

    new_cols = {}

    # TR
    p_adj_close_shift = pd.Series(adj_close).shift(1).values
    tr_val = np.maximum(
        adj_high - adj_low,
        np.maximum(np.abs(adj_high - p_adj_close_shift), np.abs(adj_low - p_adj_close_shift))
    )
    new_cols[tr_col] = np.where(mobs >= 2, tr_val, np.nan)
    new_cols[tr_rp_col] = np.where(mobs >= 2, tr_val * 100 / adj_low, np.nan)

    #  ATR
    atr_vals = np.full(len(df), np.nan)
    atr_rp_vals = np.full(len(df), np.nan)
    start_smooth = tr_p + 1  # 如 10+1=11

    lag_atr = np.nan
    lag_atr_rp = np.nan
    tr_arr = new_cols[tr_col]
    tr_rp_arr = new_cols[tr_rp_col]

    for i in range(len(df)):
        if mobs[i] == start_smooth:
            atr_vals[i] = np.mean(tr_arr[i - (tr_p - 1): i + 1])
            atr_rp_vals[i] = np.mean(tr_rp_arr[i - (tr_p - 1): i + 1])
        elif mobs[i] > start_smooth:
            atr_vals[i] = (lag_atr * (tr_p - 1) + tr_arr[i]) / tr_p
            atr_rp_vals[i] = (lag_atr_rp * (tr_p - 1) + tr_rp_arr[i]) / tr_p

        lag_atr = atr_vals[i]
        lag_atr_rp = atr_rp_vals[i]

    new_cols[atr_col] = atr_vals
    new_cols[atr_rp_col] = atr_rp_vals

    # 极值
    limit_extreme = tr_p + atr_p  # 如 10+10=20
    ser_atr = pd.Series(atr_vals)
    hi = ser_atr.rolling(window=atr_p).max().values
    lo = ser_atr.rolling(window=atr_p).min().values

    new_cols[f'{atr_col}_high'] = np.where(mobs >= limit_extreme, hi, np.nan)
    new_cols[f'{atr_col}_low'] = np.where(mobs >= limit_extreme, lo, np.nan)


    diff = hi - lo
    new_cols[f'{atr_col}_CurLow_pct'] = np.where(
        (mobs >= limit_extreme) & (diff != 0),
        (atr_vals - lo) * 100 / diff,
        np.nan
    )


    limit_cnt = limit_extreme + 1
    up_cnt, dn_cnt = np.full(len(df), np.nan), np.full(len(df), np.nan)
    h_date, l_date = np.full(len(df), np.nan), np.full(len(df), np.nan)

    for i in range(len(df)):
        if mobs[i] >= limit_cnt:
            win = atr_vals[i - atr_p: i + 1]  # 取 P1 到 P_n+1
            c_hi, c_lo = new_cols[f'{atr_col}_high'][i], new_cols[f'{atr_col}_low'][i]

            u, d = 0, 0
            for j in range(1, atr_p + 1):
                p_curr, p_prev = win[-j], win[-(j + 1)]
                if p_curr > p_prev: u += 1
                if p_curr < p_prev: d += 1
                if p_curr >= c_hi: h_date[i] = j
                if p_curr <= c_lo: l_date[i] = j

            up_cnt[i], dn_cnt[i] = u, d

    new_cols[f'{atr_col}_Up_cnt'] = up_cnt
    new_cols[f'{atr_col}_Dn_cnt'] = dn_cnt
    new_cols[f'ATR_P{atr_p}_high_date'] = h_date
    new_cols[f'ATR_P{atr_p}_low_date'] = l_date

    new_df = pd.DataFrame(new_cols)
    final_order = [
        tr_col, tr_rp_col, atr_col, atr_rp_col,
        f'{atr_col}_high', f'{atr_col}_low', f'{atr_col}_CurLow_pct',
        f'{atr_col}_Up_cnt', f'{atr_col}_Dn_cnt',
        f'ATR_P{atr_p}_high_date', f'ATR_P{atr_p}_low_date'
    ]

    return pd.concat([df[original_cols], new_df[final_order]], axis=1)

def CommodityChannelIndex(df, tp_p=20, cci_p=20, constant=0.015, up_bound=100, dn_bound=-100):
    df = df.sort_values('Date').reset_index(drop=True)
    df['D_mobs'] = df.index + 1
    df['TP'] = (df['Adj_High'] + df['Adj_Low'] + df['Adj_Close']) / 3

    # SAS: D_mobs >= 20 时开始计算
    # std(of P_TP_1 - P_TP_20) 是滑动窗口的标准差 (ddof=1)
    rolling_tp = df['TP'].rolling(window=tp_p, min_periods=tp_p)
    df['mean_TP'] = rolling_tp.mean()
    df['std_TP'] = rolling_tp.std()  # Pandas 默认 ddof=1，对齐 SAS

    df['CCI'] = np.where(
        df['D_mobs'] >= tp_p,
        (df['TP'] - df['mean_TP']) / (df['std_TP'] * constant),
        np.nan
    )


    # D_mobs >= 20 - 1 + 20 = 39
    limit_39 = tp_p - 1 + cci_p
    rolling_cci = df['CCI'].rolling(window=cci_p, min_periods=cci_p)

    df['CCI_high'] = np.where(df['D_mobs'] >= limit_39, rolling_cci.max(), np.nan)
    df['CCI_low'] = np.where(df['D_mobs'] >= limit_39, rolling_cci.min(), np.nan)

    # CCI_CurLow_pct
    diff_cci = df['CCI_high'] - df['CCI_low']
    df['CCI_CurLow_pct'] = np.where(
        (df['D_mobs'] >= limit_39) & (diff_cci != 0),
        (df['CCI'] - df['CCI_low']) * 100 / diff_cci,
        np.nan
    )

    # 计数与日期逻辑
    def get_cci_metrics(window, c_high, c_low):
        # window 长度为 20 (P1-P20)
        if np.isnan(window).any(): return [np.nan] * 4

        up_tgt_cnt = 0
        dn_tgt_cnt = 0
        h_date = 0
        l_date = 0

        # SAS: %do i = 1 %to 20
        # window[-1] 是 P1, window[0] 是 P20
        for i in range(1, 21):
            val = window[-i]

            if val > up_bound:
                up_tgt_cnt += 1
                if val >= c_high: h_date = i

            if val < dn_bound:
                dn_tgt_cnt += 1
                if val <= c_low: l_date = i

        return [float(up_tgt_cnt), float(dn_tgt_cnt), float(h_date), float(l_date)]

    # 准备存储列
    res_cols = ['CCI_Up_Tgt_cnt', 'CCI_Dn_Tgt_cnt', 'CCI_Tgt_P20_high_date', 'CCI_Tgt_P20_low_date']
    for col in res_cols: df[col] = np.nan

    # 只有 mobs >= 39 才执行循环逻辑
    mask_39 = df['D_mobs'] >= limit_39

    results = []
    for i in range(len(df)):
        if mask_39[i]:
            win = df['CCI'].values[i - cci_p + 1: i + 1]
            results.append(get_cci_metrics(win, df['CCI_high'].values[i], df['CCI_low'].values[i]))
        else:
            results.append([np.nan] * 4)

    df[res_cols] = results


    # 只保留必要的列或清理中间变量
    return df.drop(columns=['mean_TP', 'std_TP'])




def DirectionalMovementIndex(df, dm_p=14, di_p=14):
    original_cols = df.columns.tolist()
    df = df.sort_values('Date').reset_index(drop=True).copy()
    mobs = (df.index + 1).values

    #  DM
    p_h = df['Adj_High'].shift().values
    p_l = df['Adj_Low'].shift().values
    up_m = df['Adj_High'].values - p_h
    down_m = p_l - df['Adj_Low'].values

    dm_p_val = np.where((up_m > down_m) & (up_m > 0), up_m, 0)
    dm_n_val = np.where((down_m > up_m) & (down_m > 0), down_m, 0)
    dm_p_val[mobs < 2] = np.nan
    dm_n_val[mobs < 2] = np.nan

    # Wilder 平滑
    def wilder(vals, period, start_mobs):
        res = np.full(len(vals), np.nan)
        if len(vals) < start_mobs: return res
        res[start_mobs - 1] = np.mean(vals[start_mobs - period: start_mobs])
        for i in range(start_mobs, len(vals)):
            res[i] = (res[i - 1] * (period - 1) + vals[i]) / period
        return res

    adm_p = wilder(dm_p_val, dm_p, 15)
    adm_n = wilder(dm_n_val, dm_p, 15)

    # 准备新列字典
    new_data = {}
    new_data['DI_P'] = 100 * adm_p / df['ATR_14'].values
    new_data['DI_N'] = 100 * adm_n / df['ATR_14'].values
    new_data['DI_PnN_range_pct'] = new_data['DI_P'] - new_data['DI_N']

    dx = 100 * np.abs(new_data['DI_P'] - new_data['DI_N']) / (new_data['DI_P'] + new_data['DI_N'])
    new_data['ADX'] = wilder(dx, di_p, 28)
    new_data['ADX_DIN_range_pct'] = new_data['ADX'] - new_data['DI_N']

    # 极值计算
    for prefix, limit in [('DI_P', 28), ('DI_N', 28), ('ADX', 41)]:
        rol = pd.Series(new_data[prefix]).rolling(window=di_p)
        new_data[f'{prefix}_high'] = np.where(mobs >= limit, rol.max(), np.nan)
        new_data[f'{prefix}_low'] = np.where(mobs >= limit, rol.min(), np.nan)
        # CurLow_pct
        diff = new_data[f'{prefix}_high'] - new_data[f'{prefix}_low']
        new_data[f'{prefix}_CurLow_pct'] = np.where(diff > 0,
                                                    (new_data[prefix] - new_data[f'{prefix}_low']) * 100 / diff, np.nan)


    cnt_cols = ['DI_P_Up_cnt', 'DI_P_Dn_cnt', 'DI_P_P14_high_date', 'DI_P_P14_low_date',
                'DI_N_Up_cnt', 'DI_N_Dn_cnt', 'DI_N_P14_high_date', 'DI_N_P14_low_date',
                'ADX_Up_cnt', 'ADX_Dn_cnt', 'ADX_P14_high_date', 'ADX_P14_low_date', 'ADX_gt_DIPnN_cnt']
    for c in cnt_cols: new_data[c] = np.full(len(df), np.nan)


    for i in range(len(df)):
        m = mobs[i]
        if m >= 29:
            for pre in ['DI_P', 'DI_N']:
                win = new_data[pre][i - 14: i + 1]
                h, l = new_data[f'{pre}_high'][i], new_data[f'{pre}_low'][i]
                for j in range(1, 15):
                    curr, prev = win[-j], win[-(j + 1)]
                    if curr >= h: new_data[f'{pre}_P14_high_date'][i] = j
                    if curr <= l: new_data[f'{pre}_P14_low_date'][i] = j
                    if curr > prev and prev > 0: new_data[f'{pre}_Up_cnt'][i] = np.nansum(
                        [new_data[f'{pre}_Up_cnt'][i], 1])
                    if curr < prev and prev > 0: new_data[f'{pre}_Dn_cnt'][i] = np.nansum(
                        [new_data[f'{pre}_Dn_cnt'][i], 1])
        if m >= 41:
            win, dip_w, din_w = new_data['ADX'][i - 14:i + 1], new_data['DI_P'][i - 14:i + 1], new_data['DI_N'][
                                                                                               i - 14:i + 1]
            h, l = new_data['ADX_high'][i], new_data['ADX_low'][i]
            for j in range(1, 15):
                curr = win[-j]
                if curr >= h: new_data['ADX_P14_high_date'][i] = j
                if curr <= l: new_data['ADX_P14_low_date'][i] = j

            if m >= 42:
                for j in range(1, 15):
                    curr, prev = win[-j], win[-(j + 1)]
                    if curr > prev +1e-6 and prev > 0: new_data['ADX_Up_cnt'][i] = np.nansum([new_data['ADX_Up_cnt'][i], 1])
                    if curr < prev -1e-6 and prev > 0: new_data['ADX_Dn_cnt'][i] = np.nansum([new_data['ADX_Dn_cnt'][i], 1])
                    if curr > dip_w[-j] and curr > din_w[-j]: new_data['ADX_gt_DIPnN_cnt'][i] = np.nansum(
                        [new_data['ADX_gt_DIPnN_cnt'][i], 1])

    final_order = [
        'DI_P', 'DI_N', 'DI_PnN_range_pct', 'DI_P_high', 'DI_P_low', 'DI_N_high', 'DI_N_low',
        'DI_P_P14_high_date', 'DI_P_P14_low_date', 'DI_N_P14_high_date', 'DI_N_P14_low_date',
        'DI_P_CurLow_pct', 'DI_N_CurLow_pct', 'DI_P_Up_cnt', 'DI_P_Dn_cnt', 'DI_N_Up_cnt', 'DI_N_Dn_cnt',
        'ADX', 'ADX_DIN_range_pct', 'ADX_high', 'ADX_low', 'ADX_CurLow_pct', 'ADX_P14_high_date',
        'ADX_P14_low_date', 'ADX_gt_DIPnN_cnt', 'ADX_Up_cnt', 'ADX_Dn_cnt'
    ]
    new_df = pd.DataFrame(new_data)

    return pd.concat([df[original_cols], new_df[final_order]], axis=1)




def SimpleMovingAvg(df, sma1_p=20, sma2_p=10, sma_p=20):
    original_cols = df.columns.tolist()
    df = df.sort_values('Date').reset_index(drop=True).copy()
    mobs = (df.index + 1).values
    adj_close = df['Adj_Close'].values

    s1_n = f'SMA_{sma1_p}'
    s2_n = f'SMA_{sma2_p}'
    diff_n = f'SMAdiff_{sma1_p}n{sma2_p}'
    diff_short_n = f'SMAdif_{sma1_p}n{sma2_p}'

    new_cols = {}

    # SMA 与 差值
    s1_val = df['Adj_Close'].rolling(window=sma1_p).mean().values.copy()
    s2_val = df['Adj_Close'].rolling(window=sma2_p).mean().values.copy()
    s1_val[mobs < sma1_p] = np.nan
    s2_val[mobs < sma2_p] = np.nan

    diff_val = s2_val - s1_val

    new_cols[s1_n] = s1_val
    new_cols[s2_n] = s2_val
    new_cols[diff_n] = diff_val

    new_cols[f'{s1_n}_pct'] = s1_val * 100 / adj_close
    new_cols[f'{s2_n}_pct'] = s2_val * 100 / adj_close
    new_cols[f'{diff_n}_pct'] = diff_val * 100 / adj_close

    limit_extreme = max(sma1_p, sma2_p)  + sma_p-1

    # 定义计算组：(原始数据, 极值前缀, 是否是差值组)
    groups = [
        (s1_val, s1_n, False),
        (s2_val, s2_n, False),
        (diff_val, diff_short_n, True)
    ]

    for src_data, pre, is_diff in groups:
        rol = pd.Series(src_data).rolling(window=sma_p)
        hi = np.where(mobs >= limit_extreme, rol.max(), np.nan)
        lo = np.where(mobs >= limit_extreme, rol.min(), np.nan)

        new_cols[f'{pre}_high'] = hi
        new_cols[f'{pre}_low'] = lo
        new_cols[f'{pre}_high_pct'] = hi * 100 / adj_close
        new_cols[f'{pre}_low_pct'] = lo * 100 / adj_close

        # 特殊处理差值组的 CurLow_pct
        diff_range = hi - lo
        if is_diff:
            new_cols[f'{diff_n}_CurLow_pct'] = np.where(diff_range > 0, (src_data - lo) * 100 / diff_range, np.nan)
        else:
            new_cols[f'{pre}_CurLow_pct'] = np.where(diff_range > 0, (src_data - lo) * 100 / diff_range, np.nan)


    cnt_names = [
        f'{s1_n}_P{sma_p}_high_date', f'{s1_n}_P{sma_p}_low_date',
        f'{s2_n}_P{sma_p}_high_date', f'{s2_n}_P{sma_p}_low_date',
        f'{diff_short_n}_P{sma_p}_high_date', f'{diff_short_n}_P{sma_p}_low_date',
        f'{diff_short_n}_pos_cnt',
        f'{s1_n}_Up_cnt', f'{s1_n}_Dn_cnt',
        f'{s2_n}_Up_cnt', f'{s2_n}_Dn_cnt',
        f'{diff_short_n}_Up_cnt', f'{diff_short_n}_Dn_cnt'
    ]
    for c in cnt_names: new_cols[c] = np.full(len(df), np.nan)

    limit_cnt = limit_extreme
    for i in range(len(df)):
        if mobs[i] >= limit_cnt:
            for src_data, pre, is_diff in groups:
                win = src_data[i - sma_p: i + 1]
                h_val, l_val = new_cols[f'{pre}_high'][i], new_cols[f'{pre}_low'][i]

                for j in range(1, sma_p + 1):
                    curr, prev = win[-j], win[-(j + 1)]
                    if curr >= h_val : new_cols[f'{pre}_P{sma_p}_high_date'][i] = j
                    if curr <= l_val : new_cols[f'{pre}_P{sma_p}_low_date'][i] = j

                    if is_diff and curr > 0: new_cols[f'{pre}_pos_cnt'][i] = np.nansum(
                        [new_cols[f'{pre}_pos_cnt'][i], 1])

        if mobs[i] >= limit_cnt + 1:
            for src_data, pre, is_diff in groups:
                # 获取当前窗口
                win = src_data[i - sma_p: i + 1]

                # 初始化当前位置为 0
                up_count = 0
                dn_count = 0

                for j in range(1, sma_p + 1):
                    curr, prev = win[-j], win[-(j + 1)]
                    # 这里的比较会自动跳过 NaN
                    if curr > prev : up_count += 1
                    if curr < prev : dn_count += 1

                new_cols[f'{pre}_Up_cnt'][i] = up_count
                new_cols[f'{pre}_Dn_cnt'][i] = dn_count


    final_order = [
        s1_n, f'{s1_n}_pct', s2_n, f'{s2_n}_pct', diff_n, f'{diff_n}_pct',
        f'{s1_n}_high', f'{s2_n}_high', f'{diff_short_n}_high',
        f'{s1_n}_low', f'{s2_n}_low', f'{diff_short_n}_low',
        f'{s1_n}_CurLow_pct', f'{s2_n}_CurLow_pct', f'{diff_n}_CurLow_pct',
        f'{s1_n}_high_pct', f'{s2_n}_high_pct', f'{diff_short_n}_high_pct',
        f'{s1_n}_low_pct', f'{s2_n}_low_pct', f'{diff_short_n}_low_pct',
        f'{s1_n}_P{sma_p}_high_date', f'{s1_n}_P{sma_p}_low_date',
        f'{s2_n}_P{sma_p}_high_date', f'{s2_n}_P{sma_p}_low_date',
        f'{diff_short_n}_P{sma_p}_high_date', f'{diff_short_n}_P{sma_p}_low_date',
        f'{diff_short_n}_pos_cnt',
        f'{s1_n}_Up_cnt', f'{s1_n}_Dn_cnt', f'{s2_n}_Up_cnt', f'{s2_n}_Dn_cnt',
        f'{diff_short_n}_Up_cnt', f'{diff_short_n}_Dn_cnt'
    ]
    new_df = pd.DataFrame(new_cols)

    return pd.concat([df[original_cols], new_df[final_order]], axis=1)




def ExponentialMovingAvg(df, ema1_p=20, ema2_p=10, ema_p=20):
    original_cols = df.columns.tolist()
    df = df.sort_values('Date').reset_index(drop=True).copy()
    mobs = (df.index + 1).values
    adj_close = df['Adj_Close'].values

    e1_n = f'EMA_{ema1_p}'
    e2_n = f'EMA_{ema2_p}'
    diff_n = f'EMAdiff_{ema1_p}n{ema2_p}'  # 双 f
    diff_short_n = f'EMAdif_{ema1_p}n{ema2_p}'  # 单 f

    new_cols = {}

    # EMA 递归计算
    def calculate_ema(series, period):
        ema = np.full(len(series), np.nan)
        if len(series) < period: return ema
        # 起点：D_mobs == period 时，EMA = SMA
        sma_start = series[:period].mean()
        ema[period - 1] = sma_start
        # 递归：EMA = (Close - prev_EMA) * (2/(n+1)) + prev_EMA
        multiplier = 2 / (period + 1)
        for i in range(period, len(series)):
            ema[i] = (series[i] - ema[i - 1]) * multiplier + ema[i - 1]
        return ema

    e1_val = calculate_ema(adj_close, ema1_p)
    e2_val = calculate_ema(adj_close, ema2_p)

    new_cols[e1_n] = e1_val
    new_cols[e2_n] = e2_val
    new_cols[f'{e1_n}_pct'] = e1_val * 100 / adj_close
    new_cols[f'{e2_n}_pct'] = e2_val * 100 / adj_close

    # EMAdiff
    diff_val = e2_val - e1_val
    diff_val[mobs < max(ema1_p, ema2_p)] = np.nan
    new_cols[diff_n] = diff_val
    new_cols[f'{diff_n}_pct'] = diff_val * 100 / adj_close

    # 极值
    limit_extreme = max(ema1_p, ema2_p) - 1 + ema_p

    # 计算组：数据源, 前缀, 是否差异项
    groups = [(e1_val, e1_n, False), (e2_val, e2_n, False), (diff_val, diff_short_n, True)]

    for src_data, pre, is_diff in groups:
        rol = pd.Series(src_data).rolling(window=ema_p)
        hi = np.where(mobs >= limit_extreme, rol.max(), np.nan)
        lo = np.where(mobs >= limit_extreme, rol.min(), np.nan)

        new_cols[f'{pre}_high'] = hi
        new_cols[f'{pre}_low'] = lo
        new_cols[f'{pre}_high_pct'] = hi * 100 / adj_close
        new_cols[f'{pre}_low_pct'] = lo * 100 / adj_close

        diff_range = hi - lo
        if is_diff:
            new_cols[f'{diff_n}_CurLow_pct'] = np.where(diff_range > 0, (src_data - lo) * 100 / diff_range, np.nan)
        else:
            new_cols[f'{pre}_CurLow_pct'] = np.where(diff_range > 0, (src_data - lo) * 100 / diff_range, np.nan)


    cnt_names = [
        f'{e1_n}_P{ema_p}_high_date', f'{e1_n}_P{ema_p}_low_date',
        f'{e2_n}_P{ema_p}_high_date', f'{e2_n}_P{ema_p}_low_date',
        f'{diff_short_n}_P{ema_p}_high_date', f'{diff_short_n}_P{ema_p}_low_date',
        f'{diff_short_n}_pos_cnt',
        f'{e1_n}_Up_cnt', f'{e1_n}_Dn_cnt', f'{e2_n}_Up_cnt', f'{e2_n}_Dn_cnt',
        f'{diff_short_n}_Up_cnt', f'{diff_short_n}_Dn_cnt'
    ]
    for c in cnt_names: new_cols[c] = np.full(len(df), np.nan)

    for i in range(len(df)):
        if mobs[i] >= limit_extreme:
            for src_data, pre, is_diff in groups:
                # 极值日期与正值计数 (当前到过去 ema_p-1 天)
                win_p = src_data[i - (ema_p - 1): i + 1]
                h_val, l_val = new_cols[f'{pre}_high'][i], new_cols[f'{pre}_low'][i]

                for idx, val in enumerate(reversed(win_p)):
                    day_lag = idx + 1
                    if val >= h_val: new_cols[f'{pre}_P{ema_p}_high_date'][i] = day_lag
                    if val <= l_val: new_cols[f'{pre}_P{ema_p}_low_date'][i] = day_lag
                    if is_diff and val > 0: new_cols[f'{pre}_pos_cnt'][i] = np.nansum(
                        [new_cols[f'{pre}_pos_cnt'][i], 1])

        # 趋势计数 (需比极值窗口多 1 天来比较 curr/prev)
        if mobs[i] >= limit_extreme + 1:
            for src_data, pre, is_diff in groups:
                win_trend = src_data[i - ema_p: i + 1]
                for j in range(ema_p):
                    curr, prev = win_trend[-(j + 1)], win_trend[-(j + 2)]
                    if not np.isnan(prev):
                        if curr > prev: new_cols[f'{pre}_Up_cnt'][i] = np.nansum([new_cols[f'{pre}_Up_cnt'][i], 1])
                        if curr < prev: new_cols[f'{pre}_Dn_cnt'][i] = np.nansum([new_cols[f'{pre}_Dn_cnt'][i], 1])


    final_order = [
        e1_n, f'{e1_n}_pct', e2_n, f'{e2_n}_pct', diff_n, f'{diff_n}_pct',
        f'{e1_n}_high', f'{e2_n}_high', f'{diff_short_n}_high',
        f'{e1_n}_low', f'{e2_n}_low', f'{diff_short_n}_low',
        f'{e1_n}_CurLow_pct', f'{e2_n}_CurLow_pct', f'{diff_n}_CurLow_pct',
        f'{e1_n}_high_pct', f'{e2_n}_high_pct', f'{diff_short_n}_high_pct',
        f'{e1_n}_low_pct', f'{e2_n}_low_pct', f'{diff_short_n}_low_pct',
        f'{e1_n}_P{ema_p}_high_date', f'{e1_n}_P{ema_p}_low_date',
        f'{e2_n}_P{ema_p}_high_date', f'{e2_n}_P{ema_p}_low_date',
        f'{diff_short_n}_P{ema_p}_high_date', f'{diff_short_n}_P{ema_p}_low_date',
        f'{diff_short_n}_pos_cnt',
        f'{e1_n}_Up_cnt', f'{e1_n}_Dn_cnt', f'{e2_n}_Up_cnt', f'{e2_n}_Dn_cnt',
        f'{diff_short_n}_Up_cnt', f'{diff_short_n}_Dn_cnt'
    ]
    new_df = pd.DataFrame(new_cols)

    return pd.concat([df[original_cols], new_df[final_order]], axis=1)


def MovingAvgTrend(df, short_p=5, mid_p=10, long_p=20):
    original_cols = df.columns.tolist()
    # copy 一份，避免碎片化警告
    df = df.copy()
    mobs = (df.index + 1).values

    s_s, s_m, s_l = f'SMA_{short_p}', f'SMA_{mid_p}', f'SMA_{long_p}'
    e_s, e_m, e_l = f'EMA_{short_p}', f'EMA_{mid_p}', f'EMA_{long_p}'

    prefix_s = f'SMA_{short_p}_{mid_p}_{long_p}'
    prefix_e = f'EMA_{short_p}_{mid_p}_{long_p}'

    # 准备一个字典存放新列，避免频繁插入 df
    new_data = {}

    # 趋势判定 (生成 0/1 数组)
    # 使用 .values 提升计算速度并减少碎片化触发
    s_up = np.where((df[s_s].values > df[s_m].values) & (df[s_m].values > df[s_l].values) & (df[s_l].notna()), 1, 0)
    s_dn = np.where((df[s_s].values < df[s_m].values) & (df[s_m].values < df[s_l].values) & (df[s_l].notna()), 1, 0)
    e_up = np.where((df[e_s].values > df[e_m].values) & (df[e_m].values > df[e_l].values) & (df[e_l].notna()), 1, 0)
    e_dn = np.where((df[e_s].values < df[e_m].values) & (df[e_m].values < df[e_l].values) & (df[e_l].notna()), 1, 0)

    new_data[f'{prefix_s}_up'] = s_up
    new_data[f'{prefix_s}_down'] = s_dn
    new_data[f'{prefix_e}_up'] = e_up
    new_data[f'{prefix_e}_down'] = e_dn

    # 计数函数
    def get_counts(up_arr, dn_arr, is_swing=False):
        n = len(up_arr)
        cnts = np.zeros(n, dtype=int)
        cur = 0
        for i in range(n):
            if mobs[i] < long_p:
                cur = 0
            else:
                if is_swing:
                    # 震荡逻辑：既非多头也非空头
                    condition = (up_arr[i] == 0 and dn_arr[i] == 0)
                else:
                    # 单向趋势逻辑：对应的 arr 为 1 (注意调用时传对应的 arr)
                    condition = (up_arr[i] == 1)

                if condition:
                    cur += 1
                else:
                    cur = 0
            cnts[i] = cur
        return cnts

    # SMA
    new_data[f'{prefix_s}_up_cnt'] = get_counts(s_up, None, is_swing=False)
    new_data[f'{prefix_s}_down_cnt'] = get_counts(s_dn, None, is_swing=False)
    new_data[f'{prefix_s}_swing_cnt'] = get_counts(s_up, s_dn, is_swing=True)

    # EMA
    new_data[f'{prefix_e}_up_cnt'] = get_counts(e_up, None, is_swing=False)
    new_data[f'{prefix_e}_down_cnt'] = get_counts(e_dn, None, is_swing=False)
    new_data[f'{prefix_e}_swing_cnt'] = get_counts(e_up, e_dn, is_swing=True)

    #  合并
    new_df = pd.DataFrame(new_data, index=df.index)
    # 定义输出顺序
    final_order = [
        f'{prefix_s}_up', f'{prefix_s}_down',
        f'{prefix_e}_up', f'{prefix_e}_down',
        f'{prefix_s}_up_cnt', f'{prefix_s}_down_cnt', f'{prefix_s}_swing_cnt',
        f'{prefix_e}_up_cnt', f'{prefix_e}_down_cnt', f'{prefix_e}_swing_cnt'
    ]

    #转换为整数
    for col in final_order:
        new_df[col] = new_df[col].astype(pd.Int64Dtype())

    return pd.concat([df[original_cols], new_df[final_order]], axis=1)




def KeltnerChannels(df, ema_p=20, atr_p=10, mult=2):
    """
    参数:
    ema_p: EMA 周期 (如 30)
    atr_p: ATR 周期 (如 10)
    mult:  乘数 (如 2)
    """
    original_cols = df.columns.tolist()
    df = df.copy()
    mobs = (df.index + 1).values
    adj_close = df['Adj_Close'].values
    adj_high = df['Adj_High'].values
    adj_low = df['Adj_Low'].values

    ema_col = f'EMA_{ema_p}'
    atr_col = f'ATR_{atr_p}'

    if ema_col not in df.columns or atr_col not in df.columns:
        raise KeyError(f"找不到依赖列 {ema_col} 或 {atr_col}。请先运行对应的 EMA 和 ATR 函数。")

    up_n, low_n, range_n = 'KelUpLine', 'KelLowLine', 'KelRange'
    pre = f'_{ema_p}'
    new_data = {}

    #   (Threshold: D_mobs >= max(ema_p, atr_p + 1))
    limit_base = max(ema_p, atr_p + 1)

    kel_up = df[ema_col].values + (mult * df[atr_col].values)
    kel_low = df[ema_col].values - (mult * df[atr_col].values)
    kel_range = kel_up - kel_low

    mask_base = mobs >= limit_base
    new_data[up_n] = np.where(mask_base, kel_up, np.nan)
    new_data[low_n] = np.where(mask_base, kel_low, np.nan)
    new_data[range_n] = np.where(mask_base, kel_range, np.nan)

    new_data[f'{up_n}_pct'] = np.where(mask_base, kel_up * 100 / adj_close, np.nan)
    new_data[f'{low_n}_pct'] = np.where(mask_base, kel_low * 100 / adj_close, np.nan)
    new_data[f'{range_n}_pct'] = np.where(mask_base, kel_range * 100 / adj_close, np.nan)

    limit_extreme = limit_base - 1 + ema_p
    # 定义需要计算极值的组
    groups = [(kel_up, up_n), (kel_low, low_n), (kel_range, range_n)]

    for val_arr, name in groups:
        ser = pd.Series(val_arr)
        hi = ser.rolling(window=ema_p).max().values
        lo = ser.rolling(window=ema_p).min().values

        new_data[f'{name}{pre}_high'] = np.where(mobs >= limit_extreme, hi, np.nan)
        new_data[f'{name}{pre}_low'] = np.where(mobs >= limit_extreme, lo, np.nan)

        # CurLow_pct
        diff = hi - lo
        new_data[f'{name}{pre}_CurLow_pct'] = np.where(
            (mobs >= limit_extreme) & (diff != 0),
            (val_arr - lo) * 100 / diff, np.nan
        )

        # High/Low pct
        new_data[f'{name}{pre}_high_pct'] = np.where(mobs >= limit_extreme, hi * 100 / adj_close, np.nan)
        new_data[f'{name}{pre}_low_pct'] = np.where(mobs >= limit_extreme, lo * 100 / adj_close, np.nan)

    # 循环逻辑：日期、Break_cnt、Up/Dn_cnt
    limit_cnt = limit_extreme + 1

    # 初始化
    for name in [up_n, low_n, range_n]:
        new_data[f'{name}{pre}_high_date'] = np.full(len(df), np.nan)
        new_data[f'{name}{pre}_low_date'] = np.full(len(df), np.nan)
        new_data[f'{name}{pre}_Up_cnt'] = np.full(len(df), np.nan)
        new_data[f'{name}{pre}_Dn_cnt'] = np.full(len(df), np.nan)

    new_data[f'KelUpLineBreak{pre}_cnt'] = np.full(len(df), np.nan)
    new_data[f'KelLowLineBreak{pre}_cnt'] = np.full(len(df), np.nan)

    for i in range(len(df)):
        if mobs[i] >= limit_extreme:
            # 极值日期与突破计数 (P1-P_ema_p)
            for val_arr, name in groups:
                win = val_arr[i - (ema_p - 1): i + 1]
                h_val, l_val = new_data[f'{name}{pre}_high'][i], new_data[f'{name}{pre}_low'][i]

                for j in range(1, ema_p + 1):
                    if win[-j] >= h_val: new_data[f'{name}{pre}_high_date'][i] = j
                    if win[-j] <= l_val: new_data[f'{name}{pre}_low_date'][i] = j


            up_break, low_break = 0, 0
            win_high = adj_high[i - (ema_p - 1): i + 1]
            win_low = adj_low[i - (ema_p - 1): i + 1]
            win_upline = kel_up[i - (ema_p - 1): i + 1]
            win_lowline = kel_low[i - (ema_p - 1): i + 1]

            for j in range(ema_p):
                if win_high[j] > win_upline[j]: up_break += 1
                if win_low[j] < win_lowline[j]: low_break += 1
            new_data[f'KelUpLineBreak{pre}_cnt'][i] = up_break
            new_data[f'KelLowLineBreak{pre}_cnt'][i] = low_break


        if mobs[i] >= limit_cnt:
            for val_arr, name in groups:
                win_t = val_arr[i - ema_p: i + 1]
                u_c, d_c = 0, 0
                for j in range(1, ema_p + 1):
                    if win_t[-j] > win_t[-(j + 1)]: u_c += 1
                    if win_t[-j] < win_t[-(j + 1)]: d_c += 1
                new_data[f'{name}{pre}_Up_cnt'][i] = u_c
                new_data[f'{name}{pre}_Dn_cnt'][i] = d_c


    new_df = pd.DataFrame(new_data, index=df.index)
    final_order = [
        'KelUpLine', 'KelLowLine', 'KelRange', 'KelUpLine_pct', 'KelLowLine_pct', 'KelRange_pct',
        f'KelUpLine{pre}_high', f'KelLowLine{pre}_high', f'KelRange{pre}_high',
        f'KelUpLine{pre}_low', f'KelLowLine{pre}_low', f'KelRange{pre}_low',
        f'KelUpLine{pre}_CurLow_pct', f'KelLowLine{pre}_CurLow_pct', f'KelRange{pre}_CurLow_pct',
        f'KelUpLine{pre}_high_pct', f'KelLowLine{pre}_high_pct', f'KelRange{pre}_high_pct',
        f'KelUpLine{pre}_low_pct', f'KelLowLine{pre}_low_pct', f'KelRange{pre}_low_pct',
        f'KelUpLine{pre}_high_date', f'KelUpLine{pre}_low_date',
        f'KelLowLine{pre}_high_date', f'KelLowLine{pre}_low_date',
        f'KelRange{pre}_high_date', f'KelRange{pre}_low_date',
        f'KelUpLineBreak{pre}_cnt', f'KelLowLineBreak{pre}_cnt',
        f'KelUpLine{pre}_Up_cnt', f'KelUpLine{pre}_Dn_cnt',
        f'KelLowLine{pre}_Up_cnt', f'KelLowLine{pre}_Dn_cnt',
        f'KelRange{pre}_Up_cnt', f'KelRange{pre}_Dn_cnt'
    ]

    return pd.concat([df[original_cols], new_df[final_order]], axis=1)




def macd(df, ema1_p=26, ema2_p=12, signal_p=9):
    mobs = np.arange(1, len(df) + 1)
    original_cols = df.columns.tolist()
    adj_close = df['Adj_Close'].values
    pre = f'_{ema1_p}'
    res = {}


    def calc_sas_ema(arr, p):
        ema = np.full(len(arr), np.nan)
        for i in range(len(arr)):
            m = i + 1
            if m == p:
                ema[i] = np.mean(arr[:p])
            elif m > p:
                ema[i] = (arr[i] - ema[i - 1]) * (2 / (p + 1)) + ema[i - 1]
        return ema

    ema26 = calc_sas_ema(adj_close, ema1_p)
    ema12 = calc_sas_ema(adj_close, ema2_p)
    ema_diff = ema12 - ema26

    res[f'SMA_{ema1_p}'] = pd.Series(adj_close).rolling(ema1_p).mean()
    res[f'EMA_{ema1_p}'] = ema26
    res[f'SMA_{ema2_p}'] = pd.Series(adj_close).rolling(ema2_p).mean()
    res[f'EMA_{ema2_p}'] = ema12
    res[f'EMAdiff_{ema1_p}n{ema2_p}'] = ema_diff
    res['MACD'] = ema_diff
    res['MACD_pct'] = np.where(adj_close != 0, ema_diff * 100 / adj_close, np.nan)


    signal_arr = np.full(len(df), np.nan)
    start_sig_idx = ema1_p + signal_p - 1
    if len(df) >= start_sig_idx:
        signal_arr[start_sig_idx - 1] = np.mean(ema_diff[ema1_p - 1: start_sig_idx])
        for i in range(start_sig_idx, len(df)):
            signal_arr[i] = (ema_diff[i] - signal_arr[i - 1]) * (2 / (signal_p + 1)) + signal_arr[i - 1]

    res['Signal'] = signal_arr
    macd_h = ema_diff - signal_arr
    res['MACD_H'] = macd_h
    res['Signal_pct'] = np.where(adj_close != 0, signal_arr * 100 / adj_close, np.nan)
    res['MACD_H_pct'] = np.where(adj_close != 0, macd_h * 100 / adj_close, np.nan)


    def get_max_date(w):
        if np.isnan(w).all():
            return np.nan
        w_clean = np.round(w, 10)
        return float(ema1_p - np.nanargmax(w_clean))

    def get_min_date(w):
        if np.isnan(w).all():
            return np.nan
        w_clean = np.round(w, 10)
        return float(ema1_p - np.nanargmin(w_clean))

    limit_sig = ema1_p+ ema1_p - 1

    targets = [
        ('MACD', ema_diff),
        ('Signal', signal_arr),
        ('MACD_H', macd_h)
    ]

    for name, arr in targets:
        #找到该指标自身的第一行有效行 (MACD=26, Signal=34)
        valid_idx = np.where(~np.isnan(arr))[0]
        if len(valid_idx) == 0: continue
        first_val_row = valid_idx[0] + 1

        limit = ema1_p+ ema1_p - 1

        p_lag = pd.Series(arr)
        roll = p_lag.rolling(window=ema1_p, min_periods=1)

        hi = roll.max()
        lo = roll.min()


        res[f'{name}{pre}_high'] = np.where(mobs >= limit, hi, np.nan)
        res[f'{name}{pre}_low'] = np.where(mobs >= limit, lo, np.nan)
        diff = hi - lo
        res[f'{name}{pre}_CurLow_pct'] = np.where((mobs >= limit) & (diff > 0), (arr - lo) * 100 / diff, np.nan)
        res[f'{name}{pre}_high_pct'] = np.where((mobs >= limit) & (adj_close != 0), hi * 100 / adj_close, np.nan)
        res[f'{name}{pre}_low_pct'] = np.where((mobs >= limit) & (adj_close != 0), lo * 100 / adj_close, np.nan)

        res[f'{name}{pre}_high_date'] = np.where(mobs >= limit, roll.apply(get_max_date, raw=True), np.nan)
        res[f'{name}{pre}_low_date'] = np.where(mobs >= limit, roll.apply(get_min_date, raw=True), np.nan)

        pos_raw = (p_lag > 0).rolling(ema1_p).sum()
        res[f'{name}{pre}_pos_cnt'] = np.where(mobs >= limit, pos_raw, np.nan)

        diff_lag = pd.Series(arr).diff()
        res[f'{name}{pre}_Up_cnt'] = np.where(mobs >= limit + 1, (diff_lag > 1e-6).rolling(ema1_p).sum(), np.nan)
        res[f'{name}{pre}_Dn_cnt'] = np.where(mobs >= limit + 1, (diff_lag < -1e-6).rolling(ema1_p).sum(), np.nan)

    # 同向计数
    m_p, h_p = pd.Series( ema_diff), pd.Series(macd_h)
    s_up = ((m_p > 0) & (h_p > 0)).rolling(ema1_p).sum()
    s_dn = ((m_p < 0) & (h_p < 0)).rolling(ema1_p).sum()
    res['MACD_MACDH_sameUp_cnt'] = np.where(mobs >= limit_sig, s_up, np.nan)
    res['MACD_MACDH_sameDn_cnt'] = np.where(mobs >= limit_sig, s_dn, np.nan)

    ordered_cols = [
        f'SMA_{ema1_p}', f'EMA_{ema1_p}', f'SMA_{ema2_p}', f'EMA_{ema2_p}', f'EMAdiff_{ema1_p}n{ema2_p}',
        'MACD', 'MACD_pct', 'Signal', 'MACD_H', 'Signal_pct', 'MACD_H_pct',
        f'MACD{pre}_high', f'Signal{pre}_high', f'MACD_H{pre}_high',
        f'MACD{pre}_low', f'Signal{pre}_low', f'MACD_H{pre}_low',
        f'MACD{pre}_CurLow_pct', f'Signal{pre}_CurLow_pct', f'MACD_H{pre}_CurLow_pct',
        f'MACD{pre}_high_pct', f'Signal{pre}_high_pct', f'MACD_H{pre}_high_pct',
        f'MACD{pre}_low_pct', f'Signal{pre}_low_pct', f'MACD_H{pre}_low_pct',
        f'MACD{pre}_high_date', f'MACD{pre}_low_date', f'Signal{pre}_high_date', f'Signal{pre}_low_date',
        f'MACD_H{pre}_high_date', f'MACD_H{pre}_low_date',
        f'MACD{pre}_pos_cnt', f'Signal{pre}_pos_cnt', f'MACD_H{pre}_pos_cnt',
        'MACD_MACDH_sameUp_cnt', 'MACD_MACDH_sameDn_cnt',
        f'MACD{pre}_Up_cnt', f'MACD{pre}_Dn_cnt', f'Signal{pre}_Up_cnt', f'Signal{pre}_Dn_cnt',
        f'MACD_H{pre}_Up_cnt', f'MACD_H{pre}_Dn_cnt'
    ]
    res_df = pd.DataFrame(res, index=df.index).reindex(columns=ordered_cols)

    return pd.concat([df[original_cols], res_df[ordered_cols]], axis=1)

def roc(df, past_p=12, roc_p=12, up_bound=15, dn_bound=15):

    original_cols = df.columns.tolist()
    adj_close = df['Adj_Close'].values
    new_data = {}
    mobs = np.arange(1, len(df) + 1)

    p_adj_n_plus_1 = pd.Series(adj_close).shift(past_p ).values
    roc_base = ((adj_close - p_adj_n_plus_1) / p_adj_n_plus_1) * 100
    new_data[f'ROC_{past_p}'] = np.where(mobs >= past_p+1, roc_base, np.nan)

    # 所有后续统计基于 P_ROC_1 (即 roc_base 的 shift 1)
    p_roc_lag = pd.Series(roc_base)

    def get_high_date(x):
        clean = np.round(x,10)
        h_val = np.max(clean)
        for j in range(0, len(x)):
            if clean[j] == h_val: return float(len(x)-j)
        return 0.0

    def get_low_date(x):
        clean = np.round(x, 10)
        l_val = np.min(clean)
        for j in range(0, len(x)):
            if clean[j] == l_val: return float(len(x) - j)
        return 0.0

    # 极值与 12 窗口
    roll_roc = p_roc_lag.rolling(window=roc_p, min_periods=roc_p)

    hi = roll_roc.max().values
    lo = roll_roc.min().values
    new_data[f'ROC_{roc_p}_high'] = hi
    new_data[f'ROC_{roc_p}_low'] = lo

    new_data[f'ROC_P{roc_p}_high_date'] = roll_roc.apply(get_high_date, raw=True).values
    new_data[f'ROC_P{roc_p}_low_date'] = roll_roc.apply(get_low_date, raw=True).values

    new_data[f'ROC_{roc_p}_Pos_cnt'] = roll_roc.apply(lambda x: np.sum(x > 0), raw=True).values
    new_data[f'ROC_{roc_p}_Pos{up_bound}_cnt'] = roll_roc.apply(lambda x: np.sum(x > up_bound), raw=True).values
    new_data[f'ROC_{roc_p}_Neg{dn_bound}_cnt'] = roll_roc.apply(lambda x: np.sum(x < -dn_bound), raw=True).values

    diff = hi - lo
    new_data[f'ROC_{roc_p}_CurLow_pct'] = np.where(diff != 0, (roc_base - lo) * 100 / diff, np.nan)

    # 13 窗口
    roll_trend = p_roc_lag.rolling(window=roc_p + 1, min_periods=roc_p + 1)

    def calc_up(x):
        u = 0
        for i in range(1, roc_p + 1):
            if x[-i] > x[-(i + 1)] +1e-6: u += 1
        return float(u)

    def calc_dn(x):
        d = 0
        for i in range(1, roc_p + 1):
            if x[-i] < x[-(i + 1)] -1e-6: d += 1
        return float(d)

    new_data[f'ROC_{roc_p}_Up_cnt'] = roll_trend.apply(calc_up, raw=True).values
    new_data[f'ROC_{roc_p}_Dn_cnt'] = roll_trend.apply(calc_dn, raw=True).values

    ordered_cols = [
        f'ROC_{past_p}',
        f'ROC_{roc_p}_high',
        f'ROC_{roc_p}_low',
        f'ROC_P{roc_p}_high_date',
        f'ROC_P{roc_p}_low_date',
        f'ROC_{roc_p}_Pos_cnt',
        f'ROC_{roc_p}_Pos{up_bound}_cnt',
        f'ROC_{roc_p}_Neg{dn_bound}_cnt',
        f'ROC_{roc_p}_CurLow_pct',
        f'ROC_{roc_p}_Up_cnt',
        f'ROC_{roc_p}_Dn_cnt'
    ]
    res_df = pd.DataFrame(new_data, index=df.index).reindex(columns=ordered_cols)

    return pd.concat([df[original_cols], res_df[ordered_cols]], axis=1)


def rsi(df, rsi_p=14):
    adj_close = df['Adj_Close'].values
    mobs = np.arange(1, len(df) + 1)
    new_data = {}
    original_cols = df.columns.tolist()

    # 计算 Gain 和 Loss (昨日 - 前日)
    change = pd.Series(adj_close).diff(1)
    gain = np.where(change > 0, change, 0.0)
    loss = np.where(change < 0, np.abs(change), 0.0)

    avg_gain = np.full(len(df), np.nan)
    avg_loss = np.full(len(df), np.nan)

    # 递归计算
    limit = rsi_p + 1  # 第 15 行

    if len(df) >= limit:
        #  初始值：第 15 行使用前 14 天的 SMA
        # SAS: sum(of P_Gain_1 - P_Gain_14) / 14
        # 注意：P_Gain_1 在第 15 行时是第 14 天的 Gain
        avg_gain[limit - 1] = np.mean(gain[1:limit])  # 索引 1 到 14 (包含第2到15个元素)
        avg_loss[limit - 1] = np.mean(loss[1:limit])

        # 递归平滑：从第 16 行开始
        for i in range(limit, len(df)):
            # 公式：(前值 * 13 + 现值) / 14
            avg_gain[i] = (avg_gain[i - 1] * (rsi_p - 1) + gain[i]) / rsi_p
            avg_loss[i] = (avg_loss[i - 1] * (rsi_p - 1) + loss[i]) / rsi_p

    #  计算 RS 和 RSI
    # 避免除以 0
    with np.errstate(divide='ignore', invalid='ignore'):
        rs = avg_gain / avg_loss
        rsi_val = 100 - (100 / (1 + rs))

    new_data['RSI'] = rsi_val
    p_rsi_series = pd.Series(rsi_val, index=df.index)

    p_rsi_lag = p_rsi_series



    # ---  14窗口统计 (High, Low, Date, Counts) ---
    roll14 = p_rsi_lag.rolling(window=rsi_p, min_periods=rsi_p)
    hi = roll14.max().values
    lo = roll14.min().values

    new_data[f'RSI_{rsi_p}_high'] = hi
    new_data[f'RSI_{rsi_p}_low'] = lo

    # CurLow_pct (基于当天 RSI)
    diff = hi - lo
    new_data[f'RSI_{rsi_p}_CurLow_pct'] = np.where(diff != 0, (rsi_val - lo) * 100 / diff, np.nan)

    # 日期定位函数
    def get_date(x, mode='high'):
        clean = np.round(x,10)
        val = np.max(clean) if mode == 'high' else np.min(clean)
        for j in range(0, len(x)):
            if clean[j] == val: return float(len(x)-j)
        return 0.0

    new_data[f'RSI_P{rsi_p}_high_date'] = roll14.apply(get_date, args=('high',), raw=True).values
    new_data[f'RSI_P{rsi_p}_low_date'] = roll14.apply(get_date, args=('low',), raw=True).values

    # 区间阈值计数
    new_data[f'RSI_{rsi_p}_GE70_cnt'] = roll14.apply(lambda x: np.sum(x >= 70), raw=True).values
    new_data[f'RSI_{rsi_p}_LE30_cnt'] = roll14.apply(lambda x: np.sum(x <= 30), raw=True).values
    new_data[f'RSI_{rsi_p}_10TO60_cnt'] = roll14.apply(lambda x: np.sum((x >= 10) & (x <= 60)), raw=True).values
    new_data[f'RSI_{rsi_p}_40TO90_cnt'] = roll14.apply(lambda x: np.sum((x >= 40) & (x <= 90)), raw=True).values

    # --- 15窗口趋势统计 (Up/Dn cnt) ---
    roll15 = p_rsi_lag.rolling(window=rsi_p + 1, min_periods=rsi_p + 1)

    def calc_trend(x, direction='up'):
        cnt = 0
        for i in range(1, rsi_p + 1):
            if direction == 'up':
                if x[-i] > x[-(i + 1)] +1e-6: cnt += 1
            else:
                if x[-i] < x[-(i + 1)] -1e-6: cnt += 1
        return float(cnt)

    new_data[f'RSI_{rsi_p}_Up_cnt'] = roll15.apply(calc_trend, args=('up',), raw=True).values
    new_data[f'RSI_{rsi_p}_Dn_cnt'] = roll15.apply(calc_trend, args=('down',), raw=True).values


    ordered_cols = [
        'RSI',
        f'RSI_{rsi_p}_high',
        f'RSI_{rsi_p}_low',
        f'RSI_{rsi_p}_CurLow_pct',
        f'RSI_P{rsi_p}_high_date',
        f'RSI_P{rsi_p}_low_date',
        f'RSI_{rsi_p}_GE70_cnt',
        f'RSI_{rsi_p}_LE30_cnt',
        f'RSI_{rsi_p}_10TO60_cnt',
        f'RSI_{rsi_p}_40TO90_cnt',
        f'RSI_{rsi_p}_Up_cnt',
        f'RSI_{rsi_p}_Dn_cnt'
    ]

    res_df = pd.DataFrame(new_data, index=df.index).reindex(columns=ordered_cols)

    return pd.concat([df[original_cols], res_df[ordered_cols]], axis=1)



def stochrsi(df, rsi_val, rsi_p=14, stch_up=80, stch_dn=20):

    original_cols = df.columns.tolist()
    new_data = {}

    # ---  StochRSI 计算 ---
    # 需要用到 RSI 过去 14 天的极值  SAS: (RSI - RSI_14_low) / (RSI_14_high - RSI_14_low) * 100
    rsi_roll = rsi_val.rolling(window=rsi_p, min_periods=rsi_p)
    rsi_hi = rsi_roll.max()
    rsi_lo = rsi_roll.min()

    rsi_diff = rsi_hi - rsi_lo
    # 计算基础 StochRSI (处理分母为0的情况)
    stoch_rsi_base = np.where(rsi_diff != 0, (rsi_val - rsi_lo) * 100 / rsi_diff, np.nan)
    stoch_rsi_base = pd.Series(stoch_rsi_base, index=df.index)
    new_data[f'StochRSI_{rsi_p}'] = stoch_rsi_base

    p_stoch_lag = stoch_rsi_base

    #14窗口统计 (High, Low, Date, Counts)
    roll14 = p_stoch_lag.rolling(window=rsi_p, min_periods=rsi_p)
    hi = roll14.max().values
    lo = roll14.min().values

    new_data[f'StochRSI_{rsi_p}_high'] = hi
    new_data[f'StochRSI_{rsi_p}_low'] = lo

    # CurLow_pct (基于今天的 StochRSI 对比过去 14 天 StochRSI 的极值)
    diff_stch = hi - lo
    new_data[f'StochRSI_{rsi_p}_CurLow_pct'] = np.where(
        diff_stch != 0, (stoch_rsi_base - lo) * 100 / diff_stch, np.nan
    )

    # 日期定位函数
    def get_date(x, mode='high'):
        clean = np.round(x,10)
        val = np.max(clean) if mode == 'high' else np.min(clean)
        for j in range(0, len(x)):
            if clean[j] == val: return float(len(x) - j)
        return 0.0

    new_data[f'StochRSI_{rsi_p}_high_date'] = roll14.apply(get_date, args=('high',), raw=True).values
    new_data[f'StochRSI_{rsi_p}_low_date'] = roll14.apply(get_date, args=('low',), raw=True).values

    # 阈值计数 (GE80, LE20)
    new_data[f'StochRSI_{rsi_p}_GE{stch_up}_cnt'] = roll14.apply(lambda x: np.sum(x >= stch_up), raw=True).values
    new_data[f'StochRSI_{rsi_p}_LE{stch_dn}_cnt'] = roll14.apply(lambda x: np.sum(x <= stch_dn), raw=True).values

    # --- 15窗口趋势统计 (Up/Dn cnt) ---
    roll15 = p_stoch_lag.rolling(window=rsi_p + 1, min_periods=rsi_p + 1)

    def calc_trend(x, direction='up'):
        cnt = 0
        for i in range(1, rsi_p + 1):
            if direction == 'up':
                if x[-i] > x[-(i + 1)] +1e-6: cnt += 1
            else:
                if x[-i] < x[-(i + 1)] -1e-6: cnt += 1
        return float(cnt)

    new_data[f'StochRSI_{rsi_p}_Up_cnt'] = roll15.apply(calc_trend, args=('up',), raw=True).values
    new_data[f'StochRSI_{rsi_p}_Dn_cnt'] = roll15.apply(calc_trend, args=('down',), raw=True).values


    res_df = pd.DataFrame(new_data, index=df.index)
    ordered_cols = [
        f'StochRSI_{rsi_p}',
        f'StochRSI_{rsi_p}_high',
        f'StochRSI_{rsi_p}_low',
        f'StochRSI_{rsi_p}_CurLow_pct',
        f'StochRSI_{rsi_p}_high_date',
        f'StochRSI_{rsi_p}_low_date',
        f'StochRSI_{rsi_p}_GE{stch_up}_cnt',
        f'StochRSI_{rsi_p}_LE{stch_dn}_cnt',
        f'StochRSI_{rsi_p}_Up_cnt',
        f'StochRSI_{rsi_p}_Dn_cnt'
    ]

    return pd.concat([df[original_cols], res_df[ordered_cols]], axis=1)


def rolling_volatility(df, past_date=120, volty_past_date=30):
    mobs = np.arange(1, len(df) + 1)
    res = {}

    # 计算基础值
    r = np.log(df['Adj_Close'] / df['Adj_Close'].shift(1)) * 100
    v_short = r.rolling(window=volty_past_date, min_periods=volty_past_date).std() * np.sqrt(12)
    v_long = r.rolling(window=past_date, min_periods=past_date).std() * np.sqrt(12)

    # 统计位
    start_vs = volty_past_date + volty_past_date
    start_vl = past_date

    # 字典赋值
    res['R'] = r
    res[f'Volty_{volty_past_date}'] = v_short
    res[f'Volty_{past_date}'] = v_long

    v_diff_pct = (v_short - v_long) * 100 / v_long
    res[f'Volty_{volty_past_date}_Cur{past_date}_pct'] = np.where(mobs >= start_vl, v_diff_pct, np.nan)


    roll_vs = v_short.rolling(window=volty_past_date, min_periods=volty_past_date)
    res[f'Volty_{volty_past_date}_high'] = roll_vs.max()
    res[f'Volty_{volty_past_date}_low'] = roll_vs.min()

    v_range = res[f'Volty_{volty_past_date}_high'] - res[f'Volty_{volty_past_date}_low']
    res[f'Volty_{volty_past_date}_CurLow_pct'] = np.where((mobs >= start_vs) & (v_range!=0), (
                v_short - res[f'Volty_{volty_past_date}_low']) * 100 / v_range, np.nan)

    # 日期与计数
    get_max = lambda w: float(volty_past_date - np.nanargmax(np.round(w, 8))) if not np.isnan(w).all() else np.nan
    get_min = lambda w: float(volty_past_date - np.nanargmin(np.round(w, 8))) if not np.isnan(w).all() else np.nan

    res[f'Volty_P{volty_past_date}_high_date'] = np.where(mobs >= start_vs, roll_vs.apply(get_max, raw=True), np.nan)
    res[f'Volty_P{volty_past_date}_low_date'] = np.where(mobs >= start_vs, roll_vs.apply(get_min, raw=True), np.nan)

    v_diff_lag = v_short.diff()
    res[f'Volty_{volty_past_date}_Up_cnt'] = np.where(mobs > start_vs, (v_diff_lag > 1e-6).rolling(window=volty_past_date,
                                                                                                 min_periods=volty_past_date).sum(),
                                                      np.nan)
    res[f'Volty_{volty_past_date}_Dn_cnt'] = np.where(mobs > start_vs, (v_diff_lag < -1e-6).rolling(window=volty_past_date,
                                                                                                 min_periods=volty_past_date).sum(),
                                                      np.nan)

    res_df = pd.DataFrame(res, index=df.index)
    ordered_cols = [
        'R', f'Volty_{volty_past_date}', f'Volty_{past_date}', f'Volty_{volty_past_date}_Cur{past_date}_pct',
        f'Volty_{volty_past_date}_high', f'Volty_{volty_past_date}_low', f'Volty_{volty_past_date}_CurLow_pct',
        f'Volty_P{volty_past_date}_high_date', f'Volty_P{volty_past_date}_low_date',
        f'Volty_{volty_past_date}_Up_cnt', f'Volty_{volty_past_date}_Dn_cnt'
    ]


    return pd.concat([df, res_df[ordered_cols]], axis=1)





def fast_stochastic(df, p_date=14, kddif_p=3, up_bound=80, dn_bound=20):
    mobs = np.arange(1, len(df) + 1)
    res = {}

    # --- 基础 K_14 计算 ---
    roll_low = df['Adj_Low'].rolling(window=p_date, min_periods=p_date).min()
    roll_high = df['Adj_High'].rolling(window=p_date, min_periods=p_date).max()
    k_range = roll_high - roll_low
    # K 值基础
    k_val = pd.Series(np.where(k_range != 0, (df['Adj_Close'] - roll_low) * 100 / k_range, np.nan), index=df.index)
    res[f'K_{p_date}'] = k_val

    # ---  基础 D_3 和 KDdif_3 ---
    d_val = k_val.rolling(window=kddif_p, min_periods=kddif_p).mean()
    kd_dif = k_val - d_val
    res[f'D_{kddif_p}'] = d_val
    res[f'KDdif_{kddif_p}'] = kd_dif

    # ---  统计函数与阈值 ---
    def get_max_d(w):
        if np.isnan(w).all():
            return np.nan
        w_clean = np.round(w, 10)
        return float(p_date - np.nanargmax(w_clean))


    def get_min_d(w):
        if np.isnan(w).all():
            return np.nan
        w_clean = np.round(w, 10)
        return float(p_date - np.nanargmin(w_clean))

    limit_k = p_date + p_date - 1  # 27
    limit_d = p_date + kddif_p + p_date - 2  # 29


    roll_k = k_val.rolling(window=p_date, min_periods=p_date)

    res[f'K_{p_date}_high'] = np.where(mobs >= limit_k, roll_k.max(), np.nan)
    res[f'K_{p_date}_low'] = np.where(mobs >= limit_k, roll_k.min(), np.nan)

    k_diff_range = pd.Series(res[f'K_{p_date}_high']) - pd.Series(res[f'K_{p_date}_low'])
    res[f'K_{p_date}_CurLow_pct'] = np.where((mobs >= limit_k) & (k_diff_range > 0),
                                             (k_val - res[f'K_{p_date}_low']) * 100 / k_diff_range, np.nan)

    res[f'K_{p_date}_high_date'] = np.where(mobs >= limit_k, roll_k.apply(get_max_d, raw=True), np.nan)
    res[f'K_{p_date}_low_date'] = np.where(mobs >= limit_k, roll_k.apply(get_min_d, raw=True), np.nan)

    # K 趋势
    k_up = (k_val.diff() > 1e-6).rolling(p_date).sum()
    k_dn = (k_val.diff() < -1e-6).rolling(p_date).sum()
    res[f'K_{p_date}_Up_cnt'] = np.where(mobs > limit_k , k_up, np.nan)
    res[f'K_{p_date}_Dn_cnt'] = np.where(mobs > limit_k , k_dn, np.nan)

    # --- D 和 KDdif 的滑动统计 ---
    roll_d = d_val.rolling(p_date, min_periods=p_date)
    roll_kd = kd_dif.rolling(p_date, min_periods=p_date)

    res[f'D_{p_date}_high'] = np.where(mobs >= limit_d, roll_d.max(), np.nan)
    res[f'D_{p_date}_low'] = np.where(mobs >= limit_d, roll_d.min(), np.nan)
    res[f'KDdif_{p_date}_high'] = np.where(mobs >= limit_d, roll_kd.max(), np.nan)
    res[f'KDdif_{p_date}_low'] = np.where(mobs >= limit_d, roll_kd.min(), np.nan)

    d_diff_range = pd.Series(res[f'D_{p_date}_high']) - pd.Series(res[f'D_{p_date}_low'])
    res[f'D_{p_date}_CurLow_pct'] = np.where((mobs >= limit_d) & (d_diff_range > 0),
                                             (d_val - res[f'D_{p_date}_low']) * 100 / d_diff_range, np.nan)

    kd_range_stat = pd.Series(res[f'KDdif_{p_date}_high']) - pd.Series(res[f'KDdif_{p_date}_low'])
    res[f'KDdif_{p_date}_CurLow_pct'] = np.where((mobs >= limit_d) & (kd_range_stat > 0),
                                                 (kd_dif - res[f'KDdif_{p_date}_low']) * 100 / kd_range_stat, np.nan)

    res[f'D_{p_date}_high_date'] = np.where(mobs >= limit_d, roll_d.apply(get_max_d, raw=True), np.nan)
    res[f'D_{p_date}_low_date'] = np.where(mobs >= limit_d, roll_d.apply(get_min_d, raw=True), np.nan)
    res[f'KDdif_{p_date}_high_date'] = np.where(mobs >= limit_d, roll_kd.apply(get_max_d, raw=True), np.nan)
    res[f'KDdif_{p_date}_low_date'] = np.where(mobs >= limit_d, roll_kd.apply(get_min_d, raw=True), np.nan)

    # --- 组合计数 ---
    res[f'D_{p_date}_GE{up_bound}_cnt'] = np.where(mobs >= limit_d, (d_val >= up_bound).rolling(p_date).sum(), np.nan)
    res[f'D_{p_date}_LE{dn_bound}_cnt'] = np.where(mobs >= limit_d, (d_val<= dn_bound).rolling(p_date).sum(), np.nan)

    cond_pos = (d_val >= up_bound) & (kd_dif > 0)
    cond_neg = (d_val <= dn_bound) & (kd_dif < 0)
    res[f'D_{p_date}_GE{up_bound}_KDdifPos_cnt'] = np.where(mobs >= limit_d, cond_pos.rolling(p_date).sum(), np.nan)
    res[f'D_{p_date}_LE{dn_bound}_KDdifNeg_cnt'] = np.where(mobs >= limit_d, cond_neg.rolling(p_date).sum(), np.nan)

    # 趋势计数
    d_up = (d_val.diff() > 1e-6).rolling(p_date).sum()
    d_dn = (d_val.diff() < -1e-6).rolling(p_date).sum()
    kd_up = (kd_dif.diff() > 1e-6).rolling(p_date).sum()
    kd_dn = (kd_dif.diff() < -1e-6).rolling(p_date).sum()

    res[f'D_{p_date}_Up_cnt'] = np.where(mobs >= limit_d + 1, d_up, np.nan)
    res[f'D_{p_date}_Dn_cnt'] = np.where(mobs >= limit_d + 1, d_dn, np.nan)
    res[f'KDdif_{p_date}_Up_cnt'] = np.where(mobs >= limit_d + 1, kd_up, np.nan)
    res[f'KDdif_{p_date}_Dn_cnt'] = np.where(mobs >= limit_d + 1, kd_dn, np.nan)


    res_df = pd.DataFrame(res, index=df.index)
    ordered_cols = [
        f'K_{p_date}', f'K_{p_date}_high', f'K_{p_date}_low', f'K_{p_date}_CurLow_pct',
        f'K_{p_date}_high_date', f'K_{p_date}_low_date', f'K_{p_date}_Up_cnt', f'K_{p_date}_Dn_cnt',
        f'D_{kddif_p}', f'KDdif_{kddif_p}',
        f'D_{p_date}_high', f'D_{p_date}_low', f'KDdif_{p_date}_high', f'KDdif_{p_date}_low',
        f'D_{p_date}_CurLow_pct', f'KDdif_{p_date}_CurLow_pct',
        f'D_{p_date}_high_date', f'D_{p_date}_low_date', f'KDdif_{p_date}_high_date', f'KDdif_{p_date}_low_date',
        f'D_{p_date}_GE{up_bound}_cnt', f'D_{p_date}_LE{dn_bound}_cnt',
        f'D_{p_date}_GE{up_bound}_KDdifPos_cnt', f'D_{p_date}_LE{dn_bound}_KDdifNeg_cnt',
        f'D_{p_date}_Up_cnt', f'D_{p_date}_Dn_cnt', f'KDdif_{p_date}_Up_cnt', f'KDdif_{p_date}_Dn_cnt'
    ]

    return pd.concat([df, res_df[ordered_cols]], axis=1)


def volume_avg(df, vol_col='Volume', v_past=14, v_avg_past=14, chg_pos=10, chg_neg=5):
    mobs = np.arange(1, len(df) + 1)

    #  基础计算
    v_series = df[vol_col]
    v_avg = v_series.rolling(window=v_past, min_periods=v_past).mean()
    v_avg_lag1 = v_avg.shift(1)
    v_avg_chg = np.where(v_avg_lag1 !=0, (v_avg - v_avg_lag1) * 100 / v_avg_lag1, 0)
    v_avg_chg = pd.Series(v_avg_chg, index=df.index)

    roll_v = v_avg.rolling(window=v_avg_past, min_periods=v_avg_past)
    roll_chg = v_avg_chg.rolling(window=v_avg_past, min_periods=v_avg_past)

    # 收集所有新列到字典中，最后统一 concat
    res = {}
    res['vAVG'] = v_avg
    res['vAVG_Chg'] = v_avg_chg
    res['vAVG_high'] = roll_v.max()
    res['vAVG_low'] = roll_v.min()
    res['vAVG_Chg_high'] = roll_chg.max()
    res['vAVG_Chg_low'] = roll_chg.min()

    # CurLow_pct
    v_range = res['vAVG_high'] - res['vAVG_low']
    res['vAVG_CurLow_pct'] = np.where(v_range > 0, (v_avg - res['vAVG_low']) * 100 / v_range, np.nan)

    # 计数逻辑
    v_diff_lag = v_avg.diff()

    # 定义起始行号
    start_mobs_v = v_past + v_avg_past - 1
    start_mobs_chg = v_past + v_avg_past

    def apply_mask(series, start_limit):
        return np.where(mobs >= start_limit, series, np.nan)

    res['vAVG_Up_cnt'] = apply_mask((v_diff_lag > 1e-6).rolling(window=v_avg_past, min_periods=v_avg_past).sum(),
                                    start_mobs_v)
    res['vAVG_Dn_cnt'] = apply_mask((v_diff_lag < -1e-6).rolling(window=v_avg_past, min_periods=v_avg_past).sum(),
                                    start_mobs_v)

    res[f'vAVG_Chg_{chg_pos}_cnt'] = apply_mask(
        ((v_avg_chg > chg_pos) & (v_avg_chg > 0)).rolling(window=v_avg_past, min_periods=v_avg_past).sum(), start_mobs_chg)
    res[f'vAVG_Chg_Neg{chg_neg}_cnt'] = apply_mask(
        (v_avg_chg < -chg_neg).rolling(window=v_avg_past, min_periods=v_avg_past).sum(), start_mobs_chg)

    # 日期定位
    def get_date_idx(window):
        if np.isnan(window).all(): return np.nan
        return float(v_avg_past - np.nanargmax(np.round(window, 8)))

    def get_date_idx_low(window):
        if np.isnan(window).all(): return np.nan
        return float(v_avg_past - np.nanargmin(np.round(window, 8)))

    res[f'vAVG_P{v_avg_past}_high_date'] = apply_mask(roll_v.apply(get_date_idx, raw=True), start_mobs_v)
    res[f'vAVG_P{v_avg_past}_low_date'] = apply_mask(roll_v.apply(get_date_idx_low, raw=True), start_mobs_v)
    res[f'vAVG_Chg_P{v_avg_past}_high_date'] = apply_mask(roll_chg.apply(get_date_idx, raw=True), start_mobs_chg)
    res[f'vAVG_Chg_P{v_avg_past}_low_date'] = apply_mask(roll_chg.apply(get_date_idx_low, raw=True), start_mobs_chg)

    new_cols_df = pd.DataFrame(res, index=df.index)
    ordered_cols = [
        'vAVG', 'vAVG_Chg', 'vAVG_high', 'vAVG_low', 'vAVG_Chg_high', 'vAVG_Chg_low',
        'vAVG_CurLow_pct', 'vAVG_Up_cnt', 'vAVG_Dn_cnt',
        f'vAVG_P{v_avg_past}_high_date', f'vAVG_P{v_avg_past}_low_date',
        f'vAVG_Chg_{chg_pos}_cnt', f'vAVG_Chg_Neg{chg_neg}_cnt',
        f'vAVG_Chg_P{v_avg_past}_high_date', f'vAVG_Chg_P{v_avg_past}_low_date'
    ]

    return pd.concat([df, new_cols_df[ordered_cols]], axis=1)




def chaikin_money_flow(df, volume_col='volume', mf_p=20, cmf_p=20, up_bound=0.05, dn_bound=-0.05):
    mobs = np.arange(1, len(df) + 1)
    res = {}

    #基础计算
    price_range = df['Adj_High'] - df['Adj_Low']
    mf_multiplier = np.where(price_range != 0,
                             ((df['Adj_Close'] - df['Adj_Low']) - (df['Adj_High'] - df['Adj_Close'])) / price_range,
                             0.0)
    mf_volume = mf_multiplier * df[volume_col]


    res['MF_Multiplier'] = mf_multiplier.astype(float)
    res['MF_Volume'] = mf_volume.astype(float)

    #  CMF 计算
    sum_mf_v = mf_volume.rolling(window=mf_p, min_periods=mf_p).sum()
    sum_v = df[volume_col].rolling(window=mf_p, min_periods=mf_p).sum()
    cmf = np.where(sum_v > 0, sum_mf_v / sum_v, np.nan)
    res['CMF'] = cmf


    limit_stat = mf_p + cmf_p - 1
    cmf_ser = pd.Series(cmf)
    roll_cmf = cmf_ser.rolling(window=cmf_p, min_periods=cmf_p)

    cmf_hi = roll_cmf.max()
    cmf_lo = roll_cmf.min()
    res['CMF_high'] = np.where(mobs >= limit_stat, cmf_hi, np.nan)
    res['CMF_low'] = np.where(mobs >= limit_stat, cmf_lo, np.nan)

    # CMF_CurLow_pct
    c_range = cmf_hi - cmf_lo
    res['CMF_CurLow_pct'] = np.where((mobs >= limit_stat) & (c_range > 0),
                                     (cmf_ser - cmf_lo) * 100 / c_range, np.nan)

    #  计数与日期
    res['CMF_Up_Tgt_cnt'] = np.where(mobs >= limit_stat, (cmf_ser > up_bound).rolling(cmf_p).sum(), np.nan)
    res['CMF_Dn_Tgt_cnt'] = np.where(mobs >= limit_stat, (cmf_ser < dn_bound).rolling(cmf_p).sum(), np.nan)

    def get_max_d(w):
        if np.isnan(w).all(): return np.nan
        m = np.nanmax(w)
        for i in range(1, len(w) + 1):
            if w[-i] > up_bound and w[-i] >= m: return float(i)
        return 0.0

    def get_min_d(w):
        if np.isnan(w).all(): return np.nan
        m = np.nanmin(w)
        for i in range(1, len(w) + 1):
            if w[-i] < dn_bound and w[-i] <= m: return float(i)
        return 0.0

    res[f'CMF_Tgt_P{cmf_p}_high_date'] = np.where(mobs >= limit_stat, roll_cmf.apply(get_max_d, raw=True), np.nan)
    res[f'CMF_Tgt_P{cmf_p}_low_date'] = np.where(mobs >= limit_stat, roll_cmf.apply(get_min_d, raw=True), np.nan)

    res_df = pd.DataFrame(res, index=df.index)


    ordered_cols = [
        'MF_Multiplier', 'MF_Volume', 'CMF', 'CMF_high', 'CMF_low',
        'CMF_CurLow_pct', 'CMF_Up_Tgt_cnt', 'CMF_Dn_Tgt_cnt',
        f'CMF_Tgt_P{cmf_p}_high_date', f'CMF_Tgt_P{cmf_p}_low_date'
    ]

    return pd.concat([df, res_df[ordered_cols]], axis=1)

def add_months(ym, m):
    if pd.isna(ym): return np.nan
    y, mon = divmod(int(ym), 100)
    y_add, m_rem = divmod(mon + m - 1, 12)
    return (y + y_add) * 100 + (m_rem + 1)


# 临时运行内存目录设置，防止内存溢出
TMP_PATH = getattr(Inv_config, f"TMP_PATH")
TMP_PATH.mkdir(parents=True, exist_ok=True)
os.environ["TMPDIR"] = str(TMP_PATH)
os.environ["TEMP"] = str(TMP_PATH)
os.environ["TMP"] = str(TMP_PATH)
tempfile.tempdir = str(TMP_PATH)

EndDate = getattr(Inv_config, f"EndDate")
NO_OF_SYMBOL = getattr(Inv_config, f"NO_OF_SYMBOL_{EndDate}")
NO_OF_TIME = getattr(Inv_config, f"NO_OF_TIME_{EndDate}")

pathOut = str(Inv_config.OUTPUT_DIR) + os.sep
input_dir = Path(pathOut + 'sc_investing_4_subfolders')

# 忽略除以0和无效值警告，不影响数据
np.seterr(divide='ignore', invalid='ignore')
df_dict = {}
abnormal_list = []


if __name__ == "__main__":
    for i in range(1,  NO_OF_SYMBOL + 1):
        file_path = input_dir / f"data_{i}.csv"

        if file_path.exists():
            raw_df = pd.read_csv(file_path)

            # history_batch
            processed_df = history(raw_df, i, NO_OF_TIME)
            processed_df = targets(processed_df, 12)
            # indicator_batch
            processed_df = PastHistory(processed_df, 120)
            processed_df = high_low(processed_df)
            processed_df= aroon(processed_df)
            processed_df = atr(processed_df, 14, 14)
            processed_df = CommodityChannelIndex(processed_df)
            processed_df= DirectionalMovementIndex(processed_df)
            processed_df= SimpleMovingAvg(processed_df, 20, 10, 20)
            processed_df = ExponentialMovingAvg(processed_df, 20, 10, 20)
            processed_df = SimpleMovingAvg(processed_df, 30, 5, 30)
            processed_df = ExponentialMovingAvg(processed_df, 30, 5, 30)
            processed_df = MovingAvgTrend(processed_df)
            processed_df = atr(processed_df, 10, 10)
            processed_df = KeltnerChannels(processed_df)
            processed_df = macd(processed_df)
            processed_df = roc(processed_df)
            processed_df = rsi(processed_df)
            processed_df = stochrsi(processed_df, rsi_val=processed_df['RSI'])
            processed_df = rolling_volatility(processed_df)
            processed_df = fast_stochastic(processed_df)

            v_past_val, v_avg_past_val, chg_pos_val, chg_neg_val = 14, 14, 10, 5
            cmf_p_val = 20
            def get_vol_cmf_cols(
                    v_avg_past=14, chg_pos=10, chg_neg=5, cmf_p=20
            ):
                return [
                    "vAVG",
                    "vAVG_Chg",
                    "vAVG_high",
                    "vAVG_low",
                    "vAVG_Chg_high",
                    "vAVG_Chg_low",
                    "vAVG_CurLow_pct",
                    "vAVG_Up_cnt",
                    "vAVG_Dn_cnt",
                    f"vAVG_P{v_avg_past}_high_date",
                    f"vAVG_P{v_avg_past}_low_date",
                    f"vAVG_Chg_{chg_pos}_cnt",
                    f"vAVG_Chg_Neg{chg_neg}_cnt",
                    f"vAVG_Chg_P{v_avg_past}_high_date",
                    f"vAVG_Chg_P{v_avg_past}_low_date",
                    "MF_Multiplier",
                    "MF_Volume",
                    "CMF",
                    "CMF_high",
                    "CMF_low",
                    "CMF_CurLow_pct",
                    "CMF_Up_Tgt_cnt",
                    "CMF_Dn_Tgt_cnt",
                    f"CMF_Tgt_P{cmf_p}_high_date",
                    f"CMF_Tgt_P{cmf_p}_low_date",
                ]

            has_valid_vol = False
            if "volume" in processed_df.columns:
                if not processed_df["volume"].empty and processed_df["volume"].iloc[-1] > 0:
                    has_valid_vol = True

            if has_valid_vol:
                processed_df = volume_avg(
                    processed_df,
                    vol_col="volume",
                    v_past=v_past_val,
                    v_avg_past=v_avg_past_val,
                    chg_pos=chg_pos_val,
                    chg_neg=chg_neg_val,
                )
                processed_df = chaikin_money_flow(processed_df, cmf_p=cmf_p_val)
            else:
                # 根据参数动态获取需要的列名，并补齐 NaN
                dynamic_cols = get_vol_cmf_cols(
                    v_avg_past=v_avg_past_val,
                    chg_pos=chg_pos_val,
                    chg_neg=chg_neg_val,
                    cmf_p=cmf_p_val,
                )
                for col in dynamic_cols:
                    processed_df[col] = np.nan

            cond_abn = (processed_df['R_End_12m'].notna()) & (processed_df['R_End_12m'] != 0) & \
                       ((processed_df['R_End_12m'] > 10) | (processed_df['R_End_12m'] < -0.9)) & \
                       ((processed_df['Adj_Close'] < 1) | (processed_df['F_low_12m'] < 1))
            processed_df['i_abnormalReturn'] = np.where(cond_abn, 1, 0)
            processed_df['i_period'] = np.where(processed_df['YearMon'] < 200001, 1, 0)
            processed_df['i_delete'] = np.where((processed_df['i_abnormalReturn'] == 1) | (processed_df['i_period'] == 1),
                                                1, 0)

            df_dict[i] = processed_df
            mask = processed_df['i_abnormalReturn'] == 1
            if mask.any():
                abnormal_list.append(processed_df.loc[mask, ['Subcategory', 'YearMon']])
            if i % 50 == 0:
                print(f"target生成进度: {i}/{NO_OF_SYMBOL}")



    periods = [120, 60, 36, 24, 12]
    cols_2_decimals = (['Adj_Close', 'Adj_High', 'Adj_Low', 'F_high_12m', 'F_high_6m', 'F_low_12m', 'F_low_6m'] +
    [f'P{p}_{s}' for p in periods for s in ['high', 'low', 'Range']
    ] + ['P25_high','P25_low'])

    # 包括TR_14在内往后的列中,除了后缀_date _cnt _up _down和前缀是i_的其余都是4位数
    all_cols = list(processed_df.columns)
    if 'TR_14' in all_cols:
      start_idx = all_cols.index('TR_14')
      target_cols = all_cols[start_idx:]
    else:
      target_cols = all_cols  # 如果没找到 TR_14 则处理全表列

    cols_4_decimals = (['Range', 'Range_Max', 'Range_Mean', 'Range_Min', 'Range_P1', 'Range_P5', 'Range_P10', 'Range_P90',
                       'Range_P95', 'Range_P99', 'Range_StdDev', 'R_high_12m', 'R_high_6m','R_low_12m', 'R_low_6m','R_End_12m', 'R_End_6m','R_End']
                       + [f'P{p}_{s}' for p in periods for s in ['CurLow_pct', 'high_pct', 'low_pct']]
                        +[ col
                        for col in target_cols
                        if not (
                            col.endswith('_date')
                            or col.endswith('_cnt')
                            or col.startswith('i_')
                            or col.endswith('_up')
                            or col.endswith('_down')
                        )
                    ])

    # 去重
    cols_2_decimals = list(dict.fromkeys(cols_2_decimals))
    cols_4_decimals = list(dict.fromkeys(cols_4_decimals))

    print("\n\n正在提取行业异常日期...")
    if abnormal_list:
        full_abn = pd.concat(abnormal_list)
        sub_filters = full_abn.groupby('Subcategory')['YearMon'].max().reset_index()
        sub_filters["Date_abnRet"] = sub_filters["YearMon"]
        sub_filters['Date_abnRet_valid_60'] = sub_filters['Date_abnRet'].apply(lambda x: add_months(x, 60))
        sub_filters['Date_abnRet_valid_120'] = sub_filters['Date_abnRet'].apply(lambda x: add_months(x, 120))
        sub_filters = sub_filters[
            ['Subcategory', 'Date_abnRet', 'Date_abnRet_valid_60', 'Date_abnRet_valid_120']
        ]
    else:
        sub_filters = pd.DataFrame(
            columns=['Subcategory', 'Date_abnRet', 'Date_abnRet_valid_60', 'Date_abnRet_valid_120'])


    excel_buffer = io.BytesIO()
    feather_file_path = pathOut + "sc.Target_2.feather"

    fmt_mapping = {
        '0.00': cols_2_decimals,
        '0.0000': cols_4_decimals,
    }
    # feather_writer = None
    tables =[]
    try:
      with pd.ExcelWriter(
          excel_buffer,
          engine='xlsxwriter',
          engine_kwargs={
              'options': {
                  'constant_memory': True,
                  'nan_inf_to_errors': True,  # 允许NaN转为空白 Inf转为错误
                  'use_zip64': True,
              }
          },
      ) as zip_writer:
        zip_workbook = zip_writer.book
        zip_worksheet = zip_workbook.add_worksheet('Sheet1')

        # 预创建格式对象
        format_objs = {
            num_fmt: zip_workbook.add_format({'num_format': num_fmt})
            for num_fmt in fmt_mapping.keys()
        }
        header_saved = False
        current_row = 0
        symbol_keys = list(df_dict.keys())

        for symbol_no in symbol_keys:
          # 从字典中弹出（取出并移除）对应的 df
          df = df_dict.pop(symbol_no)
          final_df = df.merge(sub_filters, on='Subcategory', how='left')
          cols_to_int = ['Date_abnRet', 'Date_abnRet_valid_60', 'Date_abnRet_valid_120']
          final_df[cols_to_int] = final_df[cols_to_int].astype('Int64')
          del df

          num_cols = final_df.select_dtypes(include=[np.number]).columns
          if not num_cols.empty:
              final_df[num_cols] = final_df[num_cols].replace([np.inf, -np.inf], np.nan)

          # 输出二进制文件feather，便于后续score快速读取
          tables.append(pa.Table.from_pandas(final_df, preserve_index=False))

          # zip
          bold_format = zip_workbook.add_format({"bold": True,
                                                 "text_wrap": True }) # 自动换行
          if not header_saved:
            cols = final_df.columns.tolist()
            for col_idx, col_name in enumerate(cols):
              zip_worksheet.write_string(0, col_idx, col_name, bold_format)

              # 匹配数字格式
              for num_fmt, col_list in fmt_mapping.items():
                if col_name in col_list:
                  zip_worksheet.set_column(
                      col_idx, col_idx, None, format_objs[num_fmt]
                  )
                  break

            header_saved = True
            current_row = 1

          clean_df = final_df.copy()
          clean_df = clean_df.astype(object).where(clean_df.notna(), None)
          for row in clean_df.itertuples(index=False, name=None):
              zip_worksheet.write_row(current_row, 0, row)
              current_row += 1

          del final_df
          del clean_df

          if symbol_no % 50 == 0 or symbol_no == NO_OF_SYMBOL:
            print(f"feather、zip进度: {symbol_no}/{NO_OF_SYMBOL}")

      full_table = pa.concat_tables(tables, promote_options='default')
      feather.write_feather(
          full_table, feather_file_path, compression="zstd"
      )
      print("\nsc.Target_2.feather完成！")


      excel_buffer.seek(0)
      zip_file_path = pathOut + "sc.Target_2.zip"
      print(f"正在打包 Zip Target: {zip_file_path}")

      with zipfile.ZipFile(
          zip_file_path, "w", zipfile.ZIP_DEFLATED, allowZip64=True
      ) as z:
        z.writestr("sc.Target_2.xlsx", excel_buffer.getvalue())
      print("sc.Target_2.zip 完成！")

    finally:
      # 关闭内存缓冲区
      if "excel_buffer" in locals() and not excel_buffer.closed:
        try:
          excel_buffer.close()
        except Exception:
          pass







