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

Foram encontrados candidatos L1C para as seis observações únicas. A igualdade
literal entre `L1C_TILE_ID` L2A e metadados L1C foi confirmada para quatro delas;
em duas (2022-06-09 e 2023-09-07), o produto CDSE listado como `Online=true` ainda
precisa de confirmação no metadado granular L1C autenticado. `Online=true` apenas
indica que o produto consta disponível no catálogo: não significa que tenha sido
autorizado no Hub, que os ficheiros de imagem tenham sido descarregados ou que
tenham sido validados localmente. Nenhum download de imagens foi iniciado.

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
pela quantificação. **Corrigi os metadados, sem alterar os rasters:** no piloto
2020, o `metadata.json` agora regista `quantification_value=10000` e
`boa_add_offset=-1000` no nível da cena e nas bandas B02/B03/B04/B08. O SCL
continua sem parâmetros radiométricos. `radiometric_transform=none` mantém-se:
os DN dos originais não foram transformados.

## L1C e elegibilidade para s2cloudless

O s2cloudless oficial requer B01, B02, B04, B05, B08, B8A, B09, B10, B11 e B12
L1C. Não há ficheiros L1C locais, nem os pacotes `s2cloudless` ou `lightgbm`
instalados. As quatro bandas L2A disponíveis não substituem essas dez entradas.

### Correspondência L1C verificada

Extraí `L1C_TILE_ID`, `TILE_ID` e `SENSING_TIME` dos metadados granulares XML
L2A. Comparei `L1C_TILE_ID` com `s2:granule_id` e `s2:product_uri` dos itens
L1C Earth Search, e li o `metadata.xml` granular L1C correspondente no bucket
AWS público. Para os candidatos CDSE, comparei a identidade codificada no
`L1C_TILE_ID` com `Name`, `ContentDate` e `Online` do produto OData. Uma
coincidência apenas por data/plataforma/tile não foi aceite como identidade do
produto.

| Observação L2A | `L1C_TILE_ID` declarado pelo L2A | Correspondência L1C | Resultado |
|---|---|---|---|
| Anual 2020-07-19 (canónica) | `S2A_OPER_MSI_L1C_TL_MTI__20200719T113713_A026502_T33LUL_N02.09` | Earth Search `S2A_33LUL_20200719_0_L1C`; `s2:granule_id` igual e product URI N0209 com a mesma geração | Exacta, verificada |
| Piloto 2020-07-19 (duplicado) | `S2A_OPER_MSI_L1C_TL_S2RP_20230323T203235_A026502_T33LUL_N05.00` | AWS S3 `.../2020/7/19/1/metadata.xml`; `TILE_ID` igual. OData CDSE `eff073b6-a457-4968-802f-0632604e578c` tem product URI/generation correspondentes | Exacta, verificada; versão reprocessada alternativa, não canónica |
| Anual 2021-05-25 | `S2A_OPER_MSI_L1C_TL_VGS2_20210525T111552_A030935_T33LUL_N03.00` | Earth Search `S2A_33LUL_20210525_0_L1C`; `s2:granule_id` igual e product URI N0300 com a mesma geração | Exacta, verificada |
| Anual 2022-06-04 | `S2B_OPER_MSI_L1C_TL_2BPS_20220604T112124_A027389_T33LUL_N04.00` | Earth Search `S2B_33LUL_20220604_0_L1C`; `s2:granule_id` igual e product URI N0400 com a mesma geração | Exacta, verificada |
| Piloto 2022-06-09 | `S2A_OPER_MSI_L1C_TL_S2RP_20240619T150948_A036369_T33LUL_N05.10` | CDSE `13b7aedf-b40e-4aa5-9dc9-127cab8dff21`; nome do SAFE contém data, tile, baseline e geração correspondentes | Candidato compatível; MTD_TL do L1C não foi obtido para igualdade literal |
| Anual 2023-09-07 | `S2B_OPER_MSI_L1C_TL_S2RP_20240916T132855_A033967_T33LUL_N05.10` | CDSE `d2afd448-902d-4556-b3bb-0983e65d3b6d`; nome do SAFE contém data, tile, baseline e geração correspondentes | Candidato compatível; MTD_TL do L1C não foi obtido para igualdade literal |
| Anual 2024-08-02 | `S2B_OPER_MSI_L1C_TL_2BPS_20240802T111232_A038686_T33LUL_N05.11` | Earth Search `S2B_33LUL_20240802_0_L1C`; `s2:granule_id` igual e product URI N0511 com a mesma geração | Exacta, verificada |

