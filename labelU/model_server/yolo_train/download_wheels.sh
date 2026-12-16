#!/usr/bin/env sh
# Pre-download the wheels for the training image on the host, into ./wheels.
# The image build then installs from that directory instead of the network,
# which helps when the network inside Docker Desktop is slow or blocked.
#
# usage: sh download_wheels.sh [TORCH_INDEX_URL]
#   default index: https://download.pytorch.org/whl/cpu (CUDA: .../whl/cu124)
#
# PLATFORM / PYTHON_VERSION select the target of the image. The defaults are
# linux/arm64 + Python 3.11, matching the python:3.11-slim base on Apple Silicon.
# For an x86_64 server build set PLATFORM=manylinux_2_28_x86_64.
set -eu

TORCH_INDEX_URL="${1:-https://download.pytorch.org/whl/cpu}"
PLATFORM="${PLATFORM:-manylinux_2_28_aarch64}"
PYTHON_VERSION="${PYTHON_VERSION:-3.11}"

cd "$(dirname "$0")"
mkdir -p wheels

# A slow link is fine: pip resumes a download that stalls, so the timeouts are
# generous and only a long silence counts as a failure.
PIP_OPTIONS="--only-binary=:all: --platform ${PLATFORM} --python-version ${PYTHON_VERSION} --implementation cp --abi cp311 -d wheels --timeout 60 --retries 10 --progress-bar off"

# torch is large (about 170 MB) and is fetched on its own so that a failure in
# the smaller packages does not repeat it; pip skips files already present.
# The versions are pinned to a pair that matches: left unpinned, pip can pick
# a macOS build of torchvision when the script runs on a Mac. Override both
# when using another index, e.g. TORCH_VERSION=2.15.0+cu124.
TORCH_VERSION="${TORCH_VERSION:-2.15.0+cpu}"
TORCHVISION_VERSION="${TORCHVISION_VERSION:-0.29.2+cpu}"
# shellcheck disable=SC2086
pip download ${PIP_OPTIONS} "torch==${TORCH_VERSION}" --no-deps --index-url "${TORCH_INDEX_URL}"
# shellcheck disable=SC2086
pip download ${PIP_OPTIONS} "torchvision==${TORCHVISION_VERSION}" --no-deps --index-url "${TORCH_INDEX_URL}"
# shellcheck disable=SC2086
pip download ${PIP_OPTIONS} -r requirements.txt -i https://mirrors.aliyun.com/pypi/simple/

# The base weights baked into the image, fetched here on the host as well.
python3 fetch_weights.py wheels/weights

echo "ready: $(ls wheels/*.whl | wc -l) wheels in $(pwd)/wheels"
echo "rebuild the image, then delete the directory to free the space"
