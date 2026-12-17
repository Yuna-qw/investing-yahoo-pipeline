import pandas as pd
import numpy as np
import os
import math
from openpyxl.reader.excel import load_workbook
from openpyxl.styles import Alignment
import Yahoo_config

EndDate = getattr(Yahoo_config, f"EndDate")
CATEGORY = getattr(Yahoo_config, f"CATEGORY")

pathOut = str(Yahoo_config.RUN_OUTPUT_DIR) + "/"
input_file = pathOut + f'01_combine_{CATEGORY}.feather'
output_wide_file = pathOut + 'sc_investing_4.xlsx'
subdir = pathOut + 'sc_investing_4_subfolders' # 存放子表的文件夹

if not os.path.exists(subdir):
    os.makedirs(subdir)

df = pd.read_feather(input_file)




df['Date_orig'] = df['Date'].astype(str)
df['volume_orig'] = df['Volume']


df['Year'] = df['Date_orig'].str[:4]
df['Month'] = df['Date_orig'].str[5:7].replace('', '0').astype(int)
# 生成数值型 Date (YYYYMM)
df['Date'] = (df['Date_orig'].str[:4] + df['Date_orig'].str[5:7]).astype(int)
df['record'] = np.arange(len(df)) + 1
df['id'] = df['SubCategory']

df.rename(columns={'Adj Close':'Adj_Close'},inplace=True)
df['Close'] = df['Adj_Close']
df['volume'] = df['volume_orig'] / 1000
df['Range'] = df['High'] - df['Low']


if CATEGORY == "China":
    df['FirstDate'] = df.groupby("id")["Date"].transform("min")
    df = df[df['FirstDate'] < 200801].copy()

# 选取证券并按日期降序排列
if CATEGORY == 'TSX':
    table_time = df[df['SubCategory'] == 'IFP.TO'][['Date']].drop_duplicates()
elif CATEGORY == 'SnP':
    table_time = df[df['SubCategory'] == 'GE'][['Date']].drop_duplicates()
elif CATEGORY == "China":
    # 动态匹配符合 199012 至 EndDate 条件的第一个股票，若匹配不到则取最长时间轴股票
    group_dates = (
        df.groupby("SubCategory")["Date"]
        .agg(minDate="min", maxDate="max")
        .reset_index()
    )
    target_stocks = group_dates[
        (group_dates["minDate"] == 199012)
        & (group_dates["maxDate"] == int(EndDate))
    ]

    if not target_stocks.empty:
        item_table_time = target_stocks.iloc[0]["SubCategory"]
    else:
        # 挑选最小日期最早的股票
        item_table_time = group_dates.sort_values("minDate").iloc[0][
            "SubCategory"
        ]

    table_time = df[df["SubCategory"] == item_table_time][
        ["Date"]
    ].drop_duplicates()

table_time = table_time.sort_values('Date', ascending=False).reset_index(drop=True)
table_time['TimeNo'] = table_time.index + 1

# 合并 TimeNo 回主表
df = pd.merge(df, table_time, on='Date', how='left')


def sas_pctldef5(series, p):
    """
    n*p 为小数 -> 向上取整选取
    n*p 为整数 -> 取 j 和 j+1 的平均值
    """
    x = np.sort(series.dropna())
    n = len(x)
    if n == 0: return np.nan

    j = n * p

    if j % 1 != 0:
        # 情况：1.78 -> 取第 2 个数 (索引为 1)
        index = math.ceil(j) - 1
        return x[index]
    else:
        # 情况：2.0 -> 取第 2 个和第 3 个的平均值
        idx = int(j)
        if idx >= n: return x[-1]  # 防止越界
        return (x[idx - 1] + x[idx]) / 2.0



stats = df.groupby('id')['Range'].agg([
    ('Range_Max', 'max'),
    ('Range_Mean', 'mean'),
    ('Range_Min', 'min'),
    ('Range_StdDev', 'std'),
    ('Range_P1', lambda x: sas_pctldef5(x, 0.01)),
    ('Range_P5', lambda x: sas_pctldef5(x, 0.05)),
    ('Range_P10', lambda x: sas_pctldef5(x, 0.10)),
    ('Range_P90', lambda x: sas_pctldef5(x,0.90)),
    ('Range_P95', lambda x: sas_pctldef5(x,0.95)),
    ('Range_P99', lambda x: sas_pctldef5(x,0.99))
]).reset_index()


