from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import requests

ROOT = Path(__file__).resolve().parents[1]
DESTINATION = ROOT / "metadata" / "acquisition_plans" / "GEODATA_SENTINEL2_HISTORICAL_SERIES_2020_2025.json"
REPORT = ROOT / "docs" / "FASE3_1_HISTORICAL_SERIES_ACQUISITION_PLAN.md"
TIMESERIES = ROOT / "metadata" / "sentinel2_timeseries.json"
QUALIFIED = ROOT / "data" / "geourban" / "qualified_sentinel2_2020_2025.json"
PILOT_MANIFEST = ROOT / "metadata" / "acquisition_plans" / "FASE3_1_PILOT_BANDS_MANIFEST.json"
PC_ITEM_URL = "https://planetarycomputer.microsoft.com/api/stac/v1/collections/sentinel-2-l2a/items/{}"
PRIMARY_BANDS = ("B02", "B03", "B04", "B05", "B06", "B07", "B08", "B8A", "B11", "B12")
TEN_METER_BANDS = {"B02", "B03", "B04", "B08"}
LOCAL_BANDS = ("B02", "B03", "B04", "B08")
ANNUAL_LOTS = {2020: "lot-1-annual-reference", 2021: "lot-2", 2022: "lot-2", 2023: "lot-3", 2024: "lot-3"}
REQUEST_TIMEOUT = (5, 12)


def get_json(url: str) -> dict[str, Any]:
    response = requests.get(url, timeout=REQUEST_TIMEOUT)
    response.raise_for_status()
    return response.json()


def probe_asset(asset: dict[str, Any], probe_range: bool) -> dict[str, Any]:
    result: dict[str, Any] = {
        "head_status": None,
        "range_status": None,
        "supports_range": None if probe_range else "not_tested",
        "range_bytes_received": None,
        "probe_error": None,
    }
    try:
        response = requests.head(asset["asset_href"], timeout=REQUEST_TIMEOUT, allow_redirects=True)
        result["head_status"] = response.status_code
        length = response.headers.get("Content-Length")
        if length and length.isdigit():
            result["file_size_bytes"] = int(length)
        response.close()
    except requests.RequestException as error:
        result["head_error"] = f"{type(error).__name__}: {error}"

    if probe_range:
        try:
            response = requests.get(
                asset["asset_href"],
                headers={"Range": "bytes=0-16383", "Accept-Encoding": "identity"},
                timeout=REQUEST_TIMEOUT,
                stream=True,
            )
            result["range_status"] = response.status_code
            result["supports_range"] = (
                response.status_code == 206 and "Content-Range" in response.headers
            )
            result["range_bytes_received"] = len(response.raw.read(16 * 1024))
            content_range = response.headers.get("Content-Range", "")
            if "/" in content_range and content_range.rsplit("/", 1)[1].isdigit():
                result["file_size_bytes"] = int(content_range.rsplit("/", 1)[1])
            response.close()
        except requests.RequestException as error:
            result["range_error"] = f"{type(error).__name__}: {error}"
    return result


def stac_item(item_id: str) -> dict[str, Any]:
    item = get_json(PC_ITEM_URL.format(item_id))
    if item.get("id") != item_id:
        raise ValueError(f"STAC returned {item.get('id')!r} for requested item {item_id!r}")
    return item


def native_resolution(band: str) -> int | None:
    if band in TEN_METER_BANDS:
        return 10
    if band in PRIMARY_BANDS or band == "SCL":
        return 20
    return None


def remote_asset(item: dict[str, Any], key: str, category: str) -> dict[str, Any]:
    asset = item["assets"].get(key)
    if asset is None:
        raise KeyError(f"STAC item {item['id']} does not contain asset {key!r}")
    band = key if key in PRIMARY_BANDS or key == "SCL" else key
    return {
        "band": band,
        "category": category,
        "native_resolution_m": native_resolution(band),
        "provider": "microsoft-planetary-computer",
        "stac_collection": item["collection"],
        "stac_item_id": item["id"],
        "stac_asset_key": key,
        "asset_id": key,
        "asset_href": asset["href"],
        "media_type": asset.get("type"),
        "file_size_bytes": asset.get("file:size"),
        "exists_locally": False,
        "required_to_acquire": True,
        "authorization_status": "pending_approval",
        "download_status": "not_started",
    }


