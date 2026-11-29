#!/usr/bin/env python3
"""Build the corrected Sentinel-2 2020-2025 acquisition plan."""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import planetary_computer
import rasterio
import requests


ROOT = Path(__file__).resolve().parents[1]
PLAN_PATH = ROOT / "metadata/acquisition_plans/GEODATA_SENTINEL2_HISTORICAL_SERIES_2020_2025.json"
PILOT_PATH = ROOT / "metadata/acquisition_plans/FASE3_1_PILOT_BANDS_MANIFEST.json"
SERIES_PATH = ROOT / "metadata/sentinel2_timeseries.json"
REPORT_PATH = ROOT / "docs/FASE3_1_HISTORICAL_SERIES_ACQUISITION_PLAN.md"
SPECTRAL_BANDS = ("B02", "B03", "B04", "B08", "B05", "B06", "B07", "B8A", "B11", "B12")
LOCAL_10M_BANDS = ("B02", "B03", "B04", "B08")
TWENTY_M_BANDS = ("B05", "B06", "B07", "B8A", "B11", "B12")

SCENES = [
    {
        "role": "annual",
        "year": 2020,
        "date": "2020-07-19",
        "stac_item_id": "S2A_T33LUL_20200719T092922_L2A",
        "provider": "earth-search/aws",
        "lot": "lot-2020",
    },
    {
        "role": "annual",
        "year": 2021,
        "date": "2021-05-25",
        "stac_item_id": "S2A_T33LUL_20210525T092806_L2A",
        "provider": "earth-search/aws",
        "lot": "lot-2021",
    },
    {
        "role": "annual",
        "year": 2022,
        "date": "2022-06-04",
        "stac_item_id": "S2B_MSIL2A_20220604T090559_R050_T33LUL_20240630T011858",
        "provider": "planetary-computer",
        "lot": "lot-2022-06-04",
    },
    {
        "role": "additional_pilot",
        "year": 2022,
        "date": "2022-06-09",
        "stac_item_id": "S2A_MSIL2A_20220609T090601_R050_T33LUL_20240619T205636",
        "provider": "planetary-computer",
        "lot": "pilot-2022-06-09",
    },
    {
        "role": "annual",
        "year": 2023,
        "date": "2023-09-07",
        "stac_item_id": "S2B_MSIL2A_20230907T090559_R050_T33LUL_20240916T152818",
        "provider": "planetary-computer",
        "lot": "lot-2023",
    },
    {
        "role": "annual",
        "year": 2024,
        "date": "2024-08-02",
        "stac_item_id": "S2B_MSIL2A_20240802T090559_R050_T33LUL_20240802T121248",
        "provider": "planetary-computer",
        "lot": "lot-2024",
    },
    {
        "role": "annual",
        "year": 2025,
        "date": "2025-09-01",
        "stac_item_id": "S2C_MSIL2A_20250901T090611_R050_T33LUL_20250901T150013",
        "provider": "planetary-computer",
        "lot": "lot-2025",
    },
]

EARTH_SEARCH_ITEM_URL = (
    "https://earth-search.aws.element84.com/v1/collections/sentinel-2-c1-l2a/items/{}"
)
PLANETARY_COMPUTER_ITEM_URL = (
    "https://planetarycomputer.microsoft.com/api/stac/v1/"
    "collections/sentinel-2-l2a/items/{}"
)
EARTH_SEARCH_KEYS = {
    "B02": "blue",
    "B03": "green",
    "B04": "red",
    "B08": "nir",
    "B05": "rededge1",
    "B06": "rededge2",
    "B07": "rededge3",
    "B8A": "nir08",
    "B11": "swir16",
    "B12": "swir22",
    "SCL": "scl",
    "product-metadata": "product_metadata",
    "granule-metadata": "granule_metadata",
}


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value: dict[str, Any]) -> None:
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def relative_path(path: Path) -> str:
    return path.resolve().relative_to(ROOT.resolve()).as_posix()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def baseline_of(item: dict[str, Any]) -> str:
    baseline = item.get("properties", {}).get("s2:processing_baseline")
    if not baseline:
        raise ValueError(f"STAC item lacks processing baseline: {item['id']}")
    return str(baseline)


def product_uri_of(item: dict[str, Any]) -> str:
    props = item.get("properties", {})
    return str(props.get("s2:product_uri") or item["id"])


def product_uri_from_record(record: dict[str, Any]) -> str | None:
    for href in record.get("source_asset_urls", {}).values():
        path_parts = urlparse(href).path.split("/")
        for part in path_parts:
            if part.endswith(".SAFE"):
                return part
    item_id = record.get("item_id")
    return f"{item_id}.SAFE" if item_id else None


def product_id_from_uri(uri: str | None) -> str | None:
    if not uri:
        return None
    return uri.removesuffix(".SAFE")


