# Auditoria arquitectural, funcional e técnica — Luanda GeoData Hub

**Estado:** relatório final de auditoria do código disponível nesta revisão  
**Data:** 03-12-2026  
**Âmbito:** API, arquitectura, geoprocessamento, catálogo, aquisição, segurança,
execução de tarefas, testes, documentação e preparação operacional.  
**Regra de evidência:** “Comprovado” descreve comportamento observado no código
ou validação executada; “Risco” indica uma condição possível que depende do
ambiente ou dos dados; “Não verificado” indica que a prova exige serviços,
certificados, dados ou ensaios não disponíveis nesta revisão.

## 1. Resumo executivo

O repositório contém uma aplicação FastAPI funcional, pipelines locais de
aquisição e processamento Sentinel-2, catálogo SQLite activo, backend
PostgreSQL/PostGIS opcional, autenticação estática ou individual, filas de
trabalho e distribuição de rasters e tiles. Não é apenas uma estrutura de
pastas: a API e os componentes geoespaciais têm implementação e testes.

**Conclusão:** estado **pré-produção**, não “pronto para produção” sem
configuração, ensaios e operação controlada. O projecto dispõe de bons limites
de entrada, cliente HTTPS com restrições contra SSRF, respostas de erro
normalizadas, tarefas assíncronas e instrumentação de auditoria. As principais
lacunas remanescentes são o limite de utilização ainda local ao processo, a
coexistência de rotas antigas e versionadas, um erro do serviço de assinatura
Planetary Computer que pode ser convertido em ausência silenciosa de activo e
a falta de ensaios de produção com TLS/carga/restauro reais. A contenção de
paths de assets, resolução nativa de B11, provenance da grelha e execução dos
contentores sem root foram reforçadas após a auditoria inicial; ver secção 12.

Na suite geral executada anteriormente foram confirmados **137 testes
aprovados e 18 ignorados**. Nesta continuação, os testes focados nas alterações
de preparação para produção passaram (**36 aprovados**), o Ruff dirigido aos
ficheiros alterados passou, a configuração Compose foi validada e a imagem
endurecida foi construída. Um smoke test isolado confirmou UID 10001, root
filesystem read-only e healthchecks HTTP 200 em configuração de produção com
certificado autoassinado efémero. Uma execução temporária de PostGIS
verificou migração, retomada de esquema vazio na revisão corrente e consulta
espacial sintética. **Não** houve teste de carga real, exercício TLS com
certificados confiáveis, teste de restauro PostgreSQL contra uma instância
operacional ou migração do catálogo real. O catálogo e os dados geoespaciais
reais não foram alterados.

## 2. Estado das funcionalidades

| Estado | Funcionalidade | Evidência / limite |
|---|---|---|
| Implementada | API FastAPI, OpenAPI, validação de pedidos e payload de erro comum | `app/main.py`, `app/api/routes/` |
| Implementada | Pesquisa STAC Earth Search e Planetary Computer | `app/providers/earth_search.py`, `app/providers/planetary_computer.py` |
| Implementada | Catálogo SQLite e repositório PostgreSQL/PostGIS seleccionável | `app/catalog/`, `migrations/` |
| Implementada | Download controlado, tarefas e endpoints de estado/cancelamento | `app/acquisition/`, `app/jobs/`, `app/worker.py` |
| Implementada | Composição, índices/análise, qualidade SCL, alinhamento e tiles | `app/processing/`, `app/api/routes/tiles.py` |
| Implementada | Autenticação estática ou individual, RBAC e perfis protegidos por chave | `app/auth/`, `app/security/` |
| Implementada | Cópias de segurança cifradas e utilitários de chaves | `scripts/backup_data.py`, `scripts/manage_crypto_keys.py` |
| Parcial | Migração PostgreSQL e geometria PostGIS | Scripts e migrações existem; SQLite continua predefinido e a migração de dados é explícita |
| Parcial | Limitação de utilização | Abrange operações POST e GET de tiles/assets, mas o estado continua em memória por processo |
| Parcial | Cancelamento de tarefas | Existe contrato e estado de cancelamento; não equivale a interrupção forçada de trabalho CPU/disco já em execução |
| Parcial | Integração Planetary Computer | Consulta e assinatura de activos implementadas; a falha de assinatura é ocultada como “activo ausente” |
| Parcial | OpenAerialMap | URL configurável; não foi localizada implementação de cliente/fluxo de aquisição no runtime |
| Parcial | OpenStreetMap | Há scripts/dados de fontes OSM; não foi localizada API de fornecedor OSM activa |
| Ausente / não verificada | Integração de uma API de produção com OAM, restauro automático de dump PostgreSQL | Não há cliente OAM confirmado; restauro PostgreSQL é procedimento operacional separado |
| Não verificada | TLS real, desempenho sob concorrência e qualidade científica em aquisição integral | Exige certificados, serviços e dados representativos |

