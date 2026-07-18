"""Triangulate deviations, KPIs/OKRs, and LLM diagnostics.

This step turns case-level technical outputs into a management-facing view:
which operational deviation affected which KPI/OKR, what the LLM diagnosed,
and what priority the case suggests for follow-up.
"""

from __future__ import annotations

import csv
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
DEVIATIONS_PATH = ROOT / "results" / "tables" / "deviations_consolidated_v0_1.csv"
KPI_SUMMARY_PATH = ROOT / "results" / "tables" / "kpi_summary_v0_1.csv"
LLM_DIAGNOSTICS_PATH = ROOT / "results" / "tables" / "llm_diagnostics_v0_1.csv"

TRIANGULATION_TABLE_PATH = ROOT / "results" / "tables" / "okr_kpi_diagnostics_v0_1.csv"
TRIANGULATION_SUMMARY_PATH = ROOT / "results" / "tables" / "okr_kpi_diagnostic_summary_v0_1.csv"
MANAGEMENT_REPORT_PATH = ROOT / "results" / "reports" / "okr_kpi_diagnostics_v0_1.md"


def load_inputs() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    deviations = pd.read_csv(DEVIATIONS_PATH).fillna("")
    kpis = pd.read_csv(KPI_SUMMARY_PATH).fillna("")
    diagnostics = pd.read_csv(LLM_DIAGNOSTICS_PATH).fillna("")

    if deviations.empty:
        raise ValueError("No deviations found.")
    if kpis.empty:
        raise ValueError("No KPI summary found.")
    if diagnostics.empty:
        raise ValueError("No LLM diagnostics found.")
    return deviations, kpis, diagnostics


def okr_codes(value: str) -> list[str]:
    return sorted(set(re.findall(r"OKR\s+\d+", value)))


def find_kpi_rows(okr_related: str, kpis: pd.DataFrame) -> list[dict[str, Any]]:
    codes = okr_codes(okr_related)
    rows: list[dict[str, Any]] = []
    for _, row in kpis.iterrows():
        row_codes = okr_codes(str(row["okr"]))
        if any(code in row_codes for code in codes):
            rows.append(row.to_dict())
    return rows


def join_kpi_values(rows: list[dict[str, Any]], column: str) -> str:
    values = [str(row[column]) for row in rows if str(row.get(column, "")).strip()]
    return "; ".join(values)


def management_priority(severity: str, kpi_rows: list[dict[str, Any]]) -> str:
    statuses = {str(row.get("status", "")) for row in kpi_rows}
    if severity == "alta" and "nao_atingido" in statuses:
        return "critica"
    if severity == "alta" or "nao_atingido" in statuses:
        return "alta"
    if severity == "media":
        return "media"
    return "baixa"


def management_reading(deviation_type: str, severity: str, kpi_rows: list[dict[str, Any]]) -> str:
    statuses = {str(row.get("status", "")) for row in kpi_rows}
    if deviation_type == "atraso":
        return (
            "A media do OKR 1 esta dentro da meta, mas os casos diagnosticados mostram um grupo "
            "acima do SLA que exige monitoramento e alerta de aprovacao."
        )
    if deviation_type == "aprovacao_informal":
        return (
            "Mesmo com o OKR 3 atingido no agregado, o caso indica risco de governanca e "
            "rastreabilidade, pois houve autorizacao fora do fluxo formal."
        )
    if deviation_type == "pulo_etapa":
        return (
            "O desvio afeta diretamente a conformidade do processo; como o OKR 2 nao atingiu "
            "a meta, deve ser priorizado como controle de fluxo."
        )
    if deviation_type == "retrabalho":
        if "nao_atingido" in statuses:
            return (
                "O retrabalho sugere repeticao operacional e contribui para a baixa conformidade "
                "do OKR 2, alem de poder alongar o ciclo de aprovacao."
            )
        return (
            "O retrabalho sugere ineficiencia operacional e deve ser acompanhado para evitar "
            "recorrencia, mesmo quando o KPI agregado estiver dentro da meta."
        )
    return f"Desvio de severidade {severity} associado aos KPIs e OKRs informados."


