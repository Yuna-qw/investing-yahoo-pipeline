import datetime
import os
import json
import pandas as pd
from pathlib import Path
'''''''''''''''''''''''''''''''''''''''
Instruction:
1. manually update date
2. manually copy MasterOrigin in running folder / update the 'EndDate' & 'Update_time' in mastersheet
'''''''''''''''''''''''''''''''''''''''
INVESTING_ROOT = Path(__file__).resolve().parents[2]
with (INVESTING_ROOT / "pipeline_config.json").open("r", encoding="utf-8") as config_file:
    _config = json.load(config_file)
_period = str(_config.get("end_date", "202611"))
_year, _month = int(_period[:4]), int(_period[4:])
date = datetime.date(_year, _month, 1) + datetime.timedelta(days=32)
date = date.replace(day=1)
'''''''''''''''''''''''''''''''''''''''
below will be updated automatically
'''''''''''''''''''''''''''''''''''''''
previous_month = date.replace(day=1) - datetime.timedelta(days=1)
LastPeriod = previous_month.year * 100 + previous_month.month
Update = LastPeriod

EndDate = date - datetime.timedelta(days=1)			  	# datetime.date(2017, 12, 31) for datetime.date(2018,1,1)
EndDate_Str_1 = EndDate.strftime("%m/%d/%Y")			  	# '31/05/2018'
EndDate_Str_2 = EndDate.strftime("%Y-%m-%d")                # '2022-10-01'
print(EndDate_Str_2)
# Update = EndDate.year * 100 + EndDate.month	  			# 201805
UpdateYear = int(Update/100)							# 2018
UpdateMonth = Update - UpdateYear*100					# 5
# LastPeriod = int(EndDate.year*100 + (EndDate.month-1))

BasePath = str(INVESTING_ROOT / 'Data' / ('data_' + str(Update)))
MasterPath = str(INVESTING_ROOT / 'Inv_download' / 'Master') + os.sep
source_period_date = previous_month.replace(day=1) - datetime.timedelta(days=1)
SourcePeriod = source_period_date.year * 100 + source_period_date.month
MasterOrigin = MasterPath + 'Investing_MasterSheet_v2_' + str(SourcePeriod) + '.xlsx'  # prior master, moved to current-month name
MasterSheet = MasterPath + 'Investing_MasterSheet_v2_' + str(Update) +'.xlsx'

# excel after convert formula to value, mainly for column 'FilePath'
# 建文件夹 update = 202202 excel里面Update_time也要改成202202
RawDataPath = BasePath + os.sep + 'RawData' + os.sep
FinalDataPath = BasePath + os.sep + 'FinalData' + os.sep
LogPath = BasePath + os.sep + 'log' + os.sep
XLSQC = LogPath + 'QC_' + str(Update) + '.xlsx'