## 3. Arquitectura e responsabilidades

- `app/api/routes/`: camada HTTP para autenticação, catálogo, aquisição,
  distribuição, imagens, análise, saúde e tiles. As rotas chamam repositórios,
  fornecedores e serviços de processamento.
- `app/core/`: definições de configuração e dependências transversais.
- `app/auth/` e `app/security/`: autenticação/RBAC, armazenamento de perfis,
  cifragem e cópias de segurança.
- `app/catalog/`: modelos e repositórios SQLite/PostgreSQL. SQLite é o backend
  predefinido (`app/core/config.py`; fábrica em `app/catalog/repository.py`).
- `app/providers/`: pesquisa e resolução de activos STAC de Earth Search e
  Planetary Computer.
- `app/acquisition/`: validação de rede, downloads, gestão de aquisição e
  recuperação do fluxo piloto.
- `app/jobs/` e `app/worker.py`: submissão e execução em background, com opção
  de fila RQ/Redis.
- `app/processing/`: processamento raster, harmonização, composição,
  radiometria, qualidade SCL e análise de alterações.
- `scripts/`: operações explícitas de migração, utilizadores, chaves, backup e
  fluxos de aquisição/processamento.
- `migrations/`: esquema Alembic para o backend relacional e migrações
  incrementais.
- `tests/`: testes unitários, HTTP, migração, segurança e componentes raster.
- `docs/`, `report/`, `catalog/` e `metadata/`: documentação, auditorias,
  inventário e dados/metadados associados; são recursos diferentes do runtime
  da API e não devem ser tratados como prova de integração activa.
- `Dockerfile` e `docker-compose.yml`: imagem e serviços locais; PostgreSQL,
  Redis e API são serviços/opções de execução, não uma migração automática do
  catálogo SQLite.

A separação por módulos é razoável para o tamanho actual. Não há evidência que
justifique uma reescrita em microserviços. As principais fronteiras a
consolidar são o contrato/versionamento HTTP, a política partilhada de
limitação de utilização e a validação de caminhos de produtos no catálogo.

## 4. Inventário funcional da API

