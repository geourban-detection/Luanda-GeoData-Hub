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

## Riscos que continuam abertos

| Prioridade | Risco | Efeito | Próximo passo recomendado |
|---|---|---|---|
| Alta | SQLite é o catálogo activo; PostGIS só arranca no Compose. | Ter PostgreSQL saudável não significa que a API esteja a usar PostgreSQL. | Tornar PostGIS opcional no modo local ou implementar e documentar um repositório PostgreSQL real. |
| Alta | Aquisições e composições usam `BackgroundTasks` dentro do processo HTTP. | Uma paragem interrompe o trabalho e pode deixar estados `running` sem recuperação automática. | Mover tarefas longas para um worker persistente e recuperar estados interrompidos. |
| Média | Não há autenticação da API. O Compose agora publica portas apenas em `127.0.0.1`. | O modo local fica restrito à máquina; qualquer alteração para publicar na rede expõe rotas sem autenticação. | Manter o bind local ou definir autenticação e controlo de acesso antes de publicar na rede. |
| Média | O catálogo guarda payloads JSON e não há migrações de esquema. | Alterações ao formato e concorrência entre processos tornam-se difíceis de gerir. | Introduzir migrações e definir quando SQLite deixa de ser suficiente. |
| Média | Os produtos raster são artefactos locais ignorados pelo Git. | Uma instalação nova pode ter a API mas não os ficheiros que os endpoints de distribuição esperam. | Documentar obtenção/geração dos dados e apresentar estado explícito de produto indisponível. |
| Baixa | A disponibilidade do SCL valida resolução, mas não valida a relação espacial completa com a grelha espectral. | Um SCL individualmente válido pode cobrir uma extensão diferente. | Validar CRS, extensão e alinhamento/reprojecção explicitamente antes da visualização. |

## Validação desta auditoria

Na validação posterior, a suite completa encontrou **47 testes aprovados e 19
falhas**. As falhas dependem de rasters, relatórios e manifests locais de fases
anteriores que não estão presentes nesta cópia do repositório. Ao executar os
testes sem esses seis módulos dependentes dos dados, **42 passaram**. O catálogo
de teste foi direccionado para um directório temporário para não alterar a base
de dados local, que já estava sem permissão de escrita.

A configuração também foi ajustada para ignorar variáveis obsoletas no `.env`
local, evitando que nomes antigos impeçam o arranque da aplicação. Os ficheiros
Python alterados passaram no Ruff. O Ruff sobre todo o repositório reportou 29
problemas já existentes noutros ficheiros; não foram corrigidos nesta alteração.

O build instalou as dependências num ambiente virtual isolado dentro do
container, corrigindo o conflito com o NumPy instalado pelo sistema base. A
construção chegou à exportação da imagem, mas o BuildKit local não concluiu essa
etapa durante a validação. A imagem ainda não foi iniciada e o endpoint `/health`
não foi verificado em container.

Os testes completos devem voltar a ser executados quando os artefactos locais
necessários estiverem disponíveis. A validação em container também deve ser
repetida após resolver a exportação da imagem.

Comandos recomendados para a validação seguinte:

```bash
python -m pytest -q
ruff check .
docker compose up --build -d
curl -fsS http://localhost:8000/health
```
