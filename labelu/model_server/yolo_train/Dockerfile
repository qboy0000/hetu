# YOLO training service for hetu.
#
# Build (CPU wheels by default):
#   docker build -t hetu-yolo-train .
#
# Build with CUDA wheels (needs an NVIDIA runtime on the host):
#   docker build --build-arg TORCH_INDEX_URL=https://download.pytorch.org/whl/cu124 -t hetu-yolo-train .
#
# torch and torchvision come from the PyTorch wheel index instead of PyPI:
# the PyPI Linux wheels bundle CUDA and pull several GB of NVIDIA libraries.
ARG TORCH_INDEX_URL=https://download.pytorch.org/whl/cpu

FROM python:3.11-slim

ARG TORCH_INDEX_URL

ENV PIP_INDEX_URL=https://mirrors.aliyun.com/pypi/simple/ \
    PIP_NO_CACHE_DIR=1 \
    PIP_DEFAULT_TIMEOUT=120 \
    PIP_RETRIES=5 \
    PYTHONUNBUFFERED=1

# OpenCV (used by ultralytics for image decoding) needs these system libraries.
RUN sed -i 's/deb.debian.org/mirrors.aliyun.com/g' /etc/apt/sources.list.d/debian.sources \
    && apt-get update \
    && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# torch and torchvision come from the PyTorch wheel index instead of PyPI:
# the PyPI Linux wheels bundle CUDA and pull several GB of NVIDIA libraries.
# When ./wheels holds pre-downloaded wheels (see download_wheels.sh) the build
# installs them offline; otherwise everything is downloaded during the build.
COPY wheels* /wheels/
COPY requirements.txt /tmp/requirements.txt
RUN if [ -n "$(ls /wheels/*.whl 2>/dev/null)" ]; then \
        pip install --no-index --find-links /wheels torch torchvision \
        && pip install --no-index --find-links /wheels -r /tmp/requirements.txt; \
    else \
        pip install --no-cache-dir torch torchvision --index-url "${TORCH_INDEX_URL}" \
        && pip install --no-cache-dir -r /tmp/requirements.txt; \
    fi \
    && pip show ultralytics >/dev/null \
    && rm -rf /root/.cache/pip /tmp/requirements.txt

WORKDIR /app
COPY server.py /app/server.py

# Small official base weights ship with the image; larger ones are downloaded
# from GitHub by ultralytics on first use. Pre-downloaded copies in
# ./wheels/weights are used when present.
ENV YOLO_TRAIN_WEIGHTS_DIR=/opt/yolo-weights
COPY fetch_weights.py /tmp/fetch_weights.py
RUN if [ -n "$(ls /wheels/weights/*.pt 2>/dev/null)" ]; then \
        mkdir -p "${YOLO_TRAIN_WEIGHTS_DIR}" \
        && cp /wheels/weights/*.pt "${YOLO_TRAIN_WEIGHTS_DIR}/"; \
    else \
        python /tmp/fetch_weights.py "${YOLO_TRAIN_WEIGHTS_DIR}"; \
    fi \
    && rm -rf /wheels /tmp/fetch_weights.py

# Datasets and trained weights live here; mount a volume to keep them.
# YOLO_CONFIG_DIR is read by ultralytics when it is imported, so it must be set
# as an environment variable rather than inside server.py.
ENV YOLO_TRAIN_DATA_DIR=/data \
    YOLO_CONFIG_DIR=/data/config
RUN mkdir -p /data
VOLUME ["/data"]

EXPOSE 8080
CMD ["python", "server.py", "--host", "0.0.0.0", "--port", "8080"]