# 合并
df = pd.merge(df, stats, on='id', how='left')

df['i_range_LePct5'] = ((df['Range'] <= df['Range_P5']) & (df['Range'] > 0)).astype(int)
df['i_range_LePct10'] = ((df['Range'] <= df['Range_P10']) & (df['Range'] > 0)).astype(int)
df['i_range_GePct90'] = ((df['Range'] >= df['Range_P90']) & (df['Range'] > 0)).astype(int)
df['i_range_GePct95'] = ((df['Range'] >= df['Range_P95']) & (df['Range'] > 0)).astype(int)
df['i_range_GePct99'] = ((df['Range'] >= df['Range_P99']) & (df['Range'] > 0)).astype(int)


df = df.sort_values(['id', 'Date'], ascending=[True, False])
df['SymbolNo'] = df.groupby('id').ngroup() + 1

sas_column_order = [
    'Date_orig', 'Open', 'High', 'Low', 'Close', 'Adj_Close', 'volume_orig',
    'ItemNo', 'SubCategory', 'Year', 'Month', 'Date', 'record', 'id', 'volume',
    'Range', 'FirstDate', 'TimeNo', 'Range_Max', 'Range_Mean', 'Range_Min', 'Range_P1',
    'Range_P5', 'Range_P10', 'Range_P90', 'Range_P95', 'Range_P99',
    'Range_StdDev', 'i_range_LePct5', 'i_range_LePct10', 'i_range_GePct90',
    'i_range_GePct95', 'i_range_GePct99', 'SymbolNo'
]

df = df[[c for c in sas_column_order if c in df.columns]]

#
# if CATEGORY == "China":
#     latest_df = pd.read_feather(input_file)
#     latest_df["Date_orig"] = latest_df["Date"].astype(str)
#     latest_df["volume_orig"] = latest_df["Volume"]
#     latest_df["Year"] = latest_df["Date_orig"].str[:4]
#     latest_df["Month"] = (
#         latest_df["Date_orig"].str[5:7].replace("", "0").astype(int)
#     )
#     latest_df["Date"] = (
#         latest_df["Date_orig"].str[:4] + latest_df["Date_orig"].str[5:7]
#     ).astype(int)
#     latest_df["record"] = np.arange(len(latest_df)) + 1
#     latest_df["id"] = latest_df["SubCategory"]
#
#     latest_df.rename(columns={"Adj Close": "Adj_Close"}, inplace=True)
#     latest_df["Close"] = latest_df["Adj_Close"]
#     latest_df["volume"] = latest_df["volume_orig"] / 1000
#     latest_df["Range"] = latest_df["High"] - latest_df["Low"]
#
#     # 过滤最新的日期
#     latest_df = latest_df[latest_df["Date"] == int(EndDate)].copy()
#
#     latest_file = pathOut + "latest_data.xlsx"
#     latest_df.to_excel(latest_file, index=False)
#     print(f"Latest 数据已保存至: {latest_file}")


no_of_symbol = int(df['SymbolNo'].max())
no_of_time = int(df['TimeNo'].max())

# 将变量写入配置文件
with open(Yahoo_config.__file__, 'a', encoding='utf-8') as f:
    f.write(f"{CATEGORY}_NO_OF_SYMBOL_{EndDate} = {no_of_symbol}\n")
    f.write(f"{CATEGORY}_NO_OF_TIME_{EndDate} = {no_of_time}\n")


df.to_excel(output_wide_file, index=False,engine="openpyxl")
wb = load_workbook(output_wide_file)
ws = wb.active
for cell in ws[1]:
    cell.alignment = Alignment(
        wrap_text=True, horizontal="center", vertical="center"
    )
wb.save(output_wide_file)
print(f"宽表已生成: {output_wide_file}")


for symbol_no, group in df.groupby('SymbolNo'):
    sub_file_name = f"{subdir}/data_{symbol_no}.csv"
    group.to_csv(sub_file_name, index=False)
    if symbol_no % 50 == 0:
        print(f"已处理 {symbol_no} 个子表...")

print("所有子表已生成完毕")
