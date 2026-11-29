# Fase 3.1 — Revisão pré-autorização

Data: 29-11-2026

## Resultado executivo

Os 12 ativos no manifesto são reais, distintos e correspondem às seis bandas
20 m em falta de cada piloto canónico. Todos continuam em `pending_approval`.
Não foi iniciado qualquer download integral, SAFE ou alteração de estado.

## Observação 2020 — Collection-1 PB05.00

| Cena/data | Banda | STAC/Produto | Activo | URL remota real | Fornecedor | Resol. | Formato | HEAD / bytes | Range 16 KiB | Autorização |
|---|---|---|---|---|---|---:|---|---:|---|---|
| 2020-07-19 | B05 | `S2A_T33LUL_20200719T092922_L2A` | `rededge1` | `https://e84-earth-search-sentinel-data.s3.us-west-2.amazonaws.com/sentinel-2-c1-l2a/33/L/UL/2020/7/S2A_T33LUL_20200719T092922_L2A/B05.tif` | Earth Search/AWS | 20 m | COG GeoTIFF | 200 / 53.242.449 B | 206 / `bytes 0-16383/53242449` | `pending_approval` |
| 2020-07-19 | B06 | `S2A_T33LUL_20200719T092922_L2A` | `rededge2` | `https://e84-earth-search-sentinel-data.s3.us-west-2.amazonaws.com/sentinel-2-c1-l2a/33/L/UL/2020/7/S2A_T33LUL_20200719T092922_L2A/B06.tif` | Earth Search/AWS | 20 m | COG GeoTIFF | 200 / 56.153.092 B | 206 / `bytes 0-16383/56153092` | `pending_approval` |
| 2020-07-19 | B07 | `S2A_T33LUL_20200719T092922_L2A` | `rededge3` | `https://e84-earth-search-sentinel-data.s3.us-west-2.amazonaws.com/sentinel-2-c1-l2a/33/L/UL/2020/7/S2A_T33LUL_20200719T092922_L2A/B07.tif` | Earth Search/AWS | 20 m | COG GeoTIFF | 200 / 57.013.877 B | 206 / `bytes 0-16383/57013877` | `pending_approval` |
| 2020-07-19 | B8A | `S2A_T33LUL_20200719T092922_L2A` | `nir08` | `https://e84-earth-search-sentinel-data.s3.us-west-2.amazonaws.com/sentinel-2-c1-l2a/33/L/UL/2020/7/S2A_T33LUL_20200719T092922_L2A/B8A.tif` | Earth Search/AWS | 20 m | COG GeoTIFF | 200 / 57.649.044 B | 206 / `bytes 0-16383/57649044` | `pending_approval` |
| 2020-07-19 | B11 | `S2A_T33LUL_20200719T092922_L2A` | `swir16` | `https://e84-earth-search-sentinel-data.s3.us-west-2.amazonaws.com/sentinel-2-c1-l2a/33/L/UL/2020/7/S2A_T33LUL_20200719T092922_L2A/B11.tif` | Earth Search/AWS | 20 m | COG GeoTIFF | 200 / 55.848.736 B | 206 / `bytes 0-16383/55848736` | `pending_approval` |
| 2020-07-19 | B12 | `S2A_T33LUL_20200719T092922_L2A` | `swir22` | `https://e84-earth-search-sentinel-data.s3.us-west-2.amazonaws.com/sentinel-2-c1-l2a/33/L/UL/2020/7/S2A_T33LUL_20200719T092922_L2A/B12.tif` | Earth Search/AWS | 20 m | COG GeoTIFF | 200 / 54.921.950 B | 206 / `bytes 0-16383/54921950` | `pending_approval` |

Todos os ativos têm resolução nativa 20 m e suportam Range. Nenhum deles é
B02, B03, B04 ou SCL.

## Observação 2022 — Collection-1 PB05.10