| Método e caminho | Entrada / resultado | Observações |
|---|---|---|
| `GET /health`, `/health/live`, `/health/ready` | Sem parâmetros; estado do serviço | Liveness e readiness existem; não provam disponibilidade de todas as fontes de dados |
| `POST /api/v1/auth/login` | Credenciais; token | `GET /api/v1/auth/me` lê perfil; `POST /api/v1/auth/logout` encerra sessão/token |
| `GET /api/providers` | Sem filtros | Lista fornecedores configurados |
| `GET /api/catalog/search` | Datas, bbox, cobertura de nuvens e limite | Pesquisa STAC, valida entradas e persiste metadados |
| `GET /api/catalog/datasets`, `/api/catalog/datasets/{dataset_id}` | Paginação/ID | Consulta catálogo |
| `POST /api/acquisitions/preview`, `/search` | Critérios de aquisição | Preview/pesquisa; não deve ser confundido com transferência |
| `POST /api/acquisitions/download` | IDs de cena e opções | Resposta `202`; `GET /api/acquisitions/{acquisition_id}` consulta estado; `POST .../cancel` pede cancelamento |
| `GET /api/imagery/scenes`, `/available`, `/{scene_id}`, `/{scene_id}/assets`, `/{scene_id}/metadata`, `/{scene_id}/bands/{band}`, `/{scene_id}/preview` | Filtros ou IDs | Lista/consulta produtos locais e preview |
| `POST /api/imagery/composites` | Cenas, intervalo/opções | Resposta `202`; tem consulta e cancelamento |
| `POST /api/v1/analysis/changes` | Cenas e índice/parâmetros | Resposta `202`; consulta, raster, auditoria e cancelamento sob `/changes/{analysis_id}` |
| `GET /api/v1/catalog/scenes`, `/{scene_id}`, `/{scene_id}/assets`, `/{scene_id}/assets/{category}/{name}`, `/{scene_id}/quality` | Paginação/IDs | Metadados e ficheiros locais; links não expõem caminhos locais |
| `GET /api/v1/catalog/hydrography`, `/{dataset_id}` | ID opcional | Serve relatório local; listagem devolve lista vazia quando o ficheiro não existe |
| `GET /api/v1/satellite/products`, `/search` | Paginação ou datas/bbox/nuvens | Adaptador de compatibilidade para consumidores de produto Sentinel |
| `GET /api/tiles/{scene_id}/rgb/{z}/{x}/{y}.png` | XYZ | Renderização RGB síncrona |
| `GET /api/tiles/{scene_id}/{band}/{z}/{x}/{y}.png` | Banda e XYZ | Renderização por banda |
| `GET /api/tiles/{image_id}/{z}/{x}/{y}.png` | Imagem e XYZ | Renderização de imagem local |

Os schemas de entrada usam validação Pydantic/Query e os erros HTTP e de
validação são convertidos para um envelope comum em `app/main.py`. Tarefas de
aquisição, composição e análise usam `202 Accepted` e endpoint de estado. Não
existe um prefixo único e uniforme: rotas de catálogo, aquisição, imagens e
tiles mantêm `/api/...`, enquanto auth, análise e distribuição usam `/api/v1`.
As rotas antigas recebem cabeçalho de depreciação, mas não foram removidas.
Existem dois contratos de pesquisa de cenas (catálogo e satélite), com
propósitos/formatos relacionados.

## 5. Problemas identificados e riscos

### API, segurança e operação

| ID | Gravidade | Estado | Evidência e impacto | Recomendação |
|---|---|---|---|---|
| AUD-API-01 | MÉDIA | Comprovado | Versionamento misto e pesquisa de cenas sobreposta: `app/api/routes/catalog.py`, `distribution.py`; `app/main.py` marca rotas não versionadas como depreciadas. Clientes enfrentam contratos duplicados e migração indefinida. | Definir contrato canónico `/api/v1`, publicar prazo de remoção e manter adaptadores apenas durante a transição. |
| AUD-SEC-01 | MÉDIA | Mitigado parcialmente | `app/main.py` aplica agora limites a certos POSTs e GETs de tiles/downloads. O contador é local ao processo; pedidos através de várias réplicas ou do mesmo proxy ainda exigem gateway com limites partilhados. | Configurar e testar rate limit global no gateway; medir custo por endpoint. |
| AUD-SEC-02 | MÉDIA | Comprovado | O limitador de `app/main.py` guarda janelas em dicionário/mutex no processo. Em múltiplos workers ou réplicas, os limites não são globais e reinícios limpam o estado. | Usar backend partilhado (p.ex. Redis) ou limite no gateway; manter comportamento seguro quando o backend falha. |
| AUD-SEC-03 | MÉDIA | Mitigado no worktree | `app/api/routes/distribution.py` resolve o caminho canónico, restringe assets a raízes de dados aprovadas e recusa caminhos externos, directórios sensíveis e symlinks escapados. Testes focados cobrem path externo e symlink; validar novamente ao integrar. | Manter volumes de dados sem escritores não confiáveis e executar revisão de segurança antes da exposição pública. |
| AUD-SEC-04 | BAIXA | Comprovado | `app/providers/planetary_computer.py::resolve_asset` captura qualquer `Exception` de `sign_url` e devolve `None`. Uma indisponibilidade/erro real é apresentado como simples falta de activo, prejudicando diagnóstico e podendo produzir resultados parciais. | Capturar apenas erros esperados, registar contexto sem dados sensíveis e devolver erro de integração explícito. |
| AUD-API-02 | BAIXA | Comprovado | `GET /api/v1/catalog/hydrography` devolve `{"count": 0}` quando o relatório local não existe, enquanto o endpoint de item devolve 404. O consumidor não distingue dataset vazio de recurso não instalado. | Definir um contrato coerente: 404/503 ou estado explícito de indisponibilidade. |
| AUD-SEC-05 | MÉDIA | Risco operacional | A cifra de perfis cobre campos seleccionados, não todo o catálogo, metadados nem ficheiros activos. Backups cifrados não substituem cifragem do volume e protecção do keyring. | Manter cifragem de disco, separar recuperação de chaves e executar exercícios periódicos de restauro. |
| AUD-OPS-01 | MÉDIA | Não verificado | TLS está configurado, mas não foi exercitado com certificados reais, cadeia, renovação e proxy/cliente. | Validar em staging com certificado válido/expirado, rotação e healthcheck HTTPS antes de exposição externa. |

