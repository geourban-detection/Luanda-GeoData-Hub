# Inventory

## Downloaded datasets

| Dataset | Category | Source | Format | Resolution | Reference | Local path |
|---|---|---|---|---|---|---|
| Angola ADM1 | Administrative | geoBoundaries | GeoJSON | N/A | 2021 | `data/raw/administrative/boundaries/geoBoundaries-AGO-ADM1.geojson` |
| Angola ADM2 | Administrative | geoBoundaries | GeoJSON | N/A | 2006 | `data/raw/administrative/boundaries/geoBoundaries-AGO-ADM2.geojson` |
| Angola OSM extract | Buildings, roads, hydrography, infrastructure | Geofabrik | PBF | N/A | 2026-11-27 | `data/raw/buildings/osm/angola-latest.osm.pbf` |
| Copernicus DEM GLO-30 S09/E013 | Terrain | Copernicus / Planetary Computer | GeoTIFF | 30 m | 2021 | `data/raw/terrain/copernicus-dem/Copernicus_DSM_COG_10_S09_00_E013_00_DEM.tif` |
| Copernicus DEM GLO-30 S10/E012 | Terrain | Copernicus / Planetary Computer | GeoTIFF | 30 m | 2021 | `data/raw/terrain/copernicus-dem/Copernicus_DSM_COG_10_S10_00_E012_00_DEM.tif` |
| ESA WorldCover S09/E012 | Land cover | ESA / Planetary Computer | GeoTIFF | 10 m | 2021 | `data/raw/satellite/ESA_WorldCover_10m_2021_v200_S09E012_Map.tif` |
| ESA WorldCover S12/E012 | Land cover | ESA / Planetary Computer | GeoTIFF | 10 m | 2021 | `data/raw/satellite/ESA_WorldCover_10m_2021_v200_S12E012_Map.tif` |

## Processed Luanda outputs

- Province boundary ADM1 2021: 547811 bytes
- Historical municipalities ADM2 2006: 309403 bytes
- OSM buildings: 89220 features, 27623424 bytes
- OSM roads: 108012 features, 35688448 bytes
- OSM waterways: 1454 features, 950272 bytes
- OSM amenities: 542 features, 192512 bytes
- Copernicus DEM: 3628 x 4521, 5916757 bytes
- ESA WorldCover: 19651 x 20356, 10173394 bytes

## Sentinel-2 L2A time series

Each acquisition includes B02/B03/B04/B08 at 10 m, the SCL quality layer at
20 m, and a cloud-masked four-band GeoTIFF. All cover the same central Luanda
sample AOI completely.

| Year | Acquisition date | AOI pixels clear |
|---|---|---:|
| 2015 | 2015-08-05 | 79.63% |
| 2016 | 2016-08-09 | 96.05% |
| 2017 | 2017-08-19 | 96.39% |
| 2018 | 2018-06-05 | 98.88% |
| 2019 | 2019-07-25 | 97.28% |
| 2020 | 2020-07-19 | 97.64% |
| 2021 | 2021-05-25 | 96.55% |
| 2022 | 2022-06-04 | 99.63% |
| 2023 | 2023-09-07 | 92.89% |
| 2024 | 2024-08-02 | 99.21% |
| 2025 | 2025-05-29 | 99.26% |
| 2026 | 2026-08-22 | 99.62% |

Detailed STAC IDs, source links, pixel quality, dimensions and checksums are in
`metadata/sentinel2_timeseries.json` and `metadata/sentinel2_timeseries.csv`.
