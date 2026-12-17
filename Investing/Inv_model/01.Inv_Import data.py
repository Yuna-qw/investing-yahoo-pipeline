import pandas as pd
import numpy as np
import os
import math
import Inv_config

EndDate = getattr(Inv_config, f"EndDate")
pathOut = str(Inv_config.OUTPUT_DIR) + os.sep
input_file = pathOut + '01_combine_Inv.xlsx'
output_wide_file = pathOut + 'sc_investing_4.xlsx'
subdir = pathOut + 'sc_investing_4_subfolders'
if not os.path.exists(subdir):
    os.makedirs(subdir)

df = pd.read_excel(input_file, sheet_name='Sheet1')

df['Year'] = (df['Date'] // 100).astype(int)
df['Month'] = (df['Date'] - df['Year'] * 100).astype(int)
df['record'] = np.arange(len(df)) + 1
df['id'] = df['FilePath']

df['Adj_Close'] = df['Adj_Price']
df['Close'] = df['Adj_Close']      # 供 %history 使用
df['volume'] = df['Volume_k']
df['Range'] = df['High'] - df['Low']


df['i_future'] = (df['Futures'].fillna('').astype(str).str.upper().str.strip() == 'YES').astype(int)
df['i_nonModel'] = (df['Choose_to_ModelDev'].fillna('').astype(str).str.strip() == '').astype(int)

i_data = df['i_data'] if 'i_data' in df.columns else 0
i_event = df['i_event'] if 'i_event' in df.columns else 0
i_ExtremeValue = df['i_ExtremeValue'] if 'i_ExtremeValue' in df.columns else 0

df['i_delete'] = (
    (df['i_nonModel'] == 1) |
    (df['i_future'] == 1) |
    (i_data == 1) |
    (i_event == 1) |
    (i_ExtremeValue == 1)
).astype(int)

df = df[df['i_delete'] == 0].copy()

df = df.sort_values(['id', 'Date']).reset_index(drop=True)


# 取 USD_EUR 作为基准时间表
target_filePath = "Forex/Single Currency Crosses//USD_EUR"
pattern = r"(?i)^\s*Forex\s*[/\\]+\s*Single\s+Currency\s+Crosses\s*[/\\]+\s*USD_EUR\s*$"
table_time = df[
    df['FilePath'].str.contains(pattern, regex=True, na=False)
][['Date']].drop_duplicates()

table_time = table_time.sort_values('Date', ascending=False).reset_index(drop=True)
table_time['TimeNo'] = table_time.index + 1

df = pd.merge(df, table_time, on='Date', how='left')


def pctldef5(series, p):
    x = np.sort(series.dropna())
    n = len(x)
    if n == 0: return np.nan

    j = n * p
    if j % 1 != 0:
        index = math.ceil(j) - 1
        return x[index]
    else:
        idx = int(j)
        if idx >= n: return x[-1]
        return (x[idx - 1] + x[idx]) / 2.0

stats = df.groupby('id')['Range'].agg([
    ('Range_Max', 'max'),
    ('Range_Mean', 'mean'),
    ('Range_Min', 'min'),
    ('Range_StdDev', 'std'),
    ('Range_P1', lambda x: pctldef5(x, 0.01)),
    ('Range_P5', lambda x: pctldef5(x, 0.05)),
    ('Range_P10', lambda x: pctldef5(x, 0.10)),
    ('Range_P90', lambda x: pctldef5(x, 0.90)),
    ('Range_P95', lambda x: pctldef5(x, 0.95)),
    ('Range_P99', lambda x: pctldef5(x, 0.99))
]).reset_index()


df = pd.merge(df, stats, on='id', how='left')

df['i_range_LePct5'] = ((df['Range'] <= df['Range_P5']) & (~df['Range'].isin([0, np.nan]))).astype(int)
df['i_range_LePct10'] = ((df['Range'] <= df['Range_P10']) & (~df['Range'].isin([0, np.nan]))).astype(int)
df['i_range_GePct90'] = ((df['Range'] >= df['Range_P90']) & (~df['Range'].isin([0, np.nan]))).astype(int)
df['i_range_GePct95'] = ((df['Range'] >= df['Range_P95']) & (~df['Range'].isin([0, np.nan]))).astype(int)
df['i_range_GePct99'] = ((df['Range'] >= df['Range_P99']) & (~df['Range'].isin([0, np.nan]))).astype(int)


# 按 id 升序，Date 降序排列
df = df.sort_values(['id', 'Date'], ascending=[True, False]).reset_index(drop=True)

# 针对每个唯一的 id 生成 SymbolNo (从 1 开始)
df['SymbolNo'] = df.groupby('id', sort=False).ngroup() + 1

# 获取最大的 SymbolNo 和 TimeNo
no_of_symbol = int(df['SymbolNo'].max())
no_of_time = int(df['TimeNo'].max()) if not df['TimeNo'].isna().all() else 0

# 写入配置文件
with open('Inv_config.py', 'a') as f:
    f.write(f"NO_OF_SYMBOL_{EndDate} = {no_of_symbol}\n")
    f.write(f"NO_OF_TIME_{EndDate} = {no_of_time}\n")

# 导出总表
df.to_excel(output_wide_file, index=False)
print(f"总表已生成: {output_wide_file}")


for symbol_no, group in df.groupby('SymbolNo'):
    sub_file_name = f"{subdir}/data_{symbol_no}.csv"
    group.to_csv(sub_file_name, index=False)
    if symbol_no % 50 == 0:
        print(f"已处理 {symbol_no} 个子表...")

print(f"子表已生成完毕，共生成 {no_of_symbol} 个子表。")
