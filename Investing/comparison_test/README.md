# Investing v1.5 五个指数的 HTTP 对照测试

## 阿里云 Linux 单次 Docker 测试

在已安装 Docker 且当前账号能运行 Docker 的服务器上，从仓库根目录运行。使用 Bash 和 tar，不启动根目录的 Compose 服务。

```bash
git pull --ff-only origin main
bash Investing/comparison_test/run_cloud.sh
```

脚本使用 Python 3.12，打包指定的原版 selector、配置、202611 Master 和测试文件，在本机 Docker 中构建镜像。构建时只读检查五个标的。容器只执行 urllib 与 requests，不运行正式流水线。每种方案受限后均停止该方案，失败或跳过时脚本返回非零退出码。构建镜像包含当前 Master，请勿将镜像推送至公共仓库。

日志保存在宿主机 Investing/comparison_test/output/cloud-*.log。每次运行产生独立的 live/*-indices 目录，容器退出后仍保留。可在仓库根目录查看最新日志和汇总。

```bash
out=Investing/comparison_test/output
tail -n 35 "$(ls -t "$out"/cloud-*.log | head -n 1)"
ls -lt "$out"/live/*-indices/summary.json
```

## Windows 本地测试

从 Windows PowerShell 执行。使用现成的 Python 3.12 环境，脚本直接访问英文实站，按 urllib、requests、普通 curl_cffi、httpx 顺序串行测试。当前入口只支持五个指数和四种 HTTP 客户端。旧网页实验、模拟服务和旧运行结果不参与本轮。

```powershell
Set-Location -LiteralPath 'D:\woquda\云\Investing\comparison_test'
D:\python\python.exe -B .\run_comparison.py
```

如需独立环境，先执行以下命令即可避免修改 base。

```powershell
D:\python\python.exe -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -B .\run_comparison.py
```

## 标的和基线

启动时以只读方式查找正式 selector 所指 Master 的 RawData.Subcategory，直接使用 Link_original。缺失、重复、非国际站指数路径或未满足原版下载选择条件时终止。下表取自 202611 成功记录。ID 仅用于核对原版从实站页面提取的首个候选。没有页面 ID 时不会直接拿表中 ID 请求历史接口。

| Subcategory | 历史 ID | 历史行数 |
|---|---|---:|
| 10year_US_Treaasury_VIX | 958107 | 148 |
| BUNDF_5XL | 954117 | 54 |
| BUNDF_5XS | 954120 | 54 |
| BUNDF_10XL | 954118 | 54 |
| BUNDF_10XS | 954121 | 54 |

每次加载 Inv_download/01.investing_download_selector.py 的私有实例，调用 download_one。保留 localized_url、request_bytes、extract_ids、fetch_history、payload_rows、normalize_date 和 write_csv。基线把原 Request 交给原 urllib.request.urlopen。其他客户端在相同位置使用同一组 URL 和原版请求头。协议及自动添加的传输头由客户端决定。测试只使用国际站，限定单次请求和首个候选。遇到 403、429 或验证页面立即停止当前方案，其余项标记 skipped，不切换站点。

日期由原版读取，202611 配置为 1980-01-01 至 2026-11-30，Monthly，add-missing-rows=false。历史参考月份为 2008-02 至 2020-05 和 2015-07 至 2020-01，后者在四份 BUNDF 文件中均无 2016-03。CSV 沿用 Date、Price、Open、High、Low、Vol.、Change %。允许指数成交量为空，核对日期、月度顺序、重复月份、参考月份覆盖、数值、价格关系和行数。新增月份保留并记录 row_delta。若本轮 urllib 成功，还会对比其他客户端的原始请求参数、ID 和 CSV SHA-256。

## 查看结果

每次新建 output/live/时间戳-indices。targets.json 记录 Master 行号、原始链接和预期值。summary.json 汇总本轮结果。api 下各客户端单独保存 run.log 和各标的 result.json。CSV 在空白临时目录中生成，通过校验才发布到该标的目录。旧文件不参与判断。

```powershell
$run = Get-ChildItem .\output\live -Directory -Filter '*-indices' | Sort-Object Name -Descending | Select-Object -First 1
$results = Get-Content (Join-Path $run.FullName 'summary.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$results | Format-Table scheme,symbol,index_page,history_api,outcome,error_stage,rows,first_date,last_date
$results | Group-Object scheme,outcome | Select-Object Name,Count
$results.requests | ConvertTo-Json -Depth 8
Get-ChildItem $run.FullName -Recurse -File
```

index_page 和 history_api 分别记录指数页和历史 API 状态。not_requested 表示未发起，no_response 表示没有获得 HTTP 响应。requests 数组记录地址、实际站点、状态、协议、脱敏响应头、正文字节数、耗时和请求 ID。expected_id 为历史参考值，instrument_id 为本次历史请求使用的 ID。successful、failed 和 skipped 分开统计。只要存在失败或跳过就返回退出码 1。
