# Relatório de implementação — `improve/api-contract-alignment-and-audit`

**Data do inventário:** 03-12-2026  
**Repositório:** `deepcode-systems/Luanda-GeoData-Hub`  
**Branch:** `improve/api-contract-alignment-and-audit`  
**Base de comparação:** `main` em `e850a4b5f79ef98191ad1fee24135a0eb952dcb6`  
**HEAD inventariado:** `d0f720801fe4ba111f6968e23c2a6e70fc57876a`  
**Objectivo:** documentar exclusivamente o trabalho introduzido nesta branch e
no seu worktree actual, distinguindo alterações commitadas, alterações locais
por commit e referências ao estado herdado de `main`.

> **Nota de âmbito importante:** o HEAD local coincidia com
> `origin/improve/api-contract-alignment-and-audit` no momento do inventário.
> A comparação `main...HEAD` mostrou **6 commits**, **91 ficheiros alterados**,
> **9.959 inserções** e **281 remoções**. Existiam também alterações locais
> ainda não commitadas; estas são descritas numa secção separada e **não fazem
> parte do HEAD publicado**. Os números acima referem-se apenas ao delta
> commitado, não aos ficheiros locais nem ao próprio relatório.

## 1. Síntese executiva

Esta branch evoluiu de um conjunto de correcções de contrato/configuração para
uma implementação muito mais ampla que inclui:

1. **Contratos de API mais consistentes**, validação de pesquisas e produtos,
   paginação e um adaptador versionado de catálogo Sentinel.
2. **Distribuição de dados locais mais explícita**, com metadados de
   proveniência, estado de validação, disponibilidade de ficheiros e URLs em
   vez de caminhos locais.
3. **Aquisição segura de activos HTTPS**, com restrições contra SSRF, validação
   de rasters, hashes, manifestos e proteção contra substituição concorrente.
4. **Processamento Sentinel-2**, incluindo alinhamento/harmonização a 10 m,
   máscaras de qualidade SCL, índices NDVI/NDBI e análise temporal auditável.
5. **Tarefas em background**, primeiro persistidas em SQLite e com opção RQ /
   Redis, recuperação de tarefas interrompidas, leases, retries e endpoints de
   estado/cancelamento.
6. **Catálogo PostgreSQL/PostGIS optativo**, modelos, índices, migrações e um
   migrador explícito de SQLite para uma base de destino vazia.
7. **Autenticação individual e RBAC**, além do modo de token estático, gestão
   de contas e protecção das operações de escrita.
8. **Aquisição piloto e documentação de execução Fase 3**, com registos
   JSON de execução, scripts de download/harmonização e relatórios Sentinel.
9. **Alterações locais não commitadas**, posteriores ao HEAD, que acrescentam
   cifragem de perfis, backup cifrado, TLS de produção, correlação de pedidos,
   recuperação mais segura de migração e remoção de Prometheus/Grafana.

O resultado contém implementação e testes, mas não significa que todos os
serviços opcionais estejam ligados nem que tenha ocorrido uma migração do
catálogo real. SQLite continua a ser o backend predefinido. Os ensaios de
PostGIS foram feitos em ambiente temporário; a produção, TLS com certificados
reais e carga concorrente não foram validados.

## 2. Como interpretar este relatório

As etiquetas significam:

- **Commitado:** está em `d0f7208` ou nos commits anteriores da branch.
- **Local, não commitado:** está no worktree actual e precisa de commit para
  integrar o HEAD. Não aparece em `git diff main...HEAD`.
- **Herdado/limite:** é uma característica ou uma dependência pré-existente
  necessária para contextualizar o delta, não uma entrega desta branch.
- **Validado:** há teste ou comando de verificação referido na secção 12.
- **Não verificado:** exige certificados, serviços, dados ou ensaios não
  realizados nesta sessão.

O branch diff não inclui alterações de um eventual frontend GeoUrban noutro
repositório. O adaptador `/api/v1/satellite/*` documentado aqui é código deste
Hub; não se atribuem a esta branch modificações de interface que não constam
do diff deste repositório.

## 3. Histórico da branch

| Commit | Data | Resumo do trabalho introduzido |
|---|---|---|
| `119e773` | 30-11-2026 | Alinha contrato da API, dependências, configuração de fornecedores, validação de bbox e documentação da auditoria |
| `5303ff6` | 30-11-2026 | Isola/corrige dependências da imagem Docker e configuração de build |
| `37ae545` | 30-11-2026 | Fortalece validação de disponibilidade de cenas e actualiza testes dependentes de dados |
| `4a144f6` | 30-11-2026 | Melhora a distribuição de produtos e acrescenta testes do contrato |
| `f3f5479` | 03-12-2026 | Introduz harmonização e análise de alterações, trabalhos históricos Sentinel, fila/worker e relatórios de execução |
| `d0f7208` | 03-12-2026 | Introduz autenticação individual/RBAC, PostGIS/migração, rede de aquisição segura, healthchecks, CI e deployment |