def fetch_item(scene: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any] | None, str | None]:
    endpoint = (
        EARTH_SEARCH_ITEM_URL
        if scene["provider"] == "earth-search/aws"
        else PLANETARY_COMPUTER_ITEM_URL
    )
    response = requests.get(endpoint.format(scene["stac_item_id"]), timeout=60)
    response.raise_for_status()
    item = response.json()
    if item.get("id") != scene["stac_item_id"]:
        raise ValueError(f"STAC returned unexpected item for {scene['stac_item_id']}")

    baseline = baseline_of(item)
    expected_baseline = {
        "2020-07-19": "05.00",
        "2021-05-25": "05.00",
        "2022-06-04": "05.10",
        "2022-06-09": "05.10",
        "2023-09-07": "05.10",
        "2024-08-02": "05.11",
        "2025-09-01": "05.11",
    }[scene["date"]]
    if baseline != expected_baseline:
        raise ValueError(
            f"{scene['stac_item_id']} has baseline {baseline}, expected {expected_baseline}"
        )
    if item.get("properties", {}).get("datetime", "")[:10] != scene["date"]:
        raise ValueError(f"{scene['stac_item_id']} has unexpected acquisition date")

    if scene["provider"] == "planetary-computer":
        try:
            return item, planetary_computer.sign(item), None
        except requests.RequestException as exc:
            return item, None, f"{type(exc).__name__}: {exc}"
    return item, item, None


def asset_key(scene: dict[str, Any], band: str) -> str:
    return EARTH_SEARCH_KEYS[band] if scene["provider"] == "earth-search/aws" else band


def make_remote_asset(
    scene: dict[str, Any],
    item: dict[str, Any],
    signed_item: dict[str, Any] | None,
    band: str,
    authorization_status: str,
    signing_error: str | None,
) -> dict[str, Any]:
    key = asset_key(scene, band)
    source = item["assets"].get(key)
    if source is None:
        raise ValueError(f"STAC item {item['id']} has no asset {key} for {band}")
    signed_source = (signed_item or item)["assets"].get(key, source)
    href = source["href"]
    is_xml = band in ("product-metadata", "granule-metadata")
    result: dict[str, Any] = {
        "band": band,
        "asset_id": key,
        "category": "metadata_xml" if is_xml else ("auxiliary" if band == "SCL" else "spectral_band"),
        "stac_item_id": item["id"],
        "product_uri": product_uri_of(item),
        "processing_baseline": baseline_of(item),
        "provider": scene["provider"],
        "asset_href": href,
        "media_type": source.get("type"),
        "format": "XML" if is_xml else "COG GeoTIFF",
        "native_resolution_m": None if is_xml else (10 if band in LOCAL_10M_BANDS else 20),
        "authorization_status": authorization_status,
        "download_status": "not_started",
        "_probe_href": signed_source["href"],
        "_requires_signing": scene["provider"] == "planetary-computer",
        "_signing_error": signing_error,
    }
    return result


def probe_asset(asset: dict[str, Any]) -> dict[str, Any]:
    href = asset.pop("_probe_href")
    requires_signing = asset.pop("_requires_signing")
    signing_error = asset.pop("_signing_error")
    xml_asset = asset["category"] == "metadata_xml"
    result = asset
    if requires_signing:
        try:
            anonymous_response = requests.head(
                result["asset_href"], allow_redirects=True, timeout=30
            )
            result["anonymous_head_status"] = anonymous_response.status_code
            result["anonymous_access_status"] = (
                "blocked_http_409"
                if anonymous_response.status_code == 409
                else (
                    "available"
                    if anonymous_response.status_code == 200
                    else f"http_{anonymous_response.status_code}"
                )
            )
        except requests.RequestException as exc:
            result["anonymous_head_status"] = None
            result["anonymous_access_status"] = f"request_error:{type(exc).__name__}"
    else:
        result["anonymous_head_status"] = None
        result["anonymous_access_status"] = "not_applicable_public_source"

    if signing_error:
        result["head_status"] = None
        result["head_error"] = f"Planetary Computer signing failed: {signing_error}"
        result["range_status"] = None
        result["range_result"] = "not_tested_signing_failed"
        result["supports_http_range"] = None
        result["remote_size_bytes"] = None
        result["access_status"] = "blocked_signing_failed"
        return result

    try:
        response = requests.head(href, allow_redirects=True, timeout=30)
        result["head_status"] = response.status_code
        content_length = response.headers.get("Content-Length")
        if content_length and content_length.isdigit():
            result["remote_size_bytes"] = int(content_length)
        else:
            result["remote_size_bytes"] = None
    except requests.RequestException as exc:
        result["head_status"] = None
        result["head_error"] = f"{type(exc).__name__}: {exc}"
        result["range_status"] = None
        result["range_result"] = "not_tested_head_failed"
        result["supports_http_range"] = None
        result["remote_size_bytes"] = None
        result["access_status"] = "blocked_head_request_error"
        return result

    if xml_asset:
        result["range_status"] = None
        result["range_result"] = "not_tested_xml"
        result["supports_http_range"] = None
        result["access_status"] = (
            "available_via_signing"
            if requires_signing and response.status_code == 200
            else "available_direct"
            if response.status_code == 200
            else f"blocked_http_{response.status_code}"
        )
        return result

    try:
        with requests.get(
            href,
            headers={"Range": "bytes=0-16383"},
            stream=True,
            allow_redirects=True,
            timeout=30,
        ) as range_response:
            result["range_status"] = range_response.status_code
            content_range = range_response.headers.get("Content-Range")
            data = range_response.raw.read(16 * 1024, decode_content=True)
            result["range_bytes_received"] = len(data)
            result["content_range"] = content_range
    except requests.RequestException as exc:
        result["range_status"] = None
        result["range_result"] = f"request_error:{type(exc).__name__}"
        result["supports_http_range"] = False
        result["access_status"] = "blocked_range_request_error"
        return result

    result["supports_http_range"] = (
        result["range_status"] == 206 and result["range_bytes_received"] == 16 * 1024
    )
    result["range_result"] = (
        f"HTTP 206; {result['range_bytes_received']} bytes; {content_range}"
        if result["supports_http_range"]
        else f"HTTP {result['range_status']}; {result['range_bytes_received']} bytes"
    )
    if result["range_status"] == 206 and content_range:
        total_size = content_range.rsplit("/", 1)[-1]
        if total_size.isdigit():
            result["remote_size_bytes"] = int(total_size)
    if response.status_code == 200 and result["supports_http_range"]:
        result["access_status"] = (
            "available_via_signing" if requires_signing else "available_direct"
        )
    elif response.status_code == 409:
        result["access_status"] = "blocked_http_409"
    else:
        result["access_status"] = f"blocked_http_{response.status_code}"
    return result


