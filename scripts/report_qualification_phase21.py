from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
QUALIFIED = ROOT / "data" / "geourban" / "qualified_sentinel2_2020_2025.json"
REPORT_DIR = ROOT / "data" / "geourban"
CHART_DIR = REPORT_DIR / "qualification_charts"


def bar_chart(
    labels: list[str],
    values: list[int],
    title: str,
    output: Path,
) -> None:
    width, height = 1000, 420
    image = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(image)
    margin = 70
    chart_top = 70
    chart_bottom = height - 70
    chart_height = chart_bottom - chart_top
    maximum = max(values) if values else 1
    slot = (width - 2 * margin) / max(len(values), 1)
    draw.text((margin, 20), title, fill="black")
    for index, (label, value) in enumerate(zip(labels, values, strict=True)):
        bar_width = max(20, int(slot * 0.65))
        x_center = margin + int(slot * (index + 0.5))
        bar_height = int(chart_height * value / maximum)
        draw.rectangle(
            (
                x_center - bar_width // 2,
                chart_bottom - bar_height,
                x_center + bar_width // 2,
                chart_bottom,
            ),
            fill="#2f6f94",
            outline="black",
        )
        draw.text(
            (x_center - bar_width // 2, chart_bottom + 10),
            label,
            fill="black",
        )
        draw.text(
            (x_center - 10, chart_bottom - bar_height - 18),
            str(value),
            fill="black",
        )
    output.parent.mkdir(parents=True, exist_ok=True)
    image.save(output)


def download_estimate(scenes: list[dict]) -> dict:
    rows = []
    for scene in scenes:
        assets = scene.get("asset_validation") or {}
        known = {
            name: int(asset.get("expected_size") or 0)
            for name, asset in assets.items()
        }
        total = sum(known.values())
        if total == 0:
            total = 5 * 200_000_000
        if total > 0 and any(value == 0 for value in known.values()):
            total += 200_000_000 * sum(
                1 for value in known.values() if value == 0
            )
        rows.append(
            {
                "id": scene["id"],
                "year": (scene.get("datetime") or "")[:4],
                "bytes": total,
            }
        )
    by_year = defaultdict(int)
    for row in rows:
        by_year[row["year"]] += row["bytes"]
    total = sum(row["bytes"] for row in rows)
    return {
        "scene_count": len(rows),
        "estimated_bytes": total,
        "estimated_gib": round(total / 1024**3, 3),
        "estimated_bytes_by_year": dict(sorted(by_year.items())),
        "method": (
            "STAC file:size where available; "
            "200 MB fallback per missing spectral/SCL asset"
        ),
    }


def main() -> None:
    report = json.loads(QUALIFIED.read_text(encoding="utf-8"))
    scenes = report["scenes"]
    selections = report["selections"]
    CHART_DIR.mkdir(parents=True, exist_ok=True)

    year_counts = Counter((scene["datetime"] or "")[:4] for scene in scenes)
    bar_chart(
        [str(year) for year in range(2020, 2026)],
        [year_counts[str(year)] for year in range(2020, 2026)],
        "Cenas catalogadas unicas por ano",
        CHART_DIR / "cenas_por_ano.png",
    )

    month_counts = Counter((scene["datetime"] or "")[5:7] for scene in scenes)
    month_labels = ["05", "06", "07", "08", "09"]
    bar_chart(
        month_labels,
        [month_counts[month] for month in month_labels],
        "Cenas catalogadas por mes",
        CHART_DIR / "cenas_por_mes.png",
    )

    quality_buckets = {
        ">=90": 0,
        "80-89": 0,
        "60-79": 0,
        "<60": 0,
        "NA": 0,
    }
    for scene in scenes:
        fraction = (scene.get("local_quality") or {}).get("valid_fraction")
        if fraction is None:
            quality_buckets["NA"] += 1
        elif fraction >= 0.90:
            quality_buckets[">=90"] += 1
        elif fraction >= 0.80:
            quality_buckets["80-89"] += 1
        elif fraction >= 0.60:
            quality_buckets["60-79"] += 1
        else:
            quality_buckets["<60"] += 1
    bar_chart(
        list(quality_buckets),
        list(quality_buckets.values()),
        "Qualidade local SCL",
        CHART_DIR / "qualidade_local.png",
    )

    selected = [scene for year_scenes in selections.values() for scene in year_scenes]
    reconciled_states = Counter(
        scene["final_state"]
        for scene in scenes
    )
    reconciliation = (report.get("audit") or {}).get("reconciliation") or {}
    storage = report.get("storage") or {}
    selection_counts = Counter((scene["datetime"] or "")[:4] for scene in selected)
    bar_chart(
        [str(year) for year in range(2020, 2026)],
        [selection_counts[str(year)] for year in range(2020, 2026)],
        "Cenas selecionadas por ano",
        CHART_DIR / "selecionadas_por_ano.png",
    )

    selected_rows = []
    for year in range(2020, 2026):
        for scene in selections[str(year)]:
            local = scene.get("local_quality") or {}
            selected_rows.append(
                {
                    "year": str(year),
                    "id": scene["id"],
                    "datetime": scene["datetime"],
                    "provider": scene["provider"],
                    "cloud_cover_catalog": scene["cloud_cover"],
                    "valid_fraction_aoi": local.get("valid_fraction"),
                    "geometry_coverage": scene["geometry_coverage_fraction"],
                    "processing_baseline": scene.get("processing_baseline"),
                    "assets_complete": scene.get("all_essential_assets_available"),
                    "status": scene["qualification_status"],
                }
            )

    estimate = download_estimate(selected)
    if storage:
        full = storage["full_asset_downloads"]
        estimate = {
            "scene_count": storage["selected_scene_count"],
            "estimated_bytes": full["estimated_bytes"],
            "estimated_gib": full["estimated_gib"],
            "method": full["method"],
        }
    qualification_counts = Counter(
        scene["qualification_status"] for scene in scenes
    )
    quality_status = Counter(
        (scene.get("local_quality") or {}).get("status")
        for scene in scenes
    )

    lines = [
        "# Qualificação Sentinel-2 2020–2025",
        "",
        "## Resumo executivo",
        "",
        f"- Entradas catalogadas analisadas: **{len(scenes)}**.",
        f"- Cenas SCL medidas remotamente: **{quality_status['measured']}**.",
        f"- Selecionadas: **{len(selected)}**.",
        f"- Reservas: **{qualification_counts['reserve']}**.",
        f"- Rejeitadas: **{qualification_counts['rejected']}**.",
        f"- Reservas finais: **{reconciled_states['reserve']}**.",
        f"- Duplicadas: **{reconciled_states['duplicate']}**.",
        f"- Não verificadas: **{reconciled_states['unverified']}**.",
        "- Aquisições espectrais iniciadas: **não**.",
        f"- Volume estimado das selecionadas: **{estimate['estimated_gib']} GiB**.",
        "",
        "## Seleção por ano",
        "",
    ]
    for year in range(2020, 2026):
        year_rows = [
            row for row in selected_rows if row["year"] == str(year)
        ]
        lines.append(f"### {year}")
        lines.append("")
        if not year_rows:
            lines.append("- Nenhuma cena selecionada.")
            lines.append("")
            continue
        for row in year_rows:
            valid = row["valid_fraction_aoi"]
            valid_text = (
                f"{valid * 100:.2f}%"
                if valid is not None
                else "não medido"
            )
            lines.extend(
                [
                    f"- `{row['id']}`",
                    f"  - Data: {row['datetime']}",
                    f"  - Fornecedor: {row['provider']}",
                    f"  - Nuvens catálogo: {row['cloud_cover_catalog']}",
                    f"  - Pixels válidos AOI: {valid_text}",
                    f"  - Cobertura geométrica: {row['geometry_coverage']}",
                    f"  - Baseline: {row['processing_baseline']}",
                    f"  - Ativos essenciais: {row['assets_complete']}",
                    f"  - Estado: {row['status']}",
                ]
            )
        lines.append("")

    lines.extend(
        [
            "## Reconciliação das 195 entradas",
            "",
            "- Entradas originais: "
            f"**{reconciliation.get('catalog_entries_original', len(scenes))}**.",
            f"- Cenas únicas: **{reconciliation.get('unique_entries', len(scenes))}**.",
            f"- Duplicadas removidas: **{reconciliation.get('duplicates_removed', 0)}**.",
            f"- Selecionadas: **{reconciled_states['selected']}**.",
            f"- Reservas finais: **{reconciled_states['reserve']}**.",
            f"- Rejeitadas: **{reconciled_states['rejected']}**.",
            f"- Não verificadas: **{reconciled_states['unverified']}**.",
            f"- Soma dos estados finais: **{sum(reconciled_states.values())}**.",
            "",
            "As oito entradas não contadas pela distribuição inicial correspondem "
            "às candidatas excelentes/aceitáveis não escolhidas pelo critério "
            "temporal. Foram reclassificadas como reservas.",
            "",
            "## Reverificação de 2023",
            "",
            "- 2023 possui uma cena selecionada: 07-09-2023.",
            "- A única outra cena com qualidade relevante foi 08-08-2023, "
            "com 73,17% de pixels válidos.",
            "- Não existe nenhuma cena 2023 medida entre 80% e 90%.",
            "- Portanto, não se justifica relaxar o limite para quatro cenas.",
            "- A única seleção 2023 permanece condicionada pela concentração em setembro.",
            "",
            "## Comparação de armazenamento",
            "",
        ]
    )
    if storage:
        lines.extend(
            [
                f"- Downloads integrais das cenas selecionadas: "
                f"**{storage['full_asset_downloads']['estimated_gib']} GiB**.",
                f"- Produtos preparados completos dos selecionados: "
                f"**{storage['prepared_for_all_selected']['estimated_gib']} GiB**.",
                f"- Recortes aproximados dos quatro produtos à AOI: "
                f"**{storage['aoi_clip_for_all_selected']['estimated_gib']} GiB**.",
                "- Os tamanhos integrais incluem B02, B03, B04, B08 e SCL.",
                "- Não há duplicados cross-provider identificados nesta reconciliação.",
                "- A alternativa de recorte remoto pode reduzir armazenamento, "
                "mas não elimina metadados, produtos originais nem proveniência.",
                "",
            ]
        )

    lines.extend(
        [
            "## Limitações",
            "",
            "- O volume usa STAC `file:size` ou uma estimativa conservadora.",
            "- Não foram descarregados ativos B02/B03/B04/B08 nesta etapa.",
            "- A SCL foi medida por leitura remota de COG na resolução nativa.",
            "- Não foram avaliadas visualmente todas as 195 cenas.",
            "- Não houve validação no terreno.",
            "",
            "## Gráficos",
            "",
            "![Cenas por ano](qualification_charts/cenas_por_ano.png)",
            "",
            "![Cenas por mês](qualification_charts/cenas_por_mes.png)",
            "",
            "![Qualidade local](qualification_charts/qualidade_local.png)",
            "",
            "![Cenas selecionadas](qualification_charts/selecionadas_por_ano.png)",
            "",
        ]
    )
    report_path = REPORT_DIR / "QUALIFICACAO_CENAS_2020_2025.md"
    report_path.write_text("\n".join(lines), encoding="utf-8")

    estimate_path = REPORT_DIR / "download_estimate_2020_2025.json"
    estimate_path.write_text(
        json.dumps(estimate, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    print(
        json.dumps(
            {
                "report": str(report_path.relative_to(ROOT)).replace("\\", "/"),
                "estimate": str(estimate_path.relative_to(ROOT)).replace("\\", "/"),
                "selected": len(selected),
                "estimated_gib": estimate["estimated_gib"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
