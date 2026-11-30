# Fase 3.0 — Auditoria de dados e lacunas

**Data da auditoria:** 29-11-2026  
**Âmbito:** cenas Sentinel-2 locais da série anual 2020–2024 e pilotos GeoUrban 2020/2022.  
**Aquisições iniciadas durante esta auditoria:** nenhuma; apenas metadados e intervalos HTTP limitados foram consultados.

## Conclusão executiva

Há dados locais suficientes para visualização RGB/NIR, mas não para o perfil
espectral principal completo em todas as observações. As versões anuais locais
de 2021 e 2022-06-04 são PB03.00 e PB04.00, enquanto a decisão temporal passa a
seleccionar as versões reprocessadas Collection-1 PB05.00/PB05.10; os respectivos
rasters locais antigos não podem ser misturados com os novos produtos canónicos.
Já existem localmente quatro bandas principais e SCL da versão seleccionada para
2020, para o piloto de 2022-06-09, para 2023 e para 2024. AOT/WVP são auxiliares,
não bloqueadores da reflectância principal. Não há L1C local nem novos produtos
de probabilidade de nuvens, sombras, máscaras de qualidade ou composições
multitemporais.

Os cinco registos anuais de 2020–2024 estão em
`metadata/sentinel2_timeseries.json`; os pilotos de 2020 e 2022 têm pastas
próprias. A entrada anual e o piloto de 2020 são a mesma aquisição; a versão
Collection-1 PB05.00 do piloto passa a ser canónica e a PB02.12 anual fica
preservada como alternativa. O piloto de 2022-06-09 é uma observação distinta da
anual de 2022-06-04.

A igualdade literal `L1C_TILE_ID`→`TILE_ID` foi confirmada a partir dos XMLs
granulares para 2020 PB05.00, 2021 PB05.00 e 2024 PB05.11. Para os produtos
Collection-1 de 2022-06-04, 2022-06-09 e 2023-09-07, o XML L2A declara o
`L1C_TILE_ID` esperado e o OData identifica um candidato compatível, mas o
`MTD_TL.xml` L1C não está acessível anonimamente. Esses três L1C não devem ser
autorizados enquanto faltar a confirmação granular. `Online=true` significa
apenas que o produto está no catálogo, não que esteja autorizado ou local.

## Inventário local

| Produto / data | ID da cena L2A | Baseline | Assets locais | Estado |
|---|---|---:|---|---|
| Anual + piloto, 2020-07-19 | Anual `S2A_MSIL2A_20200719T090601_R050_T33LUL_20200816T170838` PB02.12; piloto `S2A_T33LUL_20200719T092922_L2A` PB05.00 | 02.12 / 05.00 | Em ambos: B02/B03/B04/B08 e SCL na AOI; cinco COGs no piloto | PB05.00 canónica; sem duplicar a observação |
| Anual, 2021-05-25 | Actual `S2A_MSIL2A_20210525T090601_R050_T33LUL_20210605T183117` | 03.00 | Quatro bandas principais e SCL AOI | Substituir na série pela C1 PB05.00; não reutilizar os rasters PB03 |
| Anual, 2022-06-04 | Actual `S2B_MSIL2A_20220604T090559_R050_T33LUL_20220605T004429` | 04.00 | Quatro bandas principais e SCL AOI | Substituir na série pela C1 PB05.10; não reutilizar os rasters PB04 |
| Piloto, 2022-06-09 | `S2A_MSIL2A_20220609T090601_R050_T33LUL_20240619T205636` | 05.10 | B02/B03/B04/B08 e SCL originais, cinco COGs e preview | C1 PB05.10 canónica para esta observação distinta |
| Anual, 2023-09-07 | `S2B_MSIL2A_20230907T090559_R050_T33LUL_20240916T152818` | 05.10 | Quatro bandas principais e SCL AOI | Já corresponde ao produto C1 PB05.10 seleccionado |
| Anual, 2024-08-02 | `S2B_MSIL2A_20240802T090559_R050_T33LUL_20240802T121248` | 05.11 | Quatro bandas principais e SCL AOI | Produto operacional seleccionado |

### Bandas e auxiliares

O perfil espectral principal é B02, B03, B04, B05, B06, B07, B08, B8A, B11 e
B12. B01 e B09 são bandas adicionais de 60 m; SCL, AOT, WVP e XML são auxiliares.
O estado abaixo descreve os ficheiros locais existentes. "Presente" não permite
reutilizar um raster de outra geração: em 2021 PB03.00 e em 2022-06-04 PB04.00,
as quatro bandas e SCL locais não substituem os assets das versões C1 escolhidas.

