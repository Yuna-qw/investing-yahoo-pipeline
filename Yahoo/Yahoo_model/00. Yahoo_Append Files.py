import pandas as pd
import os
import Yahoo_config

EndDate = getattr(Yahoo_config, f"EndDate")
CATEGORY = getattr(Yahoo_config, f"CATEGORY")


# list=GetFileList('C:\\Users\\Administrator\\Desktop\\investing_20170323\\Investing_data_20170419\\Commodities\\Commodity Indices',[])
pathIn = str(Yahoo_config.RAW_MARKET_DIR)
dirs = os.listdir(pathIn)


DataSelectColumn = ['Date', 'Open', 'High', 'Low', 'Close', 'Adj Close', 'Volume', 'ItemNo', 'SubCategory']
data_template = pd.DataFrame(data=None, index=None, columns=DataSelectColumn)           # create data template to load in data
frames = []



for i in range(len(dirs)):
    file = dirs[i]
    FilePath = pathIn + file
    data = pd.read_csv(FilePath, encoding="utf_8")
    data['ItemNo'] = i+1
    data['SubCategory'] = file.replace(".csv", "")
    frames.append(data)


combine = pd.concat(frames, ignore_index=True) if frames else data_template.copy()

pathOut = str(Yahoo_config.RUN_OUTPUT_DIR) + "/"
if not os.path.exists(pathOut):
    os.makedirs(pathOut)

combineFile = pathOut + f'01_combine_{CATEGORY}.xlsx'
combine_feather_path = os.path.join(pathOut, f"01_combine_{CATEGORY}.feather")

# combine.to_csv(combineFile)
combine.to_excel(combineFile, index=False)
combine.reset_index(drop=True).to_feather(combine_feather_path)

print(len(combine))
print(combine.head())


