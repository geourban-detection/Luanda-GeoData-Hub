# Auditoria de alinhamento da API

**Data:** 30-11-2026
**Ramo:** `improve/api-contract-alignment-and-audit`
**Âmbito:** dependências de runtime, validação dos pedidos HTTP, limites operacionais e correspondência entre código e documentação.

## Resultado

A API tem rotas e módulos bem separados para catálogo, aquisição, imagens,
composições, tiles e distribuição. A revisão encontrou uma falha concreta de
empacotamento: a aplicação importava bibliotecas de raster ao iniciar e os
endpoints de tiles precisavam de `rio-tiler`, mas nem todas essas dependências
eram dependências base do projecto. A instalação foi alinhada para declarar o
runtime da API numa única fonte (`pyproject.toml`).

Também foram reforçados os contratos de entrada da pesquisa e da composição. A
pesquisa agora rejeita caixas geográficas não finitas, fora dos limites ou com
coordenadas invertidas. A composição rejeita IDs duplicados e intervalos de
datas invertidos. A listagem de cenas aplica limites explícitos.

## Contrato funcional da API

| Área | Rotas principais | Comportamento esperado |
|---|---|---|
| Estado | `GET /health` | Indica que o processo HTTP está activo. Não declara que todos os fornecedores externos estão disponíveis. |
| Catálogo | `/api/providers`, `/api/catalog/*` | Pesquisa cenas STAC e guarda metadados no catálogo SQLite local. |
| Aquisição | `/api/acquisitions/*` | Só aceita cenas incluídas na lista autorizada; downloads decorrem como tarefas em segundo plano. |
| Imagens | `/api/imagery/*` | Consulta produtos locais e inicia composições a partir de activos descarregados. |
| Tiles | `/api/tiles/*` | Renderiza rasters locais; depende de Rasterio, NumPy, Pillow e rio-tiler. |
| Distribuição | `/api/v1/catalog/*` | Publica metadados e serve ficheiros locais registados no catálogo. |

### Contrato de distribuição para clientes

`GET /api/v1/catalog/scenes` e `GET /api/v1/catalog/scenes/{scene_id}`
devolvem metadados da cena e activos locais apenas quando os ficheiros existem.
Os activos são publicados por URLs HTTP relativas; caminhos do sistema de
ficheiros do servidor não fazem parte da resposta. A validação só é marcada
como concluída quando `quality_metadata.validation_status` declara esse estado
explicitamente. A ausência de dados de qualidade resulta em `pending`.

A interface GeoUrban actualmente consulta `/api/v1/satellite/products`, que não
era uma rota deste Hub. O endpoint adaptador foi implementado. `/search` consulta
Earth Search e guarda somente metadados; `/products` lista o catálogo guardado.
A interface GeoUrban usa o adaptador e apresenta valores ausentes como “não
informado”. Os campos que o STAC não fornece permanecem nulos, sem estimativas.
O par A/B é estado da interface e não é persistido nem enviado para análise: a
pipeline de detecção da aplicação ainda não está ligada ao processamento do Hub.

`GET /health` é um endpoint de disponibilidade do processo. Não deve ser
interpretado como confirmação de que Earth Search, PostGIS ou todos os dados
locais estão prontos.

## Melhorias aplicadas nesta branch

- Dependências usadas no arranque e nos tiles declaradas como dependências de
  runtime em `pyproject.toml`.
- Compatibilidade de NumPy 1.x e 2.x mantida dentro do intervalo de Python
  declarado pelo projecto; o instalador selecciona a versão com wheel compatível.
- Versões da tabela de tecnologias do README alinhadas com os limites declarados
  no projecto.
- Validação de `bbox` para quatro números finitos, coordenadas dentro dos limites
  geográficos e ordem oeste/sul/leste/norte válida.
- Validação do pedido de composição para IDs sem repetição e datas ordenadas.
- Limite explícito de 1 a 500 itens em `GET /api/imagery/scenes`.
- Erros de ligação ao Earth Search registados no servidor e resposta HTTP 502
  sem expor detalhes internos da excepção ao cliente.
- Portas do Compose limitadas a `127.0.0.1` para manter o arranque local fora da
  rede por omissão.
- `APP_NAME` passa a definir o título OpenAPI; `APP_PORT` define a porta do host
  publicada pelo Compose, sem alterar a porta interna da API.
- URLs configuráveis de Earth Search e Planetary Computer passam a ser lidas por
  `pydantic-settings`; cada integração usa o endpoint próprio do fornecedor.
- Variáveis de ambiente sem comportamento implementado (`APP_ENV` e
  `LOG_LEVEL`) removidas do exemplo e da tabela de configuração para não sugerir
  que alteram o processo.
- A validação de cenas confirma que as bandas espectrais partilham CRS, dimensões
  e transformação geográfica; o SCL precisa ter CRS compatível e cobrir pelo
  menos 95% da extensão B02.
- Testes de fases que precisam de artefactos locais agora ficam explicitamente
  ignorados quando esses ficheiros não estão disponíveis. O teste do relatório
  Fase 3.1 aponta para a localização actual em `report/sentinel2/`.