| Asset L2A | Resolução nativa | Estado local nas cenas auditadas |
|---|---:|---|
| B01 | 60 m | Adicional; em falta |
| B02 | 10 m | Presente nas versões locais actuais |
| B03 | 10 m | Presente nas versões locais actuais |
| B04 | 10 m | Presente nas versões locais actuais |
| B05 | 20 m | Principal; em falta |
| B06 | 20 m | Principal; em falta |
| B07 | 20 m | Principal; em falta |
| B08 | 10 m | Presente nas versões locais actuais |
| B8A | 20 m | Principal; em falta |
| B09 | 60 m | Adicional; em falta |
| B10 | — | Não existe no produto L2A; não procurar nem sintetizar |
| B11 | 20 m | Principal; em falta |
| B12 | 20 m | Principal; em falta |
| SCL | 20 m | Presente nas versões locais actuais; PB05.00/05.10 de 2021/2022-06-04 requerem o asset canónico se usado para QC |
| AOT | 10 m | Auxiliar opcional; justificável para QC atmosférico |
| WVP | 10 m | Auxiliar opcional; justificável para QC atmosférico |

Os catálogos STAC L2A C1 incluem as bandas, SCL, AOT, WVP e metadados XML. No
armazenamento local, as entradas anuais têm apenas o stack de quatro bandas, SCL
e uma máscara antiga. Os pilotos têm cinco rasters de banda única em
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

| Cena | PB | BOA quantification | BOA add offset | Unidade / interpretação | Evidência e proveniência |
|---|---:|---:|---:|---|---|
| 2020 anual (alternativa) | 02.12 | 10000 | Não declarado | Raster DN `uint16`; reflectância adimensional só após conversão declarada | XML original; produto operacional não C1 |
| 2020 C1 canónica | 05.00 | 10000 | -1000 por banda | Raster DN `uint16`; saída reflectância adimensional | `MTD_MSIL2A.xml` Earth Search C1; OData `origin=ESA`, `S2RP` |
| 2021 local (alternativa) | 03.00 | 10000 | Não declarado | Raster DN `uint16`; reflectância adimensional só após conversão declarada | XML original; produto operacional não C1 |
| 2021 C1 canónica | 05.00 | 10000 | -1000 por banda | Raster DN `uint16`; saída reflectância adimensional | `MTD_MSIL2A.xml` Earth Search C1; OData `origin=ESA`, `S2RP` |
| 2022-06-04 local (alternativa) | 04.00 | 10000 | -1000 por banda | Raster DN `uint16`; saída reflectância adimensional | XML do produto operacional; OData `origin=ESA` |
| 2022-06-04 C1 canónica | 05.10 | 10000 | -1000 por banda | Raster DN `uint16`; saída reflectância adimensional | `MTD_MSIL2A.xml` e `MTD_TL.xml`; OData `origin=ESA`, `S2RP` |
| 2022-06-09 piloto C1 | 05.10 | 10000 | -1000 por banda | Raster DN `uint16`; saída reflectância adimensional | `MTD_MSIL2A.xml` e `MTD_TL.xml`; OData `origin=ESA`, `S2RP` |
| 2023 C1 canónica | 05.10 | 10000 | -1000 por banda | Raster DN `uint16`; saída reflectância adimensional | `MTD_MSIL2A.xml` e `MTD_TL.xml`; OData `origin=ESA`, `S2RP` |
| 2024 operacional | 05.11 | 10000 | -1000 por banda | Raster DN `uint16`; saída reflectância adimensional | `MTD_MSIL2A.xml` e `MTD_TL.xml`; OData `origin=ESA`, `2BPS` |

Para os produtos cujo XML declara offset, a conversão oficial de DN L2A é
`(DN + BOA_ADD_OFFSET) / BOA_QUANTIFICATION_VALUE`; DN zero permanece NoData.
Para os produtos sem offset declarado, não se deve inventar o valor -1000.
Também não se deve aplicar uma segunda subtracção de 1000 depois desta fórmula.
O factor STAC `s2:reflectance_conversion_factor` foi encontrado, mas não será
aplicado sem uma decisão explícita e fundamentada sobre a sua semântica para o
produto de saída pretendido.

**Correcção já aplicada anteriormente no piloto 2020:** o `metadata.json` local
regista agora `quantification_value=10000` e
`boa_add_offset=-1000` no nível da cena e nas bandas B02/B03/B04/B08. O SCL
continua sem parâmetros radiométricos. `radiometric_transform=none` mantém-se:
os DN dos originais não foram transformados.

