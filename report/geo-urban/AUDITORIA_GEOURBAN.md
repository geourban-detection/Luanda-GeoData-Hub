# Auditoria técnica e científica do Luanda GeoData Hub

**Data:** 27 de novembro de 2026
**Repositório principal:** `C:\Users\Pedro Tchandjangombe\Repositories\Luanda-GeoData-Hub`
**Repositório de referência:** `C:\Users\Pedro Tchandjangombe\Repositories\Luanda_SatView`

## 1. Resumo executivo

O projecto contém dados reais, legíveis e coerentes em vários formatos, mas não constitui ainda uma base integralmente pronta para investigação urbana científica. Os 12 rasters Sentinel-2 de 2015–2026, o DEM, WorldCover e os vetores OSM são tecnicamente abertos e muitos possuem hashes registados que correspondem aos ficheiros locais.

As principais limitações são:

- a cobertura Sentinel-2 é uma amostra central de 0,25° × 0,25°, não toda Luanda;
- existe apenas uma aquisição por ano entre 2015 e 2026;
- as datas variam entre maio e setembro, pelo que a série não controla completamente sazonalidade;
- o Hub não possui ainda um catálogo PostGIS operacional;
- o Docker/PostGIS não foi testado porque o daemon Docker não está disponível neste ambiente;
- a composição multitemporal não preserva a proveniência temporal por pixel nem valida ponta a ponta a geração real;
- não existe Landsat, Sentinel-1, CHIRPS, GHSL, Microsoft footprints, Dynamic World ou dados oficiais localizados de drenagem confirmados;
- os vetores OSM são comunitários e podem estar incompletos ou desactualizados.

**Decisão:** **Não pronto: necessita de melhorias estruturais ou de aquisição de dados.** Existe uma base preliminar útil para preparação e exploração, mas ainda não há evidência suficiente para iniciar sem reservas uma análise científica robusta de expansão urbana.

## 2. Estado da arquitectura

### Implementado e verificado

- FastAPI inicializa e inclui endpoints de saúde, catálogo, fornecedores, aquisições, imagens e tiles.
- Earth Search pode ser consultado ao vivo. Uma consulta controlada em agosto de 2026 devolveu cinco cenas.
- O catálogo local SQLite contém cenas, aquisições e composições em tabelas separadas.
- Existem scripts de aquisição, processamento raster, limites administrativos e OSM.
- A máscara anual Sentinel-2 usa as classes SCL 4, 5 e 6 e reprojecta SCL de 20 m para a grelha espectral de 10 m.
- Os vetores processados não possuem geometrias inválidas, vazias ou duplicadas.
- A suite do Hub executou seis testes; todos passaram.
- Docker Compose é configurável, mas o daemon Docker não está ativo neste ambiente.

### Parcial ou incompleto

- PostgreSQL/PostGIS está configurado no Compose, mas o código principal continua a usar SQLite.
- Não existe implementação SQLAlchemy/PostGIS para o catálogo central.
- A aquisição Hub descarrega bandas de cena, mas não foi executada ponta a ponta nesta auditoria.
- Os tiles não têm teste integrado no Hub.
- A geração de um tile para cena individual usa apenas B04 como imagem em tons cinzentos replicada para RGB; não entrega RGB verdadeiro.
- Não foi verificada a geração real de COG dos produtos processados.
- Os tiles existentes não fazem recorte ao polígono Taki.
- Earth Engine não está implementado como dependência; apenas é declarado opcional.
- Copernicus, Digital Earth Africa e OpenAerialMap não possuem integração equivalente no Hub atual.

## 3. Inventário dos dados

O armazenamento `data/` contém aproximadamente 1,20 GiB:

- `data/raw`: 745.165.909 bytes (0,694 GiB), 47 ficheiros;
- `data/processed`: 543.082.821 bytes (0,506 GiB), 22 ficheiros;
- `data/catalog`: 40.960 bytes.

