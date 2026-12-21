import pandas as pd
import os
import sys
import Yahoo_config

EndDate = getattr(Yahoo_config, f"EndDate")
CATEGORY = getattr(Yahoo_config, f"CATEGORY")


# list=GetFileList('C:\\Users\\Administrator\\Desktop\\investing_20170323\\Investing_data_20170419\\Commodities\\Commodity Indices',[])
pathIn = Yahoo_config.RAW_MARKET_DIR
market_dirs = Yahoo_config.existing_market_data_dirs(CATEGORY, EndDate)
if not market_dirs:
    raise FileNotFoundError(
        "No raw data directory found. Checked: "
        + ", ".join(str(path) for path in Yahoo_config.market_data_dir_candidates(CATEGORY, EndDate))
    )

# Canonical directory is first. If legacy/canonical folders contain the same
# ticker, read the canonical copy and ignore the duplicate without modifying either.
csv_files = {}
for market_dir in market_dirs:
    for file_path in sorted(market_dir.glob("*.csv")):
        csv_files.setdefault(file_path.name, file_path)
dirs = list(csv_files)


DataSelectColumn = ['Date', 'Open', 'High', 'Low', 'Close', 'Adj Close', 'Volume', 'ItemNo', 'SubCategory']
data_template = pd.DataFrame(data=None, index=None, columns=DataSelectColumn)           # create data template to load in data
frames = []



for i in range(len(dirs)):
    file = dirs[i]
    FilePath = csv_files[file]
    data = pd.read_csv(FilePath, encoding="utf_8")
    data['ItemNo'] = i+1
    data['SubCategory'] = file.replace(".csv", "")
    frames.append(data)


combine = pd.concat(frames, ignore_index=True) if frames else data_template.copy()

pathOut = Yahoo_config.RUN_OUTPUT_DIR
pathOut.mkdir(parents=True, exist_ok=True)

combineFile = pathOut / f'01_combine_{CATEGORY}.xlsx'
combine_feather_path = pathOut / f"01_combine_{CATEGORY}.feather"

# combine.to_csv(combineFile)
combine.to_excel(combineFile, index=False)
combine.reset_index(drop=True).to_feather(combine_feather_path)

print(len(combine))
print(combine.head())