**Lacuna local do piloto 2022:** os campos radiométricos no `metadata.json` estão
`null`; o XML oficial do produto confirma PB05.10, quantificação 10000 e offset
-1000. Não alterei este JSON nesta tarefa. Antes de qualquer interpretação local,
registar esses valores com referência ao XML original e sem transformar o raster.

## DECISÃO CANÓNICA — COLLECTION-1

A documentação oficial define Collection-1 como o reprocessamento do arquivo
histórico Sentinel-2 para melhorar consistência temporal, calibração geométrica e
radiométrica. PB05.00 cobre aquisições até 2021-12-31; PB05.10 cobre 2022-01-01
a 2023-12-13 e também passou a ser operacional em 2023-12-13. Logo, PB05.10
isoladamente não prova Collection-1: usei em conjunto a origem OData, o
`PRODUCT_URI`, o `datastrip_id`/`TILE_ID` com geração `S2RP` e a colecção STAC
quando disponível. O produto de 2024-08-02 PB05.11 é operacional, não
Collection-1.

| Observação | Produto local actual | Produto L2A canónico e identificação | PB / origem | Decisão |
|---|---|---|---|---|
| 2020-07-19 | Anual PB02.12 e piloto PB05.00; mesma aquisição, tile 33LUL, S2A, R050, início 09:06:01.024Z | `S2A_T33LUL_20200719T092922_L2A`; URI `S2A_MSIL2A_20200719T090601_N0500_R050_T33LUL_20230324T111519.SAFE`; Earth Search C1 item de mesmo nome; OData `ac8668b6-89c4-4f77-a4b6-1459e6e5dd6f` | 05.00; origem OData `ESA`; reprocessamento `S2RP` | **Seleccionar o piloto C1 PB05.00.** É a versão temporalmente harmonizada, já existe parcialmente local. Preservar PB02.12 sem o apagar nem substituir. |
| 2021-05-25 | Anual PB03.00 | `S2A_T33LUL_20210525T092806_L2A`; URI `S2A_MSIL2A_20210525T090601_N0500_R050_T33LUL_20230208T152723.SAFE`; Earth Search C1 item; OData `b3b25171-4a9a-4cfe-96c3-2e90c9ada0e0` | 05.00; origem `ESA`; `S2RP` | **Seleccionar C1 PB05.00.** É a mesma aquisição; não reutilizar os rasters PB03.00 nem o L1C N03.00 da versão anterior. |
| 2022-06-04 | Anual PB04.00 | URI `S2B_MSIL2A_20220604T090559_N0510_R050_T33LUL_20240630T011858.SAFE`; PC STAC item `S2B_MSIL2A_20220604T090559_R050_T33LUL_20240630T011858`; OData `4b435442-615e-4159-a245-693d2fdcd258` | 05.10; origem `ESA`; `S2RP` | **Seleccionar C1 PB05.10.** Manter PB04.00 como alternativa; não reutilizar rasters de outra geração. |
| 2022-06-09 | Piloto PB05.10 já local | URI `S2A_MSIL2A_20220609T090601_N0510_R050_T33LUL_20240619T205636.SAFE`; PC STAC item com o mesmo ID local; OData `ed5ad5c4-1158-4be1-a32c-8966f2406017` | 05.10; origem `ESA`; `S2RP` | **Manter o piloto C1 PB05.10.** É outra aquisição, não duplicado de 2022-06-04. |
| 2023-09-07 | Anual PB05.10 já local | URI `S2B_MSIL2A_20230907T090559_N0510_R050_T33LUL_20240916T152818.SAFE`; PC STAC item com o mesmo ID local; OData `730d5e24-f0ab-4330-b3bb-ac056c42c931` | 05.10; origem `ESA`; `S2RP` | **Manter C1 PB05.10** como canónica. O PB05.09 alternativo do catálogo não é esta geração. |
| 2024-08-02 | Anual PB05.11 já local | URI `S2B_MSIL2A_20240802T090559_N0511_R050_T33LUL_20240802T121248.SAFE`; PC STAC item com o mesmo ID local; OData `dc690416-4594-4224-908a-ea2c85eff0d8` | 05.11; origem `ESA`; operação `2BPS` | **Manter PB05.11 operacional.** A cobertura Collection-1 reprocessada termina em 2023-12-13. |

### Provas L1C–L2A e bloqueios