### Geoespacial, ciência e dados

| ID | Gravidade | Estado | Evidência e impacto | Recomendação |
|---|---|---|---|---|
| AUD-GEO-01 | MÉDIA | Comprovado | `app/catalog/postgres_models.py` guarda geometria e índice espacial PostGIS; o repositório de cenas não oferece pesquisa espacial geral equivalente à pesquisa por bbox no fornecedor. Ter PostGIS não significa que a API use consultas espaciais. | Só após migração validada, expor filtros espaciais com SRID/índice e comparar resultados com SQLite/GeoJSON. |
| AUD-GEO-02 | MÉDIA | Risco científico | `SCLQualityPolicy.dilate_cloud_pixels` tem valor predefinido `0` (`app/processing/scl_quality.py`). Sem dilatação, pixels de borda de nuvem/cirrus e sombras residuais podem contaminar mosaicos/índices em cenas com nuvens. | Validar empiricamente por cena e resolução; documentar política configurada e comparar máscaras antes/depois. |
| AUD-GEO-03 | MÉDIA | Resolvido no worktree | `harmonize_scene` recebe agora `reference_scene_id` do chamador e regista esse identificador em metadata/tags; teste focado verifica o valor. | Preservar o identificador de referência nos manifestos e testes. |
| AUD-GEO-04 | MÉDIA | Não verificado | A execução de testes com arrays/rasters sintéticos confirma contratos, não calibração radiométrica, precisão do alinhamento de cenas reais, licenciamento ou validade do produto científico em toda Luanda. | Validar amostras Sentinel-2 reais com valores de reflectância e referências independentes; guardar versão, fontes e parâmetros. |
| AUD-DATA-01 | MÉDIA | Risco arquitectural | Registos SQLite/PostgreSQL e ficheiros raster são recursos distintos; uma transacção SQL não torna atómica a escrita/renomeação de ficheiro e o upsert do catálogo. Falha entre passos pode deixar ficheiros órfãos ou referências quebradas. | Usar escrita temporária + rename atómico, estados de ingestão e tarefa de reconciliação/idempotência. |
| AUD-DATA-02 | MÉDIA | Comprovado | SQLite permanece backend por omissão; PostGIS é opt-in via configuração/migração explícita. O Compose isoladamente não move dados nem altera backend. | Documentar execução de migração, critérios de rollback e validação de contagens/geometrias antes de mudar produção. |
| AUD-DATA-03 | BAIXA | Comprovado | Backup PostgreSQL usa `pg_dump`; o restore valida/extrai para destino isolado, mas não aplica automaticamente o dump à base activa. O restauro exige procedimento separado. | Ensaiar restauro completo em instância descartável e registar tempo/RPO/RTO. |

### Integrações, desempenho e testes

