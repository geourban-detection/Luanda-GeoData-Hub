# Deployment

## Desenvolvimento

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[geospatial,dev]"
uvicorn app.main:app --reload
```

SQLite é o backend predefinido. Para usar PostgreSQL, instale o extra do
driver, defina `CATALOG_BACKEND=postgresql` e configure `DATABASE_URL`:

```bash
python -m pip install -e ".[database]"
export CATALOG_BACKEND=postgresql
export DATABASE_URL='postgresql+psycopg://user:password@localhost:5432/geodata'
```

O esquema PostgreSQL não é criado automaticamente pela API. Aplique
`alembic upgrade head` antes de iniciar os serviços.

### Fila distribuída RQ/Redis

O worker persistido na base continua a ser o modo predefinido. Para usar RQ,
instale o extra `jobs`, disponibilize Redis e defina a mesma configuração na
API e em todos os workers:

```bash
python -m pip install -e ".[jobs]"
export JOB_QUEUE_BACKEND=rq
export REDIS_URL=redis://localhost:6379/0
export RQ_QUEUE_NAME=geodata
```

Jobs são gravados primeiro no catálogo SQL e depois despachados para Redis.
O worker reenvia jobs pendentes, reclama-os atomicamente do catálogo,
renova leases e aplica retries espaçados. Se Redis estiver indisponível, a API
responde `503` com o ID do job; a gravação no catálogo não é perdida. Redis
deve ser privado e acessível apenas a serviços confiáveis, pois RQ usa
serialização de jobs. Para escalar workers, prefira PostgreSQL; SQLite requer
um ficheiro partilhado e não é recomendado para múltiplas réplicas.

### Métricas e dashboards

O endpoint `/metrics` expõe métricas HTTP Prometheus. Em modo estático, é
protegido pelo `API_AUTH_TOKEN`; no modo individual, requer uma conta válida.
Para scraping dedicado, configura `PROMETHEUS_TOKEN`, que é verificado
independentemente do modo de autenticação:

```bash
PROMETHEUS_TOKEN=<token-aleatorio-forte>
GRAFANA_ADMIN_PASSWORD=<password-forte>
docker compose --profile observability up -d
```

O perfil inicia Prometheus e Grafana, com dados persistidos em volumes. As
interfaces são publicadas apenas em `127.0.0.1`; altera isto apenas atrás de
um proxy autenticado. O valor local de fallback da password Grafana não deve
ser usado em produção.

### Testes de carga

Os cenários Locust são somente de leitura: exercitam liveness e listagem
paginada do catálogo, sem criar downloads ou tarefas geoespaciais. Instala o
extra e usa uma conta de leitura ou token válido:

```bash
python -m pip install -e ".[loadtest]"
LOCUST_TOKEN=<token-de-teste> \
  locust -f tests/load/locustfile.py \
  --host http://127.0.0.1:8000 --headless \
  --users 10 --spawn-rate 2 --run-time 2m \
  --csv /tmp/luanda-geodata-load
```

O processo termina com erro se a taxa de falhas exceder 1% ou o p95 global
ultrapassar 1 segundo. Executa primeiro em staging com dados e recursos
representativos; não uses endpoints de escrita para gerar carga sem limites.

## Produção

Defina pelo menos:

- `APP_ENV=production`;
- `AUTH_MODE=static` com `API_AUTH_TOKEN` forte, ou `AUTH_MODE=individual`;
- `CORS_ORIGINS` com origens HTTPS explícitas;
- `DATA_DIR` e diretórios filhos persistentes;
- `RATE_LIMIT_ENABLED=true`;
- `RATE_LIMIT_PER_MINUTE`.

No modo individual, provisiona a primeira conta sem abrir o auto-registo:

```bash
python scripts/manage_users.py create-user --username admin --role admin
```

O comando solicita e confirma a password sem a expor nos argumentos. Para
PostgreSQL, aplica primeiro as migrações e aponta `DATABASE_URL` para a base
correta. O login é limitado localmente por IP; usa um proxy com rate limiting
adicional se existirem várias réplicas.

Escolhe `--role admin`, `--role operator` ou `--role viewer` ao criar contas.
Os viewers têm acesso de leitura; pesquisas que persistem resultados também
exigem papel operativo. A migração aditiva atribui `viewer` às contas
existentes. A CLI não permite desativar nem despromover o último administrador
activo.

O Docker Compose mantém SQLite e o worker de polling por defeito. Redis está
disponível como serviço interno e pode ser ativado configurando
`JOB_QUEUE_BACKEND=rq`. O serviço PostGIS continua num perfil opcional; para
usá-lo, configure `CATALOG_BACKEND=postgresql`, a `DATABASE_URL` com hostname
`postgis`, inicie o perfil `postgis` e aplique as migrações antes da API.

```bash
docker compose up -d --build api worker
curl -f http://127.0.0.1:8000/health/live
curl -f http://127.0.0.1:8000/health/ready
```

## Migração SQLite para PostgreSQL/PostGIS

O migrador é explícito e nunca apaga o SQLite. A origem deve conter as tabelas
do catálogo suportadas e não ter referências órfãs; o destino deve estar vazio.
Um backup SQLite é criado automaticamente antes da execução. A transferência
é validada por contagens e SHA-256 dos payloads e contas provisionadas,
incluindo verificação das relações de cenas nas composições. Password hashes
e hashes de tokens ativos são preservados; tokens em claro não são armazenados
nem incluídos no relatório.

1. Faça uma cópia de segurança independente do catálogo SQLite.
2. Crie uma base PostgreSQL/PostGIS de teste e instale `.[database]`.
3. Configure `DATABASE_URL` para essa base.
4. Execute o dry-run e confirme `safe_to_migrate: true`:

   ```bash
   python scripts/migrate_sqlite_to_postgres.py \
     --sqlite-path data/catalog/hub_catalog.sqlite3 \
     --database-url "$DATABASE_URL" \
     --dry-run
   ```

5. Execute a migração apenas depois de rever o relatório e confirmar origem,
   destino e backup:

   ```bash
   python scripts/migrate_sqlite_to_postgres.py \
     --sqlite-path data/catalog/hub_catalog.sqlite3 \
     --database-url "$DATABASE_URL" \
     --execute \
     --report-path data/catalog/migration-report.json
   ```

6. Confirme no relatório que contagens e hashes coincidem. Só depois de
   validar a aplicação pode selecionar `CATALOG_BACKEND=postgresql`.

O destino não pode conter cenas, aquisições, composições ou análises. Se a
execução falhar, preserve a origem e o backup; investigue o erro antes de
repetir. O downgrade Alembic está desativado para evitar apagar dados.

## Observabilidade

- `/health/live`: processo vivo.
- `/health/ready`: diretórios e catálogo disponíveis.
- Logs HTTP incluem método, caminho, estado e duração.
- Tiles expiram após 24 horas e o diretório possui limite configurado em código.