def build_triangulation_rows(
    deviations: pd.DataFrame,
    kpis: pd.DataFrame,
    diagnostics: pd.DataFrame,
) -> list[dict[str, Any]]:
    deviation_lookup = {
        (row["case_id"], row["detected_deviation_type"]): row.to_dict()
        for _, row in deviations.iterrows()
    }

    rows: list[dict[str, Any]] = []
    for _, diagnostic in diagnostics.iterrows():
        key = (diagnostic["case_id"], diagnostic["tipo_desvio"])
        if key not in deviation_lookup:
            raise ValueError(f"Diagnostic without matching deviation: {key}")

        deviation = deviation_lookup[key]
        kpi_rows = find_kpi_rows(str(deviation["okr_related"]), kpis)
        if not kpi_rows:
            raise ValueError(f"No KPI rows found for OKR relation: {deviation['okr_related']}")

        rows.append(
            {
                "case_id": diagnostic["case_id"],
                "tipo_desvio": diagnostic["tipo_desvio"],
                "severity": deviation["severity"],
                "okr_related": deviation["okr_related"],
                "kpi_affected": deviation["kpi_affected"],
                "kpi_targets": join_kpi_values(kpi_rows, "target"),
                "kpi_values": join_kpi_values(kpi_rows, "value"),
                "kpi_statuses": join_kpi_values(kpi_rows, "status"),
                "kpi_interpretations": join_kpi_values(kpi_rows, "interpretation"),
                "diagnostico": diagnostic["diagnostico"],
                "impacto": diagnostic["impacto"],
                "recomendacao": diagnostic["recomendacao"],
                "confianca": diagnostic["confianca"],
                "limites_da_evidencia": diagnostic["limites_da_evidencia"],
                "evidence_ids_used": diagnostic["evidence_ids_used"],
                "management_priority": management_priority(str(deviation["severity"]), kpi_rows),
                "management_reading": management_reading(
                    str(diagnostic["tipo_desvio"]),
                    str(deviation["severity"]),
                    kpi_rows,
                ),
            }
        )
    return rows


