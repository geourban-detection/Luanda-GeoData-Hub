FROM ghcr.io/osgeo/gdal:ubuntu-small-3.10.0

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends python3-pip python3-rasterio python3-pil \
    && rm -rf /var/lib/apt/lists/*

COPY requirements-api.txt pyproject.toml README.md ./
COPY app ./app
COPY data ./data

RUN python -m pip install --break-system-packages -r requirements-api.txt

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