As mensagens `4a144f6` (“Em ramo...”) e `f3f5479` (“parcial”) não descrevem
adequadamente o conteúdo. A tabela acima resume os ficheiros efectivamente
alterados por esses commits.

## 4. Trabalho commitado: detalhe funcional

### 4.1 Contrato, configuração e distribuição da API

**Ficheiros principais:** `app/api/routes/catalog.py`,
`app/api/routes/distribution.py`, `app/api/routes/imagery.py`,
`app/api/routes/tiles.py`, `app/main.py`, `app/core/config.py`,
`app/catalog/models.py`, `app/catalog/scene_availability.py`.

- A configuração foi centralizada em Pydantic Settings e as URLs de Earth
  Search e Planetary Computer passaram a ser configuráveis individualmente.
  Também existe `OAM_API_URL`, mas a variável configurada não equivale a uma
  integração OpenAerialMap completa.
- A pesquisa de catálogo valida bbox com quatro coordenadas finitas, limites
  geográficos e ordem oeste/sul/leste/norte; limita parâmetros de nuvens,
  datas e resultados conforme as rotas.
- Erros de validação, indisponibilidade upstream e IDs inexistentes são
  tratados com códigos HTTP explícitos; falha da pesquisa Earth Search é
  convertida em 502 sem entregar detalhes internos da excepção ao cliente.
- A disponibilidade de cenas deixou de depender apenas da presença nominal de
  bandas: lê rasters, verifica legibilidade, CRS, resolução, grelha espectral
  comum e cobertura mínima de SCL sobre B02.
- `GET /api/v1/satellite/search` consulta Earth Search e guarda metadados;
  `GET /api/v1/satellite/products` lista produtos já conhecidos. A pesquisa
  não implica download dos rasters.
- O contrato de distribuição em `/api/v1/catalog/*` omite paths físicos,
  publica URLs relativas para assets locais disponíveis, tamanho e metadados
  de proveniência, qualidade e estado de prontidão.
- O estado de validação não é inferido só pela existência de metadata: quando
  ausente, fica pendente. Produtos parciais declaram bandas presentes/em falta
  em vez de parecerem completos.
- Existem limites de paginação e metadados de paginação em respostas que os
  suportam. As rotas antigas continuam disponíveis com cabeçalhos de
  depreciação; a mudança não removeu todos os caminhos antigos.
- As rotas de tiles foram alinhadas com produtos disponíveis e com informação
  de reflectância, mantendo a grelha nativa SCL onde aplicável.
- A camada de erros inclui envelope JSON estruturado; headers de validação
  tratam campos de credenciais com redacção.
- A documentação OpenAPI permanece gerada pelo FastAPI. `APP_NAME` informa o
  título e `APP_PORT` controla a porta do host no Compose.

#### Rotas de distribuição/adaptação presentes no delta

| Rota | Responsabilidade introduzida ou alinhada |
|---|---|
| `GET /api/v1/catalog/scenes` | Listar produtos registados com paginação e estado |
| `GET /api/v1/catalog/scenes/{scene_id}` | Detalhe sem caminho físico do servidor |
| `GET /api/v1/catalog/scenes/{scene_id}/assets` | Listar assets locais disponíveis |
| `GET /api/v1/catalog/scenes/{scene_id}/assets/{category}/{name}` | Servir ficheiro local registado |
| `GET /api/v1/catalog/scenes/{scene_id}/quality` | Consultar qualidade/validação |
| `GET /api/v1/satellite/products` | Adaptador de listagem de produtos Sentinel |
| `GET /api/v1/satellite/search` | Pesquisa STAC, persistindo metadados |

### 4.2 Aquisição externa e segurança da rede

**Ficheiros principais:** `app/acquisition/network.py`,
`app/acquisition/downloader.py`, `app/providers/earth_search.py`,
`app/providers/planetary_computer.py`, `tests/test_downloader.py`,
`tests/test_provider.py`.

- As transferências de assets aceitam HTTPS na porta pública esperada, rejeitam
  credenciais embutidas na URL, fragmentos, protocolos e portas não permitidos.
- DNS é resolvido e endereços não públicos/privados são recusados; o adaptador
  fixa a ligação ao endereço validado mantendo a verificação de hostname/TLS.
- Proxies herdados do ambiente são desactivados/recusados no cliente de
  download; redirects são controlados manualmente, revalidados e limitados.
- Os clientes externos usam timeouts, retries para falhas transitórias e não
  seguem redirects de forma automática onde isso seria inseguro.
- O downloader verifica se todos os assets requeridos existem, confere
  tamanho, legibilidade, número de bandas, CRS e resolução esperada, calcula
  SHA-256 e grava manifesto de aquisição.
- Escritas temporárias e criação sem substituição evitam sobrescrever um
  produto existente sem validação; concorrência que produz conteúdo diferente
  é reportada como erro.
