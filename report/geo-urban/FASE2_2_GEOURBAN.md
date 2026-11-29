# GeoUrban — Fase 2.2: aquisição piloto selectiva

**Data:** 28 de novembro de 2026

## 1. Autorização respeitada

Foram adquiridos exclusivamente estes dois IDs:

- `S2A_T33LUL_20200719T092922_L2A`
- `S2A_MSIL2A_20220609T090601_R050_T33LUL_20240619T205636`

Nenhuma das restantes 19 cenas selecionadas foi adquirida.

## 2. Implementação

Foi criada uma interface comum para:

- identificar cenas pelos fornecedores;
- resolver ativos por nome;
- assinar apenas as URLs temporárias do Planetary Computer;
- recortar ativos remotamente pela AOI;
- preservar dtype, CRS, resolução e valores radiométricos;
- manter a SCL separada e em 20 m;
- criar COG validados;
- registrar aquisição e localização local.

Os produtos são guardados em:

- `data/geourban/imagery/sentinel2/2020/S2A_T33LUL_20200719T092922_L2A/`
- `data/geourban/imagery/sentinel2/2022/S2A_MSIL2A_20220609T090601_R050_T33LUL_20240619T205636/`

## 3. Produtos adquiridos

Cada cena possui:

- B02;
- B03;
- B04;
- B08;
- SCL;
- metadados;
- registro de aquisição;
- preview RGB;
- COG por banda.

As quatro bandas espectrais têm EPSG:32733, 2764 × 2778 pixels e 10 m.

A SCL tem EPSG:32733, 1382 × 1390 pixels e 20 m.

Todos os hashes SHA-256 foram recalculados após a sanitização das tags dos GeoTIFF.

## 4. Conservação radiométrica

Os recortes não aplicaram normalização ou conversão radiométrica.

Para Earth Search:

- Processing Baseline: 05.00;
- quantificação da banda espectral: 0.0001;
- BOA offset: -0.1;
- dtype local: uint16.

Para Planetary Computer:

- Processing Baseline: 05.10;
- o catálogo não expôs escala/offset adicionais nos metadados consultados;
- os valores foram preservados sem transformação;
- dtype local: uint16.

A aplicação não converte DN em reflectância; essa responsabilidade permanece no GeoUrban.

## 5. COG

Dez COG foram gerados e validados:

- cinco por cena;
- B02/B03/B04/B08 em 10 m;
- SCL em 20 m;
- todos passaram na validação rio-cogeo.

## 6. API

Os contratos implementados incluem:

- `GET /api/imagery/scenes`
- `GET /api/imagery/scenes/{scene_id}`
- `GET /api/imagery/scenes/{scene_id}/assets`
- `GET /api/imagery/scenes/{scene_id}/metadata`
- `GET /api/imagery/scenes/{scene_id}/bands/{band}`
- `GET /api/imagery/scenes/{scene_id}/preview`
- `POST /api/acquisitions/preview`
- `POST /api/acquisitions/download`
- `GET /api/acquisitions/{acquisition_id}`
- `GET /api/tiles/{scene_id}/{band}/{z}/{x}/{y}.png`

O endpoint de aquisição rejeita cenas fora das duas IDs autorizadas.

Quando os cinco assets já existem localmente, o endpoint de download registra reutilização concluída sem redescargar.

## 7. Segurança e proveniência

Nenhuma URL assinada Planetary Computer foi mantida em JSON permanente ou tags GeoTIFF.

Os ficheiros locais possuem:

- ID da cena;
- fornecedor;
- ativo original;
- AOI;
- Processing Baseline;
- estado de transformação radiométrica;
- SHA-256.

## 8. Armazenamento observado

- Recortes espectrais/SCL brutos: aproximadamente 81,4 MB.
- Todos os arquivos estão em `data/`, que está no `.gitignore`.
- Dez COG adicionais foram gerados localmente.

## 9. Validação

- 24 testes passaram.
- Ruff passou sem erros.
- Os dois tiles B04/SCL por banda responderam HTTP 200.
- Os endpoints de cenas, metadata, assets e preview responderam 200.
- Cenas não autorizadas foram rejeitadas por HTTP 403.

## 10. Limitações

- A aquisição recorta cada asset pela grelha original do produto.
- Não foi implementada composição temporal.
- Não foi implementado processamento científico de nuvens.
- Não foi feita migração SQLite/PostGIS.
- O restante da seleção não foi adquirido.
