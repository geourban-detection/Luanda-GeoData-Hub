# Manual de Utilização da Plataforma GeoData

## Índice

- [1. Introdução](#1-introdução)
- [2. Acesso à plataforma](#2-acesso-à-plataforma)
- [3. Conhecer a interface](#3-conhecer-a-interface)
- [4. Consultar e pesquisar dados](#4-consultar-e-pesquisar-dados)
- [5. Importação e ingestão](#5-importação-e-ingestão)
- [6. Organização e gestão de dados](#6-organização-e-gestão-de-dados)
- [7. Visualização e exploração](#7-visualização-e-exploração)
- [8. Exportação e partilha](#8-exportação-e-partilha)
- [9. Procedimentos práticos](#9-procedimentos-práticos)
- [10. Interpretação e qualidade dos dados](#10-interpretação-e-qualidade-dos-dados)
- [11. Problemas comuns](#11-problemas-comuns)
- [12. Glossário](#12-glossário)
- [13. Limitações e validação](#13-limitações-e-validação)

## 1. Introdução

### 1.1. O que é o GeoData

O **Luanda GeoData Hub** é uma plataforma de API e catálogo para dados geoespaciais de Luanda e da província homónima. Permite pesquisar cenas Sentinel-2, consultar metadados, preparar aquisições restritas, gerar composições raster e disponibilizar bandas e tiles.

O projeto não apresenta atualmente uma página web própria com mapa, painel lateral ou menus. A interface de utilização disponibilizada aos utilizadores é a **Swagger UI**, gerada automaticamente pela API FastAPI em `/docs`.

### 1.2. Dados suportados

A plataforma trabalha, conforme o módulo ou script utilizado, com:

- imagens Sentinel-2 em GeoTIFF;
- bandas B02, B03, B04, B08 e a máscara SCL;
- limites administrativos em GeoJSON;
- edifícios, vias, hidrografia e amenidades em GeoPackage;
- DEM em GeoTIFF;
- cobertura do solo em GeoTIFF;
- metadados em JSON e CSV;
- catálogo local em SQLite;
- imagens de pré-visualização e tiles em PNG.

### 1.3. Utilizadores previstos

- utilizadores técnicos que consultem dados por HTTP;
- administradores locais da plataforma;
- investigadores e analistas geoespaciais;
- gestores de dados que validem metadados e proveniência.

Não existe actualmente um perfil de utilizador visual ou uma gestão de contas na aplicação.

## 2. Acesso à plataforma

### 2.1. Abrir a documentação interativa

Com a API em execução, abra no navegador:

```text
http://localhost:8000/docs
```

Quando o serviço estiver a utilizar outra porta, substitua `8000`.

![Interface Swagger da API GeoData](./images/swagger-api.png)

**Figura 1 — Documentação OpenAPI do Luanda GeoData Hub.**

O Swagger apresenta os grupos de operações da API. A interface não possui uma página inicial separada com navegação ou mapa.

### 2.2. Autenticação da API

Não existe login de utilizador, conta ou palavra-passe pessoal. Em modo local,
a API fica sem autenticação por padrão. Em produção (`APP_ENV=production`),
`API_AUTH_TOKEN` é obrigatório e a API exige o cabeçalho
`Authorization: Bearer <token>` nas operações, excepto estado e documentação
OpenAPI. O Swagger continua acessível, mas não apresenta um formulário de
autorização; envie o cabeçalho Bearer por um cliente HTTP como `curl` ou a
aplicação cliente.

Este token identifica o serviço cliente, não uma pessoa nem as suas permissões.
Não o inclua em código JavaScript público ou variáveis `NEXT_PUBLIC_*`; para a
GeoUrban, configure-o no servidor Next como `HUB_API_TOKEN`. Uma aplicação
publicada para vários utilizadores ainda precisa de autenticação de utilizador
e autorização próprias.

### 2.3. Verificar o estado

Abra:

```text
http://localhost:8000/health
```

A resposta esperada é:

```json
{"status":"ok"}
```

## 3. Conhecer a interface

### 3.1. Estrutura do Swagger

A interface contém:

- título e versão da API;
- ligação ao ficheiro `/openapi.json`;
- grupos de operações, organizados por etiqueta;
- métodos HTTP indicados por cores e texto;
- caminhos dos endpoints;
- botão para expandir ou reduzir cada operação;
- formulários gerados para parâmetros e corpos JSON;
- botão **Execute** para enviar pedidos;
- área de resposta HTTP;
- exemplos e esquemas gerados pelo FastAPI.

Não existem menus laterais, cabeçalhos, tabelas de gestão, painéis informativos, filtros gráficos, notificações de utilizador ou formulários de importação de ficheiros.

### 3.2. Elementos de uma operação

Em cada operação do Swagger:

1. seleccione o nome do endpoint para expandir a operação;
2. preencha apenas os parâmetros obrigatórios;
3. escolha **Try it out**;
4. seleccione **Execute**;
5. confirme o código HTTP e o corpo da resposta;
6. utilize **Clear** ou feche o painel para começar de novo.

Os pedidos utilizam o servidor configurado no Swagger e não alteram directamente os ficheiros de dados, salvo nas operações expressamente de aquisição ou composição.

### 3.3. Interpretação de códigos HTTP

- `200`: pedido concluído;
- `403`: cena não autorizada;
- `404`: registo ou ficheiro local inexistente;
- `422`: parâmetro inválido;
- `500`: erro interno durante o processamento;
- `502`: fornecedor externo indisponível;
- `503`: dados locais ou dependências necessárias indisponíveis.

## 4. Consultar e pesquisar dados

### 4.1. Consultar provedores

Abra `GET /api/providers`.

Esta operação indica:

- Element84 Earth Search como fornecedor activo;
- a coleção Sentinel-2 utilizada;
- que o Earth Engine não está activo.

![Resposta JSON dos provedores configurados](./images/providers-api.png)

**Figura 2 — Resposta real de `/api/providers`.**

### 4.2. Pesquisar cenas Sentinel-2

Utilize `GET /api/catalog/search`.

Parâmetros:

| Parâmetro | Obrigatório | Limite ou comportamento |
|---|---:|---|
| `start` | Sim | Data inicial no formato `AAAA-MM-DD` |
| `end` | Sim | Data final no formato `AAAA-MM-DD` |
| `cloud_max` | Não | Percentagem máxima, entre 0 e 100; valor predefinido 60 |
| `limit` | Não | Entre 1 e 200; valor predefinido 100 |
| `bbox` | Não | `oeste,sul,leste,norte`; usa uma área Luanda por defeito |

Procedimento no Swagger:

1. expandir `/api/catalog/search`;
2. activar **Try it out**;
3. preencher `start` e `end`;
4. indicar a cobertura máxima de nuvens;
5. indicar o limite de resultados;
6. preencher `bbox` apenas para uma área personalizada;
7. seleccionar **Execute**.

Regras verificadas:

- a data inicial não pode ser posterior à final;
- não são aceites datas futuras;
- `cloud_max` deve estar entre 0 e 100;
- `limit` deve estar entre 1 e 200;
- `bbox` deve conter exactamente quatro números: oeste, sul, leste, norte.

Os resultados são enviados como JSON e guardados automaticamente no catálogo SQLite.

### 4.3. Consultar o catálogo local

Utilize `GET /api/catalog/datasets`.

Parâmetros:

| Parâmetro | Comportamento |
|---|---|
| `limit` | Entre 1 e 500; valor predefinido 100 |

A resposta é ordenada pelas cenas mais recentes segundo `acquired_at`. Não existe ordenação manual por outras colunas.

### 4.4. Consultar os detalhes de uma cena

Utilize `GET /api/catalog/datasets/{dataset_id}`.

O `dataset_id` deve ser o campo `id` devolvido pela pesquisa ou pelo catálogo local. Exemplo:

```text
earth-search:S2A_T33LTK_20260829T092751_L2A
```

Não introduza apenas o `provider_item_id` se o identificador completo guardado começar por `earth-search:`.

Os metadados podem incluir:

- fornecedor;
- coleção STAC;
- ID original;
- data de aquisição;
- cobertura de nuvens;
- resolução;
- CRS;
- envelope geográfico;
- licenciamento;
- URLs dos ativos.

Não há paginação de detalhes nem navegação anterior/próximo na interface.

## 5. Importação e ingestão

### 5.1. Estado da funcionalidade

Não existe um formulário ou endpoint para carregar ficheiros GeoJSON, GeoTIFF, GeoPackage ou PBF a partir do navegador.

A plataforma oferece **aquisição remota** de cenas Sentinel-2, mas não uma importação genérica:

- `POST /api/acquisitions/preview`;
- `POST /api/acquisitions/download`;
- `POST /api/acquisitions/search`.

Os scripts em `scripts/` realizam ingestão a partir de fontes configuradas ou ficheiros já existentes no sistema. Estes procedimentos são técnicos e não correspondem a uma interface destinada a utilizadores comuns.

### 5.2. Aquisição de uma cena

Antes de iniciar uma aquisição:

1. pesquisar uma cena com `/api/catalog/search`;
2. confirmar que o campo `id` corresponde a uma das duas cenas piloto autorizadas;
3. utilizar `/api/acquisitions/preview`.

As únicas cenas autorizadas no endpoint são:

- `S2A_T33LUL_20200719T092922_L2A`;
- `S2A_MSIL2A_20220609T090601_R050_T33LUL_20240619T205636`.

O corpo JSON é:

```json
{
  "scene_id": "S2A_T33LUL_20200719T092922_L2A"
}
```

A pré-visualização indica:

- `scene_id`;
- estado;
- se o download é necessário;
- disponibilidade dos ativos locais.

Depois, `POST /api/acquisitions/download` inicia o download em segundo plano para os ativos B02, B03, B04, B08 e SCL.

Consulte `GET /api/acquisitions/{acquisition_id}` para verificar `pending`, `running`, `completed` ou `failed`.

Se todos os ativos já existirem localmente, o sistema pode concluir imediatamente sem descarregar novamente.

### 5.3. Limitações de aquisição

- cenas fora das duas IDs autorizadas devolvem `403`;
- uma cena não presente no catálogo devolve `404`;
- não há progresso percentual;
- não existe upload de ficheiros;
- não existem limites de ficheiro configurados no Swagger;
- falhas dependem da ligação ao fornecedor e da disponibilidade dos ativos.

## 6. Organização e gestão de dados

### 6.1. Organização automática

Os dados são organizados automaticamente pelas rotas e scripts:

- dados brutos: `data/raw/`;
- dados processados: `data/processed/`;
- catálogo: `data/catalog/hub_catalog.sqlite3`;
- composições: `data/composites/`;
- cache de tiles: `data/cache/tiles/`.

O utilizador não possui uma interface para criar categorias, coleções personalizadas ou pastas.

### 6.2. Operações disponíveis

| Operação | Disponível | Controlo |
|---|---:|---|
| Consultar cenas | Sim | Token Bearer quando configurado |
| Pesquisar cenas | Sim | Token Bearer quando configurado; actualiza o SQLite |
| Consultar detalhes | Sim | Token Bearer quando configurado |
| Adicionar dados por pesquisa | Sim | Token Bearer quando configurado; actualiza o SQLite |
| Iniciar aquisição piloto | Sim | Token Bearer quando configurado; restrita a duas IDs |
| Criar composição | Sim | Token Bearer quando configurado; requer cenas descarregadas |
| Consultar estado | Sim | Sem token; endpoint de disponibilidade |
| Editar metadados | Não | Não existe endpoint |
| Eliminar cenas | Não | Não existe endpoint |
| Eliminar aquisição | Não | Não existe endpoint |
| Eliminar composição | Não | Não existe endpoint |
| Gerir utilizadores | Não | Não há gestão de contas ou papéis |

### 6.3. Duplicações

O catálogo SQLite usa o campo `id` da cena como chave primária. Uma cena consultada novamente é atualizada (`upsert`) em vez de duplicada.

Não existe uma ferramenta visual para resolver duplicações manualmente.

### 6.4. Histórico

Aquisições e composições possuem timestamps e estado. Não existe histórico visual de alterações de metadados nem auditoria de utilizadores.

## 7. Visualização e exploração

### 7.1. Interface cartográfica

O GeoData não possui mapa Leaflet, MapLibre, controlo de camadas ou painel cartográfico. Não existem zoom interactivo, basemap, escala gráfica ou caixa de seleção geográfica no navegador.

A visualização é realizada através de endpoints que devolvem:

- PNG por tile XYZ;
- PNG de pré-visualização;
- GeoTIFF por banda;
- metadados JSON;
- composições raster.

### 7.2. Consultar cenas locais

Use:

- `GET /api/imagery/scenes`;
- `GET /api/imagery/scenes/{scene_id}`;
- `GET /api/imagery/scenes/{scene_id}/assets`;
- `GET /api/imagery/scenes/{scene_id}/metadata`;

Os ativos locais são considerados disponíveis apenas quando o ficheiro existe no caminho indicado.

### 7.3. Consultar uma banda

Use `GET /api/imagery/scenes/{scene_id}/bands/{band}`.

Bandas permitidas pelos dados locais incluem B02, B03, B04, B08 e SCL, conforme a cena. A resposta é um GeoTIFF.

Não é necessário regravar a banda para a consultar.

### 7.4. Consultar pré-visualização

Use `GET /api/imagery/scenes/{scene_id}/preview`.

Esta operação devolve PNG apenas se existir `preview.png` no diretório local da cena.

### 7.5. Tiles RGB

Use:

```text
/api/tiles/{scene_id}/rgb/{z}/{x}/{y}.png
```

Parâmetros opcionais:

| Parâmetro | Intervalo | Predefinição |
|---|---:|---:|
| `contrast` | 50–200 | 100 |
| `brightness` | -25–25 | 0 |
| `gamma` | 50–200 | 100 |

As bandas B04, B03 e B02 são representadas como vermelho, verde e azul. Os parâmetros alteram apenas a visualização e não modificam o GeoTIFF original.

### 7.6. Tiles por banda

Use:

```text
/api/tiles/{scene_id}/{band}/{z}/{x}/{y}.png
```

Bandas aceites: `B02`, `B03`, `B04`, `B08` e `SCL`.

- os tiles espectrais são apresentados em escala de cinzento;
- SCL usa cores categorizadas;
- as coordenadas `z/x/y` devem estar dentro da cobertura da cena;
- os tiles fora da cobertura podem ser transparentes.

### 7.7. Criar composição

Use `POST /api/imagery/composites`.

Corpo JSON:

```json
{
  "scene_ids": [
    "earth-search:S2A_T33LTK_20260829T092751_L2A"
  ],
  "start": null,
  "end": null,
  "name": null
}
```

O máximo é 12 cenas e todas devem estar no catálogo local. Apenas cenas descarregadas com B02, B03, B04 e SCL podem ser processadas.

O estado deve ser consultado em `GET /api/imagery/composites/{composite_id}`.

Uma composição RGB preenche pixels limpos em sequência pelas cenas, portanto pode misturar observações de datas diferentes e não representa uma aquisição única.

### 7.8. Tile de composição ou imagem preparada

Use:

```text
/api/tiles/{image_id}/{z}/{x}/{y}.png
```

O `image_id` pode corresponder a uma cena ou ao ID de uma composição concluída.

## 8. Exportação e partilha

### 8.1. Exportação disponível

A API permite descarregar:

- GeoTIFFs individuais por `/api/imagery/scenes/{scene_id}/bands/{band}`;
- imagens PNG de pré-visualização;
- tiles PNG gerados pelas rotas `/api/tiles/...`.

Não existe um botão ou endpoint para exportar toda a tabela do catálogo, criar ZIP, converter formatos ou exportar GeoJSON.

### 8.2. Respostas JSON

JSON devolvido por pesquisa ou consulta pode ser copiado ou guardado manualmente a partir do Swagger ou de um cliente HTTP. Não existe uma opção de exportação CSV associada aos endpoints.

### 8.3. Partilha

Não existe uma funcionalidade de partilha de dados, emissão de links persistentes ou publicação de uma seleção.

Um administrador pode partilhar diretamente ficheiros disponíveis em `data/`, respeitando licenças e proveniência dos dados. Esta operação ocorre fora da aplicação.

## 9. Procedimentos práticos

### 9.1. Consultar dados disponíveis

**Objetivo:** listar cenas já guardadas no catálogo local.

**Pré-requisitos:** API em execução e catálogo SQLite existente.

**Passos:**

1. abra `http://localhost:8000/docs`;
2. abra `GET /api/catalog/datasets`;
3. seleccione **Try it out**;
4. indique `limit`;
5. execute.

**Resultado esperado:** JSON com `count` e uma lista `datasets`, ordenada por data mais recente.

**Limitação:** não existe pesquisa por texto ou por categoria neste endpoint.

### 9.2. Pesquisar cenas recentes

**Objetivo:** obter cenas Sentinel-2 para um período.

**Pré-requisitos:** ligação ao Element84 Earth Search.

**Passos:**

1. abra `/api/catalog/search`;
2. introduza `start` e `end` válidas;
3. defina `cloud_max`;
4. defina `limit`;
5. execute.

**Resultado esperado:** resposta `200` com `count`, `source` e `scenes`.

**Limitações:** datas futuras são rejeitadas; o fornecedor pode estar indisponível.

### 9.3. Consultar detalhes de uma cena

**Objetivo:** interpretar os metadados de uma cena.

**Passos:**

1. obtenha o campo `id` da resposta de pesquisa;
2. abra `/api/catalog/datasets/{dataset_id}`;
3. introduza o ID completo;
4. execute.

**Resultado esperado:** resposta com `dataset`.

**Limitação:** um ID desconhecido devolve `404`.

### 9.4. Verificar uma aquisição piloto

**Objetivo:** confirmar se uma cena autorizada está disponível localmente.

**Pré-requisitos:** a cena está no catálogo.

**Passos:**

1. abra `POST /api/acquisitions/preview`;
2. introduza uma das duas IDs autorizadas;
3. execute.

**Resultado esperado:** estado `preview`, `download_required` e disponibilidade dos ativos.

**Limitações:** IDs não autorizadas são rejeitadas com `403`.

### 9.5. Consultar uma banda ou pré-visualização

**Objetivo:** confirmar ou descarregar um ativo local.

**Passos:**

1. abra `/api/imagery/scenes/{scene_id}/assets`;
2. identifique os ativos com `local_available=true`;
3. abra o endpoint da banda ou pré-visualização;
4. execute.

**Resultado esperado:** GeoTIFF ou PNG.

**Limitação:** ficheiros ausentes devolvem `404`.

### 9.6. Interpretar um tile

**Objetivo:** visualizar uma área por coordenadas XYZ.

**Passos:**

1. confirme a cena e a banda disponível;
2. obtenha os valores `z`, `x` e `y` apropriados;
3. abra o endpoint `/api/tiles/{scene_id}/{band}/{z}/{x}/{y}.png`;
4. execute.

**Resultado esperado:** uma imagem PNG 256 × 256.

**Limitação:** o Swagger não oferece um mapa para obter ou selecionar os índices `z/x/y`.

## 10. Interpretação e qualidade dos dados

### 10.1. Origem

Cada cena deve indicar o fornecedor, a coleção e o identificador original. A aplicação suporta actualmente Element84 Earth Search como fonte implementada. O Earth Engine aparece como opção desactivada.

### 10.2. Dados originais e processados

- dados originais permanecem em `data/raw/`;
- dados processados estão em `data/processed/`;
- dados auxiliares podem existir em `data/geourban/`, `data/pilot/` e `data/phase2/`;
- rasters apresentados nos tiles não são substituídos pela representação visual.

### 10.3. Metadados

Metadados importantes incluem:

- data e hora;
- cobertura de nuvens;
- resolução;
- CRS;
- envelope geográfico;
- licença;
- caminho local;
- ativos disponíveis;
- hash SHA-256;
- estado da aquisição.

### 10.4. Qualidade e limitações

- a série Sentinel-2 documentada cobre uma amostra central de Luanda, não toda a província;
- limites ADM1 são de 2021;
- limites ADM2 são históricos de 2006;
- dados OSM dependem da manutenção comunitária;
- uma composição pode misturar datas;
- cobertura de nuvens é calculada pelo fornecedor ou pelos dados processados;
- dados locais podem estar desatualizados ou incompletos;
- não existe validação visual obrigatória de todos os ficheiros antes do catálogo.

### 10.5. Integridade

Aquisições podem guardar hashes SHA-256 no manifesto e no estado da aquisição. Confirme o estado `completed` e o campo `sha256` antes de considerar uma aquisição concluída.

## 11. Problemas comuns

### Pesquisa sem resultados

**Sintoma:** `count` é `0`.

**Possíveis causas:** período curto, nuvens demasiado baixas, área geográfica incorrecta ou ausência de cenas no fornecedor.

**Solução:** ampliar o período, aumentar `cloud_max`, verificar `bbox` e repetir.

### Código 422 em pesquisa

**Sintoma:** resposta de validação.

**Causa:** data inicial posterior à final, datas futuras ou bbox mal formatado.

**Solução:** verificar datas e utilizar exactamente quatro coordenadas separadas por vírgulas.

### Código 403 na aquisição

**Sintoma:** aquisição recusada.

**Causa:** ID não pertence às duas cenas piloto autorizadas.

**Solução:** utilizar uma das IDs autorizadas ou solicitar alteração funcional ao administrador.

### Código 404 em banda ou pré-visualização

**Sintoma:** ativo local não encontrado.

**Causa:** aquisição não concluída, ficheiro removido ou caminho incorreto.

**Solução:** consultar o estado de aquisição e repetir o download, se autorizado.

### Código 502 em pesquisa

**Sintoma:** Earth Search indisponível.

**Causa:** falha de Internet, DNS ou fornecedor.

**Solução:** verificar ligação e tentar novamente; contactar o administrador se persistir.

### Código 503 em tiles

**Sintoma:** tile não disponível.

**Causa:** metadados radiométricos ausentes, raster não preparado ou `rio-tiler` indisponível.

**Solução:** verificar se a banda existe localmente e se foi instalada a stack geoespacial.

### Código 500 ou estado `failed`

**Sintoma:** processamento falha.

**Causa:** ativos em falta, CRS incompatível, disco cheio ou erro interno.

**Solução:** consultar o campo `error`, verificar espaço em disco e logs da API.

**Contactar o administrador quando:** persistirem erros 500/503, houver suspeita de corrupção de ficheiros ou forem necessárias novas cenas, formatos ou permissões.

### Falta de mapa visual

**Sintoma:** a API não mostra um mapa.

**Causa:** não existe frontend cartográfico implementado.

**Solução:** utilizar o Swagger para chamar a API e ferramentas externas como QGIS para abrir GeoTIFF, GeoJSON e GeoPackage.

## 12. Glossário

| Termo | Definição |
|---|---|
| Dataset | Conjunto de dados ou cena identificada no catálogo |
| Metadados | Informações sobre origem, data, resolução, CRS, licença e localização |
| Ingestão | Entrada de dados numa estrutura persistente |
| Aquisição | Download controlado de ativos remotos |
| Persistência | Conservação de dados em ficheiros ou base de dados |
| API | Interface HTTP usada para consultar e processar dados |
| SQLite | Base de dados local usada pelo catálogo atual |
| PostGIS | Extensão geoespacial preparada no Docker, não utilizada como catálogo activo |
| Raster | Dados organizados em grelha de pixels |
| Vetor | Dados representados por pontos, linhas ou polígonos |
| GeoTIFF | Formato raster georreferenciado |
| COG | GeoTIFF em formato otimizado para acesso por blocos |
| SCL | Camada Sentinel-2 de classificação de solo, nuvens e sombra |
| B02/B03/B04/B08 | Bandas azul, verde, vermelho e infravermelho próximo |
| STAC | Padrão para descoberta de dados geoespaciais |
| Bbox | Quatro limites geográficos: oeste, sul, leste e norte |
| CRS | Sistema de referência de coordenadas |
| EPSG | Identificador de um sistema de referência, por exemplo EPSG:32733 |
| Tile XYZ | Pequena imagem raster identificada por zoom, linha X e coluna Y |
| Composição | Resultado que combina várias cenas num único raster |
| Proveniência | Registo da origem e transformação dos dados |
| SHA-256 | Impressão digital usada para verificar integridade |

## 13. Limitações e validação

### Limitações comprovadas

- não existe login;
- não existe login de utilizador nem provedor OIDC;
- o token Bearer da API é uma credencial entre serviços, sem identidade ou papéis de utilizador;
- não existe frontend gráfico próprio;
- não existe mapa interactivo;
- não existe gestão visual de utilizadores;
- não existe edição ou eliminação de metadados;
- não existe importação genérica de ficheiros;
- não existe exportação completa de catálogo;
- não existe histórico visual de alterações;
- os downloads são restritos a duas cenas;
- PostgreSQL/PostGIS não substitui o catálogo SQLite no código atual.

### Validação realizada

Foram confirmados em execução:

- API disponível em `http://127.0.0.1:8010`;
- `/health` respondeu `{"status":"ok"}`;
- `/api/providers` respondeu com Element84 Earth Search ativo;
- pesquisa real pela interface HTTP respondeu `200`;
- consulta de detalhe existente respondeu `200`;
- consulta de detalhe inexistente respondeu `404`;
- intervalo de datas inválido respondeu `422`;
- cena não autorizada respondeu `403`;
- documentação Swagger ficou disponível em `/docs`;
- foram guardadas capturas reais da Swagger UI e da resposta de provedores em `docs/images/`.

### Capturas disponíveis

- [Swagger UI](./images/swagger-api.png);
- [Resposta de provedores](./images/providers-api.png).
