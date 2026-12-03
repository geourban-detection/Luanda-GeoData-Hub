# Fase 3.1 — aquisição piloto concluída

**Data:** 30-11-2026  
**Âmbito:** duas cenas Sentinel-2 L2A, activos originais e processamento piloto.

## Resultado

Foram obtidos e verificados 12 activos autorizados individualmente, lendo os
COGs remotos por intervalos e recortando-os à área de interesse. O tamanho local
total é **32.446.300 bytes (30,94 MiB)**. A leitura remota evitou copiar os
745.265.524 bytes das fontes completas. Todos os rasters resultantes estão em
EPSG:32733, com resolução de 20 m, e têm SHA-256 registado.

| Cena | Bandas locais | Estado no catálogo |
|---|---|---|
| `S2A_T33LUL_20200719T092922_L2A` | B05, B06, B07, B8A, B11, B12 | `ready_partial` após completar o piloto |
| `S2A_MSIL2A_20220609T090601_R050_T33LUL_20240619T205636` | B05, B06, B07, B8A, B11, B12 | `ready_partial` após completar o piloto |

Para permitir executar a pipeline nesta cópia, foram ainda recortados B02,
B03, B04, B08 e SCL para as mesmas cenas: **10 activos**, 81.027.242 bytes
(77,3 MiB), todos com hash registado. As bandas-base têm 10 m; SCL tem 20 m.
Somados aos 12 activos anteriores, os rasters originais locais ocupam
113.473.542 bytes (108,2 MiB).

## Processamento executado

As duas cenas foram convertidas de DN para reflectância BOA Float32 usando
quantificação 10000 e offset -1000, conforme a evidência radiométrica da
[análise de lacunas](./FASE3_0_DATA_GAP_ANALYSIS.md). Foram gerados COGs para as
10 bandas espectrais disponíveis, SCL e sete máscaras de qualidade por cena;
**todos os 36 COGs passaram `cog_validate` sem erros ou avisos**. Também foram
geradas quatro pré-visualizações RGB/falsa cor. As bandas de 20 m continuam na
sua grelha nativa e não foram reamostradas para fingir alinhamento com 10 m.

| Cena | Bandas espectrais | Dados SCL válidos | Nuvens SCL | Água SCL |
|---|---:|---:|---:|---:|
| 2020-07-19 | 10 | 99,0394% | 0,0043% | 26,4105% |
| 2022-06-09 | 10 | 99,0394% | 0,0026% | 26,2824% |

Os registos de execução, caminhos, perfis, tamanhos, fontes e hashes estão em
`metadata/acquisition_plans/FASE3_1_EXECUTION.json` e
`metadata/acquisition_plans/FASE3_CORE_EXECUTION.json`. Os rasters e produtos
processados são dados locais ignorados pelo Git.

## Reproduzir no Linux com Docker

Com Docker Compose instalado, execute a partir da raiz do repositório. O UID/GID
do utilizador actual mantém os ficheiros graváveis fora do container:

```bash
docker compose run --rm --user "$(id -u):$(id -g)" \
  -v "$PWD/scripts:/app/scripts:ro" \
  -v "$PWD/metadata:/app/metadata" api \
  python scripts/acquire_phase3_core_assets.py --execute-pilot-assets

docker compose run --rm --user "$(id -u):$(id -g)" \
  -v "$PWD/scripts:/app/scripts:ro" \
  -v "$PWD/metadata:/app/metadata" api \
  python scripts/process_pilot_phase3.py
```

## Limites actuais

Os dois pilotos agora têm as dez bandas espectrais previstas e produtos COG
validados; o catálogo marca-os `ready_partial` porque ainda são apenas duas
cenas piloto e a análise de mudança temporal não está implementada nem ligada à
GeoUrban. As bandas de 10 m e 20 m mantêm grelhas diferentes. Antes de qualquer
comparação pixel a pixel será necessário definir e validar a estratégia de
harmonização espacial e temporal. Os resultados SCL são métricas de máscara,
não uma avaliação independente da exactidão da classificação.