| Estado | Dataset | Tipo | Fonte/licença | Caminho real | Cobertura/período | Resolução/CRS/formato |
|---|---|---|---|---|---|---|
| APROVADO COM RESTRIÇÕES | Sentinel-2 L2A 2015 | Raster multibanda + SCL | Copernicus/Microsoft PC; licença Copernicus Sentinel | `data/raw/satellite/sentinel-2/2015/...` | Amostra central, 05-08-2015 | 10 m B02/B03/B04/B08; SCL 20 m; EPSG:32733; GeoTIFF |
| APROVADO COM RESTRIÇÕES | Sentinel-2 L2A 2016 | Igual | Igual | `data/raw/satellite/sentinel-2/2016/` | Amostra central, 09-08-2016 | 10 m/20 m; EPSG:32733 |
| APROVADO COM RESTRIÇÕES | Sentinel-2 L2A 2017 | Igual | Igual | `data/raw/satellite/sentinel-2/2017/` | Amostra central, 19-08-2017 | 10 m/20 m; EPSG:32733 |
| APROVADO COM RESTRIÇÕES | Sentinel-2 L2A 2018 | Igual | Igual | `data/raw/satellite/sentinel-2/2018/` | Amostra central, 05-06-2018 | 10 m/20 m; EPSG:32733 |
| APROVADO COM RESTRIÇÕES | Sentinel-2 L2A 2019 | Igual | Igual | `data/raw/satellite/sentinel-2/2019/` | Amostra central, 25-07-2019 | 10 m/20 m; EPSG:32733 |
| APROVADO COM RESTRIÇÕES | Sentinel-2 L2A 2020 | Igual | Igual | `data/raw/satellite/sentinel-2/2020/` | Amostra central, 19-07-2020 | 10 m/20 m; EPSG:32733 |
| APROVADO COM RESTRIÇÕES | Sentinel-2 L2A 2021 | Igual | Igual | `data/raw/satellite/sentinel-2/2021/` | Amostra central, 25-05-2021 | 10 m/20 m; EPSG:32733 |
| APROVADO COM RESTRIÇÕES | Sentinel-2 L2A 2022 | Igual | Igual | `data/raw/satellite/sentinel-2/2022/` | Amostra central, 04-06-2022 | 10 m/20 m; EPSG:32733 |
| APROVADO COM RESTRIÇÕES | Sentinel-2 L2A 2023 | Igual | Igual | `data/raw/satellite/sentinel-2/2023/` | Amostra central, 07-09-2023 | 10 m/20 m; EPSG:32733 |
| APROVADO COM RESTRIÇÕES | Sentinel-2 L2A 2024 | Igual | Igual | `data/raw/satellite/sentinel-2/2024/` | Amostra central, 02-08-2024 | 10 m/20 m; EPSG:32733 |
| APROVADO COM RESTRIÇÕES | Sentinel-2 L2A 2025 | Igual | Igual | `data/raw/satellite/sentinel-2/2025/` | Amostra central, 29-05-2025 | 10 m/20 m; EPSG:32733 |
| APROVADO COM RESTRIÇÕES | Sentinel-2 L2A 2026 | Igual | Igual | `data/raw/satellite/sentinel-2/2026/` | Amostra central, 22-08-2026 | 10 m/20 m; EPSG:32733 |
| APROVADO COM RESTRIÇÕES | Sentinel-2 mascarados | Raster derivado | Processamento próprio com SCL 4/5/6 | `data/processed/satellite/sentinel-2/<ano>/` | Mesmo recorte central | 4 bandas, 2764×2778, 10 m, EPSG:32733 |
| APROVADO COM RESTRIÇÕES | ESA WorldCover 2021 | Raster bruto/derivado | ESA; licença identificada no relatório | `data/raw/satellite/ESA_WorldCover_*.tif`; `data/processed/satellite/esa-worldcover-2021.tif` | Província Luanda e tiles adjacentes | 10 m, EPSG:4326, uint8, 19651×20356 no derivado |
| APROVADO COM RESTRIÇÕES | Copernicus DEM GLO-30 | Raster bruto/derivado | Copernicus/Planetary Computer | `data/raw/terrain/copernicus-dem/*.tif`; `data/processed/terrain/copernicus-dem/luanda-copernicus-dem-glo30.tif` | Tiles S09/E013 e S10/E012; recorte provincial processado | 30 m bruto, EPSG:4326, float32 |
| APROVADO COM RESTRIÇÕES | Edifícios OSM | Vetorial | Geofabrik/OpenStreetMap, ODbL | `data/processed/buildings/osm/luanda-buildings.gpkg` | 89.220 elementos, EPSG:4326 | GPKG, geometrias válidas |
| APROVADO COM RESTRIÇÕES | Estradas OSM | Vetorial | Geofabrik/OpenStreetMap, ODbL | `data/processed/administrative/infrastructure/luanda-roads.gpkg` | 108.012 elementos | GPKG, EPSG:4326, geometrias válidas |
| APROVADO COM RESTRIÇÕES | Linhas de água OSM | Vetorial | Geofabrik/OpenStreetMap, ODbL | `data/processed/hydrography/osm/luanda-waterways.gpkg` | 1.454 elementos | GPKG, EPSG:4326, geometrias válidas |
| APROVADO COM RESTRIÇÕES | Amenidades OSM | Vetorial | Geofabrik/OpenStreetMap, ODbL | `data/processed/administrative/infrastructure/luanda-amenities.gpkg` | 542 elementos | GPKG, EPSG:4326 |
| APROVADO COM RESTRIÇÕES | Limite ADM1 | Vetorial | geoBoundaries; domínio público | `data/processed/administrative/luanda-province-adm1-2021.geojson` | Referência 2021; Luanda/Angola | EPSG:4326, uma geometria válida |
| REPROVADO PARA USO ATUAL | Limite ADM2 | Vetorial histórico | geoBoundaries; domínio público | `data/processed/administrative/luanda-municipalities-adm2-2006.geojson` | Divisão de 2006; cinco polígonos | Não representa a divisão legal atual |
| NÃO VERIFICADO | Drenagem oficial | Vetorial/raster | Não confirmada | Nenhum ficheiro oficial encontrado | — | — |
| NÃO VERIFICADO | Sentinel-1, Landsat, CHIRPS, GHSL, Microsoft buildings, Dynamic World | — | Não confirmados | Nenhum produto localizado | — | — |