Extraí `L1C_TILE_ID`, `TILE_ID` e `SENSING_TIME` do `MTD_TL.xml` L2A para
cada versão seleccionada. Comparei o identificador granular literalmente com o
`TILE_ID` do MTD_TL L1C quando esse XML está publicamente acessível; confirmei
também plataforma, tile, hora de sensing e geração. Os OData UUIDs abaixo são
registos de produto, não substituem o XML granular:

| L2A canónico | `L1C_TILE_ID` extraído do XML L2A | L1C identificado / prova independente | Estado |
|---|---|---|---|
| 2020 C1 PB05.00 | `S2A_OPER_MSI_L1C_TL_S2RP_20230323T203235_A026502_T33LUL_N05.00` | CDSE OData `eff073b6-a457-4968-802f-0632604e578c`; AWS `.../2020/7/19/1/metadata.xml` contém exactamente o mesmo `TILE_ID`; `SENSING_TIME` coincide | **Exacta, confirmada** |
| 2021 C1 PB05.00 | `S2A_OPER_MSI_L1C_TL_S2RP_20230207T204836_A030935_T33LUL_N05.00` | Earth Search `S2A_33LUL_20210525_1_L1C`, CDSE OData `2f4860ce-9fb9-4642-9085-424ccd9b72ed`; AWS `.../2021/5/25/1/metadata.xml` contém `TILE_ID` literal igual; plataforma, aquisição e `SENSING_TIME` coincidem | **Exacta, confirmada** |
| 2022-06-04 C1 PB05.10 | `S2B_OPER_MSI_L1C_TL_S2RP_20240629T191341_A027389_T33LUL_N05.10` | CDSE OData `2835c325-b9fc-408d-b359-efb27145852b`, atributos coincidem em tile/plataforma/orbita/hora/PB/geração. O `MTD_TL.xml` L1C requer autenticação; AWS público `/1/metadata.xml` devolve 404 | **Candidato, não confirmado; não autorizar** |
| 2022-06-09 C1 PB05.10 | `S2A_OPER_MSI_L1C_TL_S2RP_20240619T150948_A036369_T33LUL_N05.10` | CDSE OData `13b7aedf-b40e-4aa5-9dc9-127cab8dff21`; atributos coincidem em tile/plataforma/orbita/hora/PB/geração. Sem MTD_TL L1C autenticado | **Candidato, não confirmado; não autorizar** |
| 2023-09-07 C1 PB05.10 | `S2B_OPER_MSI_L1C_TL_S2RP_20240916T132855_A033967_T33LUL_N05.10` | CDSE OData `d2afd448-902d-4556-b3bb-0983e65d3b6d`; atributos coincidem em tile/plataforma/orbita/hora/PB/geração. Sem MTD_TL L1C autenticado | **Candidato, não confirmado; não autorizar** |
| 2024-08-02 operacional PB05.11 | `S2B_OPER_MSI_L1C_TL_2BPS_20240802T111232_A038686_T33LUL_N05.11` | CDSE OData `3d83cc84-fc1a-4ebc-9e6c-87bab71ebdb8`; AWS `.../2024/8/2/0/metadata.xml` contém `TILE_ID` literal igual; `SENSING_TIME` coincide | **Exacta, confirmada** |

Os três candidatos C1 de 2022-06-04, 2022-06-09 e 2023-09-07 não estão
confirmados apesar da correspondência dos atributos OData; não se deve autorizar
nem associar esses L1C ao catálogo de processamento até comparar o campo
granular. A alternativa Earth Search 2022-06-04 PB04.00 e 2022-06-09 PB04.00,
bem como 2023 PB05.09, não correspondem aos `L1C_TILE_ID` C1 PB05.10.

### Geometria, radiometria e consequências da substituição

- Os XMLs de tile das versões comparadas indicam CRS EPSG:32733, grelha MGRS
  33LUL fixa, `ULX=300000`, `ULY=9100000` e dimensões 10980×10980 a 10 m,
  5490×5490 a 20 m e 1830×1830 a 60 m. Esses valores de grelha são iguais nas
  versões antigas e C1 consultadas; não medem deslocamentos de pixels dentro da
  grelha. Não comparei rasters completos nem afirmo um deslocamento geométrico
  específico.
- A ESA documenta para C1 PB05.00 o refinamento geométrico com DEM Copernicus,
  a harmonização radiométrica S2B→S2A, calibrações actualizadas, máscaras de
  qualidade corrigidas e melhorias de classificação/reflectância L2A. PB05.10
  aplica o mesmo conjunto C1 à janela de sensing 2022–2023. A vantagem é reduzir
  descontinuidades entre anos; a limitação é que os rasters antigos não são
  pixel-a-pixel intercambiáveis, ainda que a grelha nominal coincida.
