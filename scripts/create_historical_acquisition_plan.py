from __future__ import annotations

import json
import re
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
EARTH_SEARCH_ITEM_URL = "https://earth-search.aws.element84.com/v1/collections/sentinel-2-c1-l2a/items/{}"
PRIMARY_BANDS = ("B02", "B03", "B04", "B05", "B06", "B07", "B08", "B8A", "B11", "B12")
TEN_METER_BANDS = {"B02", "B03", "B04", "B08"}
LOCAL_BANDS = ("B02", "B03", "B04", "B08")
CANONICAL_TARGETS = {
    2020: {"item_id": "S2A_T33LUL_20200719T092922_L2A", "provider": "earth-search/aws", "expected_baseline": "05.00"},
    2021: {"item_id": "S2A_T33LUL_20210525T092806_L2A", "provider": "earth-search/aws", "expected_baseline": "05.00"},
    2022: {"item_id": "S2A_MSIL2A_20220609T090601_R050_T33LUL_20240619T205636", "provider": "microsoft-planetary-computer", "expected_baseline": "05.10"},
    2023: {"item_id": "S2B_MSIL2A_20230907T090559_R050_T33LUL_20240916T152818", "provider": "microsoft-planetary-computer", "expected_baseline": "05.10"},
    2024: {"item_id": "S2B_MSIL2A_20240802T090559_R050_T33LUL_20240802T121248", "provider": "microsoft-planetary-computer", "expected_baseline": "05.11"},
    2025: {"item_id": "S2C_MSIL2A_20250901T090611_R050_T33LUL_20250901T150013", "provider": "microsoft-planetary-computer", "expected_baseline": "05.11"},
}
ANNUAL_LOTS = {2020: "lot-1-annual-reference", 2021: "lot-2", 2022: "lot-2", 2023: "lot-3", 2024: "lot-3", 2025: "lot-4"}
EARTH_SEARCH_ASSET_KEYS = {
    "B02": "blue", "B03": "green", "B04": "red", "B05": "rededge1",
    "B06": "rededge2", "B07": "rededge3", "B08": "nir", "B8A": "nir08",
    "B11": "swir16", "B12": "swir22", "SCL": "scl",
    "product-metadata": "product_metadata", "granule-metadata": "granule_metadata",
}
REQUEST_TIMEOUT = (15, 20)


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
            result["range_bytes_received"] = (
                len(response.raw.read(16 * 1024)) if response.status_code == 206 else 0
            )
            content_range = response.headers.get("Content-Range", "")
            if "/" in content_range and content_range.rsplit("/", 1)[1].isdigit():
                result["file_size_bytes"] = int(content_range.rsplit("/", 1)[1])
            response.close()
        except requests.RequestException as error:
            result["range_error"] = f"{type(error).__name__}: {error}"
    return result


def stac_item(item_id: str, provider: str) -> dict[str, Any]:
    url_template = EARTH_SEARCH_ITEM_URL if provider == "earth-search/aws" else PC_ITEM_URL
    item = get_json(url_template.format(item_id))
    if item.get("id") != item_id:
        raise ValueError(f"STAC returned {item.get('id')!r} for requested item {item_id!r}")
    return item


def native_resolution(band: str) -> int | None:
    if band in TEN_METER_BANDS:
        return 10
    if band in PRIMARY_BANDS or band == "SCL":
        return 20
    return None


