# Luanda GeoData Hub acquisition report

## Summary

- Sources/programmes consulted: geoBoundaries, Geofabrik, Microsoft Planetary Computer.
- STAC collections discovered: Sentinel-2 L2A, Sentinel-1 RTC, Copernicus DEM GLO-30, ESA WorldCover, JRC Global Surface Water.
- STAC items identified: 13.
- Downloaded datasets: 7.
- Repository files reported: 24 non-gitkeep files.
- Total occupied size: 346657590 bytes (approximately 330.6 MiB).

## Downloaded and validated

- Provincial and municipal administrative boundaries.
- Complete Angola OSM PBF and Luanda clips.
- Copernicus DEM GLO-30 confirmed tiles.
- ESA WorldCover 2021 confirmed tiles.

## Processing

The raw files remain unchanged in `data/raw/`.

Luanda outputs are in `data/processed/`:

- Administrative boundaries clipped from open geoBoundaries data.
- OSM buildings, roads, waterways and amenities clipped using the Luanda province geometry.
- Copernicus DEM and ESA WorldCover mosaics masked to the Luanda province.

## Data limitations

- The ADM1 boundary is from 2021 and is not an official source implementing Law 14/24.
- The ADM2 boundary is from 2006 and must not be treated as the current municipality division.
- OSM coverage is community-maintained and not a complete official infrastructure or drainage inventory.
- Sentinel-2 items found in the latest search had very high cloud cover and were not downloaded.
- Some unverified DEM tiles returned 404 or restricted-storage errors and were not downloaded.
- GHSL, WorldPop, GPW, Microsoft footprints, Overture and historical satellite collections remain future acquisition work.

## Quality and provenance

Downloaded boundaries and rasters were validated as readable files. SHA-256 hashes are recorded by the acquisition scripts or processing reports. PBF integrity and raw geometry require repeated checks for every future update.

## Recommendations

- Urban expansion: ESA WorldCover, Sentinel-2 low-cloud mosaics and GHSL built products.
- Buildings: OSM and Microsoft building footprints, with temporal verification.
- Population: GHSL POP and WorldPop.
- Hydrography: HydroRIVERS/HydroBASINS plus local OSM and official drainage information.
- Terrain: Copernicus DEM GLO-30.
- Floods: DEM derivatives, JRC Surface Water and Sentinel-1 SAR, together with local drainage data.
