FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app/Investing/comparison_test
COPY comparison_test/requirements-original.txt comparison_test/requirements-requests.txt ./
RUN python -m pip install --no-cache-dir -r requirements-requests.txt

COPY pipeline_config.json /app/Investing/
COPY Inv_download/ /app/Investing/Inv_download/
COPY comparison_test/api_clients.py comparison_test/checks.py comparison_test/run_comparison.py ./
RUN python -c "from checks import load_selector, read_targets; s = load_selector(); print('Master targets', [t.symbol for t in read_targets(s)])"

ENTRYPOINT ["python", "-B", "run_comparison.py", "--schemes", "urllib", "requests"]
