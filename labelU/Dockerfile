FROM python:3.11-slim

WORKDIR /labelu

# RUN pip3 --no-cache-dir install -U labelu
RUN apt-get update && apt-get install -y --no-install-recommends \
    pkg-config default-libmysqlclient-dev build-essential ffmpeg \
    && rm -rf /var/lib/apt/lists/* \
    && pip3 --no-cache-dir install mysqlclient
COPY labelu/ /src/labelu/labelu
COPY pyproject.toml README.md /src/labelu/
RUN cd /src/labelu && pip3 --no-cache-dir install . && \
    rm -rf /src/labelu
ENV MEDIA_HOST=http://localhost:8000


EXPOSE 8000

CMD ["sh", "-c", "labelu --host=0.0.0.0 --media-host=$MEDIA_HOST"]