FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TMPDIR=/workspace/tmp

WORKDIR /workspace
COPY requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN mkdir -p /workspace/tmp /workspace/Investing/Data /workspace/Yahoo/Yahoo_download/input/raw_data /workspace/Yahoo/Yahoo_model/output

CMD ["python", "Investing/run_pipeline.py"]