| ID | Gravidade | Estado | Evidência e impacto | Recomendação |
|---|---|---|---|---|
| AUD-INT-01 | MÉDIA | Não implementada no runtime verificado | `oam_api_url` existe em `app/core/config.py`, mas não foi encontrado cliente OAM em `app/providers/` nem fluxo de consulta/validação no runtime. Configuração, por si só, não é integração. | Implementar apenas com requisitos, licença, autenticação, timeout/retry e testes de contrato; caso contrário marcar como planeada. |
| AUD-INT-02 | BAIXA | Parcial | Earth Search e Planetary Computer fazem pedidos com timeout, retries e protecção de redirect; a assinatura Planetary tem a falha silenciosa acima. Não foi ensaiada indisponibilidade real dos serviços. | Adicionar testes de timeout, 429/5xx, resposta malformada e assinatura, com observabilidade sem registar URLs assinadas. |
| AUD-PERF-01 | MÉDIA | Risco | Tiles executam leitura/renderização raster na rota HTTP; limites locais reduzem abuso, mas não eliminam saturação de threads/disco nem substituem cache/quotas partilhadas. | Medir latência/concor­rência, cache por chave de tile e limites de dimensão/resolução. |
| AUD-ASYNC-01 | MÉDIA | Parcial | Há filas, estado persistido, worker de saúde e cancelamento; Redis/RQ é opcional. Readiness HTTP e estado do worker são verificações separadas, logo a API pode estar pronta enquanto o consumidor não progride. | Alertar por idade da tarefa mais antiga, heartbeat do worker e contagem por estado; testar reinício e reentrega. |
| AUD-TEST-01 | BAIXA | Comprovado | 18 testes foram ignorados, dependentes de condições/dados externos; não equivalem a validação integral desses caminhos. | Manter os skips explícitos e executar uma suite marcada de integração em ambiente controlado. |
| AUD-TEST-02 | INFORMATIVA | Comprovado | Ruff no âmbito CI passou; a execução global em scripts/testes históricos apresentou problemas preexistentes fora do âmbito CI. | Tratar lint de legado em trabalho separado, sem misturar com alterações funcionais. |
| AUD-DOC-01 | MÉDIA | Comprovado | `report/operations/API_CONTRACT_AUDIT.md` é anterior às alterações recentes e descreve o seu próprio âmbito/data; não é fonte actual para cifragem, backup, TLS e filas opcionais. | Usar este relatório como referência actual e manter relatórios anteriores identificados como históricos. |

## 6. Geoprocessamento: interpretação e limites

- **Vectorial:** o catálogo guarda GeoJSON e o modelo PostGIS usa geometria
  SRID 4326 e índice espacial. A migração converte geometria para PostGIS;
  não se deve inferir que o runtime SQLite fornece índice ou operadores
  espaciais PostGIS. A validação de geometria/CRS depende das rotinas de
  ingestão e da qualidade da fonte.
- **Sentinel-2:** o pipeline reconhece bandas B02/B03/B04/B08/B11 e SCL. A
  harmonização exige grelha comum de 10 m; reflectância usa bilinear e classes
  de qualidade usam nearest-neighbour. Isto evita interpolar classes, mas
  bilinear não substitui calibração nem harmonização temporal.
- **SCL:** a composição selecciona classes 4, 5 e 6; aceitar água é útil para
  composições de superfície, mas não torna água apropriada para todo índice ou
  análise. Política de classes e nuvens precisa estar ligada ao objectivo do
  produto. A dilatação predefinida zero é um risco a avaliar, não prova de
  produto incorrecto.
- **Radiometria e nodata:** há conversão de DN/reflectância e alteração recente
  para preservar nodata `NaN` em composições calibradas. A coerência final
  ainda depende de metadados de processamento por cena e validação com dados
  reais.
- **Tiles:** rotas XYZ produzem PNG a partir de raster local; a reprojecção e
  leitura dependem de Rasterio/rio-tiler. Cache e limites de consumo são
  necessários para uso público. As rotas não demonstram por si só que
  visualização RGB seja cientificamente calibrada para todos os produtos.
- **DEM, cobertura do solo, GeoPackage e OSM:** existem documentação, fontes ou
  scripts no repositório; cada presença não prova ingestão automática ou
  endpoint operacional. O inventário final de datasets activos deve ser
  publicado pelo catálogo e não inferido da documentação.

