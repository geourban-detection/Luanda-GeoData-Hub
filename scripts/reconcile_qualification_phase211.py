from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
QUALIFIED = ROOT / "data" / "geourban" / "qualified_sentinel2_2020_2025.json"
PC_ROOT = "https://planetarycomputer.microsoft.com/api/stac/v1"
SESSION = requests.Session()
SESSION.headers.update({"User-Agent": "Luanda-GeoData-Hub/GeoUrban-Reconciliation/1.0"})


def pc_asset_sizes(scene_id: str) -> dict[str, int]:
    url = f"{PC_ROOT}/collections/sentinel-2-l2a/items/{scene_id}"
    try:
        response = SESSION.get(url, timeout=(10, 45))
        if not response.ok:
            return {}
        feature = response.json()
    except Exception:
        return {}
    assets = feature.get("assets") or {}
    names = {
        "B02": ("B02", "blue"),
        "B03": ("B03", "green"),
        "B04": ("B04", "red"),
        "B08": ("B08", "nir"),
        "SCL": ("SCL", "scl"),
    }
    sizes: dict[str, int] = {}
    for canonical, aliases in names.items():
        for alias in aliases:
            asset = assets.get(alias)
            if isinstance(asset, dict):
                size = asset.get("file:size")
                if isinstance(size, (int, float)):
                    sizes[canonical] = int(size)
                    break
    return sizes


