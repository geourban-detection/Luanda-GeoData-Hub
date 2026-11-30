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
é uma rota deste Hub. A interface deve ser adaptada ao contrato de catálogo ou
deve ser implementado e documentado um adaptador com campos derivados de dados
reais. Não preencher campos orbitais, ângulo solar, tamanho ou geometria com
valores inventados para satisfazer o tipo da interface.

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
- Aviso de depreciação do Pillow removido ao inferir o modo da imagem RGBA pelos
  seus canais; testes de bbox, erros upstream, pedidos de composição e limites
  de listagem acrescentados.

## Riscos que continuam abertos

| Prioridade | Risco | Efeito | Próximo passo recomendado |
|---|---|---|---|
| Alta | SQLite é o catálogo activo; PostGIS só arranca no Compose. | Ter PostgreSQL saudável não significa que a API esteja a usar PostgreSQL. | Tornar PostGIS opcional no modo local ou implementar e documentar um repositório PostgreSQL real. |
| Alta | Aquisições e composições usam `BackgroundTasks` dentro do processo HTTP. | Uma paragem interrompe o trabalho e pode deixar estados `running` sem recuperação automática. | Mover tarefas longas para um worker persistente e recuperar estados interrompidos. |
| Média | Não há autenticação da API. O Compose agora publica portas apenas em `127.0.0.1`. | O modo local fica restrito à máquina; qualquer alteração para publicar na rede expõe rotas sem autenticação. | Manter o bind local ou definir autenticação e controlo de acesso antes de publicar na rede. |
| Média | O catálogo guarda payloads JSON e não há migrações de esquema. | Alterações ao formato e concorrência entre processos tornam-se difíceis de gerir. | Introduzir migrações e definir quando SQLite deixa de ser suficiente. |
| Média | Os produtos raster são artefactos locais ignorados pelo Git. | Uma instalação nova pode ter a API mas não os ficheiros que os endpoints de distribuição esperam. | Documentar obtenção/geração dos dados e apresentar estado explícito de produto indisponível. |

## Validação desta auditoria

Na validação posterior, a suite completa terminou com **59 testes aprovados e
18 ignorados**. Os testes ignorados precisam de rasters, relatórios e manifests
de fases anteriores, ausentes nesta cópia. O catálogo foi direccionado para um
directório temporário para não alterar a base local, que estava sem permissão
de escrita.

A configuração também foi ajustada para ignorar variáveis obsoletas no `.env`
local, evitando que nomes antigos impeçam o arranque da aplicação. Os ficheiros
Python alterados passaram no Ruff. O Ruff sobre todo o repositório reporta 26
problemas noutros scripts e testes históricos, fora do código alterado.

O build Docker concluiu e a imagem foi iniciada com `docker compose up --build
-d`. O PostGIS ficou saudável, a API iniciou e `GET /health` respondeu HTTP 200
com `{"status":"ok"}`. Os serviços estão acessíveis apenas em `127.0.0.1`.

O aviso restante vem da combinação Starlette/httpx do `TestClient`; não impede a
suite de passar. A suite completa deve ser repetida após disponibilizar os
artefactos locais ausentes para executar também os 18 testes actualmente
ignorados.

Comandos recomendados para a validação seguinte:

```bash
python -m pytest -q
ruff check .
docker compose up --build -d
curl -fsS http://localhost:8000/health
```
