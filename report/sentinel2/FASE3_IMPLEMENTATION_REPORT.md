# Fase 3.0 — Relatório de implementação

Data: 29-11-2026

## Implementação

Foram criados ou adaptados:

- `app/processing/radiometry.py`: conversão DN para reflectância BOA Float32 com metadados por banda.
- `app/processing/scl_quality.py`: máscaras independentes derivadas do SCL e política configurável.
- `scripts/process_pilot_phase3.py`: processamento reprodutível dos pilotos 2020 e 2022.
- `scripts/prepare_pilot_hydrography.py`: recorte e normalização da hidrografia OSM à AOI piloto.
- `app/api/routes/distribution.py`: contrato de distribuição `/api/v1/catalog`.
- Testes unitários e de integração para radiometria, SCL e distribuição.

## Resultados Sentinel-2

Os dois pilotos estão em estado `ready_partial`:

- Bandas disponíveis: B02, B03, B04 e B08.
- Bandas em falta: B05, B06, B07, B8A, B11 e B12.
- CRS: EPSG:32733.
- Resolução espectral: 10 m.
- Tipo científico: reflectância BOA Float32.
- DN e rasters originais não foram alterados.

Estatísticas calculadas sobre o SCL alinhado à grelha espectral:

| Cena | Pixels | Dados válidos | Nuvens | Sombras | Água | Incertos | Inválidos |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2020-07-19 | 7.678.392 | 99,0394% | 0,0043% | 0% | 26,4105% | 0,37998% | 1,34419% |
| 2022-06-09 | 7.678.392 | 99,0394% | 0,0026% | 0% | 26,2824% | 0,37070% | 1,32757% |

Todos os COGs gerados passaram `cog_validate` sem erros ou avisos.

Apenas metadados XML oficiais foram adquiridos para o piloto de 2022. O
`MTD_MSIL2A.xml` confirma quantificação 10000 e offset -1000. Os XMLs foram
arquivados em `metadata/`; o SHA-256 do XML de produto é
`0733f5a8979ee7d177b22028a3a0d91ac822d505379a85ca14e63275f3a8b2ad`.

## Resultados hidrográficos

Foi utilizada a hidrografia OSM já preservada no Hub e aplicado o recorte à AOI
oficial `data/geourban/aoi-central-luanda-pilot.geojson`.

- Feições: 539.
- Hidrografia cartografada natural: 302.
- Drenagem artificial cartografada: 237.
- Geometria: 531 LineString e 8 MultiLineString.
- CRS: EPSG:4326.
- Licença: ODbL.
- Atribuição: OpenStreetMap contributors.
- GeoPackage:
  `data/processed/hydrography/osm/geourban-pilot-waterways.gpkg`.

Não foram inventadas feições nem incluídas drenagens inferidas por modelo.

## Distribuição

Endpoints adicionados:

- `GET /api/v1/catalog/scenes`
- `GET /api/v1/catalog/scenes/{scene_id}`
- `GET /api/v1/catalog/scenes/{scene_id}/assets`
- `GET /api/v1/catalog/scenes/{scene_id}/assets/{category}/{name}`
- `GET /api/v1/catalog/scenes/{scene_id}/quality`
- `GET /api/v1/catalog/hydrography`
- `GET /api/v1/catalog/hydrography/{dataset_id}`

Foi testado um COG real em HTTP com `Range: bytes=0-16383`. O servidor devolveu:

- `HTTP 206 Partial Content`
- `Accept-Ranges: bytes`
- `Content-Length: 16384`
- `Content-Range: bytes 0-16383/16629366`

## Comandos executados

```powershell
.\.venv\Scripts\python.exe scripts\process_pilot_phase3.py
.\.venv\Scripts\python.exe scripts\prepare_pilot_hydrography.py
.\.venv\Scripts\python.exe -m pytest tests/test_radiometry.py tests/test_scl_quality.py tests/test_phase3_distribution.py tests/test_phase22_pilot.py -q
```

Resultado dos testes: 12 aprovados.

## Estado final

- Implementado e executado: radiometria parcial, máscaras SCL, COGs, previews, hidrografia piloto e API.
- Implementado e validado: testes unitários, integração e HTTP Range.
- Bloqueado por dados: bandas B05/B06/B07/B8A/B11/B12 e s2cloudless.
- Não adquirido: novos rasters Sentinel-2 ou SAFE completos.

## Validação Fase 3.0.1

Foi executada uma auditoria independente dos produtos reais. O relatório completo
está em [FASE3_0_1_SCIENTIFIC_VALIDATION.md](FASE3_0_1_SCIENTIFIC_VALIDATION.md).

- Os oito rasters de reflectância recalculados correspondem aos produtos gerados.
- Todos os COGs refletância/máscara validados correspondem aos rasters intermédios.
- Na grelha original de 20 m, os dois pilotos têm 98,9681% de dados válidos.
- Na grelha alinhada de 10 m, ambos têm 99,0394%; a coincidência deriva de
  73.760 pixels NoData numa grelha comum reamostrada por vizinho mais próximo.
- O GeoPackage piloto tem 539 feições, 302 naturais e 237 artificiais.
- Foi criada a versão projetada EPSG:32733.
- Foram gerados previews RGB e falsa cor.
- Foram resolvidos 12 ativos reais no manifesto de aquisição.
- Nenhum ativo está aprovado ou foi descarregado.

## Actualização dos pilotos — 30-11-2026

Na cópia actual, as bandas espectrais base e SCL foram adquiridas por recorte da
AOI para as mesmas duas cenas. Com as seis bandas de 20 m adquiridas na etapa
anterior, cada piloto dispõe agora de B02, B03, B04, B05, B06, B07, B08, B8A,
B11 e B12, mais SCL. As bandas mantêm a resolução nativa (10 ou 20 m).

A pipeline foi executada novamente: DN convertido para BOA Float32 usando
quantificação 10000 e offset -1000, COGs de reflectância, SCL e sete máscaras de
qualidade por cena. Os **36 COGs passaram `cog_validate` sem erros ou avisos**.
Os dois produtos continuam `ready_partial`: são pilotos de duas datas e não
constituem análise temporal nem detecção de mudança. Ver os registos auditáveis
em `metadata/acquisition_plans/FASE3_CORE_EXECUTION.json` e
`metadata/acquisition_plans/FASE3_CORE_PROCESSING.json`, e o resumo em
`FASE3_1_ACQUISITION_REPORT.md`.
