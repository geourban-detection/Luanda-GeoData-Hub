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

### Chaves, TLS e cópias de segurança

Crie o diretório de segredos antes de iniciar o Compose. A chave de dados é
gerada uma vez e não deve ser guardada no repositório, em `data/` nem junto da
cópia de segurança cifrada:

```bash
mkdir -p secrets
chmod 700 secrets
python scripts/manage_crypto_keys.py initialize
```

O keyring fica com permissões restritas no host e é montado como somente de
leitura nos contentores. Para proteger a recuperação, crie também uma cópia
cifrada do keyring e guarde a frase-passe separadamente:

```bash
python scripts/manage_crypto_keys.py backup-keyring \
  --output /caminho-seguro/field-encryption-keyring.lghkey
```

Antes de rodar chaves, pare a API e todos os workers; depois reinicie-os e
mantenha as versões antigas até expirarem todos os backups que as usam:

```bash
docker compose stop api worker
python scripts/manage_crypto_keys.py rotate
docker compose start api worker
```

O AES-GCM protege perfis e cópias de segurança, não cifra automaticamente os
metadados gerais do catálogo nem os dados activos em `data/`. Para proteger
todo o armazenamento em repouso, use cifragem de disco (por exemplo, LUKS) e
controle de acesso ao host. O keyring local não é um KMS/HSM e a sua cópia de
recuperação deve ficar noutro meio físico/local seguro.

Configure `TLS_CERT_FILE=./secrets/tls.crt` e
`TLS_KEY_FILE=./secrets/tls.key` no `.env`, colocando aí o certificado e a
chave privada. Os dois valores são obrigatórios em conjunto; `APP_ENV=production`
recusa iniciar sem TLS. Use um certificado confiável em produção. Para
certificados locais autoassinados, os clientes têm de confiar explicitamente
na CA/certificado; não desative a validação TLS em clientes de produção.

O backup contém um snapshot SQLite ou um `pg_dump` PostgreSQL, os caminhos
adicionais indicados e um manifesto SHA-256. O conteúdo é cifrado com
AES-256-GCM; o restauro valida a autenticação e os hashes e escreve numa pasta
nova, sem substituir automaticamente o catálogo activo:

```bash
python scripts/backup_data.py create \
  --output data/catalog/backups/geodata.lghbak \
  --include data/raw \
  --include data/processed \
  --include data/composites \
  --include data/derived
python scripts/backup_data.py restore \
  --input data/catalog/backups/geodata.lghbak \
  --destination /caminho-seguro/restauro-geodata
```

Para PostgreSQL, passe `--database-url "$DATABASE_URL"` em vez de usar o
catálogo SQLite; o cliente `pg_dump` tem de estar instalado. Pare os writers
de ficheiros durante o backup para manter catálogo e rasters temporalmente
coerentes. O backup da migração SQLite→PostgreSQL também é cifrado e requer o
keyring:

```bash
python scripts/migrate_sqlite_to_postgres.py \
  --sqlite-path data/catalog/hub_catalog.sqlite3 \
  --database-url "$DATABASE_URL" \
  --execute \
  --keyring-file secrets/field-encryption-keyring.json
```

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

### Observabilidade local

A API e o worker escrevem logs no terminal, e os endpoints
`/health/live` e `/health/ready` verificam o estado básico dos serviços.
Cada resposta HTTP inclui `X-Request-ID`, também registado nos logs da API para
correlacionar pedidos. O Compose não inclui Prometheus nem Grafana.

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

### Identidade e permissões dos contentores

A imagem corre como utilizador não-root `geodata` (UID/GID `10001` por
omissão). A API e o worker não montam o código do host: executam o código
incluído na imagem construída. A raiz do contentor é read-only, `/tmp` é
temporário, são removidas capabilities Linux e é activado
`no-new-privileges`.

Em Linux, antes de iniciar o Compose, escolha a identidade do serviço e
confirme que ela tem acesso aos directórios de dados e leitura do keyring/certificados.
Para usar a identidade do utilizador actual:

```bash
export APP_UID="$(id -u)"
export APP_GID="$(id -g)"
docker compose config --quiet
docker compose up -d --build api worker
```

O comando não altera ownership nem permissões existentes. Prepare os
directórios de acordo com a política do host; não use `chmod -R 777` nem
execute o contentor como root para contornar erros de permissões. O keyring e
a chave TLS devem continuar inacessíveis a utilizadores não autorizados.
O limite de `/tmp` no Compose é 256 MiB; ajuste-o com base em ensaios de
processamento, sem remover os limites de memória/armazenamento definidos pelo
operador.

Defina pelo menos:

- `APP_ENV=production`;
- `AUTH_MODE=static` com `API_AUTH_TOKEN` forte, ou `AUTH_MODE=individual`;
- `CORS_ORIGINS` com origens HTTPS explícitas;
- `DATA_DIR` e diretórios filhos persistentes;
- `RATE_LIMIT_ENABLED=true`;
- `RATE_LIMIT_PER_MINUTE`.

