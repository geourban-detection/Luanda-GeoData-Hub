from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "data" / "geourban" / "pilot_acquisition_2020_2022.json"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def main() -> None:
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    for scene in report["scenes"]:
        directory = ROOT / scene["directory"]
        for band, record in scene["band_records"].items():
            path = Path(record["path"])
            if not path.is_file():
                continue
            actual = sha256(path)
            record["sha256"] = actual
            record["validation"]["sha256"] = actual

        metadata_path = directory / "metadata.json"
        if metadata_path.is_file():
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
            for band, record in metadata.get("bands", {}).items():
                path = Path(record["path"])
                if path.is_file():
                    record["sha256"] = sha256(path)
            metadata_path.write_text(
                json.dumps(metadata, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )

    REPORT.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "report": str(REPORT.relative_to(ROOT)).replace("\\", "/"),
                "updated": sum(
                    len(scene["band_records"])
                    for scene in report["scenes"]
                ),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
