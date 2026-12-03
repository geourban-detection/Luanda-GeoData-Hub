# Luanda GeoData Hub

Plataforma técnica em Python para aquisição, organização, processamento e disponibilização de dados geoespaciais de Luanda e da província homónima, recorrendo a fontes abertas e a dados oficiais ou públicos quando disponíveis.

## Índice

- [1. Apresentação](#1-apresentação)
- [2. Funcionalidades implementadas](#2-funcionalidades-implementadas)
- [3. Tecnologias utilizadas](#3-tecnologias-utilizadas)
- [4. Arquitetura](#4-arquitetura)
- [5. Requisitos do sistema](#5-requisitos-do-sistema)
- [6. Instalação no Windows](#6-instalação-no-windows)
- [7. Instalação no Linux](#7-instalação-no-linux)
- [8. Configuração do ambiente](#8-configuração-do-ambiente)
- [9. Docker e infraestrutura](#9-docker-e-infraestrutura)
- [10. Desenvolvimento e manutenção](#10-desenvolvimento-e-manutenção)
- [11. Dados e armazenamento](#11-dados-e-armazenamento)
- [12. Segurança](#12-segurança)
- [13. Problemas comuns](#13-problemas-comuns)
- [14. Contribuição e licença](#14-contribuição-e-licença)
- [15. Validação deste README](#15-validação-deste-readme)
- [Relatórios do projeto](./report/README.md)

## 1. Apresentação

**Nome:** Luanda GeoData Hub  
**Versão da aplicação:** `0.1.0`

O projeto pretende reunir metadados e dados geoespaciais do território de Luanda para consulta, aquisição controlada, processamento e integração por APIs. Resolve a dispersão de fontes e formatos através de uma estrutura local normalizada, scripts de preparação e uma API FastAPI.

**Público-alvo:** investigadores, entidades públicas, administradores de sistemas, estudantes e programadores que trabalhem com dados urbanos, ambientais ou geoespaciais.

**Objetivos principais:**

- descobrir e catalogar cenas Sentinel-2;
- descarregar ativos raster autorizados;
- processar limites administrativos, edifícios, vias, hidrografia, terreno e cobertura do solo;
- preservar metadados, proveniência e hashes SHA-256;
- disponibilizar dados e visualizações por uma API HTTP;
- oferecer SQLite por defeito e um backend PostgreSQL/PostGIS selecionável;
- migrar explicitamente o catálogo SQLite para uma base PostgreSQL vazia, após validação e backup.

## 2. Funcionalidades implementadas

### Catálogo e pesquisa

- pesquisa STAC no Element84 Earth Search;
- filtros por intervalo de datas, cobertura de nuvens e área de interesse;
- normalização de cenas;
- persistência das cenas em `data/catalog/hub_catalog.sqlite3`;
- listagem e consulta de metadados por ID.

### Aquisição

- seleção restrita a cinco cenas autorizadas manualmente no endpoint de download;
- download em segundo plano das bandas B02, B03, B04, B08 e SCL;
- download sob demanda por operação: `rgb`, `ndvi`, `ndbi`, `composite` ou `standard`;
- NDBI utiliza B11 e B08; NDVI utiliza B08 e B04; RGB utiliza B04, B03 e B02;
- validação da presença, legibilidade, CRS e resolução de todas as bandas obrigatórias antes de marcar a aquisição como concluída;
- criação de `manifest.json` e hashes por ativo, sem substituir ficheiros existentes;
- consulta do estado de uma aquisição.

Os produtos são registados por cena no catálogo, separados em `original`,
`clipped`, `masked`, `cogs` e `previews`. Para sincronizar no catálogo os
produtos locais já existentes (série anual, piloto e aquisições), executar:

```powershell
.\.venv\Scripts\python.exe scripts\register_local_products.py
```

### Processamento

- recorte de limites administrativos;
- extração de edifícios, vias, cursos de água e amenidades de OSM;
- geração de mosaicos e recortes de DEM e cobertura do solo;
- composição RGB multitemporal com alinhamento raster e máscara SCL;
- calibração radiométrica aplicada exclusivamente à representação visual dos tiles.
- conversão radiométrica L2A para reflectância Float32;
- máscaras SCL independentes para dados válidos, nuvens, sombras, água, pixels incertos e inválidos;
- produtos parciais `ready_partial` com bandas disponíveis e bandas em falta explícitas;
- COGs e previews RGB gerados para os pilotos Sentinel-2 locais de 2020 e 2022;
- normalização da hidrografia OSM limitada à AOI piloto GeoUrban.

### Visualização e API

- estado da API;
- metadados e provedores;
- pesquisa e consulta de catálogo;
- consulta de cenas, ativos, metadados, bandas e pré-visualizações;
- criação e consulta de composições;
- tiles RGB, por banda e SCL;
- visualização de COGs de reflectância sem reaplicar calibração radiométrica, preservando a resolução nativa do SCL;
- documentação OpenAPI em `/docs`.

### Contrato da API

- `/api/v1` é a família principal e oficial para novos clientes.
- Rotas antigas `/api`, `/api/acquisitions` e `/api/imagery` permanecem disponíveis
  por compatibilidade e recebem o cabeçalho `Deprecation: true`.
- Erros seguem um envelope estruturado `{"error": {"code", "message", "details"}}`.
- Operações assíncronas devolvem HTTP `202`, um identificador da tarefa e o
  cabeçalho `Location` para acompanhamento.
- Aquisições, composições e análises aceitam `Idempotency-Key`.
- Listagens suportam `limit` e `offset`; respostas paginadas incluem metadados
  de `count`, `total`, `limit` e `offset` onde aplicável.

Para arranque, produção, health checks e migração de persistência, consulte
[docs/DEPLOYMENT.md](./docs/DEPLOYMENT.md).

Os limites administrativos de referência são históricos e não substituem a divisão oficial atual de Angola. Os dados OSM são comunitários e não constituem um inventário oficial.

## 3. Tecnologias utilizadas

| Categoria | Tecnologia |
|---|---|
| Linguagem | Python `>=3.11,<3.15` |
| Versão local configurada | Python 3.14 (`.python-version`) |
| Backend/API | FastAPI `>=0.115,<1`, Uvicorn `>=0.34,<1` |
| Configuração/modelos | Pydantic Settings `>=2.7,<3` |
| HTTP/STAC | requests `>=2.32,<3`, httpx `>=0.28,<1`, pystac-client `>=0.9,<1` |
| Dados geoespaciais | GDAL `>=3.10,<4`, GeoPandas `>=1.0,<2`, Rasterio `>=1.3.9,<2`, Shapely `>=2.0,<3`, PyProj `>=3.7,<4` |
| Runtime de rasters da API | NumPy `>=1.26,<3`, rio-tiler `>=7,<8`, Pillow `>=10.4,<13` |
| Validação/geração COG | rio-cogeo `>=5,<6` (runtime) |
| Catálogo | SQLite 3 ou PostgreSQL/PostGIS selecionado por configuração |
| ORM e migrações | SQLAlchemy 2, GeoAlchemy2 e Alembic |
| Base PostgreSQL | Imagem `postgis/postgis:17-3.5` |
| Infraestrutura | Docker e Docker Compose |
| Testes/lint | pytest `>=8.3,<9`, pytest-cov `>=6,<7`, Ruff `>=0.9,<1` |
| Empacotamento | setuptools `>=75` |

SQLite continua a ser o backend por defeito. O backend PostgreSQL/PostGIS e as migrações Alembic estão implementados, mas a aplicação não migra dados nem cria o esquema PostgreSQL automaticamente. A ligação e o esquema têm de ser configurados e inicializados explicitamente.

## 4. Arquitetura

```text
Luanda-GeoData-Hub/
├── app/
│   ├── api/routes/       endpoints FastAPI
│   ├── catalog/          modelos e repositórios SQLite/PostgreSQL
│   ├── core/             configuração Pydantic
│   ├── acquisition/      gestão e download de ativos
│   ├── processing/       composições raster
│   ├── providers/        Earth Search e Planetary Computer
│   ├── ingestion/        integração preparada
│   └── main.py           aplicação e registo dos routers
├── scripts/              aquisição e processamento operacional
├── tests/                testes pytest
├── data/
│   ├── raw/              arquivos de origem
│   ├── processed/        dados preparados
│   ├── catalog/          hub_catalog.sqlite3
│   ├── geourban/         produtos piloto e validação
│   ├── phase2/           preparados, COG e pré-visualizações
│   ├── pilot/            produtos piloto
│   ├── cache/            cache de tiles
│   └── temporary/        dados temporários
├── metadata/             inventários JSON/CSV
├── catalog/              metadados STAC estáticos
├── docs/                 guias e documentação de utilização
├── report/               relatórios organizados por tema
└── docker-compose.yml
```

Fluxo principal:

1. o cliente consulta Earth Search;
2. o módulo de catálogo normaliza e guarda cenas no backend selecionado;
3. o módulo de aquisição descarrega ativos autorizados para `data/raw/`;
4. o processamento cria composições ou outros produtos;
5. o módulo de tiles lê os rasters locais e devolve PNG;
6. os scripts adicionais geram dados administrativos, OSM e rasters processados.

### Endpoints principais

| Método | Caminho | Função |
|---|---|---|
| `GET` | `/health` | Estado da API |
| `GET` | `/api/providers` | Provedores disponíveis |
| `GET` | `/api/catalog/search` | Pesquisa STAC |
| `GET` | `/api/catalog/datasets` | Lista cenas do catálogo configurado |
| `GET` | `/api/catalog/datasets/{dataset_id}` | Consulta uma cena |
| `GET` | `/api/v1/satellite/products` | Lista cenas pesquisadas e guardadas no catálogo |
| `GET` | `/api/v1/satellite/search` | Pesquisa Earth Search e guarda metadados, sem descarregar rasters |
| `GET` | `/api/v1/catalog/scenes` | Lista produtos locais prontos/parciais, com estado explícito |
| `POST` | `/api/acquisitions/preview` | Verifica uma cena autorizada |
| `POST` | `/api/acquisitions/search` | Pesquisa por conveniência |
| `POST` | `/api/acquisitions/download` | Inicia download de cena autorizada |
| `GET` | `/api/acquisitions/{acquisition_id}` | Estado da aquisição |
| `POST` | `/api/imagery/composites` | Inicia composição |
| `GET` | `/api/imagery/composites/{composite_id}` | Estado da composição |
| `GET` | `/api/imagery/scenes` | Lista cenas |
| `GET` | `/api/imagery/scenes/available` | Lista cenas com B02/B03/B04/B08/SCL locais e validados |
| `GET` | `/api/imagery/scenes/{scene_id}/assets` | Lista ativos locais/remotos |
| `GET` | `/api/imagery/scenes/{scene_id}/bands/{band}` | Obtém GeoTIFF local |
| `GET` | `/api/imagery/scenes/{scene_id}/preview` | Obtém pré-visualização |
| `GET` | `/api/tiles/{scene_id}/rgb/{z}/{x}/{y}.png` | Tile RGB |
| `GET` | `/api/tiles/{scene_id}/{band}/{z}/{x}/{y}.png` | Tile de banda ou SCL |
| `GET` | `/api/tiles/{image_id}/{z}/{x}/{y}.png` | Tile de raster preparado |
| `POST` | `/api/v1/auth/login` | Inicia sessão individual |
| `GET` | `/api/v1/auth/me` | Consulta a conta autenticada |
| `POST` | `/api/v1/auth/logout` | Revoga o token atual |

## 5. Requisitos do sistema

### Obrigatórios

- Python `>=3.11,<3.15`;
- `pip`;
- ligação à Internet para Earth Search e downloads;
- GDAL compatível em instalações locais;
- armazenamento suficiente para dados raster;
- Windows 10/11 ou Linux.

### Opcionais

- Docker Desktop no Windows ou Docker Engine no Linux;
- Docker Compose;
- PostgreSQL/PostGIS;
- Git;
- QGIS;
- Planetary Computer.

Não existe requisito mínimo de RAM ou disco definido no projeto. Em desenvolvimento, considere pelo menos 8 GB de RAM. O conjunto atual pode ocupar mais de 1 GB em `data/`; o espaço necessário depende das aquisições e processamentos.

## 6. Instalação no Windows

Execute os comandos no PowerShell a partir da pasta onde pretende guardar o projeto.

### 6.1. Instalar requisitos

Instale Python 3.14 ou outra versão dentro de `>=3.11,<3.15`, Git e, opcionalmente, Docker Desktop.

```powershell
python --version
git --version
python -m pip --version
docker --version
docker compose version
```

### 6.2. Obter o código

```powershell
git clone https://github.com/system-detection/Luanda-GeoData-Hub.git
Set-Location .\Luanda-GeoData-Hub
```

### 6.3. Criar o ambiente

```powershell
py -3.14 -m venv .venv
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip setuptools
python -m pip install -e ".[geospatial,database,dev]"
```

Se Python 3.14 não estiver disponível, utilize o Python 3.11, 3.12 ou 3.13 disponível.

### 6.4. Configurar o ambiente

```powershell
Copy-Item .env.example .env
notepad .env
```

Substitua valores de exemplo e mantenha o ficheiro fora do controlo de versões.

### 6.5. Executar sem Docker

```powershell
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

SQLite é o backend por defeito. Para PostgreSQL, instale o extra `database`,
configure `CATALOG_BACKEND=postgresql` e `DATABASE_URL`, e aplique as migrações
antes de iniciar a API.

### 6.6. Executar com Docker

```powershell
docker compose up --build
```

Numa segunda sessão:

```powershell
Invoke-RestMethod http://localhost:8000/health
Start-Process http://localhost:8000/docs
```

Parar:

```powershell
docker compose down
```

## 7. Instalação no Linux

Os comandos abaixo usam Debian/Ubuntu. Para a opção Docker, instala primeiro Docker Engine e o plugin Docker Compose seguindo as instruções da tua distribuição. O Docker é a forma recomendada para iniciar a API com o runtime geoespacial, sem instalar GDAL e Rasterio directamente no sistema. O serviço PostGIS continua opcional e a ligação da API pelo Compose requer configuração explícita.

### 7.1. Obter o projecto

```bash
git clone https://github.com/system-detection/Luanda-GeoData-Hub.git
cd Luanda-GeoData-Hub
```

Se já tens o projecto, entra na pasta em que está o `docker-compose.yml`.

### 7.2. Iniciar com Docker (recomendado)

```bash
cp .env.example .env
mkdir -p secrets
chmod 700 secrets
export APP_UID="$(id -u)"
export APP_GID="$(id -g)"
docker compose up --build -d
docker compose ps
curl -fsS http://localhost:8000/health
```

Abre a documentação da API em <http://localhost:8000/docs>. Para acompanhar os logs ou parar os serviços:

```bash
docker compose logs -f api
docker compose down
```

O Compose lê as credenciais do ficheiro `.env`. Altera `POSTGRES_PASSWORD` para uma palavra-passe tua antes de iniciar o projecto. O ficheiro `.env` não deve ser partilhado nem enviado para o Git. Os dados da aplicação ficam em `data/` e os dados PostgreSQL num volume Docker.

Se `docker compose` indicar falta de permissões, inicia os comandos com `sudo` ou configura o acesso do teu utilizador ao Docker conforme as instruções da distribuição.

### 7.3. Executar localmente com Python (opcional)

Esta opção precisa de Python `>=3.11,<3.15`, `venv`, `pip` e das bibliotecas nativas exigidas pelo GDAL. Em Debian/Ubuntu, instala primeiro os pacotes GDAL de desenvolvimento compatíveis com o GDAL usado pelo sistema; as versões têm de corresponder.

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip python3-dev git gdal-bin libgdal-dev
python3 --version
gdal-config --version
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip setuptools
python -m pip install -e ".[geospatial,database,dev]"
cp .env.example .env
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Confirma o estado com `curl -fsS http://localhost:8000/health` e abre <http://localhost:8000/docs>. Para parar o servidor, carrega em `Ctrl+C` no terminal.

Se a instalação local falhar ao compilar GDAL ou Rasterio, usa a opção Docker acima: as dependências geoespaciais já estão preparadas no container.

## 8. Configuração do ambiente

Crie `.env` a partir de `.env.example`. O ficheiro é ignorado pelo Git.

| Variável | Finalidade | Obrigatoriedade | Exemplo seguro |
|---|---|---|---|
| `APP_NAME` | Nome apresentado pela aplicação | Opcional | `Luanda GeoData Hub` |
| `APP_ENV` | Modo da aplicação; `production` exige autenticação | Opcional | `development` |
| `APP_PORT` | Porta local publicada pelo Docker Compose; o container escuta em `8000` | Opcional | `8000` |
| `APP_BIND_ADDRESS` | Endereço local publicado pelo Compose | Opcional; manter local no desenvolvimento | `127.0.0.1` |
| `APP_UID`, `APP_GID` | Identidade não-root do API/worker no Compose | Opcional; alinhar com permissões dos volumes | UID/GID do serviço |
| `API_AUTH_TOKEN` | Bearer token estático | Obrigatório em produção com `AUTH_MODE=static` | segredo gerado fora do Git |
| `AUTH_MODE` | Autenticação `static` ou `individual` | Opcional; `static` por defeito | `individual` |
| `AUTH_TOKEN_TTL_DAYS` | Validade dos tokens individuais | Opcional | `30` |
| `AUTH_LOGIN_LIMIT_PER_MINUTE` | Limite local de tentativas de login por IP | Opcional | `10` |
| `CORS_ORIGINS` | Origens web permitidas, separadas por vírgula | Opcional | `https://app.exemplo.ao` |
| `DATA_DIR` | Diretório raiz dos dados | Opcional | `./data` |
| `RAW_DATA_DIR` | Dados não processados | Opcional | `./data/raw` |
| `PROCESSED_DATA_DIR` | Dados processados | Opcional | `./data/processed` |
| `CATALOG_DATA_DIR` | Diretório do catálogo SQLite | Opcional | `./data/catalog` |
| `COMPOSITES_DATA_DIR` | Composições raster | Opcional | `./data/composites` |
| `DERIVED_DATA_DIR` | Produtos derivados | Opcional | `./data/derived` |
| `CACHE_DATA_DIR` | Cache de tiles | Opcional | `./data/cache` |
| `TEMPORARY_DATA_DIR` | Ficheiros temporários | Opcional | `./data/temporary` |
| `EARTH_SEARCH_URL` | URL STAC Element84 | Opcional | `https://earth-search.aws.element84.com/v1` |
| `PLANETARY_COMPUTER_STAC_URL` | URL STAC Planetary Computer | Opcional | `https://planetarycomputer.microsoft.com/api/stac/v1` |
| `OAM_API_URL` | URL OpenAerialMap | Opcional | `https://api.openaerialmap.org` |
| `POSTGRES_DB` | Base PostGIS | Necessária apenas no perfil `postgis` | `geodata` |
| `POSTGRES_USER` | Utilizador PostGIS | Necessária apenas no perfil `postgis` | `geodata` |
| `POSTGRES_PASSWORD` | Palavra-passe PostGIS | Necessária apenas no perfil `postgis` | segredo longo |
| `CATALOG_BACKEND` | Backend do catálogo | Opcional; SQLite por defeito | `sqlite` ou `postgresql` |
| `DATABASE_URL` | URL SQLAlchemy para PostgreSQL | Necessária com `CATALOG_BACKEND=postgresql` | `postgresql+psycopg://geodata:segredo@localhost:5432/geodata` |
| `JOB_QUEUE_BACKEND` | Fila persistida na base ou RQ/Redis | Opcional; `database` por defeito | `database` ou `rq` |
| `REDIS_URL` | URL Redis para RQ | Necessária com `JOB_QUEUE_BACKEND=rq` | `redis://localhost:6379/0` |
| `RQ_QUEUE_NAME` | Nome da fila RQ | Opcional | `geodata` |
| `RQ_JOB_TIMEOUT_SECONDS` | Timeout máximo por job RQ | Opcional | `3600` |

Para instalar o driver PostgreSQL localmente:

```bash
python -m pip install -e ".[database]"
```

Dentro de um contentor, `localhost` aponta para o próprio
contentor; quando a aplicação estiver ligada ao serviço Compose `postgis`,
`DATABASE_URL` deve usar o hostname `postgis`. O perfil PostGIS atual não
configura automaticamente o backend da API nem a ordem de arranque; a
integração completa do Compose permanece trabalho futuro.

## 9. Docker e infraestrutura

### Serviços

- `api`: construída pelo `Dockerfile`, disponível em `127.0.0.1:8000` por omissão;
- `worker`: processa downloads, composições e análises;
- `redis`: serviço interno opcional, no perfil `rq`, sem porta publicada;
- `postgis`: serviço opcional, iniciado com o perfil `postgis`;
- volume `postgis_data`: dados persistentes do PostgreSQL opcional;
- volume Redis persistente e bind mounts de `./data` e `./secrets`.

API e worker executam como utilizador não-root, sem montar o código do host,
com filesystem raiz read-only, `/tmp` temporário limitado e sem capabilities
Linux. Em Linux, define `APP_UID`/`APP_GID` para a identidade autorizada a
escrever em `data/` e ler `secrets/`; o Compose não altera permissões por ti.
Reconstrói a imagem para aplicar alterações ao código.

O worker usa a fila persistida na base por omissão. Para distribuir tarefas
através de RQ, configure `JOB_QUEUE_BACKEND=rq` e `REDIS_URL` para um Redis
acessível pela API e pelos workers. A aplicação grava primeiro o job no
catálogo SQL; Redis transporta o trabalho, enquanto o catálogo continua a ser
a fonte do estado. O worker reconcilia jobs pendentes, aplica retries e renova
leases durante tarefas longas. Inicia o serviço Redis explicitamente com
`docker compose --profile rq up -d redis api worker`; a configuração predefinida
não inicia nem depende do Redis.

Altera `APP_PORT` no `.env` para publicar a API noutra porta local. As portas
ficam limitadas à própria máquina. Não altere o bind para `0.0.0.0`
sem configurar autenticação e controlos de acesso para a API.
O worker de polling usa um bloqueio exclusivo no catálogo (advisory lock no
PostgreSQL ou bloqueio de ficheiro no SQLite). Workers RQ usam claims
atómicos por job e podem escalar; para múltiplos workers, PostgreSQL é
preferível. SQLite continua adequado a uma única instância com armazenamento
partilhado e não é uma base recomendada para escalabilidade horizontal.
Jobs interrompidos são recuperados após expirar o lease.

### Observabilidade local

A aplicação usa logs no terminal e endpoints `/health/live` e
`/health/ready`. Não inclui Prometheus nem Grafana.

### Comandos

```powershell
# Windows
docker compose up --build
docker compose ps
docker compose logs -f api
docker compose logs -f worker
docker compose restart api
docker compose down
```

Para iniciar também o PostGIS preparado:

```bash
docker compose --profile postgis up -d postgis
```

```bash
# Linux
docker compose up --build
docker compose ps
docker compose logs -f api
docker compose logs -f postgis
docker compose restart api
docker compose down
```

Verificar PostgreSQL:

```powershell
docker compose exec postgis pg_isready -U geodata -d geodata
```

Para remover também o volume do PostGIS:

```powershell
docker compose down -v
```

Esta última operação apaga os dados PostgreSQL persistidos; não apaga o diretório `data/`.

## 10. Desenvolvimento e manutenção

Para perceber os limites actuais da API e os próximos pontos de melhoria,
consulta a [auditoria de alinhamento da API](./report/operations/API_CONTRACT_AUDIT.md).

### Desenvolvimento

```powershell
uvicorn app.main:app --reload
```

Swagger: <http://localhost:8000/docs>  
ReDoc: <http://localhost:8000/redoc>

### Testes

```powershell
python -m pytest -q
python -m pytest --cov=app --cov-report=term-missing
```

### Lint

```powershell
ruff check .
ruff format --check .
```

### Build Python

Não existe script de empacotamento dedicado. A instalação em modo editável usa a configuração setuptools:

```powershell
python -m pip install -e ".[geospatial,database,dev]"
```

### Scripts de dados

Exemplos confirmados no repositório:

```powershell
python scripts/process_boundaries.py
python scripts/process_osm.py
python scripts/download_sources.py
python scripts/download_rasters.py
python scripts/acquire_sentinel2_timeseries.py
```

Use `--help` nos scripts com argparse para consultar opções.

### Migrações

SQLite inicializa as suas tabelas na primeira utilização. PostgreSQL requer a
aplicação explícita das revisões Alembic. O migrador SQLite→PostgreSQL valida
a integridade e referências do catálogo, exige destino vazio, cria um backup
cifrado (requer keyring) e compara contagens e SHA-256 do catálogo e contas.
Consulte
[docs/DEPLOYMENT.md](./docs/DEPLOYMENT.md); não use `--execute` sem rever o
relatório `--dry-run` e confirmar o backup.

### Logs

Uvicorn escreve no terminal por defeito. Docker:

```powershell
docker compose logs -f api
```

Não existe um ficheiro de logging configurado no código atual.

### Atualizar dependências

```powershell
python -m pip install --upgrade pip
python -m pip install -e ".[geospatial,database,dev]"
```

## 11. Dados e armazenamento

### Tipos e formatos

- GeoJSON: limites administrativos e AOI;
- GeoPackage: edifícios, hidrografia, vias e amenidades OSM;
- PBF: extrato nacional OSM;
- GeoTIFF/COG: Sentinel-2, DEM, cobertura do solo e composições;
- PNG: pré-visualizações e tiles;
- SQLite: backend predefinido;
- JSON/CSV: metadados e inventários.

### Persistência

- origem bruta em `data/raw/`;
- resultados preparados em `data/processed/`;
- cenas em `data/catalog/hub_catalog.sqlite3`;
- composições em `data/composites/`;
- cache de tiles em `data/cache/tiles/`;
- produtos piloto em `data/geourban/`, `data/pilot/` e `data/phase2/`.

Os dados em `data/` são ignorados pelo Git, exceto JSON, GeoJSON e CSV permitidos pelas regras `.gitignore`.

### Metadados

Os metadados incluem ID da cena, fornecedor, ativo, data, cobertura de nuvens, CRS, bbox, licenciamento e localização local. Inventários principais:

- `metadata/sentinel2_timeseries.json`;
- `metadata/sentinel2_timeseries.csv`;
- `metadata/datasets.json`;
- `metadata/raster_downloads.json`;
- `metadata/sources.md`.

### Importação e exportação

O projeto oferece scripts de download/importação e endpoints de consulta/download. A exportação está limitada a GeoTIFF, PNG e composições disponíveis no sistema de ficheiros ou pelos endpoints. Não existe um endpoint genérico de exportação de catálogo.

### Limitações comprovadas

- Sentinel-2 representa uma área central de Luanda, não toda a província;
- ADM1 é de 2021 e ADM2 é de 2006;
- OSM é comunitário;
- a composição mistura datas e não representa uma observação única;
- PostgreSQL/PostGIS: backend selecionável, requer driver, URL e migração explícita;
- serviços externos podem estar indisponíveis ou aplicar limites.

## 12. Segurança

- nunca confirme `.env`, tokens ou palavras-passe;
- altere `POSTGRES_PASSWORD` antes de publicar o Compose;
- use permissões restritas no ficheiro `.env`;
- não publique URLs assinadas ou credenciais no catálogo ou nos rasters;
- valide parâmetros de data, bbox, nuvens e IDs;
- downloads de ativos remotos aceitam apenas HTTPS público, resolvem e fixam o IP validado, e revalidam cada redirect;
- produção exige TLS configurado, token estático com pelo menos 32 caracteres ou autenticação individual com keyring;
- assets servidos pela API têm de estar dentro das raízes de dados aprovadas; caminhos externos e symlinks escapados são recusados;
- downloads de assets e tiles têm limites locais adicionais; em várias réplicas, aplicar limites partilhados no gateway;
- mantenha Redis apenas na rede interna: RQ usa payloads serializados e não deve aceitar jobs de clientes não confiáveis;
- mantenha `data/` separado do código-fonte e faça cópias de segurança;
- execute serviços apenas na rede necessária;
- atualize Python, pip e dependências regularmente;
- respeite licenças e atribuições dos dados;
- não exponha a porta `5432` publicamente em produção.

Em `APP_ENV=production`, `AUTH_MODE=static` exige `API_AUTH_TOKEN`; `AUTH_MODE=individual` usa contas provisionadas localmente, passwords Argon2id e tokens opacos revogáveis armazenados apenas como hashes. Não há auto-registo público. Os papéis são `admin`, `operator` e `viewer`: viewers não escrevem nem executam pesquisas que persistem dados; operadores acedem às operações da API; administradores têm acesso total. Crie a primeira conta por CLI:

```bash
python scripts/manage_users.py create-user \
  --username admin \
  --name "Hub Administrator" \
  --email admin@example.test \
  --role admin
```

O CLI solicita a password sem a incluir nos argumentos do processo. `disable-user`,
`enable-user`, `reset-password`, `set-role` e `list-users` também são suportados;
a CLI impede desativar ou despromover o último administrador ativo. Contas já
existentes recebem o papel `viewer` por defeito na atualização do esquema. A API
individual disponibiliza `POST /api/v1/auth/login`, `GET /api/v1/auth/me` e
`POST /api/v1/auth/logout`. Os tokens expiram segundo `AUTH_TOKEN_TTL_DAYS`;
o limite de login é por processo e ainda não é partilhado entre réplicas.
No modo local predefinido, a autenticação fica desligada quando não existe
`API_AUTH_TOKEN`. O token estático é uma credencial entre serviços: não o
inclua em variáveis `NEXT_PUBLIC_*` nem no código do navegador. Use HTTPS e
mantenha a porta PostGIS privada.

## 13. Problemas comuns

### Dependências em falta

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[geospatial,database,dev]"
```

No Linux:

```bash
source .venv/bin/activate
python -m pip install -e ".[geospatial,database,dev]"
```

### `.env.example` ou `.env` não encontrado

Execute os comandos na raiz do repositório, onde existem `pyproject.toml`, `Dockerfile` e `.env.example`.

### Porta 8000 ou 5432 ocupada

Windows:

```powershell
Get-NetTCPConnection -LocalPort 8000,5432 -ErrorAction SilentlyContinue
```

Linux:

```bash
ss -ltnp | grep -E ':8000|:5432'
```

Pare o processo conflitante ou altere a publicação da porta no Compose.

### Earth Search indisponível

Verifique Internet/DNS:

```powershell
Invoke-RestMethod https://earth-search.aws.element84.com/v1
```

O endpoint `/api/catalog/search` devolve HTTP 502 quando o fornecedor falha.

### Base PostgreSQL não fica saudável

```powershell
docker compose config
docker compose logs postgis
docker compose ps
```

Para reconstrução limpa:

```powershell
docker compose down
docker compose up --build
```

`docker compose down -v` apaga volumes nomeados, incluindo o volume de dados
PostGIS e o volume Redis; não é um procedimento normal de recuperação e não
deve ser executado em produção.

### Ficheiros raster não encontrados

Execute primeiro a aquisição ou o script correspondente. O endpoint de tile devolve HTTP 503 quando metadados radiométricos ou bandas locais não estão disponíveis.

### Permissões no Linux

```bash
export APP_UID="$(id -u)"
export APP_GID="$(id -g)"
docker compose config --quiet
```

Confirma previamente que a identidade escolhida pode escrever nos volumes de
dados e ler apenas os secrets necessários. Evita executar a aplicação como root
ou alterar recursivamente ownership de dados existentes sem um plano aprovado.

### Caminhos no Windows

Utilize barras invertidas no PowerShell e execute os scripts a partir da raiz. Não grave caminhos absolutos no `.env`.

## 14. Contribuição e licença

O repositório não contém ainda um guia formal de contribuição ou `CODE_OF_CONDUCT.md`. Sugestões técnicas devem:

- preservar a compatibilidade Python declarada;
- incluir testes para novas APIs ou processamento;
- executar `ruff check .` e `python -m pytest -q`;
- não incluir dados confidenciais;
- documentar proveniência e licença de dados externos.

O projeto está licenciado nos termos da **MIT License** definida em [LICENSE](./LICENSE).

O ficheiro de licença identifica `Copyright (c) 2026 Detection System`.

## 15. Validação deste README

Validações realizadas no ambiente disponível:

- Python: `3.14.7`;
- Docker: `29.9.1`;
- Docker Compose: `v5.6.0`;
- `docker compose config`: válido;
- ambiente `.venv`: 34 testes aprovados;
- Ruff: todas as verificações aprovadas;
- `.env.example`: não contém credenciais reais;
- `.env`: permanece ignorado pelo Git.

Não foram validados neste ambiente: uma instalação limpa em Linux, uma instalação limpa em Windows, a aquisição ao vivo de novas cenas e a publicação externa do PostGIS. O Docker Compose foi analisado, mas não foi iniciado para concluir esta documentação.