O acesso anónimo ao índice OData dos nós do CDSE devolveu 401 ao tentar
inspeccionar os XMLs internos dos produtos. Por isso, os candidatos CDSE de
2022-06-09 e 2023-09-07 ainda não satisfazem a confirmação independente pelo
`TILE_ID` do próprio MTD_TL L1C. Não os tratar como correspondências
definitivamente verificadas.
Os itens Earth Search alternativos de 2022-06-09 (N04.00) e 2023-09-07
(N05.09) **não** correspondem aos `L1C_TILE_ID` N05.10 indicados pelo L2A.

### Duplicação de 2020 e versão canónica

As entradas anual e piloto de 2020 representam a mesma observação: S2A,
2020-07-19, tile T33LUL, órbita relativa R050 e início de aquisição
09:06:01.024Z. Não são duas datas para uma composição temporal. São produtos
L2A distintos: a série anual usa baseline 02.12 (product URI N0212, lineage L1C
N02.09), enquanto o piloto usa baseline 05.00 (product URI N0500, lineage L1C
N05.00).

**Versão canónica para a série temporal da Fase 3.0:** a entrada anual
`S2A_MSIL2A_20200719T090601_R050_T33LUL_20200816T170838`. É a fonte já
seleccionada e identificada no inventário anual, e a respectiva relação L2A→L1C
foi confirmada por igualdade de `L1C_TILE_ID`/`s2:granule_id`. A versão piloto
N0500 mantém-se intacta como produto alternativo e para compatibilidade com os
activos existentes; não será registada como uma segunda observação nem será
adquirido um segundo L1C de 2020. A escolha não declara o baseline 02.12
superior: fixa apenas uma única versão rastreável para a série.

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

Esta tabela é uma estimativa técnica, **não um pedido de autorização nem uma
ordem de download**. As seis linhas representam seis datas únicas: a versão
piloto de 2020 foi consolidada com a entrada anual, sem duplicar a aquisição.
O L1C requisitado para s2cloudless contém B01, B02, B04, B05, B08, B8A, B09,
B10, B11 e B12. O pacote L2A listado é apenas o complemento que falta localmente:
B01, B05, B06, B07, B8A, B09, B11, B12, AOT e WVP.

| Data / observação | L1C: ID e fornecedor | L1C: tamanho observado / método | L2A: ID e fornecedor | L2A em falta: tamanho / método | Estimativa AOI* |
|---|---|---:|---|---:|---:|
| 2020-07-19 anual canónica | `S2A_33LUL_20200719_0_L1C` — Earth Search/AWS | 444.756.032 B; 10 assets S3 individuais | `S2A_MSIL2A_20200719T090601_R050_T33LUL_20200816T170838` — Planetary Computer | 433.008.443 B; 10 assets | 55,4 MB |
| 2021-05-25 anual | `S2A_33LUL_20210525_0_L1C` — Earth Search/AWS | 474.232.241 B; 10 assets S3 individuais | `S2A_MSIL2A_20210525T090601_R050_T33LUL_20210605T183117` — Planetary Computer | 455.119.444 B; 10 assets | 58,6 MB |
| 2022-06-04 anual | `S2B_33LUL_20220604_0_L1C` — Earth Search/AWS | 469.248.705 B; 10 assets S3 individuais | `S2B_MSIL2A_20220604T090559_R050_T33LUL_20220605T004429` — Planetary Computer | 431.185.408 B; 10 assets | 56,8 MB |
| 2022-06-09 piloto | `13b7aedf-b40e-4aa5-9dc9-127cab8dff21` — Copernicus Data Space | 804.955.292 B; pacote SAFE completo | `S2A_MSIL2A_20220609T090601_R050_T33LUL_20240619T205636` — Planetary Computer | 546.192.559 B; 10 assets | 85,3 MB |
| 2023-09-07 anual | `d2afd448-902d-4556-b3bb-0983e65d3b6d` — Copernicus Data Space | 741.806.627 B; pacote SAFE completo | `S2B_MSIL2A_20230907T090559_R050_T33LUL_20240916T152818` — Planetary Computer | 526.235.016 B; 10 assets | 80,0 MB |
| 2024-08-02 anual | `S2B_33LUL_20240802_0_L1C` — Earth Search/AWS | 409.462.895 B; 10 assets S3 individuais | `S2B_MSIL2A_20240802T090559_R050_T33LUL_20240802T121248` — Planetary Computer | 534.129.379 B; 10 assets | 59,5 MB |