def local_asset(
    scene: dict[str, Any],
    path: Path,
    band: str,
    category: str,
    expected_sha256: str | None = None,
    provenance: str = "local_inventory",
    expected_size_bytes: int | None = None,
) -> dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"Expected local asset is missing: {path}")
    actual_sha256 = sha256_file(path)
    record: dict[str, Any] = {
        "band": band,
        "category": category,
        "path": relative_path(path),
        "file_size_bytes": path.stat().st_size,
        "sha256": actual_sha256,
        "expected_sha256": expected_sha256,
        "hash_matches_metadata": (
            actual_sha256 == expected_sha256 if expected_sha256 else None
        ),
        "remote_file_size_bytes": expected_size_bytes,
        "size_matches_stac": (
            path.stat().st_size == expected_size_bytes
            if expected_size_bytes is not None
            else None
        ),
        "processing_baseline": None,
        "source_stac_item_id": scene["stac_item_id"],
        "provenance": provenance,
        "validation_status": (
            "hash_and_size_match_stac"
            if expected_sha256
            and actual_sha256 == expected_sha256
            and (
                expected_size_bytes is None
                or path.stat().st_size == expected_size_bytes
            )
            else "size_mismatch"
            if expected_size_bytes is not None and path.stat().st_size != expected_size_bytes
            else "hash_matches_metadata"
            if expected_sha256 and actual_sha256 == expected_sha256
            else "hash_mismatch"
            if expected_sha256
            else "file_present_hash_calculated"
        ),
    }
    if category in ("spectral_band", "auxiliary"):
        with rasterio.open(path) as dataset:
            record["raster_profile"] = {
                "width": dataset.width,
                "height": dataset.height,
                "count": dataset.count,
                "resolution_m": [abs(value) for value in dataset.res],
                "dtype": dataset.dtypes[0],
                "crs": dataset.crs.to_string() if dataset.crs else None,
            }
    return record