- O conjunto de assets por operação distingue `rgb`, `ndvi`, `ndbi`,
  `composite` e `standard`; a lista de cenas autorizadas limita downloads API.
- O suporte Planetary Computer procura aliases de banda e assina URLs. A
  assinatura ainda depende do serviço externo; no estado commitado, uma falha
  de assinatura é tratada como activo indisponível.

### 4.3 Catálogo PostgreSQL/PostGIS e migração

**Ficheiros principais:** `app/catalog/postgres_models.py`,
`app/catalog/sqlalchemy_repository.py`, `app/catalog/repository.py`,
`migrations/`, `alembic.ini`, `scripts/migrate_sqlite_to_postgres.py`,
`tests/test_postgres_models.py`, `tests/test_sqlite_postgres_migration.py`.

- Foram criados modelos SQLAlchemy com payload JSON/JSONB e geometria PostGIS
  SRID 4326 para cenas.
- O esquema inclui cenas, aquisições, composições, relação
  `composite_scenes`, análises e índices/foreign keys; a geometria recebe
  índice GiST.
- O repositório PostgreSQL implementa persistência das entidades e consultas
  necessárias às rotas. A fábrica de catálogo selecciona SQLite ou PostgreSQL
  segundo configuração; **SQLite continua predefinido**.
- As migrações 0001–0003 criam catálogo PostGIS, tabelas de autenticação e role
  de utilizador. Os downgrades são deliberadamente bloqueados para evitar
  apagar dados.
- O migrador é explícito: verifica integridade SQLite, relações órfãs, destino
  vazio e revisão Alembic; cria backup antes de copiar; transfere as tabelas em
  transacção, converte geometria GeoJSON para SRID 4326 e produz relatório de
  contagens/hashes.
- Um schema de destino já criado só pode ser retomado se estiver vazio e no
  head Alembic esperado. O migrador não apaga a origem SQLite nem substitui
  dados existentes.
- `docker-compose.yml` inclui PostGIS num perfil optativo, não como backend
  automaticamente activo.

### 4.4 Autenticação, tokens e autorização

**Ficheiros principais:** `app/auth/`, `app/api/routes/auth.py`,
`app/main.py`, `scripts/manage_users.py`,
`migrations/versions/20261203_0002_individual_auth.py`,
`migrations/versions/20261203_0003_auth_roles.py`.

- Mantém dois modos configuráveis: Bearer token estático e autenticação
  individual.
- O modo individual valida passwords com Argon2; tokens de sessão aleatórios
  são emitidos ao login, armazenados como hash e têm expiração/revogação.
- A API acrescentou login, `/me` e logout em `/api/v1/auth/*`; login usa
  verificação dummy para reduzir diferenças observáveis entre conta existente
  e inexistente.
- Foram definidos papéis `admin`, `operator`, `viewer`. O middleware verifica
  método e rota: viewers são apenas leitura e não podem chamar endpoints que
  persistem pesquisas; operadores acedem às operações de negócio e admins
  mantêm acesso integral.
- Os endpoints de health e OpenAPI são públicos; restantes rotas dependem do
  modo/configuração de autenticação.
- Configuração de produção exige autenticação estática válida ou modo
  individual; CORS wildcard é recusado em produção e tokens são comparados em
  tempo constante.
- A CLI permite criar/administrar utilizadores sem colocar passwords nos
  argumentos; a migração de roles atribui `viewer` por omissão.
- Há limite de tentativas de login; no código commitado o rate limiter é local
  ao processo e não é um mecanismo distribuído.

### 4.5 Fila, worker e execução assíncrona

**Ficheiros principais:** `app/jobs/queue.py`, `app/api/job_dispatch.py`,
`app/worker.py`, `app/worker_health.py`, `app/api/routes/acquisitions.py`,
`app/api/routes/imagery.py`, `app/api/routes/analysis.py`,
`tests/test_jobs_queue.py`, `tests/test_worker_queue.py`.

- Aquisição, composição e análise podem ser submetidas como tarefas e consultadas
  por identificador; endpoints assíncronos devolvem `202 Accepted`.
- Existe backend persistido em SQL/SQLite por omissão e backend optativo RQ /
  Redis.
- A camada de dispatch guarda primeiro o job no catálogo SQL; falha de Redis
  mantém registo recuperável e responde com erro de disponibilidade sem
  apagar a tarefa.
- O worker percorre tarefas pendentes, reclama trabalhos de forma atómica,
  controla estado e lease, tenta recuperar trabalhos interrompidos, aplica
  retries e evita concorrência em SQLite com lock de ficheiro.
- Os jobs possuem identificadores estáveis para evitar duplicação no dispatch;
  RQ é opcional e tem timeout/retries.
- Foram criados endpoints de estado e pedido de cancelamento para aquisições,
  composições e análises. Cancelamento é uma transição cooperativa de estado;
  não se deve assumir interrupção imediata de uma operação GDAL/Rasterio que já
  esteja a correr.