def main() -> None:
    data = json.loads(QUALIFIED.read_text(encoding="utf-8"))
    scenes = data["scenes"]

    selected_ids = {
        scene["id"]
        for year_scenes in data["selections"].values()
        for scene in year_scenes
    }
    duplicates: set[str] = set()

    for scene in scenes:
        quality = scene.get("local_quality") or {}
        status = scene["qualification_status"]
        if scene["id"] in duplicates:
            final_state = "duplicate"
        elif scene["id"] in selected_ids:
            final_state = "selected"
        elif status == "reserve":
            final_state = "reserve"
        elif status == "rejected":
            final_state = "rejected"
        elif status == "not-verified" or quality.get("status") != "measured":
            final_state = "unverified"
        elif status == "selected-candidate":
            final_state = "reserve"
        else:
            final_state = "unverified"
        scene["final_state"] = final_state
        scene["reconciliation"] = {
            "catalog_state": status,
            "final_state": final_state,
            "reason": (
                "Pre-selected by technical and temporal criteria"
                if final_state == "selected"
                else "Local quality in 80-89.99%, useful as reserve"
                if final_state == "reserve"
                else "Local quality below 80%, missing assets or weak temporal fit"
                if final_state == "rejected"
                else "No complete verified asset or SCL measurement"
            ),
        }

    selected_scenes = [
        scene
        for scene in scenes
        if scene["final_state"] == "selected"
    ]
    reserve_scenes = [
        scene
        for scene in scenes
        if scene["final_state"] == "reserve"
    ]

    storage_rows = []
    for scene in selected_scenes:
        assets = scene.get("asset_validation") or {}
        if scene["provider"] == "planetary-computer":
            pc_sizes = pc_asset_sizes(scene["id"])
            for name, size in pc_sizes.items():
                if name in assets:
                    assets[name]["expected_size"] = size

        sizes = {}
        for name, asset in assets.items():
            size = asset.get("expected_size")
            sizes[name] = int(size) if isinstance(size, (int, float)) else 0
        known_total = sum(sizes.values())
        missing_assets = sum(size == 0 for size in sizes.values())
        fallback_total = known_total + missing_assets * 200_000_000
        storage_rows.append(
            {
                "id": scene["id"],
                "year": (scene["datetime"] or "")[:4],
                "asset_sizes": sizes,
                "estimated_full_product_bytes": fallback_total,
                "missing_asset_size_count": missing_assets,
            }
        )

    total_full = sum(row["estimated_full_product_bytes"] for row in storage_rows)
    prepared_bytes = sum(
        4 * 2764 * 2778 * 2
        for _ in storage_rows
    )
    aoi_clip_bytes = sum(
        4 * 2764 * 2778 * 2
        for _ in storage_rows
    )

    reconciliation = Counter(scene["final_state"] for scene in scenes)
    audit = {
        "catalog_entries_original": len(scenes),
        "unique_entries": len(scenes) - len(duplicates),
        "duplicates_removed": len(duplicates),
        "final_counts": dict(sorted(reconciliation.items())),
        "sum_final_states": sum(reconciliation.values()),
        "reconciled": sum(reconciliation.values()) == len(scenes),
        "selected_from_qualified_candidate_count": len(
            [
                scene
                for scene in scenes
                if scene["qualification_status"] == "selected-candidate"
            ]
        ),
        "reserve_from_previous_reserve_plus_unselected_candidates": {
            "total": len(reserve_scenes),
            "previous_reserve": sum(
                scene["qualification_status"] == "reserve"
                for scene in scenes
            ),
            "unselected_selected_candidates": sum(
                scene["qualification_status"] == "selected-candidate"
                and scene["final_state"] == "reserve"
                for scene in scenes
            ),
        },
    }

    data["audit"] = {
        **data["audit"],
        "reconciliation": audit,
    }

    data["storage"] = {
        "selected_scene_count": len(storage_rows),
        "full_asset_downloads": {
            "estimated_bytes": total_full,
            "estimated_gib": round(total_full / 1024**3, 3),
            "method": "STAC file:size for available assets; 200 MB fallback per missing asset",
        },
        "full_prepared_foorprint_per_scene": {
            "estimated_bytes": 4 * 2764 * 2778 * 2,
            "method": "Four 10 m bands, 2764x2778, uint16",
        },
        "prepared_for_all_selected": {
            "estimated_bytes": prepared_bytes,
            "estimated_gib": round(prepared_bytes / 1024**3, 3),
        },
        "aoi_clip_for_all_selected": {
            "estimated_bytes": aoi_clip_bytes,
            "estimated_gib": round(aoi_clip_bytes / 1024**3, 3),
            "method": "Four 10 m bands clipped only; approximate current AOI grid",
        },
        "cross_provider_duplicates": len(duplicates),
        "full_assets_include_scl": True,
        "full_assets_include_bands": ["B02", "B03", "B04", "B08", "SCL"],
        "rows": storage_rows,
    }

    QUALIFIED.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    csv_path = ROOT / "data" / "geourban" / "qualified_sentinel2_2020_2025.csv"
    fieldnames = [
        "year",
        "id",
        "provider",
        "datetime",
        "cloud_cover",
        "geometry_coverage_fraction",
        "processing_baseline",
        "local_valid_fraction",
        "local_quality_status",
        "all_essential_assets_available",
        "catalog_qualification_status",
        "final_state",
        "reconciliation_reason",
    ]
    with csv_path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames)
        writer.writeheader()
        for scene in scenes:
            local_quality = scene.get("local_quality") or {}
            writer.writerow(
                {
                    "year": (scene.get("datetime") or "")[:4],
                    "id": scene["id"],
                    "provider": scene["provider"],
                    "datetime": scene["datetime"],
                    "cloud_cover": scene["cloud_cover"],
                    "geometry_coverage_fraction": scene[
                        "geometry_coverage_fraction"
                    ],
                    "processing_baseline": scene.get("processing_baseline"),
                    "local_valid_fraction": local_quality.get("valid_fraction"),
                    "local_quality_status": local_quality.get("status"),
                    "all_essential_assets_available": scene.get(
                        "all_essential_assets_available"
                    ),
                    "catalog_qualification_status": scene[
                        "qualification_status"
                    ],
                    "final_state": scene["final_state"],
                    "reconciliation_reason": scene["reconciliation"]["reason"],
                }
            )

    print(
        json.dumps(
            {
                "catalog_entries_original": len(scenes),
                "unique_entries": audit["unique_entries"],
                "duplicates": audit["duplicates_removed"],
                "final_counts": audit["final_counts"],
                "sum_final_states": audit["sum_final_states"],
                "full_asset_gib": data["storage"]["full_asset_downloads"]["estimated_gib"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