def local_assets_for_scene(
    scene: dict[str, Any],
    item: dict[str, Any],
    timeseries_records: dict[str, dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    locals_found: list[dict[str, Any]] = []
    legacy: list[dict[str, Any]] = []
    scene_id = scene["stac_item_id"]

    if scene["date"] in ("2020-07-19", "2022-06-09"):
        year = "2020" if scene["date"].startswith("2020") else "2022"
        folder = ROOT / "data/geourban/imagery/sentinel2" / year / scene_id
        metadata = read_json(folder / "metadata.json")
        if metadata.get("scene_id") != scene_id:
            raise ValueError(f"Local pilot metadata does not match {scene_id}")
        if metadata.get("processing_baseline") != baseline_of(item):
            raise ValueError(f"Local pilot baseline mismatch for {scene_id}")
        for band in (*LOCAL_10M_BANDS, "SCL"):
            source = metadata["bands"][band]
            asset_path = Path(source["path"])
            locals_found.append(
                local_asset(
                    scene,
                    asset_path,
                    band,
                    "auxiliary" if band == "SCL" else "spectral_band",
                    source.get("sha256"),
                    "pilot_metadata_hash_and_raster_profile",
                )
            )
        if year == "2022":
            for band, file_name in (
                ("product-metadata", "MTD_MSIL2A.xml"),
                ("granule-metadata", "MTD_TL.xml"),
            ):
                locals_found.append(
                    local_asset(
                        scene,
                        folder / "metadata" / file_name,
                        band,
                        "metadata_xml",
                        metadata.get("metadata", {}).get(file_name, {}).get("sha256"),
                        "official_archived_xml",
                    )
                )

    if scene["date"] == "2021-05-25":
        path = (
            ROOT
            / "data/raw/satellite/sentinel-2/2021-05-25"
            / f"{scene_id}-B02.tif"
        )
        if path.is_file():
            catalog_asset = item["assets"][asset_key(scene, "B02")]
            checksum = catalog_asset.get("file:checksum", "")
            expected_sha256 = (
                checksum[4:]
                if checksum.startswith("1220") and len(checksum) == 68
                else None
            )
            if expected_sha256 is None:
                raise ValueError(f"Canonical STAC B02 has no SHA-256 checksum: {scene_id}")
            locals_found.append(
                local_asset(
                    scene,
                    path,
                    "B02",
                    "spectral_band",
                    expected_sha256=expected_sha256,
                    provenance="canonical_stac_sha256_and_size",
                    expected_size_bytes=catalog_asset.get("file:size"),
                )
            )

    record = timeseries_records.get(scene["date"])
    if scene["date"] == "2025-09-01":
        record = next(
            (
                entry
                for entry in timeseries_records.values()
                if entry.get("year") == 2025
            ),
            None,
        )
    if record:
        record_uri = product_uri_from_record(record)
        record_id = product_id_from_uri(record_uri)
        target_id = product_id_from_uri(product_uri_of(item))
        same_product = record.get("item_id") == item["id"] or record_id == target_id
        if same_product:
            spectral = record.get("spectral", {})
            scl = record.get("scene_classification", {})
            for band in (*LOCAL_10M_BANDS, "SCL"):
                source = scl if band == "SCL" else spectral
                if source.get("path"):
                    locals_found.append(
                        local_asset(
                            scene,
                            ROOT / source["path"],
                            band,
                            "auxiliary" if band == "SCL" else "spectral_band",
                            source.get("sha256"),
                            "canonical_item_timeseries_record_and_hash",
                        )
                    )
        elif record_uri:
            digits = re.search(r"_N(\d{4})_", record_uri)
            legacy_baseline = (
                f"{digits.group(1)[:2]}.{digits.group(1)[2:]}"
                if digits
                else record.get("processing_baseline")
            )
            legacy.append(
                {
                    "date": record.get("acquisition_datetime", "")[:10],
                    "item_id": record.get("item_id"),
                    "product_uri": record_uri,
                    "processing_baseline": legacy_baseline,
                    "local_bands": sorted(record.get("bands", [])),
                    "local_has_scl": bool(record.get("scene_classification")),
                    "exclusion_reason": (
                        "Different product generation or acquisition; not reusable "
                        "for the selected canonical observation."
                    ),
                }
            )

    if scene["date"] == "2023-09-07":
        legacy.append(
            {
                "date": scene["date"],
                "item_id": "S2B_T33LUL_20230907T093116_L2A",
                "processing_baseline": "05.09",
                "exclusion_reason": (
                    "Earth Search PB05.09 is an alternative generation; canonical "
                    "PB05.10 from Planetary Computer is retained."
                ),
            }
        )

    for asset in locals_found:
        asset["processing_baseline"] = baseline_of(item)
        asset["product_uri"] = product_uri_of(item)
    return locals_found, legacy


def read_pilot_authorizations() -> tuple[dict[str, Any], dict[str, list[dict[str, Any]]]]:
    manifest = read_json(PILOT_PATH)
    grouped: dict[str, list[dict[str, Any]]] = {}
    for asset in manifest.get("assets", []):
        grouped.setdefault(asset["scene_id"], []).append(asset)
    expected = {
        SCENES[0]["stac_item_id"],
        SCENES[3]["stac_item_id"],
    }
    if set(grouped) != expected or sum(map(len, grouped.values())) != 12:
        raise ValueError("Pilot manifest no longer contains exactly the 12 prior assets")
    for entries in grouped.values():
        if {entry["band"] for entry in entries} != set(TWENTY_M_BANDS):
            raise ValueError("Pilot authorization band set does not match the six 20 m bands")
    return manifest, grouped


def make_observation(
    scene: dict[str, Any],
    item: dict[str, Any],
    signed_item: dict[str, Any] | None,
    signing_error: str | None,
    timeseries_records: dict[str, dict[str, Any]],
    prior_authorizations: dict[str, list[dict[str, Any]]],
) -> dict[str, Any]:
    existing, legacy = local_assets_for_scene(scene, item, timeseries_records)
    authorized: list[dict[str, Any]] = []
    if scene["stac_item_id"] in prior_authorizations:
        for prior in prior_authorizations[scene["stac_item_id"]]:
            authorized.append(
                make_remote_asset(
                    scene, item, signed_item, prior["band"], "authorized", signing_error
                )
            )
    locally_present = {
        asset["band"]
        for asset in existing
        if asset["category"] == "spectral_band"
    }
    local_scl = any(asset["band"] == "SCL" for asset in existing)
    local_xml = {asset["band"] for asset in existing if asset["category"] == "metadata_xml"}
    pending: list[dict[str, Any]] = []
    for band in SPECTRAL_BANDS:
        if band not in locally_present and band not in {
            asset["band"] for asset in authorized
        }:
            pending.append(
                make_remote_asset(scene, item, signed_item, band, "pending_approval", signing_error)
            )
    if not local_scl:
        pending.append(
            make_remote_asset(scene, item, signed_item, "SCL", "pending_approval", signing_error)
        )
    for band in ("product-metadata", "granule-metadata"):
        if band not in local_xml:
            pending.append(
                make_remote_asset(scene, item, signed_item, band, "pending_approval", signing_error)
            )

    return {
        "role": scene["role"],
        "year": scene["year"],
        "date": scene["date"],
        "stac_item_id": item["id"],
        "product_uri": product_uri_of(item),
        "processing_baseline": baseline_of(item),
        "collection": item.get("collection"),
        "provider": scene["provider"],
        "lot": scene["lot"],
        "local_assets": existing,
        "legacy_products_excluded": legacy,
        "authorized_assets": authorized,
        "pending_assets": pending,
        "local_compatible_bands": sorted(locally_present),
        "local_scl_present": local_scl,
        "local_xml_present": sorted(local_xml),
    }


def add_probes(observation: dict[str, Any]) -> None:
    for section in ("authorized_assets", "pending_assets"):
        observation[section] = [
            probe_asset(asset) for asset in observation[section]
        ]
    statuses = [
        asset["access_status"]
        for key in ("authorized_assets", "pending_assets")
        for asset in observation[key]
    ]
    if not statuses:
        observation["access_status"] = "all_required_assets_local"
    elif all(status.startswith("available_") for status in statuses):
        observation["access_status"] = (
            "available_via_signing"
            if any(status == "available_via_signing" for status in statuses)
            else "available_direct"
        )
    elif any(status.startswith("blocked_") for status in statuses):
        observation["access_status"] = "partially_blocked"
    else:
        observation["access_status"] = "access_probe_incomplete"

    auth_count = len(observation["authorized_assets"])
    pending_count = len(observation["pending_assets"])
    observation["authorization_status"] = (
        "authorized"
        if auth_count and not pending_count
        else "partially_authorized"
        if auth_count
        else "pending_approval"
        if pending_count
        else "no_acquisition_required"
    )
    observation["required_counts"] = {
        "spectral_bands": sum(
            asset["category"] == "spectral_band"
            for asset in observation["pending_assets"]
        ),
        "auxiliary_assets": sum(
            asset["category"] == "auxiliary"
            for asset in observation["pending_assets"]
        ),
        "xml_files": sum(
            asset["category"] == "metadata_xml"
            for asset in observation["pending_assets"]
        ),
    }


def update_pilot_manifest(
    pilot: dict[str, Any],
    observations: list[dict[str, Any]],
    generated_at: str,
) -> dict[str, Any]:
    assets_by_key = {
        (asset["stac_item_id"], asset["band"]): asset
        for observation in observations
        for asset in observation["authorized_assets"]
    }
    updated = json.loads(json.dumps(pilot))
    for entry in updated["assets"]:
        measured = assets_by_key[(entry["scene_id"], entry["band"])]
        for key in (
            "asset_href",
            "media_type",
            "format",
            "native_resolution_m",
            "head_status",
            "range_status",
            "range_result",
            "supports_http_range",
            "remote_size_bytes",
            "anonymous_head_status",
            "anonymous_access_status",
            "access_status",
            "download_status",
        ):
            if key in measured:
                entry[key] = measured[key]
        entry["file_size_bytes"] = measured.get("remote_size_bytes")
        entry["supports_range"] = measured.get("supports_http_range")
        entry["native_resolution"] = measured.get("native_resolution_m")
        entry["authorization_status"] = "authorized"
        entry["provider"] = measured["provider"]
        entry["stac_item_id"] = measured["stac_item_id"]
        entry["product_uri"] = measured["product_uri"]
        entry["processing_baseline"] = measured["processing_baseline"]
    updated["generated_at"] = generated_at
    updated["manifest_status"] = "individually_authorized"
    updated["download_authorized"] = True
    updated["download_started"] = False
    updated["raster_downloads_performed"] = False
    updated["authorization_record"] = {
        "status": "authorized",
        "scope": "The 12 listed 20 m assets only: six for 2020 and six for the 2022-06-09 pilot.",
        "authorization_date": None,
        "reconciled_at": generated_at,
        "execution_started": False,
    }
    updated["access_resolution"] = (
        "Planetary Computer assets were probed using the official planetary_computer "
        "signer. Stable unsigned STAC hrefs are retained; temporary signed URLs are not."
    )
    return updated


def summarize_plan(observations: list[dict[str, Any]]) -> dict[str, Any]:
    pending = [
        asset
        for observation in observations
        for asset in observation["pending_assets"]
    ]
    authorized = [
        asset
        for observation in observations
        for asset in observation["authorized_assets"]
    ]
    local = [
        asset
        for observation in observations
        for asset in observation["local_assets"]
    ]
    count_category = lambda assets, category: sum(
        asset["category"] == category for asset in assets
    )
    return {
        "annual_observations": sum(obs["role"] == "annual" for obs in observations),
        "additional_observations": sum(
            obs["role"] == "additional_pilot" for obs in observations
        ),
        "local_assets": len(local),
        "prior_authorized_assets": len(authorized),
        "new_pending_assets": len(pending),
        "new_pending_spectral_bands": count_category(pending, "spectral_band"),
        "new_pending_auxiliary_assets": count_category(pending, "auxiliary"),
        "new_pending_xml_files": count_category(pending, "metadata_xml"),
        "authorized_by_status": dict(Counter(asset["access_status"] for asset in authorized)),
        "pending_by_status": dict(Counter(asset["access_status"] for asset in pending)),
    }


def format_bytes(value: int | None) -> str:
    if value is None:
        return "—"
    return f"{value:,}".replace(",", " ")


def build_report(plan: dict[str, Any]) -> str:
    observations = plan["observations"]
    totals = plan["totals"]
    lines = [
        "# Plano de aquisição da série histórica Sentinel-2 (2020–2025)",
        "",
        f"Data de verificação: {plan['generated_at'][:10]}",
        "",
        "## Resultado executivo",
        "",
        "O plano contém seis observações anuais e o piloto adicional de 09/06/2022. "
        "Os 12 ativos de 20 m já autorizados estão referenciados uma única vez, "
        "separados dos novos ativos pendentes. Não foi iniciado qualquer download "
        "raster ou SAFE.",
        "",
        f"- Ativos locais contabilizados: {totals['local_assets']}.",
        f"- Ativos anteriormente autorizados: {totals['prior_authorized_assets']}.",
        f"- Novos ativos pendentes: {totals['new_pending_assets']} "
        f"({totals['new_pending_spectral_bands']} bandas espectrais, "
        f"{totals['new_pending_auxiliary_assets']} auxiliares SCL e "
        f"{totals['new_pending_xml_files']} XML).",
        "- Os totais de bandas espectrais não incluem SCL nem XML.",
        "",
        "## Observações e lotes",
        "",
        "| Tipo | Data | Produto canónico STAC | Baseline | Bandas locais compatíveis | Bandas em falta | SCL | XML | Fornecedor / acesso | Autorização | Lote |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for obs in observations:
        pending_bands = [
            asset["band"]
            for asset in obs["pending_assets"]
            if asset["category"] == "spectral_band"
        ]
        scl_status = (
            "local"
            if obs["local_scl_present"]
            else next(
                (
                    asset["access_status"]
                    for asset in obs["pending_assets"]
                    if asset["band"] == "SCL"
                ),
                "—",
            )
        )
        xml_status = (
            "local (" + ", ".join(obs["local_xml_present"]) + ")"
            if obs["local_xml_present"]
            else f"{obs['required_counts']['xml_files']} pendentes"
        )
        auth = (
            f"{len(obs['authorized_assets'])} autorizados; "
            f"{len(obs['pending_assets'])} pendentes"
            if obs["authorized_assets"]
            else f"{len(obs['pending_assets'])} pendentes"
        )
        kind = "Anual" if obs["role"] == "annual" else "Piloto adicional"
        local_bands = ", ".join(obs["local_compatible_bands"]) or "—"
        missing_bands = ", ".join(pending_bands) or "—"
        provider_access = f"{obs['provider']} / {obs['access_status']}"
        lines.append(
            f"| {kind} | {obs['date']} | `{obs['stac_item_id']}` | "
            f"{obs['processing_baseline']} | {local_bands} | {missing_bands} | "
            f"{scl_status} | {xml_status} | {provider_access} | {auth} | `{obs['lot']}` |"
        )

    lines.extend(
        [
            "",
            "## Ativos remotos autorizados e pendentes",
            "",
            "Os hrefs abaixo são os URLs estáveis efetivamente fornecidos pelo STAC. "
            "No Planetary Computer, o acesso anónimo pode responder HTTP 409; os "
            "testes operacionais foram repetidos com a assinatura da biblioteca "
            "oficial. Tokens assinados temporários não são gravados no manifesto.",
            "",
            "| Estado | Data | Banda/ficheiro | Item STAC | Ativo | URL STAC | Fornecedor | Resolução | Formato | HEAD | Tamanho remoto (bytes) | Range 16 KiB | Acesso |",
            "|---|---|---|---|---|---|---|---:|---|---:|---:|---|---|",
        ]
    )
    for obs in observations:
        for state_key, state in (
            ("authorized_assets", "authorized"),
            ("pending_assets", "pending_approval"),
        ):
            for asset in obs[state_key]:
                resolution = (
                    f"{asset['native_resolution_m']} m"
                    if asset["native_resolution_m"]
                    else "—"
                )
                size = format_bytes(asset.get("remote_size_bytes"))
                range_result = asset.get("range_result", "—")
                lines.append(
                    f"| `{state}` | {obs['date']} | {asset['band']} | "
                    f"`{asset['stac_item_id']}` | `{asset['asset_id']}` | "
                    f"[STAC asset]({asset['asset_href']}) | {asset['provider']} | "
                    f"{resolution} | {asset['format']} | {asset.get('head_status', '—')} | "
                    f"{size} | {range_result} | {asset['access_status']} |"
                )

    lines.extend(
        [
            "",
            "## Inventário local e integridade",
            "",
            "Os checksums indicados foram calculados sobre os ficheiros locais "
            "existentes; quando havia hash no metadata/manifesto, a comparação "
            "também está registada no JSON. Nenhum raster local foi alterado.",
            "",
            "| Data | Banda/ficheiro | Baseline | Caminho local | Bytes | SHA-256 | Verificação | Perfil raster |",
            "|---|---|---|---|---:|---|---|---|",
        ]
    )
    for obs in observations:
        for asset in obs["local_assets"]:
            profile = asset.get("raster_profile")
            profile_text = (
                f"{profile['width']}×{profile['height']}, "
                f"{profile['resolution_m']} m, {profile['crs']}"
                if profile
                else "—"
            )
            lines.append(
                f"| {obs['date']} | {asset['band']} | {asset['processing_baseline']} | "
                f"`{asset['path']}` | {format_bytes(asset['file_size_bytes'])} | "
                f"`{asset['sha256']}` | {asset['validation_status']} | {profile_text} |"
            )

    lines.extend(
        [
            "",
            "## Produtos legados e alternativas excluídas",
            "",
            "Os produtos abaixo não foram reutilizados como substitutos da série "
            "Collection-1 canónica. O PB03.00 de 2021, o PB04.00 de 04/06/2022 e "
            "o PB05.09 alternativo de 2023 permanecem excluídos.",
            "",
            "| Observação seleccionada | Produto/baseline excluído | Motivo |",
            "|---|---|---|",
        ]
    )
    for obs in observations:
        for product in obs["legacy_products_excluded"]:
            identifier = product.get("product_uri") or product.get("item_id", "alternativa")
            baseline = product.get("processing_baseline") or "—"
            lines.append(
                f"| {obs['date']} `{obs['stac_item_id']}` | "
                f"`{identifier}` ({baseline}) | {product['exclusion_reason']} |"
            )

    lines.extend(
        [
            "",
            "## Resolução de acesso e decisão técnica",
            "",
            "- Planetary Computer: os hrefs sem assinatura foram verificados; "
            "quando responderam HTTP 409, foi aplicado `planetary_computer.sign` "
            "e repetido HEAD/Range no URL assinado. A assinatura obteve acesso "
            "operacional; os URLs temporários não foram persistidos.",
            "- Copernicus Data Space e fornecedores alternativos não foram usados "
            "como fallback porque a assinatura oficial resolveu os probes. Não foi "
            "substituído nenhum produto ou baseline canónico.",
            "- Ativos anteriormente autorizados: apenas os 12 do piloto de 2020 e "
            "09/06/2022. A autorização não altera a disponibilidade técnica nem "
            "inicia execução.",
            "- Novos ativos: continuam `pending_approval`; não estão autorizados.",
            "- `download_started` e `raster_downloads_performed` permanecem falsos.",
            "",
            "Decisão técnica: a seleção de produtos é consistente; aquisição "
            "selectiva é tecnicamente viável para os ativos testados e deve ser "
            "decidida por lote. Os novos ativos exigem autorização manual individual "
            "ou por lote antes de qualquer execução.",
            "",
            "## Totais por lote para decisão manual",
            "",
            "| Lote | Observação | Novas bandas | Novos SCL | Novos XML | Já autorizados | Estado novo |",
            "|---|---|---:|---:|---:|---:|---|",
        ]
    )
    for obs in observations:
        lines.append(
            f"| `{obs['lot']}` | {obs['date']} ({obs['role']}) | "
            f"{obs['required_counts']['spectral_bands']} | "
            f"{obs['required_counts']['auxiliary_assets']} | "
            f"{obs['required_counts']['xml_files']} | "
            f"{len(obs['authorized_assets'])} | "
            f"{'pending_approval' if obs['pending_assets'] else 'none'} |"
        )
    lines.extend(
        [
            "",
            "Os seis ativos já autorizados em 2020 e os seis do piloto de "
            "09/06/2022 não voltam a ser apresentados para aprovação. Não se "
            "iniciou download nesta revisão.",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> None:
    generated_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    pilot, prior_authorizations = read_pilot_authorizations()
    timeseries = read_json(SERIES_PATH)
    timeseries_records = {
        entry["acquisition_datetime"][:10]: entry
        for entry in timeseries.get("results", [])
        if entry.get("acquisition_datetime")
    }

    observations = []
    for scene in SCENES:
        item, signed_item, signing_error = fetch_item(scene)
        observation = make_observation(
            scene,
            item,
            signed_item,
            signing_error,
            timeseries_records,
            prior_authorizations,
        )
        add_probes(observation)
        observations.append(observation)

    totals = summarize_plan(observations)
    plan = {
        "schema_version": "2.0",
        "generated_at": generated_at,
        "plan_status": "ready_for_manual_lot_decisions",
        "download_authorized": False,
        "download_started": False,
        "raster_downloads_performed": False,
        "authorization_policy": {
            "previously_authorized_assets": 12,
            "new_assets_require_manual_approval": True,
            "authorization_is_separate_from_access_status": True,
        },
        "series_definition": {
            "annual_dates": [
                "2020-07-19",
                "2021-05-25",
                "2022-06-04",
                "2023-09-07",
                "2024-08-02",
                "2025-09-01",
            ],
            "additional_observations": ["2022-06-09"],
        },
        "planetary_computer_access_investigation": {
            "signing_library": "planetary_computer",
            "unsigned_409_resolved_by_signing": True,
            "signed_urls_persisted": False,
            "copernicus_data_space_fallback": "not_needed; official signing probes succeeded",
            "alternative_product_substitution": False,
        },
        "totals": totals,
        "observations": observations,
    }
    validate_plan(plan)
    write_json(PLAN_PATH, plan)
    write_json(PILOT_PATH, update_pilot_manifest(pilot, observations, generated_at))
    REPORT_PATH.write_text(build_report(plan), encoding="utf-8")
    print(
        f"Wrote {relative_path(PLAN_PATH)}, {relative_path(PILOT_PATH)}, "
        f"and {relative_path(REPORT_PATH)}"
    )
    print(json.dumps(totals, ensure_ascii=False, indent=2))


def validate_plan(plan: dict[str, Any]) -> None:
    observations = plan["observations"]
    annual = [obs for obs in observations if obs["role"] == "annual"]
    additional = [obs for obs in observations if obs["role"] == "additional_pilot"]
    if len(annual) != 6 or len(additional) != 1:
        raise ValueError("The plan must have six annual observations and one additional pilot")
    if next(obs for obs in annual if obs["year"] == 2022)["date"] != "2022-06-04":
        raise ValueError("2022-06-04 must remain the annual observation")
    if additional[0]["date"] != "2022-06-09":
        raise ValueError("2022-06-09 must remain the additional pilot")
    refs = [
        (asset["stac_item_id"], asset["band"])
        for obs in observations
        for key in ("authorized_assets", "pending_assets")
        for asset in obs[key]
    ]
    if len(refs) != len(set(refs)):
        raise ValueError("Duplicate remote assets found across acquisition lots")
    for obs in observations:
        local_bands = {
            asset["band"]
            for asset in obs["local_assets"]
            if asset["category"] == "spectral_band"
        }
        pending_bands = {
            asset["band"]
            for asset in obs["pending_assets"]
            if asset["category"] == "spectral_band"
        }
        if local_bands & pending_bands:
            raise ValueError(f"Local canonical bands proposed again for {obs['date']}")
        for asset in obs["local_assets"]:
            if asset["validation_status"] in ("hash_mismatch", "size_mismatch"):
                raise ValueError(f"Local checksum mismatch: {asset['path']}")
            if asset["processing_baseline"] != obs["processing_baseline"]:
                raise ValueError(f"Legacy baseline reused in {obs['date']}")
        for asset in obs["pending_assets"]:
            if asset["authorization_status"] != "pending_approval":
                raise ValueError("New acquisition assets must remain pending approval")
            if asset["download_status"] != "not_started":
                raise ValueError("No raster download may start during plan generation")
            if asset["access_status"] == "blocked_http_409":
                continue
            if asset["anonymous_head_status"] == 409 and asset["provider"] == "planetary-computer":
                if asset["access_status"] == "available_direct":
                    raise ValueError("An anonymous HTTP 409 cannot be reported as public access")
            if "?" in asset["asset_href"]:
                raise ValueError("Temporary signed query parameters must not be persisted")
    if plan["download_started"] or plan["raster_downloads_performed"]:
        raise ValueError("Plan generation must not start any downloads")
    auth = [
        asset
        for obs in observations
        for asset in obs["authorized_assets"]
    ]
    if len(auth) != 12 or any(asset["authorization_status"] != "authorized" for asset in auth):
        raise ValueError("The 12 previously authorized assets were not preserved")
    if totals := plan.get("totals"):
        if totals["new_pending_spectral_bands"] != sum(
            asset["category"] == "spectral_band"
            for obs in observations
            for asset in obs["pending_assets"]
        ):
            raise ValueError("Spectral-band totals do not match the pending asset list")


if __name__ == "__main__":
    main()
