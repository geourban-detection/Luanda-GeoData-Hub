# Relatório dos projetos Luanda GeoData Hub e Luanda SatView

**Data da análise:** 27 de novembro de 2026  
**Projetos analisados:**

- `Luanda-GeoData-Hub` — `C:\Users\Pedro Tchandjangombe\Repositories\Luanda-GeoData-Hub`
- `Luanda_SatView` — `C:\Users\Pedro Tchandjangombe\Repositories\Luanda_SatView`

## 1. Resumo executivo

Os projetos tratam de partes complementares de uma solução geoespacial para Luanda. O **Luanda GeoData Hub** organiza conjuntos de dados e disponibiliza scripts de aquisição e processamento, mas a API atualmente expõe apenas um endpoint de saúde. O **Luanda SatView** já implementa uma aplicação web funcional para pesquisar e visualizar imagens sobre uma área-piloto em Viana.

O SatView está mais avançado como produto utilizável. O Hub tem uma base valiosa de dados e processamento que pode evoluir para um serviço comum de catálogo e dados para o visualizador. Os testes existentes passaram nos dois projetos. A análise foi feita sobre documentação e código local; não incluiu uma validação ao vivo dos serviços externos de imagens.

## 2. Luanda GeoData Hub

### Objetivo e tecnologias

Plataforma em Python para adquirir, organizar, processar e disponibilizar dados geoespaciais de Luanda. A configuração define FastAPI/Uvicorn, Pydantic, bibliotecas geoespaciais (GeoPandas, Rasterio, GDAL, Shapely e PyProj), PostgreSQL/PostGIS e Docker Compose. O intervalo declarado de Python é `>=3.11,<3.15`.

### Estado observado

- A API é inicializada em `app/main.py` e inclui somente `GET /health`, que devolve `{"status":"ok"}`.
- Existe um modelo Pydantic para metadados de conjuntos de dados em `app/catalog/models.py`.
- Os scripts em `scripts/` cobrem descoberta de catálogos, aquisição de dados e processamento de raster, limites e dados OpenStreetMap.
- A documentação e os inventários registam dados administrativos, OSM, Copernicus DEM, ESA WorldCover e uma série Sentinel-2.
- O Docker Compose configura a API e um serviço PostGIS com volume persistente.

### Dados e resultados registados

Segundo o inventário e o relatório de aquisição do projeto:

- Foram selecionadas 12 aquisições Sentinel-2 L2A, uma por ano entre 2015 e 2026, cobrindo integralmente a área de amostra central de Luanda.
- A percentagem de pixels localmente claros indicada varia entre **79,63% e 99,63%**.
- A série inclui bandas B02/B03/B04/B08 a 10 m e a camada SCL na resolução nativa de 20 m.
- O conjunto adquirido ocupa aproximadamente **1,20 GiB**, segundo a documentação.
- Foram processados dados de limites, edifícios, estradas, cursos de água, amenidades, elevação e cobertura do solo.

### Limitações e próximos passos

- A API ainda não disponibiliza endpoints de catálogo, pesquisa, ingestão ou acesso aos resultados processados; a implementação funcional atual limita-se ao endpoint de saúde.
- A série Sentinel-2 documentada cobre uma amostra central, não toda a província.
- Os limites administrativos usados têm referências de 2021 (ADM1) e 2006 (ADM2), e a própria documentação alerta que não devem ser tratados como divisão municipal oficial atual.
- A cobertura OSM é comunitária e não equivale a um inventário oficial e completo.
- Recomenda-se priorizar endpoints de catálogo e metadados, formalizar a proveniência/licença dos dados e adicionar testes para os scripts de aquisição e processamento.
- A configuração PostGIS do Compose usa credenciais predefinidas; antes de qualquer implantação acessível externamente, devem ser substituídas por configuração segura e adequada ao ambiente.

## 3. Luanda SatView

### Objetivo e tecnologias

