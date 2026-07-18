"""Run process discovery over the synthetic purchasing event log.

This script uses PM4Py for the actual discovery step and writes lightweight
project artifacts that do not depend on the external Graphviz executable.
"""

from __future__ import annotations

import csv
import html
import json
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd
import pm4py


ROOT = Path(__file__).resolve().parents[1]
EVENT_LOG_PATH = ROOT / "data" / "synthetic" / "event_log_v0_1.csv"

DFG_TABLE_PATH = ROOT / "results" / "tables" / "dfg_edges_v0_1.csv"
VARIANTS_TABLE_PATH = ROOT / "results" / "tables" / "process_variants_v0_1.csv"
CASE_METRICS_PATH = ROOT / "results" / "tables" / "case_metrics_v0_1.csv"
PROCESS_TREE_PATH = ROOT / "results" / "reports" / "process_tree_inductive_v0_1.txt"
DISCOVERY_REPORT_PATH = ROOT / "results" / "reports" / "process_discovery_v0_1.md"
DFG_SVG_PATH = ROOT / "results" / "figures" / "process_dfg_v0_1.svg"

TO_BE_FLOW = [
    "solicitacao_criada",
    "cotacao_realizada",
    "aprovacao_gerencial",
    "ordem_compra_emitida",
    "recebimento_registrado",
    "pagamento_registrado",
]

EXPECTED_EDGES = set(zip(TO_BE_FLOW, TO_BE_FLOW[1:]))

NODE_LABELS = {
    "solicitacao_criada": "Solicitacao\ncriada",
    "cotacao_realizada": "Cotacao\nrealizada",
    "aprovacao_gerencial": "Aprovacao\ngerencial",
    "ordem_compra_emitida": "Ordem de compra\nemitida",
    "recebimento_registrado": "Recebimento\nregistrado",
    "pagamento_registrado": "Pagamento\nregistrado",
}


def load_event_log() -> pd.DataFrame:
    df = pd.read_csv(EVENT_LOG_PATH)
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    df = df.sort_values(["case_id", "timestamp", "event_order"]).reset_index(drop=True)
    return df


def format_for_pm4py(df: pd.DataFrame) -> pd.DataFrame:
    return pm4py.format_dataframe(
        df,
        case_id="case_id",
        activity_key="activity",
        timestamp_key="timestamp",
    )


def discover_with_pm4py(formatted_log: pd.DataFrame) -> dict[str, Any]:
    dfg, start_activities, end_activities = pm4py.discover_dfg(formatted_log)
    performance_dfg, _, _ = pm4py.discover_performance_dfg(formatted_log)
    process_tree = pm4py.discover_process_tree_inductive(formatted_log)

    return {
        "dfg": dfg,
        "start_activities": start_activities,
        "end_activities": end_activities,
        "performance_dfg": performance_dfg,
        "process_tree": str(process_tree),
    }


def build_case_metrics(df: pd.DataFrame) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []

    for case_id, case_df in df.groupby("case_id", sort=True):
        case_df = case_df.sort_values(["timestamp", "event_order"])
        activities = case_df["activity"].tolist()
        start_time = case_df["timestamp"].iloc[0]
        end_time = case_df["timestamp"].iloc[-1]
        approval_times = case_df.loc[case_df["activity"] == "aprovacao_gerencial", "timestamp"]

        if approval_times.empty:
            approval_lag_days = ""
        else:
            approval_lag_days = (approval_times.iloc[0] - start_time).days

        rows.append(
            {
                "case_id": case_id,
                "deviation_type": case_df["deviation_type"].iloc[0],
                "case_conformant_expected": case_df["case_conformant"].iloc[0],
                "start_time": start_time.strftime("%Y-%m-%d %H:%M:%S"),
                "end_time": end_time.strftime("%Y-%m-%d %H:%M:%S"),
                "cycle_time_days": (end_time - start_time).days,
                "approval_lag_days": approval_lag_days,
                "event_count": len(case_df),
                "follows_to_be_sequence": str(activities == TO_BE_FLOW).lower(),
                "variant": " > ".join(activities),
            }
        )

    return rows


def build_variants(case_metrics: list[dict[str, Any]]) -> list[dict[str, Any]]:
    variant_counts = Counter(row["variant"] for row in case_metrics)
    total_cases = len(case_metrics)
    rows: list[dict[str, Any]] = []

    for index, (variant, count) in enumerate(variant_counts.most_common(), start=1):
        activities = variant.split(" > ")
        rows.append(
            {
                "variant_id": f"V{index:02d}",
                "case_count": count,
                "case_share": round(count / total_cases, 4),
                "follows_to_be_sequence": str(activities == TO_BE_FLOW).lower(),
                "activity_sequence": variant,
            }
        )

    return rows


