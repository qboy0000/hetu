FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    git build-essential libgl1 libglib2.0-0 tar gzip && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
COPY sam3-src.tar.gz ./
RUN tar -xf sam3-src.tar.gz && rm sam3-src.tar.gz && \
    pip install --no-cache-dir -r requirements.txt -i https://mirrors.aliyun.com/pypi/simple/
COPY server.py .

EXPOSE 5000

CMD ["python", "server.py", "--device", "cuda"]