def remote_asset(item: dict[str, Any], key: str, category: str, provider: str) -> dict[str, Any]:
    asset_key = EARTH_SEARCH_ASSET_KEYS.get(key, key) if provider == "earth-search/aws" else key
    asset = item["assets"].get(asset_key)
    if asset is None:
        raise KeyError(f"STAC item {item['id']} does not contain asset {asset_key!r}")
    band = key if key in PRIMARY_BANDS or key == "SCL" else key
    return {
        "band": band,
        "category": category,
        "native_resolution_m": native_resolution(band),
        "provider": provider,
        "stac_collection": item["collection"],
        "stac_item_id": item["id"],
        "stac_asset_key": asset_key,
        "asset_id": asset_key,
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


def local_product_uri(record: dict[str, Any]) -> str | None:
    for source_url in record.get("source_asset_urls", {}).values():
        for component in source_url.split("/"):
            if component.endswith(".SAFE"):
                return component
    return None


def product_baseline(product_uri: str | None) -> str | None:
    if product_uri is None:
        return None
    match = re.search(r"_N(\d{4})_", product_uri)
    if match is None:
        return None
    version = match.group(1)
    return f"{version[:2]}.{version[2:]}"


def build_observation(
    year: int,
    record: dict[str, Any],
    item: dict[str, Any],
    prior_asset_keys: set[tuple[str, str, str]],
) -> dict[str, Any]:
    properties = item["properties"]
    baseline = properties.get("s2:processing_baseline")
    if not baseline:
        raise ValueError(f"STAC item {item['id']} has no processing baseline")
    target = CANONICAL_TARGETS[year]
    if baseline != target["expected_baseline"]:
        raise ValueError(
            f"{year} target {item['id']} baseline is {baseline}, "
            f"expected {target['expected_baseline']}"
        )

    canonical_product = product_id(item)
    legacy_product_uri = local_product_uri(record)
    local_product_matches = bool(canonical_product) and canonical_product == legacy_product_uri
    matching_local_assets = local_asset_records(record) if local_product_matches else []
    matching_local_bands = {asset["band"] for asset in matching_local_assets}
    candidate_assets = [
        remote_asset(item, band, "primary", target["provider"])
        for band in PRIMARY_BANDS if band not in matching_local_bands
    ]
    if "SCL" not in matching_local_bands:
        candidate_assets.append(remote_asset(item, "SCL", "auxiliary", target["provider"]))

    assets = []
    pending_assets = []
    for asset in candidate_assets:
        key = (asset["stac_collection"], asset["stac_item_id"], asset["stac_asset_key"])
        if key in prior_asset_keys:
            asset["manifest_source"] = str(PILOT_MANIFEST.relative_to(ROOT))
            pending_assets.append(asset)
        else:
            assets.append(asset)
    assets.extend(
        remote_asset(item, key, "metadata", target["provider"])
        for key in ("product-metadata", "granule-metadata")
    )
    legacy_assets = [] if local_product_matches else local_asset_records(record)

    return {
        "year": year,
        "date": properties.get("datetime", record["acquisition_datetime"])[:10],
        "datetime": item["properties"].get("datetime"),
        "scene_id": item["id"],
        "product_id": canonical_product,
        "platform": properties.get("platform"),
        "tile": "33LUL",
        "processing_baseline": baseline,
        "collection": item["collection"],
        "lot": ANNUAL_LOTS[year],
        "local_assets": matching_local_assets,
        "legacy_local_assets": legacy_assets,
        "local_product_matches_target": local_product_matches,
        "pending_assets_from_prior_manifest": pending_assets,
        "assets": assets,
        "series_source": target["provider"],
        "legacy_record": {
            "item_id": record["item_id"],
            "date": record["acquisition_datetime"][:10],
            "spectral_path": record.get("spectral", {}).get("path"),
            "product_uri": legacy_product_uri,
            "processing_baseline": product_baseline(legacy_product_uri),
        },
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
        "- Os ativos novos e os 12 ativos piloto continuam `pending_approval`; o manifesto piloto original não foi alterado.",
        "- Os links piloto desta cópia usam hrefs atuais do STAC sem tokens SAS temporários; os probes limitados foram repetidos para esta revisão.",
        "- Não descarregar pacotes SAFE nem iniciar aquisições até aprovação manual por asset.",
        "- Cada observação usa um único produto e baseline. Os ativos anuais locais de 2020, 2021 e 2022 pertencem a PB02.12, PB03.00 e PB04.00 e não são contados como ativos dos produtos canónicos PB05.00/PB05.10.",
        "- Os produtos de 2023 PB05.10 e 2024 PB05.11 coincidem com os registos locais por URI de produto; só nesses anos as bandas locais correspondentes são descontadas.",
        "- Os hrefs do Planetary Computer foram confirmados no STAC, mas o armazenamento respondeu HTTP 409 (acesso público não permitido) aos probes. Esses ativos não estão prontos para aquisição anónima; exigir resolução de acesso antes da autorização.",
        "",
        "## Escolha de 2025",
        "",
        "A lista abaixo vem do inventário qualificado local e está ordenada pela fracção válida SCL dentro da AOI (desempate por menor cloud cover global). A recomendação é 2025-09-01: 99,7624% de pixels válidos na AOI e cobertura integral. O produto local de 2025-05-29 é outra aquisição; os seus pixels não satisfazem os assets de 2025-09-01.",
        "",
        "| Rank | Data | Item qualificado | Baseline | Cloud cover % | AOI válida % | Cobertura AOI |",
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
        f"Item PC verificado para a recomendação: `{manifest['recommended_2025']['stac_item_id']}` "
        f"(candidato Earth Search `{manifest['recommended_2025']['earth_search_item_id']}`); "
        f"produto `{manifest['recommended_2025']['product_id']}`.",
        "",
        "## Inventário local e observações",
        "",
        "| Ano | Data canónica | Item STAC canónico | Baseline | Bandas locais compatíveis | Legado excluído | Novos assets | Pendentes piloto | Lote |",
        "|---:|---|---|---|---|---|---|---:|---|",
    ])
    for observation in manifest["observations"]:
        local_bands = ", ".join(asset["band"] for asset in observation["local_assets"]) or "—"
        legacy_bands = ", ".join(asset["band"] for asset in observation["legacy_local_assets"]) or "—"
        to_acquire = ", ".join(asset["band"] for asset in observation["assets"]) or "—"
        already_pending = len(observation["pending_assets_from_prior_manifest"])
        lines.append(
            f"| {observation['year']} | {observation['date']} | `{observation['scene_id']}` | "
            f"{observation['processing_baseline']} | {local_bands} | {legacy_bands} | {to_acquire} | "
            f"{already_pending} | {observation['lot']} |"
        )
    lines.extend([
        "",
        "Os ativos locais de 2020–2022 e 2025 são inventariados como legado, mas não reduzem a aquisição do produto canónico porque a URI de produto ou a observação não coincide. O item qualificado de 2023 da Earth Search (PB05.09) não foi usado: selecionou-se o produto PC PB05.10. A aquisição local 2025-05-29 também é diferente da recomendação 2025-09-01.",
        "",
        "## Assets pendentes — detalhe remoto",
        "",
        "Tamanho refere-se ao `Content-Length` do HEAD ou ao total declarado em `Content-Range`; se ambos não o forneceram, é indicado como desconhecido. `Range` só é suportado quando o pedido limitado respondeu com 206 e `Content-Range`; respostas 409 indicam href conhecido, mas acesso público recusado. URLs são hrefs atuais publicados pelo STAC; tokens SAS temporários do manifesto de origem não foram copiados.",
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
    for observation in manifest["prior_pilot_assets"]:
        for asset in observation["assets"]:
            href = asset["asset_href"]
            size = asset.get("file_size_bytes")
            resolution = asset.get("native_resolution_m")
            range_value = asset.get("supports_range")
            range_text = "206" if range_value is True else (
                "não" if range_value is False else str(asset.get("range_status") or "não testado")
            )
            lines.append(
                f"| piloto existente | {observation['date']} | `{observation['scene_id']}` | "
                f"{observation['processing_baseline']} | {asset['band']} | `{asset['asset_id']}` | "
                f"{resolution if resolution is not None else '—'} | "
                f"`{asset.get('media_type') or 'desconhecido'}` | "
                f"{size if size is not None else 'desconhecido'} | "
                f"{asset.get('head_status') or 'erro'} | {range_text} | "
                f"{asset.get('range_bytes_received') if asset.get('range_bytes_received') is not None else '—'} | "
                f"{asset['authorization_status']} | <{href}> |"
            )
    lines.extend([
        "",
        "### Resumo dos probes",
        "",
        "| Fornecedor | Assets | HEAD | Range 206 | Range recusado/falhado | Range não testado |",
        "|---|---:|---|---:|---:|---:|",
    ])
    for provider in sorted({
        asset["provider"]
        for observation in manifest["observations"]
        for asset in observation["assets"] + observation["pending_assets_from_prior_manifest"]
    }):
        provider_assets = [
            asset
            for observation in manifest["observations"]
            for asset in observation["assets"] + observation["pending_assets_from_prior_manifest"]
            if asset["provider"] == provider
        ]
        head_counts = {}
        for asset in provider_assets:
            status = str(asset.get("head_status") or "erro")
            head_counts[status] = head_counts.get(status, 0) + 1
        range_ok = sum(asset.get("range_status") == 206 for asset in provider_assets)
        range_failed = sum(
            asset.get("range_status") not in (None, 206)
            and asset.get("range_status") != "not_tested"
            for asset in provider_assets
        )
        range_unchecked = sum(
            asset.get("range_status") is None
            or asset.get("range_status") == "not_tested"
            for asset in provider_assets
        )
        head_summary = ", ".join(
            f"{status}: {count}" for status, count in sorted(head_counts.items())
        )
        lines.append(
            f"| {provider} | {len(provider_assets)} | {head_summary} | "
            f"{range_ok} | {range_failed} | {range_unchecked} |"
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
        "- Validação estrutural: cada par STAC item + asset key proposto é único; os 12 ativos piloto aparecem apenas uma vez como pendentes existentes; todos os novos ativos estão pendentes.",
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
        if 2020 <= record["year"] <= 2025
    }
    if set(annual_records) != set(CANONICAL_TARGETS):
        raise ValueError("The local inventory must contain exactly one record for each target year 2020–2025")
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
    if recommended_item_id != CANONICAL_TARGETS[2025]["item_id"]:
        raise ValueError("The qualified 2025 recommendation does not match the configured canonical item")

    prior_lot_1 = []
    pilot_years = {
        "S2A_T33LUL_20200719T092922_L2A": (2020, "2020-07-19"),
        "S2A_MSIL2A_20220609T090601_R050_T33LUL_20240619T205636": (2022, "2022-06-09"),
    }
    for pilot_asset in pilot_manifest["assets"]:
        if pilot_asset["scene_id"] not in pilot_years:
            raise ValueError(f"Unrecognized pilot scene {pilot_asset['scene_id']!r}")
        year, date = pilot_years[pilot_asset["scene_id"]]
        prior_lot_1.append({
            "year": year,
            "date": date,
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

    prior_asset_keys = {
        (asset["collection"], asset["scene_id"], asset["asset_id"])
        for observation in prior_lot_1
        for asset in observation["assets"]
    }
    observations = []
    for year, target in CANONICAL_TARGETS.items():
        if year == 2025 and recommended_item_id != target["item_id"]:
            raise ValueError("The selected candidate differs from the canonical 2025 observation")
        item = stac_item(target["item_id"], target["provider"])
        observations.append(
            build_observation(year, annual_records[year], item, prior_asset_keys)
        )

    for observation in observations:
        for asset in observation["assets"]:
            asset["range_probe_requested"] = asset["category"] != "metadata"
        for asset in observation["pending_assets_from_prior_manifest"]:
            asset["range_probe_requested"] = asset["category"] != "metadata"

    probe_jobs = []
    for observation in observations:
        for asset in observation["assets"] + observation["pending_assets_from_prior_manifest"]:
            probe_jobs.append((asset, asset["range_probe_requested"]))
    with ThreadPoolExecutor(max_workers=10) as executor:
        futures = {
            executor.submit(probe_asset, asset, probe_range): asset
            for asset, probe_range in probe_jobs
        }
        for future in as_completed(futures):
            asset = futures[future]
            asset.update(future.result())

    prior_pilot_assets = []
    for observation in observations:
        pending_assets = observation["pending_assets_from_prior_manifest"]
        if pending_assets:
            prior_pilot_assets.append({
                "year": observation["year"],
                "date": observation["date"],
                "scene_id": observation["scene_id"],
                "processing_baseline": observation["processing_baseline"],
                "assets": pending_assets,
            })

    all_new_assets = [
        asset
        for observation in observations
        for asset in observation["assets"]
    ]
    all_pending_assets = [
        asset
        for observation in observations
        for asset in observation["pending_assets_from_prior_manifest"]
    ]
    unique_asset_keys = {
        (asset["stac_collection"], asset["stac_item_id"], asset["stac_asset_key"])
        for asset in all_new_assets + all_pending_assets
    }
    if len(unique_asset_keys) != len(all_new_assets) + len(all_pending_assets):
        raise ValueError("Duplicate STAC item + asset key found in the acquisition plan")
    if any(asset["authorization_status"] != "pending_approval" for asset in all_new_assets):
        raise ValueError("A new asset is not pending approval")
    if pilot_manifest.get("download_authorized") is not False or any(
        asset["authorization_status"] != "pending_approval"
        for asset in pilot_manifest["assets"]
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
            "stac_item_id": CANONICAL_TARGETS[2025]["item_id"],
            "earth_search_item_id": recommended_candidate["id"],
            "product_id": recommended_candidate["radiometric_tags"]["s2:product_uri"],
            "processing_baseline": CANONICAL_TARGETS[2025]["expected_baseline"],
            "reason": "Highest measured AOI valid-pixel fraction among the qualified 2025 candidates; the local 2025-05-29 product is a separate acquisition.",
        },
        "observations": observations,
        "prior_pilot_assets": prior_pilot_assets,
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
        "lot-1-annual-reference": "2020 canonical PB05.00 observation; six band assets are already listed in the pending pilot manifest",
        "lot-2": "2021–2022 annual-series products",
        "lot-3": "2023–2024 annual-series products",
        "lot-4": "Recommended 2025-09-01 product",
    }
    for lot, description in lot_descriptions.items():
        count = sum(
            len(observation["assets"]) + len(observation["pending_assets_from_prior_manifest"])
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
        "preserved_pilot_assets": len(all_pending_assets),
        "recommended_2025": manifest["recommended_2025"],
        "lot_summary": manifest["lot_summary"],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
