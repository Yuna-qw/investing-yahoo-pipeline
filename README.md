# Investing & Yahoo Data Pipeline

Combined monthly download, cleaning, modeling, and reporting workflows for Investing and Yahoo Finance data.

## Repository name

`investing-yahoo-pipeline`

## Configure a run

Edit `Investing/pipeline_config.json` and `Yahoo/pipeline_config.json` before running. Set the target `end_date` (`YYYYMM`); Yahoo also accepts `market`: `TSX`, `SnP`, or `China`.

## Run with Docker on Ubuntu

Install Docker Engine and the Docker Compose plugin, clone this repository, then run one pipeline at a time:

```sh
docker compose build
docker compose run --rm investing
docker compose run --rm yahoo
```

The containers use Python 3.14. Persistent Investing source data is under `Investing/Data`; Investing model files are under `Investing/Inv_model/raw_data`. Yahoo raw downloads and model outputs are under `Yahoo/Yahoo_download/input/raw_data` and `Yahoo/Yahoo_model/output`. Each project writes a `run.log`; temporary files go under `tmp`.

## Data and model assets

The current tree includes the Investing and Yahoo master workbooks, Yahoo sector/decision workbooks, and the existing Investing combined input workbook. Before a production model run, supply the proprietary `ScoreFormula` assets and Investing `reporting_template` workbooks expected by the scoring/report scripts. They are not present in this working copy.

The current Investing combined workbook is about 67 MB. GitHub accepts individual files below 100 MB, but warns above 50 MB. If monthly combined workbooks are versioned, use Git LFS or keep generated month-by-month outputs in server storage to avoid rapid repository growth.

## Important

This repository contains market data and reference workbooks. Confirm you are permitted to publish those files before making the GitHub repository public. Do not commit credentials or access tokens.