def build_summary_rows(triangulation_rows: list[dict[str, Any]], kpis: pd.DataFrame) -> list[dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in triangulation_rows:
        for code in okr_codes(row["okr_related"]):
            grouped[code].append(row)

    summary_rows: list[dict[str, Any]] = []
    for code, rows in sorted(grouped.items()):
        kpi_rows = [
            kpi_row.to_dict()
            for _, kpi_row in kpis.iterrows()
            if code in okr_codes(str(kpi_row["okr"]))
        ]
        deviation_counts = Counter(row["tipo_desvio"] for row in rows)
        priority_counts = Counter(row["management_priority"] for row in rows)

        summary_rows.append(
            {
                "okr_code": code,
                "okr": join_kpi_values(kpi_rows, "okr"),
                "kpi": join_kpi_values(kpi_rows, "kpi"),
                "target": join_kpi_values(kpi_rows, "target"),
                "value": join_kpi_values(kpi_rows, "value"),
                "status": join_kpi_values(kpi_rows, "status"),
                "diagnosed_cases": len(rows),
                "deviation_mix": "; ".join(f"{key}={value}" for key, value in sorted(deviation_counts.items())),
                "priority_mix": "; ".join(f"{key}={value}" for key, value in sorted(priority_counts.items())),
                "executive_reading": executive_reading_for_okr(code, rows, kpi_rows),
            }
        )
    return summary_rows


def executive_reading_for_okr(code: str, rows: list[dict[str, Any]], kpi_rows: list[dict[str, Any]]) -> str:
    status = join_kpi_values(kpi_rows, "status")
    deviation_counts = Counter(row["tipo_desvio"] for row in rows)
    if code == "OKR 1":
        return (
            "Meta media atingida, mas os diagnosticos de atraso e retrabalho indicam bolsao "
            "de risco operacional que pode comprometer casos especificos."
        )
    if code == "OKR 2":
        return (
            "Meta nao atingida; os diagnosticos de pulo de etapa e retrabalho reforcam que "
            "a conformidade do fluxo deve ser o foco de controle."
        )
    if code == "OKR 3":
        return (
            "Meta agregada atingida, mas os casos de aprovacao informal continuam relevantes "
            "por risco de rastreabilidade e governanca."
        )
    return f"Status agregado: {status}. Desvios diagnosticados: {dict(deviation_counts)}."


def validate_results(
    diagnostics: pd.DataFrame,
    triangulation_rows: list[dict[str, Any]],
    summary_rows: list[dict[str, Any]],
) -> None:
    if len(triangulation_rows) != len(diagnostics):
        raise ValueError("Triangulation row count does not match diagnostics row count.")

    invalid_diagnostics = diagnostics.loc[diagnostics["validation_status"] != "ok", "case_id"].tolist()
    if invalid_diagnostics:
        raise ValueError(f"Diagnostics not validated: {invalid_diagnostics[:10]}")

    if not summary_rows:
        raise ValueError("Summary rows were not generated.")

    missing_priority = [row["case_id"] for row in triangulation_rows if not row["management_priority"]]
    if missing_priority:
        raise ValueError(f"Missing management priority: {missing_priority[:10]}")


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return

    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def render_report(
    triangulation_rows: list[dict[str, Any]],
    summary_rows: list[dict[str, Any]],
) -> str:
    deviation_counts = Counter(row["tipo_desvio"] for row in triangulation_rows)
    priority_counts = Counter(row["management_priority"] for row in triangulation_rows)

    lines = [
        "# Triangulacao OKR x KPI x Diagnostico V0.1",
        "",
        "Status: executado.",
        "",
        "## Entrada",
        "",
        f"- Desvios consolidados: `{DEVIATIONS_PATH.relative_to(ROOT)}`",
        f"- KPIs por OKR: `{KPI_SUMMARY_PATH.relative_to(ROOT)}`",
        f"- Diagnosticos LLM: `{LLM_DIAGNOSTICS_PATH.relative_to(ROOT)}`",
        "",
        "## Artefatos Gerados",
        "",
        f"- Tabela OKR x KPI x diagnostico: `{TRIANGULATION_TABLE_PATH.relative_to(ROOT)}`",
        f"- Resumo gerencial por OKR: `{TRIANGULATION_SUMMARY_PATH.relative_to(ROOT)}`",
        f"- Relatorio gerencial: `{MANAGEMENT_REPORT_PATH.relative_to(ROOT)}`",
        "",
        "## Resultado Geral",
        "",
        f"- Diagnosticos triangulados: {len(triangulation_rows)}",
        f"- OKRs com diagnosticos associados: {len(summary_rows)}",
        "- Unidade de analise: caso desviante com evidencia textual e diagnostico LLM validado.",
        "",
        "## Distribuicao Por Tipo De Desvio",
        "",
        "| Tipo de desvio | Casos |",
        "| --- | ---: |",
    ]
    for deviation_type, count in sorted(deviation_counts.items()):
        lines.append(f"| `{deviation_type}` | {count} |")

    lines.extend(
        [
            "",
            "## Prioridade Gerencial",
            "",
            "| Prioridade | Casos |",
            "| --- | ---: |",
        ]
    )
    for priority, count in sorted(priority_counts.items()):
        lines.append(f"| `{priority}` | {count} |")

    lines.extend(
        [
            "",
            "## Resumo Por OKR",
            "",
            "| OKR | KPI | Meta | Valor | Status | Casos diagnosticados | Leitura executiva |",
            "| --- | --- | --- | ---: | --- | ---: | --- |",
        ]
    )
    for row in summary_rows:
        lines.append(
            f"| {row['okr']} | {row['kpi']} | `{row['target']}` | {row['value']} | "
            f"{row['status']} | {row['diagnosed_cases']} | {row['executive_reading']} |"
        )

    lines.extend(
        [
            "",
            "## Casos Prioritarios",
            "",
            "| Caso | Desvio | OKR relacionado | Status KPI | Prioridade | Leitura gerencial |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
    )
    priority_order = {"critica": 0, "alta": 1, "media": 2, "baixa": 3}
    ordered_rows = sorted(
        triangulation_rows,
        key=lambda row: (priority_order.get(row["management_priority"], 99), row["case_id"]),
    )
    for row in ordered_rows[:10]:
        lines.append(
            f"| {row['case_id']} | `{row['tipo_desvio']}` | {row['okr_related']} | "
            f"{row['kpi_statuses']} | {row['management_priority']} | {row['management_reading']} |"
        )

    lines.extend(
        [
            "",
            "## Leitura Gerencial V0.1",
            "",
            "A triangulacao transforma a saida tecnica em uma leitura de negocio. "
            "Ela mostra que nem todo KPI agregado atingido elimina risco operacional: atrasos e aprovacoes informais ainda aparecem em casos especificos e devem ser acompanhados.",
            "",
            "O principal ponto de atencao e o OKR 2, cuja meta de conformidade nao foi atingida. "
            "Os diagnosticos de `pulo_etapa` e `retrabalho` reforcam que controles de sequencia e bloqueios de fluxo sao candidatos naturais para recomendacao gerencial.",
            "",
            "Esta versao v0.1 cobre apenas os 15 casos desviantes com evidencia textual. "
            "Os demais casos desviantes permanecem fora da triangulacao LLM ate que exista evidencia textual associada ou uma regra explicita para diagnostico sem texto.",
        ]
    )
    return "\n".join(lines) + "\n"


def main() -> None:
    deviations, kpis, diagnostics = load_inputs()
    triangulation_rows = build_triangulation_rows(deviations, kpis, diagnostics)
    summary_rows = build_summary_rows(triangulation_rows, kpis)
    validate_results(diagnostics, triangulation_rows, summary_rows)

    write_csv(TRIANGULATION_TABLE_PATH, triangulation_rows)
    write_csv(TRIANGULATION_SUMMARY_PATH, summary_rows)
    MANAGEMENT_REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    MANAGEMENT_REPORT_PATH.write_text(render_report(triangulation_rows, summary_rows), encoding="utf-8")

    print(f"Triangulacao concluida: {MANAGEMENT_REPORT_PATH}")
    print(f"Tabela: {TRIANGULATION_TABLE_PATH}")
    print(f"Resumo: {TRIANGULATION_SUMMARY_PATH}")


if __name__ == "__main__":
    main()
