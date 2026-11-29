# Fase 3.0 — Auditoria de dados e lacunas

**Data da auditoria:** 29-11-2026  
**Âmbito:** cenas Sentinel-2 locais da série anual 2020–2024 e pilotos GeoUrban 2020/2022.  
**Aquisições iniciadas durante esta auditoria:** nenhuma.

## Conclusão executiva

Há dados locais suficientes para visualização RGB/NIR e para iniciar uma preparação
**parcial** de reflectância e SCL. Ainda não há dados locais suficientes para o perfil
completo descrito na especificação: faltam oito bandas L2A por cena, AOT/WVP e os
activos L1C exigidos pelo s2cloudless. Também não existem produtos locais de
probabilidade de nuvens, sombras, máscaras de qualidade novas ou composições
multitemporais.

Os cinco registos anuais de 2020–2024 são itens distintos da série
`metadata/sentinel2_timeseries.json`. Os pilotos 2020 e 2022 em
`data/geourban/imagery/sentinel2/` têm metadados e pastas próprias. O piloto de 2020
corresponde à mesma observação/data e tile da entrada anual de 2020, mas a uma
versão de produto L2A diferente (baseline 05.00 versus 02.12). O piloto de 2022 é
uma observação separada, de 9 de Junho; a entrada anual de 2022 é de 4 de Junho.
Não se devem juntar esses produtos apenas pelo ano.

Os identificadores L1C correspondentes às seis datas de aquisição foram encontrados
no catálogo OData do Copernicus Data Space e indicam `Online=true`. Isso comprova
que os produtos estão listados como disponíveis no catálogo, não que os ficheiros
tenham sido descarregados, autorizados no Hub ou validados localmente. Os nomes e
IDs estão abaixo para autorização manual. Nenhum download foi iniciado.

## Inventário local

| Produto / data | ID da cena L2A | Baseline | Assets locais | Estado |
|---|---|---:|---|---|
| Série anual, 2020-07-19 | `S2A_MSIL2A_20200719T090601_R050_T33LUL_20200816T170838` | 02.12 | B02/B03/B04/B08 empilhadas a 10 m; SCL a 20 m; stack mascarado antigo | Parcial |
| Piloto, 2020-07-19 | `S2A_T33LUL_20200719T092922_L2A` | 05.00 | B02/B03/B04/B08 e SCL originais, cinco COGs correspondentes e preview | Parcial |
| Série anual, 2021-05-25 | `S2A_MSIL2A_20210525T090601_R050_T33LUL_20210605T183117` | 03.00 | B02/B03/B04/B08 empilhadas a 10 m; SCL a 20 m; stack mascarado antigo | Parcial |
| Série anual, 2022-06-04 | `S2B_MSIL2A_20220604T090559_R050_T33LUL_20220605T004429` | 04.00 | B02/B03/B04/B08 empilhadas a 10 m; SCL a 20 m; stack mascarado antigo | Parcial |
| Piloto, 2022-06-09 | `S2A_MSIL2A_20220609T090601_R050_T33LUL_20240619T205636` | 05.10 | B02/B03/B04/B08 e SCL originais, cinco COGs correspondentes e preview | Parcial |
| Série anual, 2023-09-07 | `S2B_MSIL2A_20230907T090559_R050_T33LUL_20240916T152818` | 05.10 | B02/B03/B04/B08 empilhadas a 10 m; SCL a 20 m; stack mascarado antigo | Parcial |
| Série anual, 2024-08-02 | `S2B_MSIL2A_20240802T090559_R050_T33LUL_20240802T121248` | 05.11 | B02/B03/B04/B08 empilhadas a 10 m; SCL a 20 m; stack mascarado antigo | Parcial |

### Bandas e auxiliares

As bandas Sentinel-2 L2A verificadas no catálogo são:

| Asset L2A | Resolução nativa | Estado local nas cenas auditadas |
|---|---:|---|
| B01 | 60 m | Em falta |
| B02 | 10 m | Presente |
| B03 | 10 m | Presente |
| B04 | 10 m | Presente |
| B05 | 20 m | Em falta |
| B06 | 20 m | Em falta |
| B07 | 20 m | Em falta |
| B08 | 10 m | Presente |
| B8A | 20 m | Em falta |
| B09 | 60 m | Em falta |
| B10 | — | Não existe no produto L2A; não procurar nem sintetizar |
| B11 | 20 m | Em falta |
| B12 | 20 m | Em falta |
| SCL | 20 m | Presente |
| AOT | 10 m | Em falta |
| WVP | 10 m | Em falta |