| Cena/data | Banda | STAC/Produto | Activo | URL remota real | Fornecedor | Resol. | Formato | HEAD / bytes | Range 16 KiB | Autorização |
|---|---|---|---|---|---|---:|---|---:|---|---|
| 2022-06-09 | B05 | `S2A_MSIL2A_20220609T090601_R050_T33LUL_20240619T205636` | `B05` | `https://sentinel2l2a01.blob.core.windows.net/sentinel2-l2/33/L/UL/2022/06/09/S2A_MSIL2A_20220609T090601_N0510_R050_T33LUL_20240619T205636.SAFE/GRANULE/L2A_T33LUL_A036369_20220609T092246/IMG_DATA/R20m/T33LUL_20220609T090601_B05_20m.tif` | Planetary Computer/Azure | 20 m | COG GeoTIFF | 200 / 66.382.622 B | 206 / `bytes 0-16383/66382622` | `pending_approval` |
| 2022-06-09 | B06 | `S2A_MSIL2A_20220609T090601_R050_T33LUL_20240619T205636` | `B06` | `https://sentinel2l2a01.blob.core.windows.net/sentinel2-l2/33/L/UL/2022/06/09/S2A_MSIL2A_20220609T090601_N0510_R050_T33LUL_20240619T205636.SAFE/GRANULE/L2A_T33LUL_A036369_20220609T092246/IMG_DATA/R20m/T33LUL_20220609T090601_B06_20m.tif` | Planetary Computer/Azure | 20 m | COG GeoTIFF | 200 / 68.980.877 B | 206 / `bytes 0-16383/68980877` | `pending_approval` |
| 2022-06-09 | B07 | `S2A_MSIL2A_20220609T090601_R050_T33LUL_20240619T205636` | `B07` | `https://sentinel2l2a01.blob.core.windows.net/sentinel2-l2/33/L/UL/2022/06/09/S2A_MSIL2A_20220609T090601_N0510_R050_T33LUL_20240619T205636.SAFE/GRANULE/L2A_T33LUL_A036369_20220609T092246/IMG_DATA/R20m/T33LUL_20220609T090601_B07_20m.tif` | Planetary Computer/Azure | 20 m | COG GeoTIFF | 200 / 69.580.736 B | 206 / `bytes 0-16383/69580736` | `pending_approval` |
| 2022-06-09 | B8A | `S2A_MSIL2A_20220609T090601_R050_T33LUL_20240619T205636` | `B8A` | `https://sentinel2l2a01.blob.core.windows.net/sentinel2-l2/33/L/UL/2022/06/09/S2A_MSIL2A_20220609T090601_N0510_R050_T33LUL_20240619T205636.SAFE/GRANULE/L2A_T33LUL_A036369_20220609T092246/IMG_DATA/R20m/T33LUL_20220609T090601_B8A_20m.tif` | Planetary Computer/Azure | 20 m | COG GeoTIFF | 200 / 69.720.805 B | 206 / `bytes 0-16383/69720805` | `pending_approval` |
| 2022-06-09 | B11 | `S2A_MSIL2A_20220609T090601_R050_T33LUL_20240619T205636` | `B11` | `https://sentinel2l2a01.blob.core.windows.net/sentinel2-l2/33/L/UL/2022/06/09/S2A_MSIL2A_20220609T090601_N0510_R050_T33LUL_20240619T205636.SAFE/GRANULE/L2A_T33LUL_A036369_20220609T092246/IMG_DATA/R20m/T33LUL_20220609T090601_B11_20m.tif` | Planetary Computer/Azure | 20 m | COG GeoTIFF | 200 / 68.471.813 B | 206 / `bytes 0-16383/68471813` | `pending_approval` |
| 2022-06-09 | B12 | `S2A_MSIL2A_20220609T090601_R050_T33LUL_20240619T205636` | `B12` | `https://sentinel2l2a01.blob.core.windows.net/sentinel2-l2/33/L/UL/2022/06/09/S2A_MSIL2A_20220609T090601_N0510_R050_T33LUL_20240619T205636.SAFE/GRANULE/L2A_T33LUL_A036369_20220609T092246/IMG_DATA/R20m/T33LUL_20220609T090601_B12_20m.tif` | Planetary Computer/Azure | 20 m | COG GeoTIFF | 200 / 67.299.523 B | 206 / `bytes 0-16383/67299523` | `pending_approval` |

Os URLs assinados são temporários. A fonte operacional é o Item STAC do
Planetary Computer; o manifesto preserva a URL real resolvida na criação.

## Verificação de correspondência

- 2020: os seis ativos pertencem à cena Collection-1 PB05.00 `S2A_T33LUL_20200719T092922_L2A`.
- 2022: os seis ativos pertencem ao piloto Collection-1 PB05.10 `S2A_MSIL2A_20220609T090601_R050_T33LUL_20240619T205636`.
- Todos têm resolução nativa 20 m.
- Os ativos são distintos: não há duplicados nem bandas B02/B03/B04/SCL.
- Nenhum baseline alternativo foi incluído.
- Não foram iniciados downloads integrais.

## Contagem SCL

O perfil real dos dois rasters SCL é 1382 × 1390, 20 m, EPSG:32733:

- `1382 × 1390 = 1.920.980` pixels.
- A indicação anterior de 1.920.780 pixels estava incorreta.
- Os relatórios foram corrigidos para 1.920.980 pixels na grelha nativa.

## Pixel B02 2020 acima de reflectância 1

Existe exatamente **1 pixel** em `7.678.392`:

- Quantidade: 1.
- Percentagem: `1,302356 × 10^-5%`.
- Linha/coluna 10 m: 1831/46.
- Coordenada EPSG:32733: (302425, 9019655).
- Coordenada WGS84 aproximada: (13.203404 E, -8.864462 N).
- Valor reflectância: 2,1847999.
- DN original correspondente: `DN + offset / quantificação` deve ser interpretado
  pela fórmula literal; não foi aplicado clipping.
- Classe SCL nativa no pixel: 5 — Not Vegetated.
- Classe SCL após alinhamento por vizinho mais próximo: 5 — Not Vegetated.

Este pixel não é NoData, nuvem, sombra ou água segundo o SCL. Não foi
identificada uma divergência radiométrica que justifique corrigir ou substituir
o raster.

## Correção tipográfica

O limite hidrográfico `-8.747 E` foi confirmado como longitude/latitude mal
designada. A notação correta é `-8.747 N`.

## Decisão técnica

Decisão técnica: adquirir seletivamente os 12 ativos após autorização manual
individual. A aquisição permite completar o perfil espectral principal de dez
bandas sem repetir B02/B03/B04/SCL ou descarregar SAFE.

Todos os estados permanecem `pending_approval`.

| Ação | 2020 | 2022 |
|---|---|---|
| Autorizar individualmente | B05, B06, B07, B8A, B11, B12 | B05, B06, B07, B8A, B11, B12 |
| Estado | `pending_approval` | `pending_approval` |