def local_asset_records(record: dict[str, Any]) -> list[dict[str, Any]]:
    assets = []
    for band in LOCAL_BANDS:
        if band not in record["bands"]:
            continue
        assets.append({
            "band": band,
            "category": "primary",
            "path": record["spectral"]["path"],
            "size_bytes": record["spectral"]["size_bytes"],
            "sha256": record["spectral"]["sha256"],
            "native_resolution_m": 10,
            "validation_status": record["status"],
        })
    scl = record.get("scene_classification")
    if scl:
        assets.append({
            "band": "SCL",
            "category": "auxiliary",
            "path": scl["path"],
            "size_bytes": scl["size_bytes"],
            "sha256": scl["sha256"],
            "native_resolution_m": 20,
            "validation_status": record["status"],
        })
    return assets


def product_id(item: dict[str, Any]) -> str | None:
    return item.get("properties", {}).get("s2:product_uri")


def build_annual_observation(
    year: int,
    record: dict[str, Any],
    item: dict[str, Any],
    missing_bands: tuple[str, ...],
    candidates: list[dict[str, Any]],
) -> dict[str, Any]:
    properties = item["properties"]
    baseline = properties.get("s2:processing_baseline")
    if not baseline:
        raise ValueError(f"STAC item {item['id']} has no processing baseline")
    assets = [remote_asset(item, band, "primary") for band in missing_bands]
    if not record.get("scene_classification"):
        assets.append(remote_asset(item, "SCL", "auxiliary"))
    assets.extend(
        remote_asset(item, key, "metadata")
        for key in ("product-metadata", "granule-metadata")
    )
    earth_search_candidate = next(
        (
            candidate for candidate in candidates
            if candidate["datetime"][:10] == record["acquisition_datetime"][:10]
            and candidate["platform"].lower() in item["id"].lower()
        ),
        None,
    )
    return {
        "year": year,
        "date": record["acquisition_datetime"][:10],
        "datetime": item["properties"].get("datetime"),
        "scene_id": item["id"],
        "product_id": product_id(item),
        "platform": properties.get("platform"),
        "tile": "33LUL",
        "processing_baseline": baseline,
        "collection": item["collection"],
        "lot": ANNUAL_LOTS[year],
        "local_assets": local_asset_records(record),
        "assets": assets,
        "series_source": "metadata/sentinel2_timeseries.json",
        "catalog_alternative": earth_search_candidate,
    }