- PB05.00/05.10/05.11 declaram `BOA_QUANTIFICATION_VALUE=10000` e
  `BOA_ADD_OFFSET=-1000` por banda. PB02.12 e PB03.00 consultados não declaram
  offset; não inferir um. PB04.00 e PB05.09 declaram -1000. Aplicar somente os
  valores do XML original de cada produto: `(DN + offset) / 10000`, com DN zero
  tratado como NoData. Unidade do resultado: reflectância adimensional. Não
  aplicar outra harmonização nem o factor STAC de conversão como segunda escala.
- PB05.11 renomeia a classe SCL 2 de DARK_FEATURES para CAST_SHADOW; a ESA diz
  que o cálculo da classe não mudou. Inclui ainda ajustes de geometria, máscara
  de pacotes perdidos e neve/gelo; ver nota oficial nas fontes.

**Vantagens da substituição:** uma série histórica mais coerente e offsets
explícitos nas gerações C1; a escolha 2020 PB05.00 evita contar duas vezes uma
observação. **Limitações:** 2021 e 2022-06-04 requerem novos assets da versão C1,
sem reutilizar rasters antigos; os auxiliares e o perfil completo ainda faltam;
três relações L1C C1 carecem de XML granular. Os produtos antigos permanecem
intactos e podem servir a comparações controladas, não à mesma série canónica.

### s2cloudless

O perfil oficial s2cloudless exige B01, B02, B04, B05, B08, B8A, B09, B10, B11
e B12 **L1C**. As 10 bandas L2A principais deste relatório não substituem esse
perfil. Não há ficheiros L1C locais nem as dependências `s2cloudless` e
`lightgbm`; não executar o detector até os produtos L1C serem confirmados e
adquiridos.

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

### Divergência dos hashes e revalidação dos COGs

Nos dez rasters `raw/` dos pilotos, o hash calculado agora coincide com o
`sha256` de primeiro nível em `metadata.json`. Não coincide com o
`validation.sha256` aninhado (cinco bandas por cena). A origem dessa divergência
histórica não pode ser reconstruída a partir dos metadados disponíveis; os
valores antigos foram preservados, sem os reescrever como se fossem hashes
actuais. Os hashes de primeiro nível passam a ser a referência de integridade
recalculada nesta auditoria.

Os dez COGs foram novamente validados com `rio-cogeo` em modo estrito: todos
passaram sem erros nem avisos. Para cada banda, CRS, transformação, dimensões,
dtype e NoData coincidem com o raster `raw/`, e a leitura pixel a pixel confirmou
valores idênticos. Assim, os COGs são cópias sem alteração dos valores originais;
esta verificação estrutural não certifica radiometria nem qualidade de máscara.
Versão da ferramenta: `rio-cogeo 5.4.2`. SHA-256 actual dos COGs:

| Cena | B02 | B03 | B04 | B08 | SCL |
|---|---|---|---|---|---|
| Piloto 2020 | `cb072abffe389e92ec1b6ee3451dee2758279b0ff0b56b38200c322331e09b80` | `8bcb5940a46986ba82a3f04cd92f92c873a47ad4c63e2ec204d25063e8050946` | `bf1c2d95a14286e6a7c3b2ab8ba7b893b8fffdc772d7ca81c1eec451b9cc2be4` | `221582e6854bfafcae7a1e16df7ea0217ea3d4efce5afb03d55fc5bfeea1f81a` | `d58a9c39afb31f3b8c2fcd926aa2cdf4db90b1858608ea9514187cabf89202e2` |
| Piloto 2022 | `a40ad75b0273f62dd43a87ecdad0ffc5400a208599a1a9b497dfc2d26c69fecf` | `0fee1302fb248d21d41807df42bb183dce0c5bf10f637b7c7cc1530cfdee72e8` | `b53b6228279d6da3836a7faeebeacfa144493c60271d192409295f3e62ca70f1` | `67d42000b4b6815ac6782abe6b101364fc8a8ea6ad0b8ab2d6ee7837ebb2b6bf` | `f9b7810bc0c1692ff7ad5632f88d91df8ef58f333b7d5269fc82dbbcf9e9c333` |

## Plano de aquisição, transferência e volume estimado

Os tamanhos SAFE são `ContentLength` consultados no catálogo OData, ou seja,
transferência integral do produto, não estimativa por banda. A origem OData é
`ESA`; Earth Search/AWS e Planetary Computer/Azure são as localizações públicas
dos assets individuais usados para leitura selectiva. Produtos C1 já existentes
localmente são assinalados para não repetir a aquisição dos seus assets.

