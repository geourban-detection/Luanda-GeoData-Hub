# Luanda GeoData Hub

Uma plataforma de aquisição, organização, processamento e disponibilização de dados geoespaciais de Luanda, provenientes de fontes abertas e oficiais.

## Stack inicial

- Python 3.14 local ou Python 3.11+ no Docker
- FastAPI e Uvicorn
- Pydantic
- GeoPandas, Rasterio, GDAL, Shapely e PyProj
- PostgreSQL/PostGIS
- Docker Compose

## Estrutura

```text
app/
  api/routes/       API HTTP
  catalog/          modelos de metadados e catálogo
  core/             configuração partilhada
  ingestion/        integrações com fontes externas
  processing/       processamento raster e vectorial
data/
  raw/              dados originais
  processed/        resultados preparados
  catalog/          metadados e itens STAC
scripts/            tarefas operacionais
tests/              testes automatizados
```

## Configuração local

No Windows PowerShell:

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[geospatial,database,dev]"
Copy-Item .env.example .env
```

Inicia a API:

```powershell
uvicorn app.main:app --reload
```

Documentação: <http://localhost:8000/docs>

## Docker

```powershell
docker compose up --build
```

A API fica disponível em <http://localhost:8000> e o PostGIS em `localhost:5432`.

## Testes

```powershell
pytest
ruff check .
```
