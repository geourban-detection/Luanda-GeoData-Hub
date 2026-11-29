# Luanda GeoData Hub — resumo do repositório

**Actualizado:** 29 de novembro de 2026  
**Âmbito:** repositório Luanda-GeoData-Hub; o SatView é um projecto separado.

## Em poucas palavras

O Luanda GeoData Hub é um backend Python para catalogar, adquirir,
processar e disponibilizar dados geoespaciais de Luanda. A API usa FastAPI;
os dados de catálogo activos são guardados em SQLite; os rasters e outros
produtos ficam organizados sob `data/`. O SatView consome a API para apresentar
mapas, mas não faz parte deste repositório.

## Componentes principais

| Caminho | Responsabilidade |
|---|---|
| `app/api/routes/` | Endpoints de saúde, catálogo, aquisições, imagens, tiles e distribuição |
| `app/catalog/` | Modelos, catálogo e disponibilidade de produtos locais |
| `app/acquisition/` | Resolução e aquisição controlada de activos |
| `app/providers/` | Integrações com catálogos/provedores STAC |
| `app/processing/` | Radiometria, qualidade SCL e processamento raster |
| `scripts/` | Tarefas operacionais de descoberta, validação, registo e processamento |
| `tests/` | Testes unitários e de integração |
| `data/` | Dados de origem, produtos processados, catálogo e cache locais |
| `metadata/` | Manifestos, inventários e planos de aquisição |
| `report/` | Relatórios organizados por tema |
| `docs/` | Guias de utilização e documentação de apoio |

## Tecnologias e execução

- Python suportado: `>=3.11,<3.15` (o ambiente local foi configurado com Python 3.14).
- API: FastAPI e Uvicorn.
- Geoespacial: Rasterio, GDAL, GeoPandas, Shapely e PyProj.
- Catálogo activo: SQLite. PostgreSQL/PostGIS está preparado no Docker Compose,
  mas não substitui automaticamente o catálogo SQLite.
- Configuração local: `.env`, que não deve ser partilhado nem adicionado ao Git.

Para executar o Hub numa instalação Windows já preparada, a partir da raiz:

```powershell
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --host 127.0.0.1 --port 8001
```

O porto `8001` é usado quando o Hub serve o SatView local no porto `8000`.
Para execução independente, consulte o [README principal](../README.md) e a
rota `/docs` depois de iniciar a API.

## Sentinel-2: estado e interpretação

Os relatórios registam pilotos locais para 2020 e 09/06/2022, com produtos de
reflectância BOA Float32 validados para as bandas RGB/NIR disponíveis. B02,
B03, B04 e B08 têm resolução nativa de 10 m; o SCL original tem 20 m. A
visualização pode ajustar o contraste para o ecrã, mas isso não altera os
rasters científicos.

A série histórica planeada tem seis observações anuais de 2020 a 2025 e um
piloto adicional de 09/06/2022. A observação anual de 2022 é 04/06/2022; não
deve ser confundida com o piloto. Baselines diferentes (por exemplo, PB03/PB04
legados e Collection-1) não devem ser misturados como se fossem o mesmo
produto canónico. Consulte o [plano histórico](./sentinel2/FASE3_1_HISTORICAL_SERIES_ACQUISITION_PLAN.md)
e o [manifesto JSON](../metadata/acquisition_plans/GEODATA_SENTINEL2_HISTORICAL_SERIES_2020_2025.json).

## Limitações importantes

- A área central GeoUrban é uma área de estudo/piloto, não o limite oficial de
  toda a província de Luanda. O polígono Taki do SatView é uma área separada.
- Uma série com uma observação anual não controla totalmente diferenças
  sazonais, condições atmosféricas ou variação entre sensores.
- Nem todas as bandas espectrais estão disponíveis localmente para todas as
  observações planeadas; consulte os estados nos manifestos antes de qualquer
  análise ou aquisição.
- Uma autorização de aquisição não garante que o provedor permita o acesso.
- Não foi demonstrada equivalência pixel a pixel entre os produtos locais e o
  Google Earth Engine (GEE). É necessária comparação controlada da mesma cena,
  bandas, escala, grelha, máscara e reamostragem.
- Dados OSM são comunitários; limites históricos não devem ser tratados como
  divisão administrativa oficial actual sem validação externa.

## Cuidados antes de operar

- Não execute scripts de aquisição ou endpoints de download sem confirmar
  produto, baseline, autorização, acesso ao provedor e destino local.
- Não descarregue SAFE completos como alternativa automática a um activo
  bloqueado.
- Preserve os originais, manifestos, hashes e proveniência; não altere produtos
  científicos validados sem uma nova versão e validação.
- Não confunda visualização RGB/contraste com melhoria de resolução ou com
  validação científica.

## Onde encontrar mais

- [Índice temático de relatórios](./README.md)
- [README de instalação e arquitectura](../README.md)
- [Guia de utilização](../docs/GUIA_DE_UTILIZACAO.md)
- [Manifesto do plano histórico](../metadata/acquisition_plans/GEODATA_SENTINEL2_HISTORICAL_SERIES_2020_2025.json)
