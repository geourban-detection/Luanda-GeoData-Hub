# Data quality

## Successful validations

- ADM1 GeoJSON: readable and SHA-256 recorded.
- ADM2 GeoJSON: readable and SHA-256 recorded.
- OSM PBF: downloaded and locally readable with Pyogrio/GDAL OSM support.
- DEM GeoTIFF tiles: readable by Rasterio and merged/clipped.
- WorldCover GeoTIFF tiles: readable by Rasterio and merged/clipped.

## Known issues

- Community OSM roads and buildings may be incomplete or outdated.
- OSM `building`, `waterway`, `highway` and amenity extraction is based on tags present in the extract.
- geoBoundaries ADM2 represents 2006, not the 2024 division.
- The 2021 ADM1 source should be replaced with official updated provincial limits when available.
- JRC water asset metadata did not expose a directly downloadable asset in this search pass.
