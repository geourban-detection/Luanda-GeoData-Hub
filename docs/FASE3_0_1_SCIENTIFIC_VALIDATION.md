# Fase 3.0.1 — Validação científica

Data: 29-11-2026

## Resultado geral

A auditoria independente dos produtos locais terminou sem defeitos demonstrados.
Não foram modificados nem eliminados rasters originais; não foi iniciado qualquer
download integral Sentinel-2.

## Radiometria

Os dois pilotos aplicam `Q=10000` e `offset=-1000` por banda. A conversão
recomputada corresponde pixel a pixel aos rasters Float32 gerados e aos respetivos
COGs. Os originais permanecem `uint16` com DN 0 como NoData.

| Cena | Banda | Mínimo | Máximo | Média | Mediana |
|---|---|---:|---:|---:|---:|
| 2020 | B02 | 0.0272 | 2.1848 | 0.0790 | 0.0774 |
| 2020 | B03 | 0.0366 | 0.9088 | 0.1047 | 0.1074 |
| 2020 | B04 | 0.0288 | 0.6960 | 0.1276 | 0.1378 |
| 2020 | B08 | 0.0168 | 1.7912 | 0.1722 | 0.2036 |
| 2022 | B02 | 0.0035 | 0.6064 | 0.0781 | 0.0750 |
| 2022 | B03 | 0.0211 | 0.6624 | 0.1006 | 0.1042 |
| 2022 | B04 | 0.0155 | 0.6776 | 0.1222 | 0.1332 |
| 2022 | B08 | 0.0105 | 0.7488 | 0.1713 | 0.2062 |

Não foi aplicado clipping 0–1. Os valores superiores a 1 correspondem à aplicação
literal da fórmula e podem representar ruído, saturação ou valores altos da
imagem; não são automaticamente corrompidos.

No piloto de 2020 existe um único pixel B02 com reflectância superior a 1:

- Linha/coluna 10 m: 1831/46.
- Quantidade: 1 em 7.678.392 pixels (aproximadamente `1,302356 × 10^-5%`).
- Coordenada EPSG:32733: (302425, 9019655).
- Coordenada WGS84 aproximada: 13.203404 E, -8.864462 N.
- Valor máximo de reflectância: 2,1847999.
- Classe SCL nativa e alinhada: 5 — Not Vegetated.

Não se aplicou clipping nem se alterou o raster por este resultado isolado.

## Qualidade SCL

Na grelha nativa de 20 m:

| Cena | Pixels 20 m | Válidos | Nuvens | Sombras | Água | Incertos | NoData |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2020 | 1.920.980 | 98,9681% | 0,00432% | 0% | 26,3915% | 0,37970% | 1,0319% |
| 2022 | 1.920.980 | 98,9681% | 0,00255% | 0% | 26,2635% | 0,37044% | 1,0319% |

Na grelha reamostrada por vizinho mais próximo para 10 m:

| Cena | Pixels 10 m | Válidos | Nuvens | Sombras | Água | Incertos | NoData |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2020 | 7.678.392 | 99,0394% | 0,00432% | 0% | 26,4105% | 0,37998% | 0,9606% |
| 2022 | 7.678.392 | 99,0394% | 0,00255% | 0% | 26,2824% | 0,37070% | 0,9606% |

A igualdade de 99,0394% resulta da reamostragem do SCL: ambos os pilotos têm
73.760 pixels NoData sobre uma grelha 10 m comum. Não há reutilização de uma
mascara estrangeira; os resultados foram recalculados a partir dos SCL originais.

A classe 2 não é sombra; representa superfície escura ou ambígua. A classe 3 é
sombra de nuvem. Classes 8–10 representam nuvens, e a classe 6 permanece água
separada de NoData e da mascara inválida.

## COGs e previews

Todos os COGs cientificos validados são estrutura COG válida, sem erros ou
avisos, e os pixels correspondem aos rasters intermédios. Foram gerados previews
RGB e falsa cor no diretório `phase3/previews`.

## Hidrografia

O GeoPackage original EPSG:4326 contém 539 feições válidas:

- 302 naturais/cartografadas.
- 237 artificiais/cartografadas.
- 531 LineString e 8 MultiLineString.
- Limites: 13.20–13.45 E, -8.95–-8.747 N.

Foi criada uma versão EPSG:32733 com os mesmos 539 atributos e geometrias,
sem feições inferidas.

## Aquisição

Foi criado o manifesto
`metadata/acquisition_plans/FASE3_1_PILOT_BANDS_MANIFEST.json`.

- 12 ativos propostos.
- 6 ativos Earth Search/AWS para 2020.
- 6 ativos Planetary Computer/Azure para 2022.
- Todos em `pending_approval`.
- Nenhum download Sentinel-2 foi iniciado.
- Nenhum SAFE completo foi adquirido.
