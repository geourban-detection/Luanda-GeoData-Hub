# GeoUrban — Fase 2: série multitemporal 2020–2025

**Data:** 28 de novembro de 2026
**Estado:** conclusão técnica da composição piloto, com limitações explicitamente registadas

## 1. Área geográfica

Mantive a AOI consolidada já criada na Fase 1:

- `data/geourban/aoi-central-luanda-pilot.geojson`
- EPSG:4326
- limites: 13.20 / -8.95 / 13.45 / -8.70
- área declarada: 760,45 km²
- geometria válida

A área central foi utilizada para aquisição e comparação. O polígono Taki de 0,8 km² preservado no SatView não foi substituído e não foi usado nesta composição.

## 2. Pesquisa

Foram pesquisados 2020 e 2025 em janelas sazonais de 1 de maio a 30 de setembro.

Resultados por fornecedor:

| Ano | Earth Search | Planetary Computer |
|---|---:|---:|
| 2020 | 20 cenas; 9 elegíveis | 19 cenas; 9 elegíveis |
| 2025 | 26 cenas; 9 elegíveis | 26 cenas; 9 elegíveis |

As cenas elegíveis tinham cobertura geométrica completa da AOI e ativos previstos B02, B03, B04, B08 e SCL.

## 3. Aquisição controlada

Foram escolhidas três cenas por ano:

### 2020

| Cena | Data | Nuvens catálogo | Estado |
|---|---|---:|---|
| `S2A_MSIL2A_20200719T090601_R050_T33LUL_20200816T170838` | 19-07-2020 | 0,017176% | Reutilizada da série já válida |
| `S2B_MSIL2A_20200704T090559_R050_T33LUL_20200919T020121` | 04-07-2020 | 0,639789% | Adquirida |
| `S2A_MSIL2A_20200619T090601_R050_T33LUL_20200823T070215` | 19-06-2020 | 2,256947% | Adquirida; B08 substituído por ativo T33LUL Earth Search |

### 2025

| Cena | Data | Nuvens catálogo | Estado |
|---|---|---:|---|
| `S2B_MSIL2A_20250529T090559_R050_T33LUL_20250529T114058` | 29-05-2025 | 5,974668% | Reutilizada da série já válida |
| `S2C_MSIL2A_20250613T090611_R050_T33LUL_20250613T130016` | 13-06-2025 | 6,798869% | Adquirida; B03 substituído por ativo T33LUL Earth Search |
| `S2C_MSIL2A_20250514T090611_R050_T33LUL_20250514T145716` | 14-05-2025 | 10,534772% | Adquirida |

Todos os 30 ativos espectrais/SCL das seis cenas foram submetidos a leitura integral pelo Rasterio. Nenhum erro de leitura ficou no conjunto final.

## 4. Máscara e alinhamento

Cada cena foi:

- recortada pela AOI;
- reprojetada para EPSG:32733;
- alinhada numa grelha de 2764 × 2778 pixels;
- convertida no pixel size 10 m;
- mascarada com SCL classes 4, 5 e 6.

Para 2020:

| Cena | Fração local clara |
|---|---:|
| 19-07-2020 | 96,67037056717084% |
| 04-07-2020 | 93,15290232642459% |
| 19-06-2020 | 82,62124413549087% |

Para 2025:

| Cena | Fração local clara |
|---|---:|
| 29-05-2025 | 98,2765662393897% |
| 13-06-2025 | 6,350392113348732% |
| 14-05-2025 | 27,9079005083356% |

A cobertura global de nuvens não substituiu a máscara local. As frações acima foram calculadas sobre a grelha da AOI após o recorte e o alinhamento da SCL.

## 5. Composições multitemporais

Foi criada uma composição independente por ano usando mediana por banda.

- 2020: mediana das observações válidas;
- 2025: mediana das observações válidas;
- não houve mistura entre anos;
- pixels fora da AOI ou sem observação válida permanecem zero;
- o RGB usa B04 vermelho, B03 verde e B02 azul.

Produtos 2020:

- `data/phase2/prepared/2020/2020-median-B02-B03-B04-B08.tif`
- `data/phase2/prepared/2020/2020-median-RGB.tif`
- `data/phase2/prepared/2020/2020-valid-mask.tif`
- `data/phase2/prepared/2020/2020-provenance.tif`
- `data/phase2/prepared/2020/2020-observation-date.tif`