O catálogo STAC remoto lista as bandas L2A, SCL, AOT, WVP e metadados XML para os
produtos. No armazenamento local, as entradas anuais têm apenas o stack de quatro
bandas, SCL e uma máscara antiga. Os pilotos têm cinco rasters de banda única em
`raw/`, cinco COGs em `cog/`, `metadata.json`, `acquisition.json` e `preview.png`;
não têm as restantes bandas, AOT/WVP ou XML original guardado. Os dez COGs dos dois
pilotos passaram `rio-cogeo` com validação estrita. Isso atesta a estrutura COG,
não a qualidade científica ou radiométrica.

### Integridade e geometria

- Os hashes dos produtos espectrais, SCL e máscara da série anual para 2020–2024
  coincidem com os hashes registados em `metadata/sentinel2_timeseries.json`.
- Os hashes actuais dos dez rasters `raw/` dos pilotos coincidem com os respectivos
  `sha256` de primeiro nível em `metadata.json`. Em todos os dez casos, o hash
  aninhado em `validation.sha256` é diferente do ficheiro actual; reconciliar esse
  histórico antes de o usar como evidência de validação.
- Os rasters espectrais locais estão em EPSG:32733, 10 m e grelha comum
  2764 × 2778. O SCL está em EPSG:32733, 20 m e 1382 × 1390, numa grelha
  separada. Não reamostrar tudo para 10 m como se todas as bandas tivessem essa
  resolução nativa.
- A AOI `data/geourban/aoi-central-luanda-pilot.geojson` é um polígono válido em
  EPSG:4326, com limites 13.20–13.45 E e -8.95–-8.70 N. É a AOI piloto central,
  não o limite administrativo completo da província de Luanda.
- As entradas anuais estão referenciadas no catálogo SQLite como originais,
  recortados e mascarados. Não têm COGs nem previews registados; `local_directory`
  está vazio. A existência desses registos não equivale a produtos
  analysis-ready.

## Proveniência e radiometria

Os GeoTIFFs locais são DN `uint16`; os rasters não declaram escala/offset
GeoTIFF (`scale=1`, `offset=0`) e contêm tags de transformação radiométrica
`none`. Portanto, nenhum deles já contém reflectância Float32. Não se deve
interpretar o seu DN como reflectância nem aplicar uma conversão duas vezes.

Baseline, quantificação e offsets foram conferidos nos metadados STAC/XML dos
produtos correspondentes:

| Cena | Baseline | BOA quantification | BOA add offset | Evidência / nota |
|---|---:|---:|---:|---|
| Série anual 2020 | 02.12 | 10000 | Não declarado | XML do produto; não presumir offset -1000 |
| Piloto 2020 | 05.00 | 10000 | -1000 por banda | XML oficial do produto Earth Search |
| Série anual 2021 | 03.00 | 10000 | Não declarado | XML do produto; baseline anterior a 04.00 |
| Série anual 2022 | 04.00 | 10000 | -1000 por banda | XML oficial do produto |
| Piloto 2022 | 05.10 | 10000 | -1000 por banda | XML oficial do produto Planetary Computer |
| Série anual 2023 | 05.10 | 10000 | -1000 por banda | XML oficial do produto |
| Série anual 2024 | 05.11 | 10000 | -1000 por banda | XML oficial do produto |

Para os produtos cujo XML declara offset, a conversão oficial de DN L2A é
`(DN + BOA_ADD_OFFSET) / BOA_QUANTIFICATION_VALUE`; DN zero permanece NoData.
Para os produtos sem offset declarado, não se deve inventar o valor -1000.
Também não se deve aplicar uma segunda subtracção de 1000 depois desta fórmula.
O factor STAC `s2:reflectance_conversion_factor` foi encontrado, mas não será
aplicado sem uma decisão explícita e fundamentada sobre a sua semântica para o
produto de saída pretendido.

**Inconsistência a resolver no piloto 2020:** o `metadata.json` local regista
`quantification_value=0.0001` e `boa_add_offset=-0.1`, embora os nomes desses
campos indiquem os valores oficiais em unidades DN, que no XML são 10000 e
-1000. Os valores locais parecem representar já o factor e o offset divididos
pela quantificação. Não reutilizar esses campos como se fossem os parâmetros
literais da fórmula. No piloto 2022 os dois campos estão nulos, mas o XML remoto
fornece os parâmetros oficiais acima.

## L1C e elegibilidade para s2cloudless

O s2cloudless oficial requer B01, B02, B04, B05, B08, B8A, B09, B10, B11 e B12
L1C. Não há ficheiros L1C locais, nem os pacotes `s2cloudless` ou `lightgbm`
instalados. As quatro bandas L2A disponíveis não substituem essas dez entradas.

Foram encontrados os seguintes produtos L1C por data, plataforma e tile T33LUL
no catálogo OData do Copernicus Data Space. Todos indicavam `Online=true` na
consulta, mas nenhum foi adquirido:

| Observação L2A | Produto L1C exacto para autorização manual | ID OData |
|---|---|---|
| 2020-07-19 S2A | `S2A_MSIL1C_20200719T090601_N0500_R050_T33LUL_20230323T203235.SAFE` | `eff073b6-a457-4968-802f-0632604e578c` |
| 2021-05-25 S2A | `S2A_MSIL1C_20210525T090601_N0500_R050_T33LUL_20230207T204836.SAFE` | `2f4860ce-9fb9-4642-9085-424ccd9b72ed` |
| 2022-06-04 S2B | `S2B_MSIL1C_20220604T090559_N0510_R050_T33LUL_20240629T191341.SAFE` | `2835c325-b9fc-408d-b359-efb27145852b` |
| 2022-06-09 S2A | `S2A_MSIL1C_20220609T090601_N0510_R050_T33LUL_20240619T150948.SAFE` | `13b7aedf-b40e-4aa5-9dc9-127cab8dff21` |
| 2023-09-07 S2B | `S2B_MSIL1C_20230907T090559_N0510_R050_T33LUL_20240916T132855.SAFE` | `d2afd448-902d-4556-b3bb-0983e65d3b6d` |
| 2024-08-02 S2B | `S2B_MSIL1C_20240802T090559_N0511_R050_T33LUL_20240802T111232.SAFE` | `3d83cc84-fc1a-4ebc-9e6c-87bab71ebdb8` |

O produto de 2020 também aparece no Earth Search como
`S2A_33LUL_20200719_0_L1C`, com assets para as bandas necessárias. O produto
L1C foi seleccionado por horário de aquisição e tile, mas a paridade de baseline
com cada versão L2A ainda deve ser documentada no manifesto após a aquisição.
Os assets L1C remotos não foram descarregados nem testados.

## Qualidade já existente e lacunas

- A série anual antiga aplicou uma máscara SCL com classes claras 4/5/6. Isso
  não é o novo perfil de máscara especificado, não detecta probabilisticamente
  nuvens nem sombras e inclui água como classe clara. Não reutilizar esse produto
  como máscara científica da Fase 3.0.
- Os pilotos possuem o SCL original, mas não têm máscara de nuvens/sombras
  produzida pela Fase 3.0.
- Não existem Cloud Probability, Cloud Mask, Shadow Mask, Valid Data Mask,
  Quality Mask, estatísticas/relatórios de qualidade novos ou dados de referência
  anotados para precisão/recall/F1.
- Não há composições multitemporais, medoid, mosaico por qualidade, contagem de
  observações ou data de observação por pixel.
- Os produtos anuais têm métricas antigas de fracção clara do SCL, mas não são
  métricas de qualidade validadas pelo perfil novo.
- O registo de aquisição Earth Search 2021 referido anteriormente é diferente do
  item Planetary Computer 2021 inventariado aqui. Este relatório não usa o estado
  daquele job para afirmar que o produto anual Planetary Computer foi adquirido.

## Autorização e sequência recomendada

Para processar o perfil completo, autorizar manualmente e adquirir, sem substituir
os originais:

1. Os seis produtos L1C listados acima para o detector s2cloudless.
2. Para cada versão L2A que será processada, as bandas em falta
   **B01, B05, B06, B07, B8A, B09, B11, B12**, mais **AOT, WVP e XML do produto**.
   Manter a mesma versão/baseline do produto L2A já escolhido para cada cena.
3. Antes do processamento dos pilotos, reconciliar os hashes de validação internos
   e normalizar os metadados radiométricos do piloto 2020.

Não iniciar o pipeline completo nem declarar qualquer cena `analysis_ready` antes
de estes activos terem sido autorizados, adquiridos e validados. Pode ser
implementado e testado um perfil parcial com os dados actuais, mas deve permanecer
explicitamente `ready_partial`; não produz probabilidade s2cloudless nem substitui
as bandas L2A em falta.

## Fontes consultadas

- Inventário local: `metadata/sentinel2_timeseries.json` e
  `data/geourban/imagery/sentinel2/{2020,2022}/`.
- Catálogo local: SQLite do Hub, registos das cinco cenas anuais.
- AOI: `data/geourban/aoi-central-luanda-pilot.geojson`.
- Planetary Computer STAC: `https://planetarycomputer.microsoft.com/api/stac/v1`.
- Earth Search STAC: `https://earth-search.aws.element84.com/v1`.
- Copernicus Data Space OData: `https://catalogue.dataspace.copernicus.eu/odata/v1/Products`.
- XMLs de produto L2A obtidos dos assets de metadados STAC, sem descarregar bandas
  de imagem.
