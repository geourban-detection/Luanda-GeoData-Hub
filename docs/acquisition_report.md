# Luanda GeoData Hub acquisition report

## Summary

- Sources/programmes consulted: geoBoundaries, Geofabrik, Microsoft Planetary Computer.
- STAC collections discovered: Sentinel-2 L2A, Sentinel-1 RTC, Copernicus DEM GLO-30, ESA WorldCover, JRC Global Surface Water.
- Annual Sentinel-2 scenes downloaded: 12 (2015–2026).
- All 12 scenes cover 100% of the central Luanda sample AOI.
- Local clear-pixel coverage, measured from SCL: 79.63%–99.63%.
- Data directory size after acquisition: approximately 1.20 GiB.
- Sentinel-2 scene-level metadata and SHA-256 hashes: `metadata/sentinel2_timeseries.json`.
- Tabular scene inventory: `metadata/sentinel2_timeseries.csv`.

## Downloaded and validated

- Provincial and municipal administrative boundaries.
- Complete Angola OSM PBF and Luanda clips.
- Copernicus DEM GLO-30 confirmed tiles.
- ESA WorldCover 2021 confirmed tiles.
- Sentinel-2 L2A blue, green, red and near-infrared bands plus SCL for each year from 2015 to 2026.
- Cloud-masked four-band GeoTIFFs for each selected year.

## Processing

The raw files remain unchanged in `data/raw/`.

Luanda outputs are in `data/processed/`:

- Administrative boundaries clipped from open geoBoundaries data.
- OSM buildings, roads, waterways and amenities clipped using the Luanda province geometry.
- Copernicus DEM and ESA WorldCover mosaics masked to the Luanda province.
- Sentinel-2 imagery clipped to a 0.25° x 0.25° central Luanda sample area in tile T33LUL.
- Sentinel-2 spectral products are stored in EPSG:32733 at 10 m; SCL remains at its native 20 m.
- Sentinel-2 pixels outside the AOI and pixels not classified as clear land, vegetation or water (SCL classes 4, 5 and 6) are NoData in the cloud-masked products.

## Data limitations

- The ADM1 boundary is from 2021 and is not an official source implementing Law 14/24.
- The ADM2 boundary is from 2006 and must not be treated as the current municipality division.
- OSM coverage is community-maintained and not a complete official infrastructure or drainage inventory.
- The Sentinel-2 series is a central-city sample, not full-province coverage; other Sentinel tiles are still needed for provincial monitoring.
- 2015 is the least clear acquisition (79.63% locally clear); 2023's scene-level cloud percentage is higher, but 92.89% of pixels in the study AOI passed the local SCL check.
- Some unverified DEM tiles returned 404 or restricted-storage errors and were not downloaded.
- GHSL, WorldPop, GPW, Microsoft footprints, Overture and historical satellite collections remain future acquisition work.

## Quality and provenance

All selected Sentinel-2 files passed readability checks, SHA-256 verification, full AOI-footprint coverage checks and local SCL coverage tests. Cloud-masked rasters were separately checked to ensure cloudy/invalid pixels are NoData. Scene IDs, acquisition dates, source assets, quality metrics, CRS, dimensions and hashes are recorded in `metadata/sentinel2_timeseries.json`.

## Recommendations

- Urban expansion: ESA WorldCover, Sentinel-2 low-cloud mosaics and GHSL built products.
- Buildings: OSM and Microsoft building footprints, with temporal verification.
- Population: GHSL POP and WorldPop.
- Hydrography: HydroRIVERS/HydroBASINS plus local OSM and official drainage information.
- Terrain: Copernicus DEM GLO-30.
- Floods: DEM derivatives, JRC Surface Water and Sentinel-1 SAR, together with local drainage data.