- Healthcheck do worker é separado da saúde HTTP da API.

### 4.6 Processamento Sentinel-2 e análise de alterações

**Ficheiros principais:** `app/processing/scl_quality.py`,
`app/processing/composites.py`, `app/processing/harmonization.py`,
`app/processing/change_analysis.py`, `app/api/routes/analysis.py`,
`scripts/harmonize_sentinel2_series.py`,
`tests/test_scl_quality.py`, `tests/test_harmonization.py`,
`tests/test_change_analysis.py`.

- A qualidade SCL produz máscaras distintas de dados válidos, nuvens, sombras,
  água, neve, pixels incertos, defectivos, áreas escuras e uma máscara
  categórica. Política parametriza dilatação e inclusão de classes.
- A entrada SCL valida tipo inteiro e intervalo permitido antes da conversão
  para `uint8`, evitando que valores negativos ou acima do intervalo façam
  wraparound para classes aparentemente válidas.
- A composição RGB multitemporal alinha bandas à grelha de referência, usa
  vizinho mais próximo para SCL, selecciona pixels claros e regista a origem
  temporal por pixel. A versão local actual também mantém nodata `NaN` em
  composição calibrada.
- A harmonização cria produtos para B02, B03, B04, B08 e B11 numa grelha
  comum de 10 m; usa bilinear para reflectância e nearest para qualidade
  categórica; escreve e valida COGs e regista hashes, grelha e resampling.
- A análise temporal aceita NDVI e NDBI. Calcula índice por data, compara
  “mais recente menos anterior”, usa pixels classificados como qualidade 6 em
  ambas as datas, grava GeoTIFF/COG, estatísticas e `audit.json`.
- A documentação do resultado limita interpretação: delta de NDVI não prova
  transição de cobertura; delta de NDBI não é prova de nova construção.
- A análise depende de bandas já harmonizadas e mascaradas. Não é uma
  classificação supervisionada de uso do solo nem substitui validação
  científica de terreno.

### 4.7 Pilotos, inventários e aquisição da Fase 3

**Ficheiros principais:** `scripts/acquire_phase3_core_assets.py`,
`scripts/acquire_historical_analysis_assets.py`,
`scripts/download_authorized_phase31_assets.py`,
`scripts/harmonize_sentinel2_series.py`,
`scripts/process_pilot_phase3.py`,
`metadata/acquisition_plans/`, `report/sentinel2/`.

- Foram incluídos scripts para download autorizado, aquisição de activos
  necessários a análises históricas, processamento do núcleo Sentinel e
  harmonização da série.
- Manifestos JSON registam plano/execução, activos, estado, paths, metadados e
  resultados. Estes manifests são parte do repositório; os rasters gerados
  localmente são dados de runtime e não devem ser confundidos com ficheiros
  versionados.
- O relatório piloto documenta duas cenas Sentinel-2 (2020 e 2022), activos
  originais com SHA-256 e COGs/máscaras/previews produzidos no ambiente
  correspondente.
- O relatório indica que 36 COGs foram validados sem erros/avisos para o
  conjunto de produtos então processado e que bandas de 10 m/20 m mantiveram
  resoluções nativas antes da harmonização.
- O estado `ready_partial` é intencional: duas cenas piloto não equivalem a uma
  série completa nem comprovam análise temporal para toda Luanda.
- Não se deve concluir que todos os downloads registados foram repetidos no
  ambiente actual: os relatórios descrevem a execução documentada e os dados
  locais podem não estar presentes noutra checkout.

## 5. Alterações locais ainda não commitadas

Esta secção descreve alterações presentes no worktree em 03-12-2026, posteriores
ao `HEAD d0f7208`. São trabalho desta checkout/branch, mas ainda não integradas
no histórico commitado.

### 5.1 Protecção de perfis e gestão de chaves

**Ficheiros:** `app/security/crypto.py`, `app/auth/repository.py`,
`migrations/versions/20261203_0004_encrypted_user_profiles.py`,
`scripts/manage_crypto_keys.py`, `scripts/manage_users.py`.

- Acrescentado keyring versionado e cifra autenticada AES-256-GCM para nome e
  email do perfil de utilizador; os valores em claro não são usados como coluna
  de pesquisa.
- Email é normalizado, cifrado e pesquisado através de hash HMAC estável, com
  índice único para unicidade sem expor o endereço.
- Há operações para inicializar, rodar, fazer backup e restaurar keyring.
- A migração 0004 acrescenta colunas de perfil cifrado, hash de consulta e
  eventos de auditoria.
- As alterações a perfil e privilégios geram eventos de auditoria.
- Contas antigas continuam activas, com nome/email vazios até preenchimento
  administrativo; contas novas passam a exigir nome e email.
- A CLI ganhou operações de gestão de perfis/auditoria/rotação.