- Contrato de distribuição não declara toda cena como `surface_reflectance` nem
  infere validação apenas pela existência de metadados de qualidade.
- Respostas de listagem e detalhe omitem caminhos locais e fornecem URLs HTTP e
  tamanho dos ficheiros existentes; testes isolados cobrem estes casos sem
  depender dos rasters privados do catálogo.
- Adaptador `/api/v1/satellite/products` e busca explícita
  `/api/v1/satellite/search` alinham o catálogo Sentinel com a página GeoUrban;
  a pesquisa não inicia downloads de raster.
- GeoUrban deixou de substituir erros do backend por cenas mockadas na página de
  satélite. O token do Hub passa por uma rota server-side do Next.
- `APP_ENV=production` exige `API_AUTH_TOKEN`; o token é comparado em tempo
  constante, CORS permite origens configuradas e o bind do Compose pode ser
  configurado, mantendo `127.0.0.1` como padrão.
- Downloads e composições agora entram numa fila persistida em SQLite; o worker
  reclama uma tarefa por transacção e recupera tarefas interrompidas no arranque.
  Um lock de ficheiro impede dois workers sobre o mesmo catálogo.
- Aviso de depreciação do Pillow removido ao inferir o modo da imagem RGBA pelos
  seus canais; testes de bbox, erros upstream, pedidos de composição e limites
  de listagem acrescentados.

## Riscos que continuam abertos

| Prioridade | Risco | Efeito | Próximo passo recomendado |
|---|---|---|---|
| Média | SQLite é o catálogo activo; PostGIS está no perfil opcional e não é usado pela API. | Postgres não fornece alta disponibilidade nem é uma camada de armazenamento activa. | Implementar o repositório PostgreSQL e migrações apenas quando a escala exigir essa mudança. |
| Alta | O login visual da GeoUrban ainda não estabelece uma sessão de utilizador. | A rota proxy Next pode ser chamada por utilizadores anónimos; o token entre serviços não é autenticação de utilizador. | Integrar um provedor OIDC ou autenticação institucional antes de abrir a aplicação publicamente. |
| Média | O catálogo guarda payloads JSON e não há migrações de esquema. | Alterações ao formato e concorrência entre processos tornam-se difíceis de gerir. | Introduzir migrações e definir quando SQLite deixa de ser suficiente. |
| Alta | A interface permite escolher o par temporal mas não o envia para uma análise real. | A página não executa detecção de mudança nem produz resultados auditáveis. | Definir e validar cientificamente o algoritmo e implementar um endpoint de análise antes de activar essa ação. |
| Alta | Existem apenas dois pilotos Sentinel-2 processados; bandas de 10 m e 20 m mantêm grelhas nativas diferentes e ainda não há análise temporal integrada. | Não é possível interpretar a selecção A/B da GeoUrban como detecção de mudança nem generalizar os pilotos à cidade/província. | Definir e validar harmonização temporal/espacial e o algoritmo de mudança; ligar um endpoint auditável à interface. O inventário dos pilotos está em `report/sentinel2/FASE3_1_ACQUISITION_REPORT.md`. |

## Validação desta auditoria

Após a aquisição e processamento dos dois pilotos, a suite terminou com **75
testes aprovados e 16 ignorados**. Os testes da distribuição Sentinel-2
passaram contra produtos reais. Os ignorados continuam dependentes de
outros rasters, composições e inventários de fases anteriores ausentes nesta
cópia. Foram adquiridos 22 activos originais (12 bandas de 20 m e 10 bandas
base/SCL), com hashes e perfis em EPSG:32733. Foram gerados 36 COGs, todos
validados sem erros ou avisos, e registados como `ready_partial`. O catálogo
devolveu 310 cenas na última verificação; este total pode variar com pesquisas
STAC realizadas pela interface.

A configuração também foi ajustada para ignorar variáveis obsoletas no `.env`
local, evitando que nomes antigos impeçam o arranque da aplicação. Os ficheiros
Python alterados passaram no Ruff. O Ruff sobre todo o repositório reporta 26
problemas noutros scripts e testes históricos, fora do código alterado.

O build Docker concluiu com `rio-cogeo` declarado como dependência de runtime.
A API e o worker estão activos; `GET /health` respondeu HTTP 200, o endpoint
de produtos devolveu 310 cenas e o proxy Next devolveu a página e os produtos.
O PostGIS está parado por padrão e pode ser activado pelo perfil opcional. Os
serviços estão acessíveis apenas em `127.0.0.1`.

Uma tentativa posterior de reconstrução encontrou timeout do PyPI ao transferir
o wheel do Rasterio. Os containers activos continuam na última imagem construída
com sucesso; confirmei nela `rio-cogeo 5.4.2` e as rotas de API/COG. A imagem
deve ser reconstruída quando a ligação ao PyPI estiver estável.

O aviso restante vem da combinação Starlette/httpx do `TestClient`; não impede a
suite de passar. Os 16 testes ignorados dependem de produtos raster, composições
e inventários de fases anteriores que ainda não estão disponíveis nesta cópia.

Comandos recomendados para a validação seguinte:

```bash
python -m pytest -q
ruff check .
docker compose up --build -d
curl -fsS http://localhost:8000/health
```
