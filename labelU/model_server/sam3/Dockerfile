# SAM 3 model server.
#
# CPU wheels by default (works on any host, including Mac Docker):
#   docker build -t labelu-sam3 .
#
# CUDA wheels (needs an NVIDIA runtime on the host):
#   docker build --build-arg TORCH_INDEX_URL=https://download.pytorch.org/whl/cu128 -t labelu-sam3 .
#
# The device is chosen at runtime by server.py (auto -> CUDA if available, else CPU).

FROM python:3.12-slim

ARG TORCH_INDEX_URL=https://download.pytorch.org/whl/cpu

ENV PIP_INDEX_URL=https://mirrors.aliyun.com/pypi/simple/ \
    PIP_NO_CACHE_DIR=1 \
    SAM3_DEVICE=auto \
    PYTHONUNBUFFERED=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    git build-essential libgl1 libglib2.0-0 tar gzip && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
COPY sam3-src.tar.gz ./
COPY sam3-cpu-compat.patch ./
RUN pip install --no-cache-dir 'torch==2.7.1' 'torchvision==0.22.1' \
        --index-url "${TORCH_INDEX_URL}" && \
    tar -xf sam3-src.tar.gz && rm sam3-src.tar.gz && \
    cd sam3-src && git apply ../sam3-cpu-compat.patch && cd .. && \
    pip install --no-cache-dir -r requirements.txt && \
    python -c "from sam3.model_builder import build_sam3_image_model, _create_position_encoding; from sam3.model.sam3_image_processor import Sam3Processor; _create_position_encoding(precompute_resolution=1008)"
COPY server.py .

EXPOSE 5000

CMD ["python", "server.py"]