def candidate_summary(scenes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    ranked = sorted(
        (scene for scene in scenes if scene["datetime"].startswith("2025")),
        key=lambda scene: (
            -scene.get("local_quality", {}).get("valid_fraction", 0),
            scene.get("cloud_cover", 100),
        ),
    )
    return [
        {
            "rank": rank,
            "date": scene["datetime"][:10],
            "datetime": scene["datetime"],
            "id": scene["id"],
            "platform": scene["platform"],
            "processing_baseline": scene["processing_baseline"],
            "product_uri": scene["radiometric_tags"].get("s2:product_uri"),
            "catalog_cloud_cover_percent": scene["cloud_cover"],
            "aoi_valid_fraction": scene.get("local_quality", {}).get("valid_fraction"),
            "aoi_coverage_fraction": scene["geometry_coverage_fraction"],
            "assets_available_in_qualification": scene["assets_available"],
            "provider": scene["provider"],
        }
        for rank, scene in enumerate(ranked[:5], start=1)
    ]


def stac_item_id_from_product_uri(uri: str) -> str:
    if not uri.endswith(".SAFE") or "_N" not in uri:
        raise ValueError(f"Unexpected Sentinel product URI: {uri!r}")
    return uri[:-5].replace("_N0511_", "_")


def render_report(manifest: dict[str, Any]) -> str:
    lines = [
        "# GeoUrban Sentinel-2 2020–2025 — plano de aquisição",
        "",
        f"Gerado em {manifest['generated_at']}. Este documento é um plano, não uma autorização.",
        "",
        "## Decisão operacional",
        "",
        "- Nenhum raster foi descarregado durante a geração deste plano. Os testes remotos limitaram-se a `HEAD` e pedidos `Range: bytes=0-16383` (os XML só foram verificados por `HEAD`).",
        "- Todos os novos assets propostos ficam `pending_approval`; os 12 registos do lote piloto foram copiados sem alterar os seus estados.",
        "- Não descarregar pacotes SAFE nem iniciar aquisições até aprovação manual por asset.",
        "- Cada observação usa um único produto e baseline. Os produtos locais de 2020, 2021 e 2022 são PB02.12, PB03.00 e PB04.00; os pilotos do lote 1 são observações/reprocessamentos separados PB05.00 e PB05.10, e não devem ser misturados com os mosaicos anuais.",
        "",
        "## Escolha de 2025",
        "",
        "A lista abaixo vem do inventário qualificado local e está ordenada pela fracção válida SCL dentro da AOI (desempate por menor cloud cover global). A recomendação é 2025-09-01: 99,7624% de pixels válidos na AOI e cobertura integral. O produto local de 2025-05-29 é outra aquisição; os seus pixels não satisfazem os assets de 2025-09-01.",
        "",
        "| Rank | Data | STAC Earth Search | Baseline | Cloud cover % | AOI válida % | Cobertura AOI |",
        "|---:|---|---|---|---:|---:|---:|",
    ]
    for candidate in manifest["candidates_2025"]:
        valid = candidate["aoi_valid_fraction"] * 100
        coverage = candidate["aoi_coverage_fraction"] * 100
        lines.append(
            f"| {candidate['rank']} | {candidate['date']} | `{candidate['id']}` | "
            f"{candidate['processing_baseline']} | {candidate['catalog_cloud_cover_percent']:.4f} | "
            f"{valid:.4f} | {coverage:.1f}% |"
        )
    lines.extend([
        "",
        f"Item PC verificado para a recomendação: `{manifest['recommended_2025']['stac_item_id']}`; "
        f"produto `{manifest['recommended_2025']['product_id']}`.",
        "",
        "## Inventário local e observações",
        "",
        "| Ano | Data | STAC item (série anual) | Baseline confirmado | Bandas locais | Assets a adquirir | Lote |",
        "|---:|---|---|---|---|---|---|",
    ])
    for observation in manifest["observations"]:
        local_bands = ", ".join(asset["band"] for asset in observation["local_assets"]) or "—"
        to_acquire = ", ".join(asset["band"] for asset in observation["assets"]) or "—"
        lines.append(
            f"| {observation['year']} | {observation['date']} | `{observation['scene_id']}` | "
            f"{observation['processing_baseline']} | {local_bands} | {to_acquire} | {observation['lot']} |"
        )
    lines.extend([
        "",
        "O produto PC de 2025-05-29 já tem B02/B03/B04/B08 e SCL validados localmente, mas foi mantido como alternativa, não combinado com a observação recomendada de 2025-09-01. Os assets locais são os registados em `metadata/sentinel2_timeseries.json`; as referências `product_id`, `processing_baseline` e hrefs remotos foram lidas dos itens STAC correspondentes.",
        "",
        "## Assets pendentes — detalhe remoto",
        "",
        "Tamanho refere-se ao `Content-Length` do HEAD ou ao total declarado em `Content-Range`; se ambos não o forneceram, é indicado como desconhecido. `Range` apenas significa que o pedido limitado respondeu com 206 e `Content-Range`. URLs são hrefs reais publicados pelo STAC ou preservados do manifesto piloto.",
        "",
        "| Lote | Data | Cena | Baseline | Banda/ficheiro | ID do asset | Res. m | Formato | Bytes | HEAD | Range | Bytes lidos | Autorização | URL remoto real |",
        "|---|---|---|---|---|---|---:|---|---:|---:|---|---:|---|---|",
    ])
    for observation in manifest["observations"]:
        for asset in observation["assets"]:
            size = asset.get("file_size_bytes")
            size_text = str(size) if size is not None else "desconhecido"
            resolution = asset.get("native_resolution_m")
            resolution_text = str(resolution) if resolution is not None else "—"
            range_value = asset.get("supports_range")
            range_text = "206" if range_value is True else (
                "não" if range_value is False else str(asset.get("range_status") or range_value or "não testado")
            )
            href = asset.get("asset_href", "")
            lines.append(
                f"| {observation['lot']} | {observation['date']} | `{observation['scene_id']}` | "
                f"{observation['processing_baseline']} | {asset['band']} | `{asset['asset_id']}` | "
                f"{resolution_text} | `{asset.get('media_type') or 'desconhecido'}` | {size_text} | "
                f"{asset.get('head_status') or 'erro'} | {range_text} | "
                f"{asset.get('range_bytes_received') if asset.get('range_bytes_received') is not None else '—'} | "
                f"{asset.get('authorization_status', 'pending_approval')} | <{href}> |"
            )
    for observation in manifest["prior_lot_1"]:
        for asset in observation["assets"]:
            href = asset["asset_href"]
            lines.append(
                f"| lot-1-pilots | {observation['date']} | `{observation['scene_id']}` | "
                f"{observation['processing_baseline']} | {asset['band']} | `{asset['asset_id']}` | "
                f"{asset['native_resolution']} | `{asset['media_type']}` | {asset['file_size_bytes']} | "
                f"{asset.get('head_status', 'pré-verificado')} | {asset.get('range_status', 'pré-verificado')} | "
                f"— | {asset['authorization_status']} | <{href}> |"
            )
    lines.extend([
        "",
        "## Lotes e controlos",
        "",
        "| Lote | Conteúdo | Assets | Estado |",
        "|---|---|---:|---|",
    ])
    for lot, details in manifest["lot_summary"].items():
        lines.append(
            f"| {lot} | {details['description']} | {details['asset_count']} | "
            f"{details['authorization_status']} |"
        )
    lines.extend([
        "",
        "- Bandas primárias: B02/B03/B04/B08 a 10 m; B05/B06/B07/B8A/B11/B12 a 20 m.",
        "- SCL é auxiliar nativo a 20 m. MTD_MSIL2A.xml e MTD_TL.xml são listados como metadados; os seus corpos não foram lidos.",
        "- Não foram incluídos AOT/WVP, bandas B01/B09, previews, produtos L1C ou assets do item alternativo de 2025.",
        "- Validação estrutural: cada par STAC item + asset key proposto é único; todos os novos assets estão pendentes; Lot 1 conserva `download_authorized=false` e `pending_approval`.",
        "",
        "## Autorização individual",
        "",
        "A tabela de assets pendentes acima é a lista de controlo: autorize individualmente apenas os registos escolhidos. A criação do plano não autoriza qualquer transferência.",
        "",
    ])
    return "\n".join(lines)


def main() -> None:
    timeseries = json.loads(TIMESERIES.read_text(encoding="utf-8"))
    qualified = json.loads(QUALIFIED.read_text(encoding="utf-8"))
    pilot_manifest = json.loads(PILOT_MANIFEST.read_text(encoding="utf-8"))
    annual_records = {
        record["year"]: record
        for record in timeseries["results"]
        if 2020 <= record["year"] <= 2024
    }
    if set(annual_records) != {2020, 2021, 2022, 2023, 2024}:
        raise ValueError("The annual series must contain exactly one local record for 2020–2024")
    candidates_2025 = candidate_summary(qualified["scenes"])
    if not candidates_2025:
        raise ValueError("No qualified 2025 candidates were found")
    recommended_candidate = next(
        scene for scene in qualified["scenes"]
        if scene["id"] == candidates_2025[0]["id"]
    )
    if recommended_candidate.get("final_state") != "selected":
        raise ValueError("The recommended 2025 candidate is not marked selected in the qualified inventory")
    recommended_item_id = stac_item_id_from_product_uri(
        recommended_candidate["radiometric_tags"]["s2:product_uri"]
    )

    observations = []
    for year, record in annual_records.items():
        item = stac_item(record["item_id"])
        observations.append(
            build_annual_observation(
                year,
                record,
                item,
                tuple(band for band in PRIMARY_BANDS if band not in LOCAL_BANDS),
                candidates_2025,
            )
        )

    recommended_item = stac_item(recommended_item_id)
    if product_id(recommended_item) != recommended_candidate["radiometric_tags"]["s2:product_uri"]:
        raise ValueError("The 2025 PC item does not match the selected Earth Search product URI")
    recommended_observation = {
        "year": 2025,
        "date": recommended_item["properties"]["datetime"][:10],
        "datetime": recommended_item["properties"]["datetime"],
        "scene_id": recommended_item["id"],
        "earth_search_item_id": recommended_candidate["id"],
        "product_id": product_id(recommended_item),
        "platform": recommended_item["properties"].get("platform"),
        "tile": "33LUL",
        "processing_baseline": recommended_item["properties"].get("s2:processing_baseline"),
        "collection": recommended_item["collection"],
        "lot": "lot-4",
        "local_assets": [],
        "assets": [
            remote_asset(recommended_item, band, "primary") for band in PRIMARY_BANDS
        ] + [
            remote_asset(recommended_item, "SCL", "auxiliary"),
            remote_asset(recommended_item, "product-metadata", "metadata"),
            remote_asset(recommended_item, "granule-metadata", "metadata"),
        ],
        "series_source": "2025 qualified Earth Search candidate, cross-checked against Planetary Computer item",
        "catalog_alternative": recommended_candidate,
    }
    observations.append(recommended_observation)

    for observation in observations:
        for asset in observation["assets"]:
            asset["range_probe_requested"] = asset["category"] != "metadata"

    probe_jobs = []
    for observation in observations:
        for asset in observation["assets"]:
            probe_jobs.append((asset, asset["range_probe_requested"]))
    with ThreadPoolExecutor(max_workers=10) as executor:
        futures = {
            executor.submit(probe_asset, asset, probe_range): asset
            for asset, probe_range in probe_jobs
        }
        for future in as_completed(futures):
            asset = futures[future]
            asset.update(future.result())

    prior_lot_1 = []
    for pilot_asset in pilot_manifest["assets"]:
        year = 2020 if pilot_asset["scene_id"].startswith("S2A_T33LUL_20200719") else 2022
        prior_lot_1.append({
            "year": year,
            "date": "2020-07-19" if year == 2020 else "2022-06-09",
            "scene_id": pilot_asset["scene_id"],
            "processing_baseline": pilot_asset["processing_baseline"],
            "assets": [pilot_asset],
        })
    prior_by_scene: dict[str, dict[str, Any]] = {}
    for observation in prior_lot_1:
        key = observation["scene_id"]
        if key not in prior_by_scene:
            prior_by_scene[key] = {**observation, "assets": []}
        prior_by_scene[key]["assets"].extend(observation["assets"])
    prior_lot_1 = list(prior_by_scene.values())

    all_new_assets = [
        asset
        for observation in observations
        for asset in observation["assets"]
    ]
    unique_asset_keys = {
        (asset["stac_collection"], asset["stac_item_id"], asset["stac_asset_key"])
        for asset in all_new_assets
    }
    if len(unique_asset_keys) != len(all_new_assets):
        raise ValueError("Duplicate STAC item + asset key found in the acquisition plan")
    if any(asset["authorization_status"] != "pending_approval" for asset in all_new_assets):
        raise ValueError("A new asset is not pending approval")
    if pilot_manifest.get("download_authorized") is not False or any(
        asset["authorization_status"] != "pending_approval"
        for observation in prior_lot_1 for asset in observation["assets"]
    ):
        raise ValueError("The existing Lot 1 authorization state must remain unchanged")

    manifest = {
        "generated_at": datetime.now(UTC).isoformat(),
        "plan_status": "pending_approval",
        "download_authorized": False,
        "safe_download_allowed": False,
        "raster_downloads_performed": False,
        "aoi": timeseries["study_area"],
        "series_profile": {
            "primary_bands": list(PRIMARY_BANDS),
            "local_bands_by_observation": list(LOCAL_BANDS),
            "auxiliary_required": ["SCL", "product-metadata", "granule-metadata"],
            "note": "The processing baseline is verified independently for each product; assets from different product IDs or baselines must not be mixed.",
        },
        "candidates_2025": candidates_2025,
        "recommended_2025": {
            "stac_item_id": recommended_item["id"],
            "product_id": product_id(recommended_item),
            "processing_baseline": recommended_item["properties"].get("s2:processing_baseline"),
            "reason": "Highest measured AOI valid-pixel fraction among the qualified 2025 candidates; the local 2025-05-29 product is a separate acquisition.",
        },
        "observations": observations,
        "prior_lot_1": prior_lot_1,
        "lot_summary": {},
        "restrictions": [
            "No Sentinel-2 raster assets were downloaded while preparing this plan.",
            "No complete SAFE package may be acquired.",
            "No asset is approved; each requires individual manual authorization.",
            "Do not mix assets from different STAC products or processing baselines.",
            "Do not modify previously validated scientific products.",
        ],
    }
    lot_descriptions = {
        "lot-1-annual-reference": "2020 annual-series product; separate from the pending PB05.00 pilot reprocessing",
        "lot-2": "2021–2022 annual-series products",
        "lot-3": "2023–2024 annual-series products",
        "lot-4": "Recommended 2025-09-01 product",
        "lot-1-pilots": "12 assets preserved from the existing pilot manifest",
    }
    for lot, description in lot_descriptions.items():
        if lot == "lot-1-pilots":
            count = sum(len(observation["assets"]) for observation in prior_lot_1)
        else:
            count = sum(
                len(observation["assets"])
                for observation in observations if observation["lot"] == lot
            )
        manifest["lot_summary"][lot] = {
            "description": description,
            "asset_count": count,
            "authorization_status": "pending_approval",
        }

    DESTINATION.parent.mkdir(parents=True, exist_ok=True)
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    DESTINATION.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    REPORT.write_text(render_report(manifest), encoding="utf-8")
    print(json.dumps({
        "manifest": str(DESTINATION),
        "report": str(REPORT),
        "observations": len(observations),
        "proposed_assets": len(all_new_assets),
        "preserved_lot_1_assets": sum(len(item["assets"]) for item in prior_lot_1),
        "recommended_2025": manifest["recommended_2025"],
        "lot_summary": manifest["lot_summary"],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