def build_dfg_edges(discovery: dict[str, Any], total_cases: int) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    performance_dfg = discovery["performance_dfg"]

    for (source, target), count in sorted(
        discovery["dfg"].items(),
        key=lambda item: (-item[1], item[0][0], item[0][1]),
    ):
        performance = performance_dfg.get((source, target), {})
        rows.append(
            {
                "source": source,
                "target": target,
                "count": count,
                "case_share": round(count / total_cases, 4),
                "relation_to_to_be": "to_be" if (source, target) in EXPECTED_EDGES else "extra",
                "mean_duration_days": round(float(performance.get("mean", 0)) / 86400, 2),
                "median_duration_days": round(float(performance.get("median", 0)) / 86400, 2),
            }
        )

    return rows


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return

    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def render_dfg_svg(dfg_edges: list[dict[str, Any]]) -> str:
    node_positions = {
        "solicitacao_criada": (95, 210),
        "cotacao_realizada": (285, 210),
        "aprovacao_gerencial": (475, 210),
        "ordem_compra_emitida": (665, 210),
        "recebimento_registrado": (855, 210),
        "pagamento_registrado": (1045, 210),
    }
    node_width = 140
    node_height = 54

    def node_anchor(activity: str, side: str) -> tuple[int, int]:
        x, y = node_positions[activity]
        if side == "left":
            return x - node_width // 2, y
        if side == "right":
            return x + node_width // 2, y
        if side == "top":
            return x, y - node_height // 2
        return x, y + node_height // 2

    def edge_path(source: str, target: str) -> tuple[str, tuple[float, float]]:
        if source == target:
            x, y = node_anchor(source, "top")
            return (
                f"M {x - 24} {y} C {x - 58} {y - 70}, {x + 58} {y - 70}, {x + 24} {y}",
                (x, y - 58),
            )

        source_x = node_positions[source][0]
        target_x = node_positions[target][0]
        if source_x < target_x:
            sx, sy = node_anchor(source, "right")
            tx, ty = node_anchor(target, "left")
            dy = -70 if target_x - source_x > 210 else 0
            path = f"M {sx} {sy} C {sx + 60} {sy + dy}, {tx - 60} {ty + dy}, {tx} {ty}"
            return path, ((sx + tx) / 2, sy + dy - 8)

        sx, sy = node_anchor(source, "left")
        tx, ty = node_anchor(target, "right")
        path = f"M {sx} {sy + 18} C {sx - 80} {sy + 112}, {tx + 80} {ty + 112}, {tx} {ty + 18}"
        return path, ((sx + tx) / 2, sy + 96)

    svg_lines = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1160" height="420" viewBox="0 0 1160 420">',
        "<defs>",
        '<marker id="arrow-ok" markerWidth="10" markerHeight="8" refX="9" refY="4" orient="auto">',
        '<path d="M 0 0 L 10 4 L 0 8 z" fill="#256f62"/>',
        "</marker>",
        '<marker id="arrow-extra" markerWidth="10" markerHeight="8" refX="9" refY="4" orient="auto">',
        '<path d="M 0 0 L 10 4 L 0 8 z" fill="#b84a4a"/>',
        "</marker>",
        "</defs>",
        '<rect width="1160" height="420" fill="#fbfaf7"/>',
        '<text x="40" y="42" font-family="Arial, sans-serif" font-size="24" font-weight="700" fill="#1f2a2e">DFG as-is - Compras Corporativas v0.1</text>',
        '<text x="40" y="70" font-family="Arial, sans-serif" font-size="13" fill="#546166">Descoberto com PM4Py a partir de event_log_v0_1.csv. Verde = fluxo to-be; vermelho = caminhos extras/desvios.</text>',
    ]

    for edge in reversed(dfg_edges):
        source = edge["source"]
        target = edge["target"]
        relation = edge["relation_to_to_be"]
        path, label_pos = edge_path(source, target)
        color = "#256f62" if relation == "to_be" else "#b84a4a"
        width = "3.2" if relation == "to_be" else "2.2"
        marker = "arrow-ok" if relation == "to_be" else "arrow-extra"
        label = f"{edge['count']}"
        svg_lines.append(
            f'<path d="{path}" fill="none" stroke="{color}" stroke-width="{width}" '
            f'stroke-linecap="round" marker-end="url(#{marker})" opacity="0.82"/>'
        )
        svg_lines.append(
            f'<text x="{label_pos[0]:.0f}" y="{label_pos[1]:.0f}" text-anchor="middle" '
            f'font-family="Arial, sans-serif" font-size="12" font-weight="700" fill="{color}">{label}</text>'
        )

    for activity in TO_BE_FLOW:
        x, y = node_positions[activity]
        svg_lines.append(
            f'<rect x="{x - node_width // 2}" y="{y - node_height // 2}" '
            f'width="{node_width}" height="{node_height}" rx="8" fill="#ffffff" '
            f'stroke="#253238" stroke-width="1.4"/>'
        )
        label_lines = NODE_LABELS[activity].split("\n")
        for idx, line in enumerate(label_lines):
            y_offset = y - 7 + idx * 17 if len(label_lines) == 2 else y + 5
            svg_lines.append(
                f'<text x="{x}" y="{y_offset}" text-anchor="middle" '
                f'font-family="Arial, sans-serif" font-size="13" font-weight="700" '
                f'fill="#253238">{html.escape(line)}</text>'
            )

    svg_lines.extend(
        [
            '<rect x="40" y="342" width="18" height="4" fill="#256f62"/>',
            '<text x="68" y="349" font-family="Arial, sans-serif" font-size="13" fill="#253238">transicoes esperadas no fluxo to-be</text>',
            '<rect x="340" y="342" width="18" height="4" fill="#b84a4a"/>',
            '<text x="368" y="349" font-family="Arial, sans-serif" font-size="13" fill="#253238">transicoes adicionais associadas a desvios</text>',
            '<text x="40" y="382" font-family="Arial, sans-serif" font-size="12" fill="#69757a">Os numeros nas setas indicam frequencia observada no Directly-Follows Graph.</text>',
            "</svg>",
        ]
    )
    return "\n".join(svg_lines) + "\n"


