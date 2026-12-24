#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
image=investing-comparison:indices-py312
out="$PWD/comparison_test/output"
mkdir -p "$out"
log=$(mktemp "$out/cloud-$(date -u +%Y%m%dT%H%M%SZ)-XXXXXX.log")
echo "Host log: $log"

run_test() {
    docker version --format 'Docker server {{.Server.Version}}' || return $?
    # Supply only the selector and its inputs. Never send local results to Docker.
    tar -cf - \
        comparison_test/Dockerfile \
        comparison_test/requirements-original.txt comparison_test/requirements-requests.txt \
        comparison_test/api_clients.py comparison_test/checks.py comparison_test/run_comparison.py \
        pipeline_config.json Inv_download/01.investing_download_selector.py \
        Inv_download/util/aSetting.py Inv_download/util/master_paths.py \
        Inv_download/Master/Investing_MasterSheet_v2_202611.xlsx |
        docker build -f comparison_test/Dockerfile -t "$image" - || return $?

    docker run --rm --read-only --cap-drop ALL --security-opt no-new-privileges \
        --user "$(id -u):$(id -g)" --tmpfs /tmp:rw,nosuid,nodev \
        -v "$out:/app/Investing/comparison_test/output:Z" "$image"
}

run_test 2>&1 | tee "$log"
