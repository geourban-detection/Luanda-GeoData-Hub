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

## Série temporal Sentinel-2

Uma série de referência L2A para a área de amostra central de Luanda
(2015–2026) foi descarregada, recortada e validada. A lista de cenas,
datas, cobertura e qualidade está em
[`metadata/sentinel2_timeseries.csv`](./metadata/sentinel2_timeseries.csv).

Para repetir a aquisição e a validação:

```powershell
python scripts/acquire_sentinel2_timeseries.py
```

Os GeoTIFF multibanda com máscara de nuvens ficam em
`data/processed/satellite/sentinel-2/<ano>/`. A ordem das bandas é
B02 (azul), B03 (verde), B04 (vermelho), B08 (infravermelho próximo).
No QGIS, para visualização RGB natural, seleccione as bandas 3, 2 e 1
como vermelho, verde e azul.

Esta série cobre uma área de amostra central, não toda a província.
Ver [relatório de aquisição](./docs/acquisition_report.md) para datas,
percentagem de pixels claros e limitações.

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

## API central de integração

O backend central já expõe interfaces iniciais para pesquisa e preparação de dados:

- `GET /api/providers`
- `GET /api/catalog/search`
- `GET /api/catalog/datasets`
- `GET /api/catalog/datasets/{dataset_id}`
- `POST /api/acquisitions/download`
- `GET /api/acquisitions/{acquisition_id}`
- `POST /api/imagery/composites`
- `GET /api/imagery/composites/{composite_id}`
- `GET /api/tiles/{image_id}/{z}/{x}/{y}.png`

### Pesquisa de cenas

```powershell
Invoke-RestMethod "http://localhost:8000/api/catalog/search?start=2026-07-01&end=2026-08-31&cloud_max=40&limit=20"
```

As cenas são normalizadas e persistidas no catálogo local
`data/catalog/hub_catalog.sqlite3`. Os produtos originais são descarregados em
`data/raw/satellite/sentinel-2/<data>/`, e as composições são escritas em
`data/composites/`. Os tiles gerados são guardados em `data/cache/tiles/`.

O catálogo SQLite atual permite uso local e testes sem um servidor de base de
dados. A configuração PostgreSQL/PostGIS continua preparada para centralização
do catálogo em implantação Docker; migrações e política de escrita devem ser
aplicadas antes de substituir a persistência local.