| Observação | L2A canónico / OData UUID | Assets principais novos (perfil 10 bandas) | L1C correspondente / estado | Tamanho SAFE integral L2A / L1C |
|---|---|---|---|---:|
| 2020-07-19 | `S2A_T33LUL_20200719T092922_L2A` / `ac8668b6-89c4-4f77-a4b6-1459e6e5dd6f` | B05, B06, B07, B8A, B11, B12; B02/B03/B04/B08 já locais | `eff073b6-a457-4968-802f-0632604e578c`, correspondência exacta | 1.120.770.486 B / 744.517.967 B |
| 2021-05-25 | `S2A_T33LUL_20210525T092806_L2A` / `b3b25171-4a9a-4cfe-96c3-2e90c9ada0e0` | B02/B03/B04/B05/B06/B07/B08/B8A/B11/B12; PB03 local não reutilizável | `2f4860ce-9fb9-4642-9085-424ccd9b72ed`, correspondência exacta | 1.137.461.206 B / 800.377.600 B |
| 2022-06-04 | `S2B_MSIL2A_20220604T090559_N0510_R050_T33LUL_20240630T011858.SAFE` / `4b435442-615e-4159-a245-693d2fdcd258` | As 10 bandas; PB04 local não reutilizável | `2835c325-b9fc-408d-b359-efb27145852b`, candidato sem MTD_TL confirmado | 1.133.150.703 B / 800.053.643 B |
| 2022-06-09 | `S2A_MSIL2A_20220609T090601_N0510_R050_T33LUL_20240619T205636.SAFE` / `ed5ad5c4-1158-4be1-a32c-8966f2406017` | B05, B06, B07, B8A, B11, B12; B02/B03/B04/B08 já locais | `13b7aedf-b40e-4aa5-9dc9-127cab8dff21`, candidato sem MTD_TL confirmado | 1.138.604.345 B / 804.955.292 B |
| 2023-09-07 | `S2B_MSIL2A_20230907T090559_N0510_R050_T33LUL_20240916T152818.SAFE` / `730d5e24-f0ab-4330-b3bb-ac056c42c931` | B05, B06, B07, B8A, B11, B12; B02/B03/B04/B08 já locais | `d2afd448-902d-4556-b3bb-0983e65d3b6d`, candidato sem MTD_TL confirmado | 1.140.346.242 B / 741.806.627 B |
| 2024-08-02 | `S2B_MSIL2A_20240802T090559_N0511_R050_T33LUL_20240802T121248.SAFE` / `dc690416-4594-4224-908a-ea2c85eff0d8` | B05, B06, B07, B8A, B11, B12; B02/B03/B04/B08 já locais | `3d83cc84-fc1a-4ebc-9e6c-87bab71ebdb8`, correspondência exacta | 1.086.184.466 B / 685.631.303 B |

### Cenários de transferência

**A. SAFE integral (volume exacto do catálogo).** Transferir as seis versões
L2A e os seis L1C como pacotes completos custaria **6.756.517.448 B L2A +
4.577.342.432 B L1C = 11.333.859.880 B (11,334 GB)**. Este método retransfere
bandas que já estão locais e ignora a AOI; não é recomendado. Os três L1C
Collection-1 de 2022-06-04, 2022-06-09 e 2023-09-07 totalizam
**2.346.815.562 B (2,347 GB)** se for necessário obter os SAFE completos via
CDSE. Permanecem bloqueados até validar o MTD_TL L1C.

**B. Assets COG/JP2 por HTTP Range para a AOI.** Os L2A canónicos estão
disponíveis como GeoTIFFs Cloud-Optimized no Earth Search/AWS (C1 2020/2021)
ou Planetary Computer/Azure (C1 2022/2023 e operacional 2024); o L1C público
usa assets em S3. Os assets já locais da versão canónica não devem ser
requisitados outra vez.

O `HEAD` dos assets L1C B02 JP2 públicos confirmou `Accept-Ranges: bytes`:
2020 C1 `88.023.123 B`, 2021 C1 `97.493.349 B` e 2024 operacional
`82.336.095 B`. Os caminhos públicos C1 L1C `/1/B02.jp2` de 2022-06-04,
2022-06-09 e 2023-09-07 não existem (404); os respectivos candidatos continuam
limitados aos registos CDSE/SAFE descritos acima.

Teste real em B02, sem guardar ficheiro no repositório:

