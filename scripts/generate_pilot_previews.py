from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import rasterio
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "data" / "geourban" / "pilot_acquisition_2020_2022.json"


def main() -> None:
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    previews = []
    for scene in report["scenes"]:
        directory = ROOT / scene["directory"]
        raw = directory / "raw"
        with rasterio.open(raw / "B04.tif") as red, \
             rasterio.open(raw / "B03.tif") as green, \
             rasterio.open(raw / "B02.tif") as blue:
            bands = [
                red.read(1, masked=True),
                green.read(1, masked=True),
                blue.read(1, masked=True),
            ]
        stretch = []
        for band in bands:
            values = band.compressed()
            if values.size:
                low = float(np.percentile(values, 2))
                high = float(np.percentile(values, 98))
                if high <= low:
                    high = low + 1
                result = np.ma.clip(
                    (band.astype("float32") - low) * 255 / (high - low),
                    0,
                    255,
                )
                stretch.append(result.filled(0).astype("uint8"))
            else:
                stretch.append(
                    np.zeros(band.shape, dtype="uint8")
                )
        preview = directory / "preview.png"
        Image.fromarray(np.dstack(stretch), "RGB").save(preview)
        previews.append(
            {
                "scene_id": scene["scene_id"],
                "path": str(preview.relative_to(ROOT)).replace("\\", "/"),
                "bytes": preview.stat().st_size,
            }
        )
    print(json.dumps(previews, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
