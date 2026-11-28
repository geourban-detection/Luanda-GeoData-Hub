# GeoUrban — Fase 1: consolidação da área e fluxo piloto de imagens

**Data:** 27 de novembro de 2026
**Estado:** concluída parcialmente, com validações e limitações explicitamente separadas

## 1. Área consolidada

Foi criada uma única AOI piloto em [data/geourban/aoi-central-luanda-pilot.geojson](C:/Users/Pedro%20Tchandjangombe/Repositories/Luanda-GeoData-Hub/data/geourban/aoi-central-luanda-pilot.geojson).

- CRS: EPSG:4326 / WGS 84;
- limite oeste: 13.20;
- limite sul: -8.95;
- limite este: 13.45;
- limite norte: -8.70;
- área calculada: 760,45 km²;
- identificação: `geourban-central-luanda-pilot`;
- origem: quadrado central de 0,25° × 0,25° usado anteriormente pela série Sentinel-2 do Hub;
- descrição: área-piloto, não limite administrativo ou provincial.

O polígono Taki existente no SatView continua preservado e não foi substituído. O polígono central foi escolhido nesta fase porque já possui imagens, metadados e produtos locais validados.

## 2. Pesquisa multitemporal

Os períodos assumidos, após a informação de períodos permanecerem incompletos no pedido, foram:

- 2015: 01-05-2015 a 30-09-2015;
- 2026: 01-05-2026 a 30-09-2026.

O Microsoft Planetary Computer encontrou três cenas elegíveis em 2015. Earth Search encontrou 15 cenas em 2026.

Cenas seleccionadas:

| Período | Fornecedor | ID | Aquisição | Nuvens catálogo | Cobertura geométrica | Ativos |
|---|---|---|---|---:|---:|---|
| 2015 | Microsoft Planetary Computer | `S2A_MSIL2A_20150805T091006_R050_T33LUL_20210411T181959` | 05-08-2015 | 3,302116% | 100% | B02, B03, B04, B08, SCL |
| 2026 | Element84 Earth Search | `S2B_T33LUL_20260822T092511_L2A` | 22-08-2026 | 0,078915% | 100% da AOI pela geometria de pesquisa | B02, B03, B04, B08, SCL |

Foram encontrados candidatos com cobertura espacial completa. Os ativos necessários estavam disponíveis em ambos os fornecedores.

## 3. Aquisição piloto

Foram descarregados cinco ativos por cena:

- B02;
- B03;
- B04;
- B08;
- SCL.

A 2015 e 2026 tiveram diretórios originais separados em:

- `data/pilot/raw/2015/S2A_MSIL2A_20150805T091006_R050_T33LUL_20210411T181959/`
- `data/pilot/raw/2026/S2B_T33LUL_20260822T092511_L2A/`

Todos os ficheiros originais piloto podem ser abertos pelo Rasterio. A primeira execução foi retomada sem redescarga dos ativos já existentes.

## 4. Processamento técnico

Os dois produtos apresentam:

- CRS EPSG:32733;
- largura de 2764 pixels;
- altura de 2778 pixels;
- resolução de 10 m;
- grelha espacial e limites coincidentes;
- bandas B02, B03, B04 e B08;
- máscara SCL aplicada com classes 4, 5 e 6;
- composição RGB verdadeira como B04 vermelho, B03 verde e B02 azul;
- uma banda de proveniência por pixel.

Qualidade local após recorte e máscara:

- 2015: 78,86489775463404% de pixels claros;
- 2026: 98,66289712741939% de pixels claros.

Os produtos derivados estão em `data/pilot/prepared/2015/` e `data/pilot/prepared/2026/`. Incluem:

- quádrupla de bandas;
- raster mascarado;
- RGB;
- raster de proveniência.

## 5. Proveniência

Os produtos 2015 e 2026 têm um raster de proveniência com:

- 1 para pixel claro observado na cena fonte;
- 0 para pixel sem observação válida.

O ficheiro inclui tags de ID e data da cena. Esta implementação é adequada para uma única cena de origem por período. Ainda não é uma composição multitemporal com várias cenas nem um mapa de proveniência para preenchimento por cenas anteriores.

## 6. COG e pré-visualizações

Os dois RGB foram convertidos com o driver COG e validados por `rio-cogeo`:

- `data/pilot/cog/2015-RGB-cog.tif`;
- `data/pilot/cog/2026-RGB-cog.tif`.

Ambos passaram na validação COG. As pré-visualizações estão em:

- `data/pilot/previews/2015-RGB.png`;
- `data/pilot/previews/2026-RGB.png`.

## 7. Catálogo e API

As duas cenas foram registadas no catálogo SQLite local. Foram criados:

- 2 registros de aquisição, ambos completos;
- 2 registros de composição, ambos completos;
- o caminho dos COG completos em cada composição.

A API foi iniciada numa porta local livre, 8010:

- `/health`: 200;
- `/api/catalog/datasets`: 200, 6 datasets;
- os dois IDs piloto: 200;
- os dois composites: estado `completed`;
- tiles do centro da AOI: 200 em ambas as cenas.

Os tiles foram guardados como:

- `data/pilot/previews/2015-tile.png`;
- `data/pilot/previews/2026-tile.png`.

## 8. Testes

- pytest: 10 testes aprovados;
- Ruff: todos os ficheiros verificados passaram;
- Docker Compose: configuração válida;
- Docker/PostGIS: não executado porque o daemon Docker não estava disponível;
- COG: 2 validados;
- API piloto: saúde, catálogo e tiles testados;
- pós-inventário: 18 rasters validados no relatório de validação.

## 9. Problemas pendentes

1. A área central continua de 760 km², não o Taki de 0,8 km².
2. O processo não implementa composição entre múltiplas cenas para um período.
3. O raster de proveniência representa apenas uma cena por período.
4. O catálogo de produção continua SQLite; PostGIS não foi migrado.
5. O Docker/PostGIS não foi iniciado neste ambiente.
6. Os períodos foram assumidos como 2015 e 2026 por a especificação não indicar datas específicas.
7. Não existe ainda COG do composto mascarado ou das quatro bandas; os COG atuais são RGB piloto.
8. O fluxo não substitui validação visual, radiométrica ou no terreno.

## 10. Conclusão

A fase demonstrou pesquisa real, aquisição piloto, leitura, recorte, máscara SCL, RGB verdadeiro, proveniência para uma cena por período, COG validado, catálogo SQLite e disponibilização por tile.

Não foi concluída uma composição multitemporal cientificamente válida, migração PostGIS ou monitorização completa de toda Luanda. O resultado atual é uma base piloto reproduzível e adequada para continuar a Fase 2 após confirmação dos períodos oficiais e da AOI definitiva.