| Item remoto | Tamanho total do B02 | GET com Range | Leitura AOI Rasterio | Resultado local temporário em memória |
|---|---:|---|---|---:|
| 2020 C1 PB05.00, AWS COG | 191.031.519 B | HTTP 206; `Content-Range: bytes 0-16383/191031519`; 16.384 B recebidos no teste explícito | EPSG:32733; 1×2778×2764 `uint16` | 15.356.784 B descomprimidos; GeoTIFF DEFLATE em `MemoryFile`: 10.074.574 B |
| 2022-06-09 C1 PB05.10, Azure COG | 244.413.376 B | HTTP 206; `Content-Range: bytes 0-16383/244413376`; 16.384 B recebidos no teste explícito | EPSG:32733; 1×2778×2764 `uint16` | 15.356.784 B descomprimidos; GeoTIFF DEFLATE em `MemoryFile`: 10.165.584 B |

O teste confirma que os endpoints aceitam Range e que Rasterio consegue ler a
janela da AOI. Os 16.384 B são apenas o pedido Range de verificação; não são a
transferência total provocada pela leitura Rasterio. O total de bytes de rede
da leitura GDAL não foi instrumentado, por isso não o apresento como medido.
Os GeoTIFFs de saída existiram apenas em memória e foram descartados ao fechar
`MemoryFile`.

Para planeamento de armazenamento local, as janelas já verificadas têm
2764×2778 pixels a 10 m e 1382×1390 a 20 m. À resolução nativa e `uint16`, o
perfil L2A de 10 bandas ocupa **84.478.896 B (84,48 MB) descomprimidos por AOI**.
Como B02/B03/B04/B08 já existem para quatro produtos canónicos, os novos dados
principais somam **261.164.832 B (261,16 MB) descomprimidos** nas seis
observações. Isto é volume de pixels local, não bytes transferidos: compressão,
blocos COG e intervalos HTTP alteram o total de rede. Não foi aplicada uma
proporção área-tile como se fosse uma medição.

| Cena | Bytes locais estimados para o perfil principal que falta, à resolução nativa |
|---|---:|
| 2020 C1 | 23.051.760 B — seis bandas 20 m; quatro bandas 10 m existentes |
| 2021 C1 | 84.478.896 B — dez bandas; versão local PB03 não reutilizada |
| 2022-06-04 C1 | 84.478.896 B — dez bandas; versão local PB04 não reutilizada |
| 2022-06-09 C1 | 23.051.760 B — seis bandas 20 m; quatro bandas 10 m existentes |
| 2023 C1 | 23.051.760 B — seis bandas 20 m; quatro bandas 10 m existentes |
| 2024 operacional | 23.051.760 B — seis bandas 20 m; quatro bandas 10 m existentes |

B01+B09 opcionais acrescentariam cerca de **5.122.632 B** descomprimidos nas
seis AOIs. SCL, útil para QC, já existe na versão canónica de 2020, 2022-06-09,
2023 e 2024; para QC PB05.00/PB05.10, adquirir SCL de 2021 e 2022-06-04
acrescentaria **7.683.920 B** descomprimidos. AOT+WVP não são bloqueadores;
se uma análise de QC atmosférico justificar ambos para as seis cenas, o volume
local adicional descomprimido é **184.281.408 B**. XML de produto/tile e
metadados devem acompanhar cada versão para proveniência e parâmetros, não
porque AOT/WVP sejam requisitos universais da reflectância.

**C. Método misto.** Fazer L2A por Range/COG, mantendo apenas os assets
necessários e já ausentes. Para s2cloudless, L1C C1 2020/2021 e o operacional
2024 têm XML granular público e assets AWS; os L1C C1 de 2022-06-04, 2022-06-09
e 2023-09-07 só têm, nesta verificação, candidatos CDSE com OData e conteúdo
SAFE completo. Se forem confirmados e não houver acesso a assets granulares,
esses três obrigariam a até **2,347 GB** em SAFE. Não autorizar nem transferir
esses três enquanto o MTD_TL não confirmar a igualdade literal.

O Hub ainda não implementa ingestão L1C nem este fluxo misto de fornecedores.
A autorização manual e a implementação de transferência são passos distintos;
esta auditoria não iniciou nenhum deles.

## Lista exacta para autorização manual (quando o utilizador decidir)

Esta lista é uma recomendação, não uma autorização já concedida. Para o perfil
de reflectância L2A, autorizar apenas os assets indicados e preservar os
existentes:

1. **2020 C1 PB05.00** — Earth Search item
   `S2A_T33LUL_20200719T092922_L2A`, OData
   `ac8668b6-89c4-4f77-a4b6-1459e6e5dd6f`: somente B05/B06/B07/B8A/B11/B12.
   Não adquirir novamente B02/B03/B04/B08/SCL nem baixar o SAFE inteiro.