### 5.2 Backup/restore cifrado e migração

**Ficheiros:** `app/security/backups.py`, `scripts/backup_data.py`,
`scripts/migrate_sqlite_to_postgres.py`.

- Backup é cifrado em streaming com AES-GCM; aceita snapshot SQLite ou
  `pg_dump`, caminhos adicionais de dados, manifesto e hashes SHA-256.
- Valida inputs regulares, rejeita symlinks, evita pôr a saída dentro de uma
  árvore incluída e recusa nomes duplicados/inseguros no archive.
- Restore valida autenticação/hash e extrai apenas para destino novo e isolado;
  não substitui automaticamente base activa.
- Migração SQLite→PostgreSQL agora gera backup cifrado, com validações de
  destino, retomada de schema vazio na revisão corrente e transferência de
  utilizadores/eventos cifrados.
- Corrigido um caso em que `DATABASE_URL` herdada pelo processo podia
  redireccionar Alembic para outra base que não o destino CLI explícito; a
  variável é temporariamente definida e restaurada, com teste de regressão.
- Não houve migração do catálogo real nem aplicação automática de dump a uma
  instância activa.

### 5.3 TLS, healthcheck, correlação e deployment

**Ficheiros:** `app/server.py`, `app/healthcheck.py`, `app/main.py`,
`app/core/config.py`, `docker-compose.yml`, `Dockerfile`, `.env.example`,
`docs/DEPLOYMENT.md`.

- Configuração de produção exige certificado e chave TLS juntos; o servidor
  Uvicorn recebe estes paths.
- Em produção há validação para exigir TLS e, no modo individual, keyring
  existente. A autenticação estática continua a exigir token.
- O healthcheck do contentor usa `python -m app.healthcheck` e reconhece HTTP
  ou HTTPS configurado.
- Cada resposta HTTP recebe `X-Request-ID`; o ID é incluído no log estruturado
  com método, path, status e duração.
- Segredos são montados read-only no Compose.
- Documentação cobre inicialização/recuperação/rotação de chaves, TLS, backups,
  perfil Redis, migração e limites de protecção em repouso.
- O Compose mantém Redis em perfil opcional `rq`; `postgis` também é opcional.

### 5.4 Remoção local de Prometheus/Grafana

No HEAD commitado foram introduzidos ficheiros de provisionamento Prometheus e
Grafana. O worktree actual **remove** `monitoring/prometheus.yml`,
`monitoring/grafana/provisioning/datasources/prometheus.yml`, configuração e
dependências/endpoints associados. Esta remoção ainda não está no HEAD. A
observabilidade proposta nesta versão local usa healthchecks, logs e request ID;
não se deve afirmar que a branch publicada já removeu Prometheus/Grafana.

### 5.5 Correcções raster locais

- `app/processing/scl_quality.py`: rejeita valores fora do domínio e valores
  não inteiros antes de converter para `uint8`.
- `app/processing/composites.py`: valor inicial inválido de composição
  calibrada passa a `NaN`, preservando nodata em vez de criar zeros com aspecto
  de dado válido.
- Testes cobrem os casos de entrada e nodata adicionados.

### 5.6 Relatórios locais

O worktree já contém `report/operations/FINAL_ARCHITECTURAL_AUDIT.md`, que é
uma auditoria global do projecto, e alterações ao índice `report/README.md`.
Este documento é específico do delta da branch e não substitui a auditoria
global. Ambos os relatórios ainda precisam de ser commitados se forem para
integrar a branch.

### 5.7 Preparação para produção acrescentada nesta continuação

**Ficheiros:** `Dockerfile`, `docker-compose.yml`, `app/core/config.py`,
`app/main.py`, `app/api/routes/distribution.py`,
`app/acquisition/downloader.py`, `app/processing/harmonization.py`,
`scripts/harmonize_sentinel2_series.py`, `README.md`,
`docs/DEPLOYMENT.md` e testes correspondentes.

- A imagem e os serviços API/worker passam a executar sem root; o Compose não
  monta o código local sobre a imagem, usa filesystem raiz read-only, `/tmp`
  temporário com limite, `no-new-privileges`, sem capabilities e com init
  process.
- A identidade de runtime é configurável por `APP_UID`/`APP_GID` para
  corresponder ao proprietário autorizado dos volumes/secrets. Nenhuma
  permissão ou ownership de dados existentes é alterada automaticamente.
- Em produção, token estático com menos de 32 caracteres é recusado e os
  ficheiros de certificado/chave TLS têm de existir antes do arranque.
  Validar conteúdo, cadeia e hostname continua a ser ensaio de staging.
- Rate limit interno passa a abranger GET de tiles e download individual de
  assets, além das operações POST anteriores. Continua em memória por processo;
  o guia exige gateway com limite partilhado para várias réplicas.
- A distribuição resolve paths e symlinks e só serve ficheiros dentro das
  raízes de dados aprovadas; caminhos externos, catálogos/cache/temporários e
  symlinks escapados são recusados sem devolver o path ao cliente.
