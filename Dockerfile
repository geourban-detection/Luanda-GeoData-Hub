FROM ghcr.io/osgeo/gdal:ubuntu-small-3.10.0

WORKDIR /app

COPY requirements.txt pyproject.toml README.md ./
COPY app ./app
COPY data ./data

RUN python -m pip install --no-cache-dir -r requirements.txt

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