2. **2021 C1 PB05.00** — Earth Search item
   `S2A_T33LUL_20210525T092806_L2A`, OData
   `b3b25171-4a9a-4cfe-96c3-2e90c9ada0e0`: as dez bandas principais; SCL
   apenas se requerido para QC. O L1C exacto foi confirmado.
3. **2022-06-04 C1 PB05.10** — PC STAC item
   `S2B_MSIL2A_20220604T090559_R050_T33LUL_20240630T011858`, OData
   `4b435442-615e-4159-a245-693d2fdcd258`: as dez bandas principais; SCL para
   QC, se requerido. A aquisição L2A pode ser autorizada sem afirmar que o L1C
   candidato já está confirmado.
4. **2022-06-09 piloto C1 PB05.10** — já existe localmente como
   `S2A_MSIL2A_20220609T090601_R050_T33LUL_20240619T205636`, OData
   `ed5ad5c4-1158-4be1-a32c-8966f2406017`: somente B05/B06/B07/B8A/B11/B12;
   não duplicar as quatro bandas 10 m ou SCL.
5. **2023-09-07 C1 PB05.10** — já existe localmente como
   `S2B_MSIL2A_20230907T090559_R050_T33LUL_20240916T152818`, OData
   `730d5e24-f0ab-4330-b3bb-ac056c42c931`: somente as seis bandas 20 m em falta.
6. **2024-08-02 operacional PB05.11** — já existe localmente como
   `S2B_MSIL2A_20240802T090559_R050_T33LUL_20240802T121248`, OData
   `dc690416-4594-4224-908a-ea2c85eff0d8`: somente as seis bandas 20 m em falta.

Para s2cloudless, e só depois da decisão de o incluir, os L1C de autorização
manual com correspondência exacta comprovada são: 2020 PB05.00
`eff073b6-a457-4968-802f-0632604e578c`, 2021 PB05.00
`2f4860ce-9fb9-4642-9085-424ccd9b72ed` e 2024 PB05.11
`3d83cc84-fc1a-4ebc-9e6c-87bab71ebdb8`. **Não autorizar ainda** os candidatos
L1C de 2022-06-04 (`2835c325-b9fc-408d-b359-efb27145852b`), 2022-06-09
(`13b7aedf-b40e-4aa5-9dc9-127cab8dff21`) nem 2023-09-07
(`d2afd448-902d-4556-b3bb-0983e65d3b6d`): falta o `TILE_ID` literal do MTD_TL.

**Restrições mantidas:** nenhum produto foi autorizado; nenhum SAFE integral
foi descarregado; nenhum raster, catálogo ou produto canónico foi alterado ou
eliminado; nenhum pipeline foi executado. Os testes Range foram leituras
selectivas limitadas e não uma aquisição persistente. Não marcar como
`analysis_ready` até todos os assets exigidos para o perfil escolhido existirem,
passarem validação e conservarem metadados/rastreabilidade.

## Fontes consultadas

- Inventário local: `metadata/sentinel2_timeseries.json` e
  `data/geourban/imagery/sentinel2/{2020,2022}/`.
- AOI: `data/geourban/aoi-central-luanda-pilot.geojson`.
- Copernicus, descrição dos baselines e das versões Collection-1:
  `https://documentation.dataspace.copernicus.eu/Data/Others/Sentinel2_baseline.html`.
- Copernicus, proveniência e disponibilidade L2A por origem/baseline:
  `https://documentation.dataspace.copernicus.eu/Data/Others/Sentinel2_L2A_baseline.html`.
- ESA SentiWiki, âmbito temporal, melhorias e baselines de Collection-1:
  `https://sentiwiki.copernicus.eu/web/s2-processing`.
- Nota oficial PB05.11:
  `https://dataspace.copernicus.eu/news/2024-7-19-deployment-sentinel-2-processing-baseline-version-0511-23-july`.
- Planetary Computer STAC: `https://planetarycomputer.microsoft.com/api/stac/v1`.
- Earth Search STAC C1: `https://earth-search.aws.element84.com/v1`.
- Copernicus Data Space OData:
  `https://catalogue.dataspace.copernicus.eu/odata/v1/Products`.
- XMLs L2A `MTD_MSIL2A.xml`/`MTD_TL.xml` lidos dos assets de metadados STAC;
  MTD_TL L1C lido por HTTP Range no bucket público AWS para 2020, 2021 e 2024.
  Não foram obtidos rasters completos.