- A validação de resolução por banda passa a preservar a resolução nativa
  Sentinel-2: B11 é validada a 20 m, não 10 m; demais bandas relevantes têm
  resolução esperada explícita. A grelha analítica continua a ser 10 m após
  reamostragem declarada na harmonização.
- O identificador da cena de referência deixa de ser hard-coded:
  `harmonize_scene` recebe `reference_scene_id` do script chamador e escreve
  esse valor nos metadados/tags.
- `README.md` e `docs/DEPLOYMENT.md` ganharam critérios de go-live, identidade
  de container, gateway/rate limit, backups/restauro, testes TLS/carga, escolha
  do catálogo e cautela contra `docker compose down -v`.

## 6. Configuração e operação que resultam do trabalho

### Modo local por omissão

- SQLite é o catálogo activo por omissão.
- O worker SQL/polling é o backend de tarefas por omissão.
- A API e o worker partilham volumes de dados e secrets; a API serve na porta
  interna 8000, com bind local por omissão.
- Redis/RQ requer instalação do extra, URL Redis e perfil Compose `rq`.
- PostgreSQL/PostGIS requer `CATALOG_BACKEND=postgresql`, URL apropriada,
  serviço opcional e aplicação explícita das migrações.

### Produção

- Definir ambiente produção, autenticação, TLS/certificados, CORS explícito,
  limites, volumes persistentes e segredos com permissões restritas.
- Autenticação individual requer provisionar keyring e utilizador administrador;
  não há auto-registo público.
- Fazer backup e validar recuperação antes da migração.
- A migração deve começar por dry-run e destino vazio; o SQLite continua a
  origem e não é apagado pelo script.
- Cifra de perfil/backup não equivale a cifragem de todo o catálogo e dos
  ficheiros activos; documentação recomenda cifragem do volume e separação da
  custódia do keyring.
- O serviço Redis não publica porta pelo Compose e deve permanecer em rede
  privada; RQ usa serialização de jobs.

## 7. Testes e validação registados

### Testes automatizados

Na validação final das alterações locais, em container isolado com Python 3.12
e `CATALOG_DATA_DIR` temporário:

- **137 passaram; 18 foram ignorados.**
- Um aviso de depreciação Starlette/httpx permaneceu.
- Ruff do âmbito CI passou:
  `ruff check app tests --exclude tests/test_historical_acquisition_plan.py`.
- Os seis ficheiros novos principais de segurança/backup passaram formatação
  Ruff.
- Compilação Python passou.
- Os skips dependem de artefactos/dados que não estavam disponíveis; não são
  prova de funcionamento dessas fases.

### Integração/infraestrutura

- `docker compose config` passou.
- `docker compose build api` terminou com sucesso para a imagem local.
- `locust -f tests/load/locustfile.py --list` validou descoberta do cenário;
  **não foi executado teste de carga**.
- Um PostGIS temporário validou migração nova, retomada de schema vazio no
  head, backup cifrado e uma intersecção espacial sintética.
- `git diff --check` passou.
- O PostGIS temporário foi encerrado; `docker compose ps --all` não mostrou
  contentores activos no momento verificado.

### Não executado

- Não foi migrado/escrito o catálogo real SQLite ou uma base PostGIS real.
- TLS não foi ensaiado com certificados reais, terminação de proxy ou
  renovação.
- Locust não mediu latência/concor­rência numa API activa.
- Não foi executado pentest nem ensaio de exploração adversarial do catálogo.
- Não houve validação científica integral com cenas reais representativas de
  todos os anos/área de interesse.
- Não foi feito restauro de backup PostgreSQL para uma base operacional.

### Verificação da preparação para produção (03-12-2026)

- O build final da imagem API endurecida terminou com sucesso, incluindo a
  criação do utilizador `geodata` UID/GID 10001 sem aviso de criação de grupo.
- `docker compose config --quiet` e `git diff --check` passaram.
- A repetição dos testes focados com pytest 8.4.2 e Ruff 0.17.6 passou:
  **36 testes aprovados**, com um aviso de depreciação Starlette/httpx.
  `ruff check` passou nos módulos e testes alterados para esta preparação.
- Smoke test isolado em modo `APP_ENV=production`: processo executado como
  UID 10001, root filesystem read-only, volumes temporários com permissões
  correspondentes ao UID do serviço, limites de capabilities activos e
  certificado autoassinado efémero; readiness e liveness devolveram HTTP 200
  e o healthcheck Docker chegou a `healthy`.
- O certificado do smoke test não valida hostname, cadeia de confiança,
  renovação ou configuração de proxy; TLS de produção real, carga e restauro
  PostgreSQL continuam por executar.

## 8. Limitações e decisões explícitas

1. **PostGIS é preparação funcional, não backend activo por defeito.** A
   presença de serviço Docker, modelos e migrações não muda a configuração
   SQLite nem move dados.