Aplicação web local para explorar imagens de satélite numa área-piloto aproximada de **0,8 km²** em Viana, na zona da Bacia de Retenção do Taki. O backend usa FastAPI; o frontend usa HTML, CSS, JavaScript e Leaflet. O projeto também usa Rasterio/rio-tiler, Pillow e NumPy para servir tiles e composições.

### Funcionalidades implementadas

- Mapa com Esri World Imagery e opção de cartografia OpenStreetMap.
- Pesquisa por intervalo de datas e limite de cobertura de nuvens.
- Pesquisa de cenas Sentinel-2 e apresentação de cenas disponíveis.
- Tiles de imagens COG, mascaramento baseado na camada SCL e composição multitemporal que pode preencher pixels nublados com observações limpas mais antigas.
- Pesquisa multi-origem documentada para Earth Search, Copernicus, Digital Earth Africa (quando configurado), OpenAerialMap e Earth Engine (com configuração e credenciais).
- Cache de tiles e persistência local de metadados do catálogo em SQLite.
- Endpoints documentados/implementados incluem `/api/health`, `/api/scenes`, `/api/providers`, `/api/catalog/search`, `/tiles/...` e `/api/info`.

### Limitações e cuidados de uso

- A área de estudo é aproximada e não é um limite administrativo oficial; deve ser validada antes de uso em relatórios ou decisões.
- Sentinel-2 tem resolução nativa de 10 m/pixel nas bandas RGB utilizadas e não permite identificar casas ou telhados individuais com fiabilidade.
- A composição pode misturar datas e deixa transparentes pixels sem observação limpa. Não representa uma nova imagem diária nem dados em tempo real.
- O mosaico Esri tem resolução e datas variáveis; os pontos amostrados na documentação não garantem cobertura uniforme de Luanda.
- O uso depende de serviços externos e de ligação à Internet. O conector Earth Engine está presente, mas a documentação informa que não estava configurado/validado para o uso descrito.
- A documentação do README contém uma inconsistência: descreve a composição multitemporal como funcional, mas numa secção de limitações afirma que a versão mostra uma cena por vez e não cria essa composição. Convém atualizar essa secção para refletir o comportamento atual.
- A imagem OpenAerialMap de 2017 identificada na documentação tem licença **CC BY-NC 4.0**; o uso deve respeitar a restrição não comercial e os termos de atribuição aplicáveis.

## 4. Verificação de testes

| Projeto | Comando/escopo executado | Resultado |
|---|---|---|
| Luanda GeoData Hub | `python -m pytest -q` | **1 teste passou**. Foi emitido um aviso de depreciação de integração entre `httpx` e `starlette.testclient`. |
| Luanda SatView | `python -m unittest discover -s backend -t . -p 'test_*.py' -v` | **9 testes passaram**. Cobrem ordenação de cenas, estimativa de cobertura, persistência do catálogo, licenças OAM e geração/recorte de tiles. |

Os testes são unitários e não demonstram, por si só, a disponibilidade atual dos catálogos, dos tiles ou dos serviços externos.

## 5. Relação entre os projetos e recomendação

Os projetos podem formar uma solução complementar: o **GeoData Hub** como camada de aquisição, organização e catálogo dos dados de Luanda; o **SatView** como interface de exploração visual. Como primeiro passo de integração, recomenda-se acordar um formato comum para metadados, identificadores, licenças e cobertura geográfica. Depois, o SatView poderá consumir um catálogo fornecido pelo Hub, evitando duplicar a gestão de dados, sem perder a possibilidade de consultar fontes externas quando apropriado.

## 6. Conclusão

O SatView já oferece uma experiência de visualização com funcionalidades úteis, acompanhadas de limitações de resolução e cobertura que estão parcialmente documentadas. O GeoData Hub contém dados e ferramentas de processamento importantes, mas ainda precisa de transformar esse conteúdo numa API de catálogo para cumprir plenamente o papel de “hub”. A prioridade recomendada é consolidar os metadados e as interfaces entre os projetos, ampliar testes do Hub e corrigir a secção desatualizada do README do SatView.