## 7. Persistência, tarefas e segurança

- SQLite é uma escolha válida para instalação individual e é o modo efectivo
  por omissão. O repositório PostgreSQL/PostGIS e Alembic estão presentes; uma
  migração real continua a ser uma operação deliberada, com backup, validação
  e rollback.
- A cópia de segurança cifrada usa manifesto/hash e validação antes de
  extrair. A cópia protege ficheiros exportados, mas não cifra automaticamente
  o banco activo. A recuperação de chaves é um requisito crítico de
  disponibilidade: perder o keyring pode tornar perfis/backups irrecuperáveis.
- As integrações externas usam timeouts/retries e a camada de rede restringe
  redirects e destinos, reduzindo risco de SSRF. Não foi realizado pentest ou
  teste de rede em produção.
- CORS não é autenticação. Em produção, configurar origens concretas,
  `APP_ENV`, token/chaves, TLS, volumes e secrets. Não colocar chaves em
  relatórios, imagens ou repositório.
- Redis é opcional e isolado pelo perfil Compose `rq`; habilitar esse perfil
  requer configuração de fila e worker. PostgreSQL e Redis não são expostos
  indistintamente como serviços públicos pela configuração de desenvolvimento.
- API e worker do Compose correm sem root, com filesystem raiz read-only,
  código incluído na imagem (sem bind mount de `app/`), `/tmp` temporário,
  capabilities removidas e `no-new-privileges`. A identidade dos volumes
  deve ser configurada sem alterar ownership automaticamente.
- Não há evidência de limite de tamanho/concor­rência global para todos os
  pedidos de processamento/tiles. O rate limit actual não substitui quotas,
  quotas de armazenamento nem controlo de custos por cliente.

## 8. Documentação e contrato

O README e `docs/DEPLOYMENT.md` foram actualizados nesta série de trabalho com
informação sobre TLS, Redis opcional, segredos, cifragem, backup e gestão de
chaves. O OpenAPI é gerado pelo FastAPI e expõe as rotas activas. O relatório
anterior de contrato permanece útil como registo histórico, não como estado
actual consolidado. A documentação deve evitar declarar “PostGIS activo”,
“integração OAM” ou “produção pronta” apenas com base em dependências,
configuração ou serviços Docker.

## 9. Validação realizada e não realizada

**Executado e aprovado nesta série de validação:**

- `137 passed, 18 skipped`; um aviso de depreciação Starlette/httpx.
- Ruff no âmbito CI; formatação Ruff dos seis ficheiros novos de segurança e
  backup; compilação Python.
- `docker compose config`, `docker compose build api`, descoberta de cenários
  Locust e `git diff --check`.
- PostGIS temporário: migração nova, retomada de schema vazio na revisão
  corrente, backup cifrado e consulta espacial sintética.
- Correcção e teste de regressão para garantir que a URL de destino explícita
  da migração não é sobrescrita por `DATABASE_URL` herdada.

**Não executado / não afirmado:**

- Teste de carga Locust contra API em execução.
- TLS com certificados reais e terminação/proxy de produção.
- Migração ou escrita no catálogo real do projecto.
- Restauro validado de backup PostgreSQL num ambiente operacional.
- Pentest, ensaio de fuga de paths com catálogo adversarial ou verificação de
  licenças de cada dataset.
- Validação científica com amostras reais representativas de toda a área e
  épocas de interesse.

## 10. Roadmap por etapas

As prioridades são relativas; “P0” precede exposição pública, “P1” é trabalho
de consolidação e “P2” é evolução. Dependências indicadas são pré-requisitos
reais, não uma sequência artificial.

### Etapa 1 — Correcções críticas e estabilidade

