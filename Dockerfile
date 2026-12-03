FROM ghcr.io/osgeo/gdal:ubuntu-small-3.10.0

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends passwd python3-pip python3-venv \
    && rm -rf /var/lib/apt/lists/*

RUN python3 -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

COPY pyproject.toml README.md ./

RUN python -c 'import tomllib; print("\n".join(tomllib.load(open("pyproject.toml", "rb"))["project"]["dependencies"]))' \
    > /tmp/runtime-requirements.txt \
    && python -m pip install -r /tmp/runtime-requirements.txt \
    && rm /tmp/runtime-requirements.txt

COPY app ./app
RUN python -m pip install --no-deps -e .
RUN python -m pip install '.[database,jobs]'
RUN groupadd --system --gid 10001 geodata \
    && useradd --uid 10001 --gid geodata --no-create-home --home-dir /nonexistent \
       --shell /usr/sbin/nologin geodata \
    && mkdir -p /app/data \
    && chown geodata:geodata /app/data

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -m app.healthcheck || exit 1

ENV PYTHONDONTWRITEBYTECODE=1
USER geodata

CMD ["python", "-m", "app.server"]

