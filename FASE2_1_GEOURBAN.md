# GeoUrban — Fase 2.1: inventário expandido Sentinel-2 2020–2025

**Data:** 28 de novembro de 2026
**Estado:** inventário de catálogo concluído; aquisição de novos candidatos pendente

## 1. Área e fornecedores

Foi usada a AOI oficial:

- `data/geourban/aoi-central-luanda-pilot.geojson`
- EPSG:4326
- área calculada: 760,449632913002 km²
- limites: 13.20–13.45 longitude; -8.95–-8.70 latitude

Fornecedores pesquisados:

- Element84 Earth Search;
- Microsoft Planetary Computer;
- Copernicus Data Space identificado como não configurado nesta pesquisa.

Não foram descarregadas imagens novas nesta fase.

## 2. Inventário pesquisado

O manifesto consolidado foi criado em:

- `data/geourban/sentinel2_inventory_2020_2025.json`

Os resultados deduplicados foram contabilizados por ano:

| Ano | Candidatos catalogados | Elegíveis já medidos | Primárias | Restritas | Insuficientes | Pendentes de SCL |
|---:|---:|---:|---:|---:|---:|---:|
| 2020 | 30 | 3 | 2 | 1 | 0 | 27 |
| 2021 | 30 | 1 | 1 | 0 | 0 | 29 |
| 2022 | 30 | 1 | 1 | 0 | 0 | 29 |
| 2023 | 30 | 1 | 1 | 0 | 0 | 29 |
| 2024 | 30 | 1 | 1 | 0 | 0 | 29 |
| 2025 | 45 | 3 | 2 | 0 | 1 | 42 |

## 3. Distribuição temporal

A pesquisa mostrou candidatas em maio, junho, julho, agosto e setembro em todos os anos.

Por ano existem aproximadamente seis observações por mês no inventário antes da deduplicação e distribuição por fornecedor. Os candidatos já medidos não estão distribuídos uniformemente:

- 2020: medições em junho e julho;
- 2021: medição em maio;
- 2022: medição em junho;
- 2023: medição em setembro;
- 2024: medição em agosto;
- 2025: medições em maio e junho.

Portanto, ainda não existe uma janela uniformemente observada para os seis anos. 2021–2024 possuem apenas uma cena cada já validada localmente.

## 4. Qualidade já medida

As frações locais SCL já disponíveis são:

| Ano | Cena | Nuvens catálogo | Pixels válidos locais |
|---|---|---:|---:|
| 2020 | `S2A_MSIL2A_20200719T090601_R050_T33LUL_20200816T170838` | 0,017176% | 97,641858% |
| 2020 | `S2B_MSIL2A_20200704T090559_R050_T33LUL_20200919T020121` | 0,639789% | 94,053835% |
| 2020 | `S2A_MSIL2A_20200619T090601_R050_T33LUL_20200823T070215` | 2,256947% | 83,417948% |
| 2021 | `S2A_MSIL2A_20210525T090601_R050_T33LUL_20210605T183117` | 1,973650% | 96,548945% |
| 2022 | `S2B_MSIL2A_20220604T090559_R050_T33LUL_20220605T004429` | 0,525015% | 99,625071% |
| 2023 | `S2B_MSIL2A_20230907T090559_R050_T33LUL_20240916T152818` | 39,398304% | 92,892805% |
| 2024 | `S2B_MSIL2A_20240802T090559_R050_T33LUL_20240802T121248` | 0,006022% | 99,210376% |
| 2025 | `S2B_MSIL2A_20250529T090559_R050_T33LUL_20250529T114058` | 5,974668% | 99,264396% |
| 2025 | `S2C_MSIL2A_20250514T090611_R050_T33LUL_20250514T145716` | 10,534772% | 99,989361% |

Os 2020-06-19 e 2025-06-13 também foram adquiridos na Fase 2, mas não entram como medição positiva automática para o conjunto principal sem uma validação adicional no catálogo individual.

## 5. Candidatas selecionadas para validação

O manifest inclui até seis candidatas por ano em `selected_for_validation`.

As candidatas já aprovadas por qualidade local são preferenciais. As restantes estão marcadas como `pending-scl-acquisition` e não podem ser consideradas elegíveis até que a sua SCL seja descarregada e medida.

Exemplos das primeiras selecionadas:

| Ano | Candidata | Estado |
|---|---|---|
| 2020 | `S2A_T33LUL_20200719T092922_L2A` | Medida, 97,64% |
| 2021 | `S2A_T33LUL_20210525T092806_L2A` | Medida, 96,55% |
| 2022 | `S2B_MSIL2A_20220604T090559_R050_T33LUL_20240630T011858` | Medida, 99,63% |
| 2023 | `S2B_MSIL2A_20230907T090559_R050_T33LUL_20240916T152818` | Medida, 92,89% |
| 2024 | `S2B_MSIL2A_20240802T090559_R050_T33LUL_20240802T121248` | Medida, 99,21% |
| 2025 | `S2B_T33LUL_20250529T092331_L2A` | Medida, 99,26% |

O campo completo de seleção, a Processing Baseline e as frações locais encontram-se no manifesto.

## 6. Metadados coletados

Cada entrada contém:

- ID;
- fornecedor;
- plataforma;
- data;
- cobertura global de nuvens;
- cobertura geométrica;
- ativos disponíveis;
- resolução;
- CRS;
- Processing Baseline;
- metadados radiométricos relevantes;
- estado de aquisição;
- qualidade local quando disponível.

As URLs assinadas não são incluídas no manifesto.

## 7. Lacunas e recomendações

- Não há três a seis cenas localmente validadas em 2021–2024.
- A melhor janela inicial deve ser definida após medir várias cenas dentro da mesma faixa mensal.
- O fornecedor Copernicus Data Space não foi configurado nesta pass.
- Earth Search e Planetary Computer devem ser comparados por ID, data e tile.
- Antes de adquirir, aprovar no máximo seis candidatos por ano.
- Adquirir primeiro os candidatos em meses mais próximos às cenas já medidas.
- Não adquirir um candidato apenas pela nuvem global.

## 8. Testes

- 13 testes existentes do projeto passaram antes desta expansão.
- O script de inventário passou no Ruff.
- Não houve download completo de imagens nesta fase.
- O manifesto JSON foi criado e pode ser regenerado pelo script.

Comando:

```powershell
python scripts/inventory_sentinel2_phase21.py
```