No modo individual, provisiona a primeira conta sem abrir o auto-registo:

```bash
python scripts/manage_users.py create-user \
  --username admin \
  --name "Hub Administrator" \
  --email admin@example.test \
  --role admin
```

O comando solicita e confirma a password sem a expor nos argumentos. Para
usar autenticação individual, inicialize antes o keyring. Para PostgreSQL,
aplica primeiro as migrações e aponta `DATABASE_URL` para a base correta. O
token estático tem mínimo de 32 caracteres. Certificado e chave TLS têm de
existir antes de iniciar. Login, operações POST dispendiosas, tiles e
downloads de assets têm limites locais; o estado do limite não é partilhado
entre processos. Coloca a API atrás de um gateway/reverse proxy com rate limit
partilhado, TLS/gestão de certificados, limites de tamanho e registos de
acesso, especialmente se houver várias réplicas.

Escolhe `--role admin`, `--role operator` ou `--role viewer` ao criar contas.
Os viewers têm acesso de leitura; pesquisas que persistem resultados também
exigem papel operativo. A migração aditiva atribui `viewer` às contas
existentes. A CLI não permite desativar nem despromover o último administrador
activo.

O Docker Compose mantém SQLite e o worker de polling por defeito. Redis está
desactivado por omissão; para usar RQ, configure `JOB_QUEUE_BACKEND=rq` e inicie
o perfil `rq`. O serviço PostGIS continua num perfil opcional; para usá-lo,
configure `CATALOG_BACKEND=postgresql`, a `DATABASE_URL` com hostname `postgis`,
inicie o perfil `postgis` e aplique as migrações antes da API.

```bash
APP_UID="$(id -u)" APP_GID="$(id -g)" \
  docker compose up -d --build api worker
curl -f http://127.0.0.1:8000/health/live
curl -f http://127.0.0.1:8000/health/ready
```

Com RQ/Redis:

```bash
docker compose --profile rq up -d --build redis api worker
```

### Critérios antes de disponibilizar tráfego público

Não disponibilize a API publicamente até confirmar todos os pontos abaixo em
staging:

1. Construir a imagem a partir de uma revisão identificada; guardar tag/digest,
   resultado de CI e dependências usadas. Não usar `latest` como única
   identificação de release.
2. Confirmar que os directórios persistentes e o keyring/certificados são
   acessíveis apenas à identidade operacional escolhida (`APP_UID`/`APP_GID`).
   O Compose executa a API e o worker sem root e sem montar código fonte do
   host.
3. Configurar autenticação, pelo menos 32 caracteres no token estático, ou
   provisionar conta admin individual e proteger o keyring. O modo individual
   não permite auto-registo.
4. Testar certificado TLS real, hostname, cadeia de confiança, renovação,
   chave correspondente e comportamento de falha. Não usar certificado de
   teste nem desactivar validação TLS em clientes.
5. Configurar CORS só para origens necessárias. Colocar a API atrás de gateway
   com rate limiting partilhado, gestão de certificado, limites de corpo,
   timeouts e logs de acesso; o limitador interno é por processo e não
   substitui o gateway.
6. Confirmar destino e persistência de SQLite ou PostgreSQL. Se escolher
   PostgreSQL, ensaiar migração em cópia e destino descartável, validar
   contagens/hashes e provar restauro antes do cutover.
7. Executar backup e restauro isolado do catálogo **e** dos dados raster; medir
   RPO/RTO e guardar cópia de recuperação das chaves separadamente.
8. Ensaiar readiness/liveness, worker parado, indisponibilidade Redis/STAC,
   espaço em disco, concorrência de tiles, filas acumuladas e reinício.
9. Executar carga em staging com dados e recursos comparáveis aos de produção;
   definir SLOs e alertas antes de aceitar tráfego real.
10. Confirmar política de retenção, licenças/proveniência, resposta a
    incidentes, actualização de imagem e rollback que não dependa de apagar
    volumes.

O Compose deste repositório não instala um gateway, não inclui Prometheus/
Grafana e não foi submetido a ensaio TLS/carga de produção. Trate estes itens
como pré-requisitos operacionais, não como funcionalidades automaticamente
fornecidas pela imagem.

## Migração SQLite para PostgreSQL/PostGIS

O migrador é explícito e nunca apaga o SQLite. A origem deve conter as tabelas
do catálogo suportadas e não ter referências órfãs; o destino deve estar vazio.
Um backup SQLite cifrado é criado automaticamente antes da execução, usando o
keyring configurado. A transferência é validada por contagens e SHA-256 dos
payloads e contas provisionadas,
incluindo verificação das relações de cenas nas composições. Password hashes
e hashes de tokens ativos são preservados; tokens em claro não são armazenados
nem incluídos no relatório.

1. Faça também uma cópia de segurança independente e confirme que consegue
   restaurar o keyring.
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
     --keyring-file secrets/field-encryption-keyring.json \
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
- Logs HTTP incluem request ID, método, caminho, estado e duração.
- Tiles expiram após 24 horas e o diretório possui limite configurado em código.