2. **Resolução B11 e proveniência da grelha foram corrigidas no worktree local.**
   B11 valida a 20 m e a cena de referência é fornecida pelo chamador. Os novos
   testes focados passaram; estas alterações ainda não estão commitadas.
3. **Contenção de caminhos foi adicionada no worktree local.** Paths externos,
   diretórios sensíveis e symlinks escapados são recusados. Os testes cobrem
   ficheiro externo e symlink; uma revisão de implantação deve continuar a
   proteger os volumes contra escritores não confiáveis.
4. **O limitador interno continua não global.** Cobre agora tiles/assets GET,
   além dos POSTs, mas é em memória por processo e não substitui gateway com
   rate limit partilhado.
5. **OAM não está integrado só por haver URL de configuração.** A pesquisa
   identificou fornecedor Earth Search e Planetary Computer; não confirma um
   cliente OAM de runtime nesta branch.
6. **Análise NDVI/NDBI não prova transição urbana.** São proxies espectrais com
   limites de interpretação documentados.
7. **Pilotos não são uma série completa.** O estado parcial é coerente com a
   cobertura limitada e não certifica validade para toda Luanda.
8. **Workers e limites têm fronteiras de escala.** O backend local e o
   limitador em memória não garantem coordenação global entre réplicas.
9. **Cifrar perfis/backups não cifra automaticamente todo o armazenamento.**
   São necessárias medidas de volume/host e retenção segura de chaves.
10. **As alterações locais não commitadas não estão publicadas.** Em particular,
   cifragem, backup, TLS, remoção de métricas e correcções finais de SCL/nodata
   nem as correcções de preparação para produção aparecem no HEAD `d0f7208` à
   data deste inventário.

## 9. Inventário dos ficheiros commitados no delta `main...HEAD`

Lista organizada dos ficheiros no diff commitado desta branch; ficheiros
adicionados/alterados por `main` antes do ponto de divergência não são
recontados aqui.

### Configuração, build e documentação

`.dockerignore`, `.env.example`, `.github/workflows/ci.yml`, `.gitignore`,
`Dockerfile`, `README.md`, `alembic.ini`, `docker-compose.yml`,
`app/core/config.py`, `pyproject.toml`, `requirements-api.txt`, `requirements.txt`,
`docs/DEPLOYMENT.md`, `docs/GUIA_DE_UTILIZACAO.md`.

### API, aquisição e fornecedores

`app/acquisition/downloader.py`, `app/acquisition/network.py`,
`app/api/job_dispatch.py`, `app/api/routes/acquisitions.py`,
`app/api/routes/analysis.py`, `app/api/routes/auth.py`,
`app/api/routes/catalog.py`, `app/api/routes/distribution.py`,
`app/api/routes/health.py`, `app/api/routes/imagery.py`,
`app/api/routes/tiles.py`, `app/main.py`, `app/providers/earth_search.py`,
`app/providers/planetary_computer.py`.

### Autenticação, catálogo e tarefas

`app/auth/__init__.py`, `app/auth/passwords.py`,
`app/auth/permissions.py`, `app/auth/repository.py`,
`app/catalog/models.py`, `app/catalog/postgres_models.py`,
`app/catalog/repository.py`, `app/catalog/scene_availability.py`,
`app/catalog/sqlalchemy_repository.py`, `app/jobs/__init__.py`,
`app/jobs/queue.py`, `app/worker.py`, `app/worker_health.py`,
`migrations/env.py`, `migrations/script.py.mako`,
`migrations/versions/20261203_0001_catalog_postgis.py`,
`migrations/versions/20261203_0002_individual_auth.py`,
`migrations/versions/20261203_0003_auth_roles.py`,
`scripts/manage_users.py`, `scripts/migrate_sqlite_to_postgres.py`.

### Processamento, aquisição piloto e metadata

`app/processing/change_analysis.py`, `app/processing/composites.py`,
`app/processing/harmonization.py`, `app/processing/scl_quality.py`,
`metadata/acquisition_plans/FASE3_1_EXECUTION.json`,
`metadata/acquisition_plans/FASE3_2_SERIES_EXECUTION.json`,
`metadata/acquisition_plans/FASE3_CORE_EXECUTION.json`,
`metadata/acquisition_plans/FASE3_CORE_PROCESSING.json`,
`metadata/acquisition_plans/FASE3_HARMONIZATION.json`,
`scripts/acquire_historical_analysis_assets.py`,
`scripts/acquire_phase3_core_assets.py`,
`scripts/download_authorized_phase31_assets.py`,
`scripts/harmonize_sentinel2_series.py`,
`scripts/process_pilot_phase3.py`.

### Relatórios e monitorização no HEAD