Os quatro IDs Earth Search são itens STAC L1C cujos `s2:granule_id` coincidem
com o `L1C_TILE_ID` L2A. Os dois UUIDs CDSE correspondem aos candidatos
provisórios da tabela anterior; os tamanhos são de produto completo publicados
no OData, não tamanhos medidos por banda. Total planeado: **6,27 GB** de
transferência de tile/assets se os assets forem obtidos integralmente, incluindo
os dois SAFE completos. O subtotal L1C é 3,344 GB e o subtotal dos dez assets
L2A em falta é 2,926 GB.

**Método previsto:** nos itens Earth Search, obter apenas os dez assets L1C
requeridos de S3; nos L2A, usar os dez assets STAC do Planetary Computer, com URL
assinada. Os cabeçalhos `HEAD` de amostra nos dois fornecedores confirmaram
`Accept-Ranges: bytes`, permitindo testar leitura parcial por AOI antes de
processar em lote. O Hub ainda não implementa
ingestão L1C nem este fluxo misto de fornecedores. Para os dois produtos CDSE,
a transferência actualmente quantificada é o SAFE completo via OData
autenticado; acesso apenas aos ficheiros/bandas dentro do SAFE requer
credenciais e uma implementação específica.

**Estimativa para AOI:** área projectada 760,48 km²; os ficheiros Sentinel
consultados cobrem aproximadamente 109,8 × 109,8 km. Aplicando a proporção
areal de 6,31% aos bytes integrais observados, estima-se cerca de **395,7 MB**
para leitura/transferência selectiva de pixels da AOI (L1C: 211,0 MB; L2A:
184,6 MB). É uma aproximação proporcional, não uma medição de download: a
compressão JPEG2000/TIFF, os blocos internos, pedidos de intervalo e metadados
alteram o volume real. **Se os dois SAFE forem descarregados integralmente, só
esses pacotes somam 1,547 GB**, independentemente do tamanho da AOI; não aplicar
a estimativa de 395,7 MB a esse método bulk.

## Autorização e sequência recomendada

Para processar o perfil completo, autorizar manualmente e adquirir, sem substituir
os originais:

1. Resolver a autenticação/leitura dos metadados granulares dos dois produtos
   CDSE provisórios e confirmar a igualdade literal do `L1C_TILE_ID`.
2. Autorizar/adquirir apenas os seis L1C correspondentes às seis observações
   únicas, usando a tabela de transferência e escolhendo explicitamente entre
   transferir assets por AOI ou pacotes SAFE completos.
3. Para cada versão L2A escolhida, obter **B01, B05, B06, B07, B8A, B09, B11,
   B12**, AOT, WVP e XML do produto. Preservar a versão canónica de 2020 e as
   outras versões indicadas na matriz.
4. Manter no relatório os hashes históricos discordantes; a revalidação actual
   e o seu método já estão documentados acima.

**Não iniciar downloads nem o pipeline completo** até a correspondência dos dois
produtos CDSE estar confirmada e a aquisição ser autorizada manualmente. Nenhuma
imagem foi descarregada para esta auditoria. Nenhuma cena pode ser marcada como
`analysis_ready` antes dos activos serem adquiridos e validados. Um eventual
perfil parcial com os dados actuais deve permanecer `ready_partial`; não produz
probabilidade s2cloudless nem substitui bandas L2A em falta.

## Fontes consultadas

- Inventário local: `metadata/sentinel2_timeseries.json` e
  `data/geourban/imagery/sentinel2/{2020,2022}/`.
- Catálogo local: SQLite do Hub, registos das cinco cenas anuais.
- AOI: `data/geourban/aoi-central-luanda-pilot.geojson`.
- Planetary Computer STAC: `https://planetarycomputer.microsoft.com/api/stac/v1`.
- Earth Search STAC: `https://earth-search.aws.element84.com/v1`.
- Copernicus Data Space OData: `https://catalogue.dataspace.copernicus.eu/odata/v1/Products`.
- Índice de nós OData consultado sem descarregar ficheiros de imagem:
  `https://download.dataspace.copernicus.eu/odata/v1/Products`.
- XMLs de produto L2A obtidos dos assets de metadados STAC, sem descarregar bandas
  de imagem.