| Prioridade | Tarefa e ficheiros | Dependências | Critério de conclusão |
|---|---|---|---|
| P0 | **Concluído no worktree:** conter caminhos servidos em `app/api/routes/distribution.py` | Raízes de dados aprovadas | Testes focados rejeitam paths externos e symlinks escapados; manter validação de regressão |
| P0 | Exercitar rotação/recuperação de chaves e backup em `app/security/`, `scripts/backup_data.py`, `docs/DEPLOYMENT.md` | Custódia separada das chaves | Backup novo e antigo restauram em pasta isolada; procedimento documentado e repetido por operador |
| P0 | **Parcialmente verificado:** configuração TLS e healthcheck em `app/server.py`, `app/healthcheck.py`, `docker-compose.yml` | Certificado confiável de staging | Smoke test autoassinado e recusas de configuração cobertos; ainda verificar cadeia, hostname, renovação, certificado expirado e proxy em staging |
| P1 | Tornar falha de assinatura Planetary explícita em `app/providers/planetary_computer.py` | Definir erro de integração HTTP | Teste comprova que erro de assinatura não se transforma em “asset ausente” e segredo/URL assinada não aparece nos logs |

### Etapa 2 — Consolidação da arquitectura e API

| Prioridade | Tarefa e ficheiros | Dependências | Critério de conclusão |
|---|---|---|---|
| P1 | Escolher contrato canónico e plano de remoção de rotas legadas em `app/api/routes/`, `app/main.py`, OpenAPI e documentação | Inventário de clientes | Todos endpoints públicos têm versão, esquema e exemplos; testes verificam depreciação/compatibilidade |
| P1 | Uniformizar respostas de indisponibilidade, especialmente hydrography em `app/api/routes/distribution.py` | Decisão de contrato HTTP | Dataset ausente distingue-se de conjunto vazio; resposta documentada e testada |
| P1 | Adicionar contratos/retries e estados de fornecedor em `app/providers/`, `app/api/routes/catalog.py`, `distribution.py` | Sandbox de integração | Fixtures cobrem timeout, 429, 5xx, JSON inválido e resposta vazia |

### Etapa 3 — Robustez geoespacial e científica

| Prioridade | Tarefa e ficheiros | Dependências | Critério de conclusão |
|---|---|---|---|
| P1 | Corrigir proveniência de referência em `app/processing/harmonization.py` | Definir identificador/artefacto da referência | O metadata identifica o raster/scene realmente usado; teste com referências diferentes |
| P1 | Definir/validar política SCL e dilatação em `app/processing/scl_quality.py`, `composites.py`, `change_analysis.py` | Cenas rotuladas e objectivo analítico | Comparação documentada de máscara e contaminação em cenas reais; parâmetros registados |
| P1 | Criar validação científica de cenas Sentinel-2 reais | Amostras licenciadas e valores esperados independentes | CRS, grelha, reflectância, nodata, nuvens e índices verificados para amostras e épocas definidas |
| P2 | Completar testes GeoJSON/GeoPackage, CRS e geometria inválida | Fixtures vectoriais pequenas | Transformação e validação reprodutíveis, com erros explícitos para CRS inválido |

### Etapa 4 — Persistência e evolução para PostGIS

| Prioridade | Tarefa e ficheiros | Dependências | Critério de conclusão |
|---|---|---|---|
| P1 | Formalizar ensaio de migração `scripts/migrate_sqlite_to_postgres.py`, `migrations/` | Cópia cifrada e instância de staging | Contagens, IDs, geometria/SRID, índices, auditoria e aplicações comparam sem divergências não justificadas |
| P1 | Acrescentar consultas espaciais ao repositório PostGIS, mantendo backend SQLite funcional | Contrato espacial/API | Testes de intersecção/recorte usam fixtures e plano confirma uso do índice |
| P2 | Definir reconciliação entre ficheiros e catálogo | Estados idempotentes e regras de retenção | Tarefa detecta órfãos e referências ausentes sem apagar automaticamente dados não aprovados |

### Etapa 5 — Segurança e desempenho

| Prioridade | Tarefa e ficheiros | Dependências | Critério de conclusão |
|---|---|---|---|
| P0 | Aplicar limite partilhado a tiles e transferências em `app/main.py` ou gateway | Estratégia multi-worker e política por cliente | Limite permanece efectivo em dois processos; testes verificam 429, reset e chave de cliente |
| P1 | Medir/cachear tiles e processamento em `app/api/routes/tiles.py`, `app/processing/` | Dados e carga representativos | SLO de latência/memória definido; cache invalidada quando muda produto/parâmetro |
| P1 | Alertar para falhas/atraso de fila em `app/worker.py`, `app/worker_health.py`, `app/api/routes/health.py` | Métricas/logs operacionais escolhidos | Worker parado e tarefa antiga geram alerta; readiness não mascara falha de capacidade |
| P1 | Rever exposição de perfis, retenção de logs e custódia de secrets | Política operacional | Revisão de acesso e exercício de recuperação documentados, sem segredos em logs |