`report/README.md`, `report/operations/API_CONTRACT_AUDIT.md`,
`report/sentinel2/FASE3_1_ACQUISITION_REPORT.md`,
`report/sentinel2/FASE3_IMPLEMENTATION_REPORT.md`,
`monitoring/grafana/provisioning/datasources/prometheus.yml`,
`monitoring/prometheus.yml`.

Os dois ficheiros `monitoring/*` acima foram adicionados no HEAD commitado e
estão marcados para remoção no worktree actual.

### Testes commitados no delta

`tests/load/locustfile.py`, `tests/test_api_auth.py`,
`tests/test_auth_repository.py`, `tests/test_catalog.py`,
`tests/test_change_analysis.py`, `tests/test_distribution_contract.py`,
`tests/test_downloader.py`, `tests/test_geourban_phase1.py`,
`tests/test_geourban_phase2.py`, `tests/test_harmonization.py`,
`tests/test_health.py`, `tests/test_jobs_queue.py`,
`tests/test_phase22_pilot.py`, `tests/test_phase3_distribution.py`,
`tests/test_postgres_models.py`, `tests/test_provider.py`,
`tests/test_qualification_phase21.py`, `tests/test_scene_availability.py`,
`tests/test_scl_quality.py`, `tests/test_sentinel2_inventory_phase21.py`,
`tests/test_sqlite_postgres_migration.py`, `tests/test_tiles.py`,
`tests/test_worker_queue.py`.

## 10. Inventário das alterações locais não commitadas

Além dos ficheiros listados na secção 9, o worktree tem alterações em:

`.env.example`, `Dockerfile`, `README.md`, `app/api/routes/auth.py`,
`app/acquisition/downloader.py`, `app/api/routes/distribution.py`,
`app/auth/repository.py`, `app/core/config.py`, `app/main.py`,
`app/processing/composites.py`, `app/processing/harmonization.py`,
`app/processing/scl_quality.py`, `docker-compose.yml`, `docs/DEPLOYMENT.md`,
`pyproject.toml`,
`report/README.md`, `scripts/manage_users.py`,
`scripts/harmonize_sentinel2_series.py`,
`scripts/migrate_sqlite_to_postgres.py`, `tests/test_api_auth.py`,
`tests/test_auth_repository.py`, `tests/test_composites.py`,
`tests/test_distribution_contract.py`, `tests/test_downloader.py`,
`tests/test_harmonization.py`, `tests/test_health.py`, `tests/test_scl_quality.py`,
`tests/test_sqlite_postgres_migration.py`.

Foram também identificados como novos e ainda não commitados:

`app/healthcheck.py`, `app/security/__init__.py`, `app/security/backups.py`,
`app/security/crypto.py`, `app/server.py`,
`migrations/versions/20261203_0004_encrypted_user_profiles.py`,
`report/operations/FINAL_ARCHITECTURAL_AUDIT.md`,
`scripts/backup_data.py`, `scripts/manage_crypto_keys.py`,
`tests/test_backup_data.py`, `tests/test_crypto.py`.

Ficheiros `monitoring/prometheus.yml` e
`monitoring/grafana/provisioning/datasources/prometheus.yml` estão apagados no
worktree, mas continuam presentes no HEAD até as remoções serem commitadas.

## 11. Referências operacionais da branch

- Contrato/auditoria anterior: [API_CONTRACT_AUDIT.md](./API_CONTRACT_AUDIT.md)
- Relatório de execução piloto: [FASE3_1_ACQUISITION_REPORT.md](../sentinel2/FASE3_1_ACQUISITION_REPORT.md)
- Guia de deployment: [DEPLOYMENT.md](../../docs/DEPLOYMENT.md)
- Auditoria global do estado técnico: [FINAL_ARCHITECTURAL_AUDIT.md](./FINAL_ARCHITECTURAL_AUDIT.md)
- Testes: `tests/`; cenário Locust: `tests/load/locustfile.py`
- Configuração de CI: `.github/workflows/ci.yml`

## 12. Parecer

O delta desta branch é extenso e muda a capacidade do Hub em várias camadas:
API, aquisição, processamento temporal, persistência relacional, jobs,
autenticação, deployment e documentação. As alterações estão cobertas por
testes unitários e de integração em ambiente isolado, mas não devem ser
interpretadas como certificação de produção.

Para representar o estado exacto no Git, há duas entregas distintas:

1. **Entrega commitada/publicada até `d0f7208`:** 6 commits, 91 ficheiros,
   incluindo catálogo/PostGIS, autenticação individual/RBAC, filas,
   processamento e API.
2. **Entrega local pendente de commit:** cifragem de perfis e backups, TLS e
   healthcheck, request IDs, migração/recuperação reforçada, remoção de métricas,
   correcções SCL/nodata e relatórios desta sessão.

O catálogo real e dados locais não foram migrados, substituídos ou apagados
durante a validação descrita. Recomenda-se rever o `git status` e decidir
explicitamente se o conjunto local não commitado deve integrar esta branch
antes de abrir/actualizar um pull request.