Os produtos duplicados ou incompletos não foram eliminados. As duas tiles WorldCover cobrem os blocos adjacentes e foram fundidas no derivado. Os diretórios reservados para GHSL, GPW, WorldPop, Microsoft, Overture, JRC, SRTM e AW3D30 estão vazios ou contêm apenas `.gitkeep`.

## 4. Auditoria das imagens de satélite

### Integridade

Todos os 12 pares espectrais e os 12 pares SCL foram abertos pelo Rasterio. Os rasters espectrais têm 4 bandas, 2764×2778, resolução 10 m e EPSG:32733. Os SCL têm 1 banda, 1382×1390, resolução 20 m e EPSG:32733.

Os 12 pares processados têm a mesma grelha, dimensão, resolução e EPSG que os produtos espectrais. Os limites geográficos são idênticos:

- sul: 9010190 m;
- norte: 9037970 m;
- oeste: 301960 m;
- este: 329600 m.

Todos os hashes SHA-256 dos três tipos por ano — espectral, mascarado e SCL — correspondem aos valores registados em `metadata/sentinel2_timeseries.json`.

Os rasters não devem ser apresentados como COG confirmados. Não foi encontrada conversão COG no código de processamento. O campo GTiff, a ausência de validação COG sistemática e a indicação de blocks não confirmam um layout Cloud Optimized.

### Qualidade técnica e visual

A camada SCL contém classes de 2 a 10 nas amostras. Os produtos anuais registram entre 79,63% e 99,62% de pixels claros no AOI. Os anos de melhor qualidade são 2022, 2024, 2025 e 2026; 2015 é o mais baixo.

Uma pré-visualização composta de 2015, 2023 e 2026 mostrou:

- 2015 com elevada cobertura de nuvens visíveis;
- 2023 com nuvens e sombras visíveis em várias áreas;
- 2026 com cobertura visualmente limpa e maior utilidade para inspeção;
- diferenças expressivas de cor e contraste, atribuíveis tanto à composição quanto às condições atmosféricas e sazonais.

2023 não tem 39,4% de nuvens localmente; o valor catalogado é de 39,398304%. A fração local válida segundo SCL é 92,89%, uma medida mais relevante para o AOI. O produto pode ter nuvens fora ou dentro da máscara, mas a máscara local foi aplicada pelo script.

## 5. Qualidade e adequação científica