Produtos 2025:

- `data/phase2/prepared/2025/2025-median-B02-B03-B04-B08.tif`
- `data/phase2/prepared/2025/2025-median-RGB.tif`
- `data/phase2/prepared/2025/2025-valid-mask.tif`
- `data/phase2/prepared/2025/2025-provenance.tif`
- `data/phase2/prepared/2025/2025-observation-date.tif`

Cada produto B04 mediano foi associado à cena cuja B04 esteve mais próxima do valor mediano nesse pixel. O resultado é uma aproximação de medoid por banda, não uma cor artificialmente normalizada.

## 6. Proveniência por pixel

Cada composição possui:

- raster `provenance`, uint16, com ID inteiro da cena;
- raster `observation-date`, uint32, com data no formato YYYYMMDD;
- tabela de correspondência no relatório:
  - `data/phase2/composites_2020_2025.json`;
- metadados no raster de proveniência.

Esta implementação identifica a cena fonte e a data da observação usada para o valor B04 mediano mais próximo. Não interpreta uma composição completa como uma única aquisição.

## 7. Comparabilidade 2020–2025

Os dois produtos:

- têm EPSG:32733;
- têm 2764 × 2778 pixels;
- têm resolução 10 m;
- têm os mesmos limites geográficos;
- usam a mesma grelha;
- usam máscaras SCL consistentes;
- não foram normalizados radiometricamente.

Frações válidas:

- 2020: 97,44445191128559%;
- 2025: 98,29672671048835%;
- simultaneamente válidos: 96,99244320946365%;
- área comum aproximada: 744,746 km².

Os intervalos entre as cenas também são sazonais próximos dentro de maio–julho. A comparação não é totalmente livre de efeitos atmosféricos e sazonais.

## 8. COG e API

Dois COG RGB foram gerados e validados:

- `data/phase2/cog/2020-median-RGB-cog.tif`
- `data/phase2/cog/2025-median-RGB-cog.tif`

Ambos passaram em `rio-cogeo`.

Pré-visualizações:

- `data/phase2/previews/2020-median-RGB.png`
- `data/phase2/previews/2025-median-RGB.png`

Tiles HTTP no centro da AOI:

- 2020: 200, 5431 bytes;
- 2025: 200, 543 bytes.

Os tiles são gerados a partir dos COG RGB completos, não de uma única banda replicada.

## 9. PostgreSQL/PostGIS

O Docker ficou disponível.

Foi realizado um teste isolado:

- imagem `postgis/postgis:17-3.5`;
- porta temporária 55432;
- volume Docker temporário;
- PostGIS 3.5.2 / PostgreSQL 17;
- extensão PostGIS criada;
- geometria inserida e consultada;
- persistência confirmada após reiniciar o container.
- tabela e container temporários removidos após o teste.

Não foi feita migração destrutiva nem substituição do catálogo SQLite.

O serviço Compose oficial não iniciou na porta 5432 porque essa porta já estava ocupada pelo encaminhamento Docker/WSL.

## 10. Testes

- pytest: 13 testes aprovados;
- COG: 2 validados;
- rasters compostos: 10 validados;
- API: saúde, catálogo e tiles testados;
- integração PostGIS temporária: aprovada;
- Ruff: todos os ficheiros Python verificados passaram.

## 11. Limitações

- A mediana é por banda e não um medoid multibanda completo.
- A proveniência corresponde à banda B04 mediana mais próxima, não a todas as quatro bandas.
- Os 2025-06-13 e 2025-05-14 tinham localmente menor quantidade de pixels válidos.
- Os ativos substituídos foram obtidos de Earth Search e não alteraram os arquivos originais da série anual.
- A normalização radiométrica entre 2020 e 2025 não foi aplicada.
- A comparação não elimina efeitos sazonais ou atmosféricos restantes.
- A migração SQLite/PostGIS não foi executada.
- Docker Compose oficial continua bloqueado pelo conflito da porta 5432.

## 12. Conclusão

A Fase 2 produziu duas composições anuais independentes com três cenas por ano, uma grelha espacial comum, máscaras locais, proveniência por pixel e COG RGB validados.

A base pode apoiar estudos preliminares de alterações urbanas em Luanda, mas não deve ser apresentada como detecção científica concluída. Ainda são necessárias normalização radiométrica, validação no terreno e confirmação futura da AOI e dos critérios de mudança.