### Etapa 6 — Testes, documentação e preparação para produção

| Prioridade | Tarefa e ficheiros | Dependências | Critério de conclusão |
|---|---|---|---|
| P1 | Adicionar integração externa isolada e falhas simuladas em `tests/` | Fixtures HTTP; credenciais apenas em CI seguro se necessárias | Suite cobre provider indisponível e respostas inválidas sem depender da Internet por defeito |
| P1 | Executar carga com Locust e endpoints GET de custo elevado | Ambiente staging e limites configurados | Relatório com concorrência, latência p95/p99, erros e uso de memória; nenhum teste contra produção sem autorização |
| P1 | Fazer exercício de restauro SQLite e PostgreSQL | Backups representativos e ambiente descartável | Restauro isolado reproduz catálogo/ficheiros; RPO/RTO medidos e verificados |
| P1 | Actualizar índice de relatórios e exemplos OpenAPI | Decisões das etapas 1–5 | Um documento actual identifica explicitamente funcionalidades implementadas, parciais, ausentes e não verificadas |
| P2 | Definir critérios de produção por ambiente | Resultados TLS, carga, restauro e segurança | Checklist assinada por operador; nenhum risco P0 sem mitigação aceite |

## 11. Actualização — preparação para produção (03-12-2026)

Após o relatório inicial, foram implementadas no worktree as seguintes medidas:

- contentores API/worker não-root, root filesystem read-only, tmpfs limitado,
  init, capabilities removidas, `no-new-privileges` e remoção do bind mount de
  código do host;
- validação de produção exige token estático com pelo menos 32 caracteres e
  existência dos ficheiros de certificado/chave TLS;
- limitador aplica-se também a GET de tiles e transferência de assets;
- caminhos de distribuição são confinados às raízes aprovadas e symlinks
  escapados são recusados;
- resolução Sentinel-2 B11 validada na resolução nativa de 20 m;
- identificador da cena de referência da harmonização passa a vir do chamador;
- README e guia de deployment descrevem identidade/permissões, critérios
  go-live, gateway, restauro e não utilização de `docker compose down -v`.

O build da imagem não-root e a configuração Compose passaram. A repetição com
pytest 8.4.2 passou **36 testes focados**, e Ruff 0.17.6 passou nos ficheiros
alterados. Smoke test isolado em `APP_ENV=production` confirmou execução como
UID 10001, filesystem raiz read-only e respostas HTTP 200 em readiness e
liveness; o healthcheck Docker chegou a `healthy`. Foi usado certificado
autoassinado efémero, suficiente para testar o arranque TLS, mas não para
validar cadeia de confiança, hostname ou renovação. Os primeiros dois ensaios
de container sem volume gravável/proprietário alinhado falharam antes do
arranque da aplicação; o teste final reproduziu o volume `/app/data` com
propriedade UID 10001, conforme esperado pela configuração Compose. Não foram
alterados o catálogo nem dados geoespaciais reais.

## 12. Parecer final

O projecto está **implementado e testado para desenvolvimento e validação
controlada**, com evolução significativa em segurança, armazenamento,
operações e geoprocessamento. A imagem endurecida passou build e smoke test,
mas ainda não há evidência suficiente para afirmar que está validada para
exposição pública ou carga de produção. Antes disso, executar TLS com
certificados confiáveis, carga e restauro em staging e fechar a validação
científica com dados representativos; instalar um gateway com limites
partilhados; validar permissões reais dos volumes e operar backup/recuperação
de chaves. A migração para PostgreSQL/PostGIS deve continuar explícita e
precedida de backup/ensaio; não é necessária uma reescrita arquitectural.