| Aplicação | Classificação | Justificação |
|---|---|---|
| Exploração visual | Adequado com restrições | Três bandas mascaradas permitem inspeção em 10 m, mas o AOI é limitado e não cobre toda Luanda |
| Cobertura e ocupação do solo | Adequado com restrições | É possível comparar padrões amplos; WorldCover 2021 é estático e não anual |
| Detecção de alterações urbanas | Adequado com restrições | Uma imagem por ano pode suportar alterações de grande escala, mas não controla sazonalidade nem aquisições mensais |
| Identificação de edifícios individuais | Insuficiente | 10 m não permite identificar com segurança telhados ou casas individuais |
| Relação com drenagem | Insuficiente | Falta drenagem oficial atual e estruturada; OSM é incompleto como evidência negativa |
| Treino supervisionado de IA | Insuficiente | Existem imagens e WorldCover, mas faltam rótulos temporais, amostras positivas/negativas e conjunto treino/validação/teste |
| Monitorização multitemporal robusta | Insuficiente | Datas espalhadas por maio–setembro e uma observação por ano não formam série comparável suficiente |

## 6. Cobertura geográfica e temporal

Os anos reais são 2015–2026, com uma cena por ano:

- 2015: 05-08
- 2016: 09-08
- 2017: 19-08
- 2018: 05-06
- 2019: 25-07
- 2020: 19-07
- 2021: 25-05
- 2022: 04-06
- 2023: 07-09
- 2024: 02-08
- 2025: 29-05
- 2026: 22-08

As datas não são comparáveis quanto à época do ano: variam entre o final da estação seca e o início de setembro. Podem existir diferenças radiométricas e de vegetação que produzem falsos sinais urbanos. 2021 e 2025 foram adquiridas em maio, 2018 e 2022 em junho, 2023 em setembro.

A área espacial é um recorte central de 0,25° × 0,25° dentro de Luanda, não a província inteira.

## 7. Dados vectoriais e de apoio

Os vetores processados estão em EPSG:4326, sem geometrias inválidas, vazias ou duplicadas. Os números de elementos são:

- 89.220 edifícios;
- 108.012 estradas;
- 1.454 linhas de água;
- 542 amenidades.

As geometrias possuem cobertura espacial e limites válidos, mas a actualidade não foi confirmada. O PBF foi descarregado em 27-11-2026, mas o conteúdo pode refletir a edição mais recente naquele momento e não uma inspeção oficial.

Os limites ADM1 são de 2021 e os ADM2 de 2006. Ambos possuem limitações conhecidas e não devem representar a divisão administrativa oficial atual. Não foram encontrados dados oficiais de valas ou drenagem localizadas.

## 8. Aquisição e fornecedores

O fornecedor Earth Search é funcional no código e uma consulta live confirmou resultados. A integração pode pesquisar área, período, nuvens e ativos.

Não foi confirmado:

- que Copernicus Data Space devolve cenas utilizáveis no Hub;
- que Digital Earth Africa está configurado com uma coleção adequada;
- que OpenAerialMap tem pesquisa operacional no Hub;
- que o endpoint de aquisição descarrega um conjunto completo sem falhas;
- que os tiles Hub podem consumir todos os formatos exigidos;
- persistência PostGIS.

Microsoft Planetary Computer foi usado pelos scripts históricos para adquirir Sentinel-2 e os ficheiros existentes estão confirmados. Não depende do Google Earth Engine.

## 9. Integração do SatView

| Funcionalidade | SatView | Hub | Estado |
|---|---|---|---|
| Pesquisa Earth Search | Implementada | Implementada | Parcialmente validada; live Earth Search confirmado, aquisição endpoint não |
| Fornecedores múltiplos | Earth Search, Copernicus, DE África, OAM e GEE opcional | Apenas Earth Search declarado como ativo | Hub incompleto |
| Aquisição de cenas | Leitura por range dos COG remotos | Endpoint de download em segundo plano | Não validado ponta a ponta |
| SCL | Implementada na visualização e composição | Implementada em script/anual e composição | Implementação anual validada por ficheiros |
| Recorte | AOI Taki | AOI central Luanda | Dois recortes diferentes; não unificados |
| Composição multitemporal | Até 12 cenas com máscaras | Função RGB com reprojeção e 12 cenas máximas no modelo | Unitariamente testada; sem prova ponta a ponta |
| Tiles | COG remoto e cache | Raster local e cache de PNG | Sem teste de tile no Hub |
| Cache | RAM e disco com TTL | Apenas disco sem TTL definido | Hub parcial |
| Catálogo | SQLite de cenas | SQLite de cenas, aquisições e composições | Centralização PostGIS ausente |

## 10. Resultados dos testes

### Comandos executados