def write_dfg_svg(dfg_edges: list[dict[str, Any]]) -> None:
    DFG_SVG_PATH.parent.mkdir(parents=True, exist_ok=True)
    DFG_SVG_PATH.write_text(render_dfg_svg(dfg_edges), encoding="utf-8")


def summarize_findings(
    df: pd.DataFrame,
    case_metrics: list[dict[str, Any]],
    variants: list[dict[str, Any]],
    dfg_edges: list[dict[str, Any]],
    discovery: dict[str, Any],
) -> dict[str, Any]:
    total_cases = len(case_metrics)
    total_events = len(df)
    conformant_sequence_cases = sum(row["follows_to_be_sequence"] == "true" for row in case_metrics)
    extra_edges = [edge for edge in dfg_edges if edge["relation_to_to_be"] == "extra"]
    to_be_edges = [edge for edge in dfg_edges if edge["relation_to_to_be"] == "to_be"]

    deviation_counts = Counter(row["deviation_type"] for row in case_metrics)
    top_variant = variants[0] if variants else {}

    return {
        "pm4py_version": pm4py.__version__,
        "total_cases": total_cases,
        "total_events": total_events,
        "total_variants": len(variants),
        "conformant_sequence_cases": conformant_sequence_cases,
        "conformant_sequence_rate": round(conformant_sequence_cases / total_cases, 3),
        "to_be_edge_count": len(to_be_edges),
        "extra_edge_count": len(extra_edges),
        "start_activities": discovery["start_activities"],
        "end_activities": discovery["end_activities"],
        "deviation_counts": dict(sorted(deviation_counts.items())),
        "top_variant": top_variant,
        "extra_edges": extra_edges,
    }