- `python -m pytest -q`: 6 testes aprovados.
- `python -m ruff check app tests`: todos os verificadores passaram.
- `docker compose config --quiet`: configuração válida.
- `docker compose ps --format json`: não executável porque Docker Desktop/Linux engine não estava disponível.
- Consulta live Earth Search: 5 cenas recebidas em agosto de 2026.
- Validação Rasterio/GeoPandas: todos os rasters principais abriram; vetores processados passaram em validade, vazio e duplicado.

### Resultados

- 36 hashes Sentinel registados foram comparados localmente: todos os valores disponíveis coincidiram.
- Nenhum dos vetores processados apresentou geometrias inválidas ou vazias.
- Não foi testado um download real do novo endpoint de aquisição.
- Não foi testada uma composição multitemporal ponta a ponta com cenas descarregadas.
- Não foi testada a geração ou consulta de tiles no endpoint Hub.
- Não foi testado o PostgreSQL/PostGIS.

## 11. Problemas identificados

### Crítico

- A base temporal não é adequada para detecção urbana científica robusta: uma cena por ano, meses variáveis e cobertura limitada.
- Falta a proveniência temporal por pixel em composições; o campo atual indica apenas as cenas usadas, não a origem de cada pixel.
- Não existe conjunto de dados supervisionado para treino ou validação de IA.

### Alto

- Códigos usam duas áreas geográficas diferentes: amostra central e Taki.
- A centralização PostGIS não foi implementada; o catálogo continua SQLite.
- PostGIS/Docker não foi validado operacionalmente.
- Cenas mascaradas não são COG confirmados.
- O tile de cena individual não utiliza RGB real.
- Dados atuais de drenagem e limites administrativos oficiais não foram confirmados.
- OSM pode omitir valas, edifícios e estradas sem representar ausência física.

### Médio

- Cache de tiles não possui TTL ou invalidação por origem.
- Cobertura de nuvens local não é produzida para cada composício no novo módulo; depende dos metadados externos.
- O relatório visual não substitui inspeções radiométricas ou atmosféricas completas.

### Baixo

- A documentação contém referências antigas que podem não refletir todos os componentes integrados.
- O diretório de catálogos pode ficar desatualizado se forem usados dois formatos de catálogo.

## 12. Plano de correcção

1. Consolidar uma única AOI oficial e documentada para todo o projeto.
2. Adquirir várias cenas por ano, preferencialmente por datas comparáveis.
3. Estender a cobertura além da amostra central.
4. Preservar um mapa de proveniência temporal por pixel em cada composição.
5. Implementar catálogo PostGIS com metadados, estados e relações de proveniência.
6. Validar Docker/PostGIS e persistência após reinício.
7. Gerar COG confirmados e testar tiles ponta a ponta.
8. Executar download real controlado de uma cena e produzir a composição correspondente.
9. Integrar pelo menos Copernicus ou outro fornecedor independente além de Earth Search.
10. Obter limites administrativos oficiais atualizados e dados oficiais de drenagem.
11. Adicionar rótulos, amostras positivas/negativas e conjuntos temporais de validação.

## 13. Decisão final

**Não pronto: necessita de melhorias estruturais ou de aquisição de dados.**

O Hub possui ficheiros reais, hashes consistentes, vetores válidos e uma série Sentinel-2 mínima. Isso permite exploração visual e desenvolvimento inicial. Porém, para a investigação GeoUrban:

- uma cena por ano não oferece uma série temporal robusta;
- a área central não representa toda Luanda;
- as datas não são comparáveis sazonalmente;
- a proveniência de pixel das composições não está registada;
- a drenagem oficial e os rótulos de treino estão ausentes;
- PostGIS e Docker não foram validados;
- a preparação de COG e tiles não foi exercitada ponta a ponta.

Portanto, não devem ser produzidas conclusões científicas sobre expansão urbana, novas construções ou alterações reais até serem corrigidos os bloqueios acima.

## 14. Questões que necessitam de validação externa

- Disponibilidade e credenciais dos fornecedores Copernicus, Digital Earth Africa e OpenAerialMap.
- Licenças detalhadas de todos os ativos do SatView e dos produtos derivados.
- Limites administrativos oficiais de Angola a partir de 2024.
- Dados oficiais e atualizados de drenagem, valas e canais em Luanda.
- Precisa-se confirmar por inspeção especializada se a seleção anual representa condições sazonais adequadas.
- Precisa-se avaliar a qualidade visual completa de todos os anos, não apenas das pré-visualizações 2015/2023/2026.
- Precisa-se de validação no terreno para confirmar qualquer deteção de construção ou alteração.