def render_report(summary: dict[str, Any], variants: list[dict[str, Any]], dfg_edges: list[dict[str, Any]]) -> str:
    lines = [
        "# Descoberta De Processo V0.1",
        "",
        "Status: executada com PM4Py.",
        "",
        "## Entrada",
        "",
        f"- Event log: `{EVENT_LOG_PATH.relative_to(ROOT)}`",
        f"- PM4Py: `{summary['pm4py_version']}`",
        "",
        "## Artefatos Gerados",
        "",
        f"- Figura DFG: `{DFG_SVG_PATH.relative_to(ROOT)}`",
        f"- Arestas DFG: `{DFG_TABLE_PATH.relative_to(ROOT)}`",
        f"- Variantes: `{VARIANTS_TABLE_PATH.relative_to(ROOT)}`",
        f"- Metricas por caso: `{CASE_METRICS_PATH.relative_to(ROOT)}`",
        f"- Arvore de processo indutiva: `{PROCESS_TREE_PATH.relative_to(ROOT)}`",
        "",
        "## Resumo",
        "",
        f"- Casos analisados: {summary['total_cases']}",
        f"- Eventos analisados: {summary['total_events']}",
        f"- Variantes descobertas: {summary['total_variants']}",
        f"- Casos com sequencia exatamente aderente ao to-be: {summary['conformant_sequence_cases']} ({summary['conformant_sequence_rate']:.1%})",
        f"- Arestas esperadas do to-be observadas: {summary['to_be_edge_count']}",
        f"- Arestas extras associadas a desvios: {summary['extra_edge_count']}",
        f"- Atividades iniciais: `{json.dumps(summary['start_activities'], ensure_ascii=True)}`",
        f"- Atividades finais: `{json.dumps(summary['end_activities'], ensure_ascii=True)}`",
        "",
        "## Distribuicao Por Tipo De Caso",
        "",
        "| Tipo | Casos |",
        "| --- | ---: |",
    ]

    for deviation_type, count in summary["deviation_counts"].items():
        lines.append(f"| `{deviation_type}` | {count} |")

    lines.extend(
        [
            "",
            "## Principais Variantes",
            "",
            "| Variante | Casos | % | Aderente ao to-be | Sequencia |",
            "| --- | ---: | ---: | --- | --- |",
        ]
    )
    for variant in variants[:8]:
        lines.append(
            f"| `{variant['variant_id']}` | {variant['case_count']} | "
            f"{variant['case_share']:.1%} | {variant['follows_to_be_sequence']} | "
            f"`{variant['activity_sequence']}` |"
        )

    lines.extend(
        [
            "",
            "## Arestas Extras Do DFG",
            "",
            "| Origem | Destino | Frequencia | Interpretacao inicial |",
            "| --- | --- | ---: | --- |",
        ]
    )

    for edge in summary["extra_edges"]:
        lines.append(
            f"| `{edge['source']}` | `{edge['target']}` | {edge['count']} | "
            f"{interpret_extra_edge(edge['source'], edge['target'])} |"
        )

    lines.extend(
        [
            "",
            "## Leitura Inicial",
            "",
            "O modelo as-is confirma que o fluxo predominante segue a sequencia to-be de Compras Corporativas. "
            "A variante principal concentra os casos conformes e os casos de atraso, porque o atraso altera o tempo entre solicitacao e aprovacao, mas nao altera a ordem das atividades.",
            "",
            "As arestas extras do DFG representam os desvios sinteticos previstos no escopo: aprovacoes informais, pulos de etapa e retrabalho. "
            "Essa separacao e adequada para a proxima etapa, em que a conformidade sera classificada por `case_id` e associada aos KPIs definidos.",
            "",
            "Observacao tecnica: a visualizacao nativa do PM4Py depende do executavel externo Graphviz `dot`, que nao esta disponivel no PATH atual. "
            "Por isso, a descoberta foi feita com PM4Py e a figura SVG foi renderizada diretamente a partir do DFG descoberto.",
        ]
    )

    return "\n".join(lines) + "\n"


def interpret_extra_edge(source: str, target: str) -> str:
    if source == target:
        return "repeticao de atividade, indicando retrabalho"
    if source == "ordem_compra_emitida" and target == "aprovacao_gerencial":
        return "ordem emitida antes da aprovacao formal, indicando aprovacao informal"
    if source == "cotacao_realizada" and target == "ordem_compra_emitida":
        return "transicao sem aprovacao formal intermediaria"
    if source == "solicitacao_criada" and target == "aprovacao_gerencial":
        return "transicao sem cotacao registrada"
    if source == "ordem_compra_emitida" and target == "pagamento_registrado":
        return "transicao sem recebimento registrado"
    if source == "aprovacao_gerencial" and target == "recebimento_registrado":
        return "transicao sem ordem de compra intermediaria"
    return "caminho adicional fora do fluxo to-be"


def main() -> None:
    df = load_event_log()
    formatted_log = format_for_pm4py(df)
    discovery = discover_with_pm4py(formatted_log)

    case_metrics = build_case_metrics(df)
    variants = build_variants(case_metrics)
    dfg_edges = build_dfg_edges(discovery, total_cases=len(case_metrics))
    summary = summarize_findings(df, case_metrics, variants, dfg_edges, discovery)

    write_csv(CASE_METRICS_PATH, case_metrics)
    write_csv(VARIANTS_TABLE_PATH, variants)
    write_csv(DFG_TABLE_PATH, dfg_edges)

    PROCESS_TREE_PATH.parent.mkdir(parents=True, exist_ok=True)
    PROCESS_TREE_PATH.write_text(discovery["process_tree"] + "\n", encoding="utf-8")

    write_dfg_svg(dfg_edges)
    DISCOVERY_REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    DISCOVERY_REPORT_PATH.write_text(render_report(summary, variants, dfg_edges), encoding="utf-8")

    print(f"Descoberta concluida: {DISCOVERY_REPORT_PATH}")
    print(f"DFG SVG: {DFG_SVG_PATH}")
    print(f"Variantes: {VARIANTS_TABLE_PATH}")


if __name__ == "__main__":
    main()
