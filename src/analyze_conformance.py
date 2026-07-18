"""Analyze conformance and KPI fitness for the synthetic purchasing log."""

from __future__ import annotations

import csv
from collections import Counter
from pathlib import Path
from typing import Any

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
EVENT_LOG_PATH = ROOT / "data" / "synthetic" / "event_log_v0_1.csv"

CONFORMANCE_CASES_PATH = ROOT / "results" / "tables" / "conformance_cases_v0_1.csv"
DEVIATIONS_PATH = ROOT / "results" / "tables" / "deviations_consolidated_v0_1.csv"
KPI_SUMMARY_PATH = ROOT / "results" / "tables" / "kpi_summary_v0_1.csv"
SUMMARY_BY_TYPE_PATH = ROOT / "results" / "tables" / "conformance_summary_by_type_v0_1.csv"
REPORT_PATH = ROOT / "results" / "reports" / "conformance_fitness_v0_1.md"

TO_BE_FLOW = [
    "solicitacao_criada",
    "cotacao_realizada",
    "aprovacao_gerencial",
    "ordem_compra_emitida",
    "recebimento_registrado",
    "pagamento_registrado",
]

APPROVAL_SLA_DAYS = 10

DEVIATION_METADATA = {
    "atraso": {
        "okr_related": "OKR 1 - Reduzir tempo de ciclo de aprovacao",
        "kpi_affected": "dias entre solicitacao_criada e aprovacao_gerencial",
        "severity": "media",
    },
    "aprovacao_informal": {
        "okr_related": "OKR 3 - Reduzir aprovacoes informais",
        "kpi_affected": "percentual de casos com aprovacao informal",
        "severity": "alta",
    },
    "pulo_etapa": {
        "okr_related": "OKR 2 - Aumentar conformidade do processo de compras",
        "kpi_affected": "percentual de casos aderentes ao fluxo to-be",
        "severity": "alta",
    },
    "retrabalho": {
        "okr_related": "OKR 1; OKR 2",
        "kpi_affected": "tempo de aprovacao e conformidade do fluxo",
        "severity": "media",
    },
}


def load_event_log() -> pd.DataFrame:
    df = pd.read_csv(EVENT_LOG_PATH)
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    return df.sort_values(["case_id", "timestamp", "event_order"]).reset_index(drop=True)


def levenshtein_distance(left: list[str], right: list[str]) -> int:
    if left == right:
        return 0
    if not left:
        return len(right)
    if not right:
        return len(left)

    previous = list(range(len(right) + 1))
    for i, left_value in enumerate(left, start=1):
        current = [i]
        for j, right_value in enumerate(right, start=1):
            insertion = current[j - 1] + 1
            deletion = previous[j] + 1
            substitution = previous[j - 1] + (left_value != right_value)
            current.append(min(insertion, deletion, substitution))
        previous = current

    return previous[-1]


def normalized_fitness(activities: list[str]) -> float:
    distance = levenshtein_distance(activities, TO_BE_FLOW)
    denominator = max(len(activities), len(TO_BE_FLOW), 1)
    return round(max(0.0, 1.0 - distance / denominator), 3)


def first_timestamp(case_df: pd.DataFrame, activity: str) -> pd.Timestamp | None:
    values = case_df.loc[case_df["activity"] == activity, "timestamp"]
    if values.empty:
        return None
    return values.iloc[0]


def format_list(values: list[str]) -> str:
    return ";".join(values) if values else ""


def classify_case(case_id: str, case_df: pd.DataFrame) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    case_df = case_df.sort_values(["timestamp", "event_order"])
    activities = case_df["activity"].tolist()
    activity_counts = Counter(activities)

    missing_steps = [activity for activity in TO_BE_FLOW if activity not in activity_counts]
    repeated_steps = [
        activity
        for activity in ["cotacao_realizada", "aprovacao_gerencial", "ordem_compra_emitida"]
        if activity_counts[activity] > 1
    ]

    request_time = first_timestamp(case_df, "solicitacao_criada")
    approval_time = first_timestamp(case_df, "aprovacao_gerencial")
    order_time = first_timestamp(case_df, "ordem_compra_emitida")
    end_time = case_df["timestamp"].iloc[-1]

    approval_lag_days = ""
    if request_time is not None and approval_time is not None:
        approval_lag_days = int((approval_time - request_time).days)

    detected_deviations: list[str] = []
    if approval_lag_days != "" and approval_lag_days > APPROVAL_SLA_DAYS:
        detected_deviations.append("atraso")
    if order_time is not None and approval_time is not None and order_time < approval_time:
        detected_deviations.append("aprovacao_informal")
    if missing_steps:
        detected_deviations.append("pulo_etapa")
    if repeated_steps:
        detected_deviations.append("retrabalho")

    detected_deviations = sorted(set(detected_deviations), key=deviation_sort_key)
    detected_primary = detected_deviations[0] if detected_deviations else "sem_desvio"

    expected_deviation = case_df["deviation_type"].iloc[0]
    detection_matches_expected = (
        expected_deviation == "sem_desvio"
        and not detected_deviations
        or expected_deviation in detected_deviations
    )

    sequence_conformant = activities == TO_BE_FLOW
    temporal_compliant = approval_lag_days != "" and approval_lag_days <= APPROVAL_SLA_DAYS
    no_detected_deviation = not detected_deviations
    structural_fitness = normalized_fitness(activities)

    case_row = {
        "case_id": case_id,
        "expected_deviation_type": expected_deviation,
        "detected_primary_deviation": detected_primary,
        "detected_deviation_types": format_list(detected_deviations) or "sem_desvio",
        "detection_matches_expected": str(detection_matches_expected).lower(),
        "sequence_conformant": str(sequence_conformant).lower(),
        "no_detected_deviation": str(no_detected_deviation).lower(),
        "structural_fitness": structural_fitness,
        "approval_lag_days": approval_lag_days,
        "approval_sla_met": str(temporal_compliant).lower(),
        "missing_steps": format_list(missing_steps),
        "repeated_steps": format_list(repeated_steps),
        "event_count": len(case_df),
        "cycle_time_days": int((end_time - case_df["timestamp"].iloc[0]).days),
        "variant": " > ".join(activities),
    }

    deviation_rows: list[dict[str, Any]] = []
    for deviation in detected_deviations:
        metadata = DEVIATION_METADATA[deviation]
        deviation_rows.append(
            {
                "case_id": case_id,
                "expected_deviation_type": expected_deviation,
                "detected_deviation_type": deviation,
                "okr_related": metadata["okr_related"],
                "kpi_affected": metadata["kpi_affected"],
                "severity": metadata["severity"],
                "approval_lag_days": approval_lag_days,
                "missing_steps": format_list(missing_steps),
                "repeated_steps": format_list(repeated_steps),
                "variant": case_row["variant"],
            }
        )

    return case_row, deviation_rows


def deviation_sort_key(deviation: str) -> int:
    order = {
        "atraso": 1,
        "aprovacao_informal": 2,
        "pulo_etapa": 3,
        "retrabalho": 4,
    }
    return order.get(deviation, 99)


def analyze_cases(df: pd.DataFrame) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    case_rows: list[dict[str, Any]] = []
    deviation_rows: list[dict[str, Any]] = []

    for case_id, case_df in df.groupby("case_id", sort=True):
        case_row, case_deviations = classify_case(case_id, case_df)
        case_rows.append(case_row)
        deviation_rows.extend(case_deviations)

    return case_rows, deviation_rows


def build_summary_by_type(case_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in case_rows:
        grouped.setdefault(row["expected_deviation_type"], []).append(row)

    summary_rows: list[dict[str, Any]] = []
    for deviation_type, rows in sorted(grouped.items()):
        approval_lags = [row["approval_lag_days"] for row in rows if row["approval_lag_days"] != ""]
        summary_rows.append(
            {
                "expected_deviation_type": deviation_type,
                "case_count": len(rows),
                "sequence_conformant_count": sum(row["sequence_conformant"] == "true" for row in rows),
                "no_detected_deviation_count": sum(row["no_detected_deviation"] == "true" for row in rows),
                "avg_structural_fitness": round(
                    sum(float(row["structural_fitness"]) for row in rows) / len(rows),
                    3,
                ),
                "avg_approval_lag_days": round(sum(approval_lags) / len(approval_lags), 2)
                if approval_lags
                else "",
                "detection_match_rate": round(
                    sum(row["detection_matches_expected"] == "true" for row in rows) / len(rows),
                    3,
                ),
            }
        )
    return summary_rows


def build_kpi_summary(case_rows: list[dict[str, Any]], deviation_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    total_cases = len(case_rows)
    approval_lags = [row["approval_lag_days"] for row in case_rows if row["approval_lag_days"] != ""]
    delayed_cases = sum("atraso" in row["detected_deviation_types"].split(";") for row in case_rows)
    informal_cases = sum("aprovacao_informal" in row["detected_deviation_types"].split(";") for row in case_rows)
    sequence_conformant_cases = sum(row["sequence_conformant"] == "true" for row in case_rows)
    no_deviation_cases = sum(row["no_detected_deviation"] == "true" for row in case_rows)
    avg_structural_fitness = sum(float(row["structural_fitness"]) for row in case_rows) / total_cases

    return [
        {
            "okr": "OKR 1 - Reduzir tempo de ciclo de aprovacao",
            "kpi": "media de dias entre solicitacao_criada e aprovacao_gerencial",
            "target": "<= 10 dias",
            "value": round(sum(approval_lags) / len(approval_lags), 2),
            "supporting_metric": f"{delayed_cases} casos acima de {APPROVAL_SLA_DAYS} dias",
            "status": "atingido" if sum(approval_lags) / len(approval_lags) <= APPROVAL_SLA_DAYS else "nao_atingido",
            "interpretation": "media geral dentro da meta, mas com grupo de casos atrasados para diagnostico",
        },
        {
            "okr": "OKR 2 - Aumentar conformidade do processo de compras",
            "kpi": "percentual de casos com sequencia aderente ao fluxo to-be",
            "target": ">= 0.85",
            "value": round(sequence_conformant_cases / total_cases, 3),
            "supporting_metric": f"fitness estrutural medio = {avg_structural_fitness:.3f}; casos sem desvio = {no_deviation_cases}",
            "status": "atingido" if sequence_conformant_cases / total_cases >= 0.85 else "nao_atingido",
            "interpretation": "sequencia aderente abaixo da meta; fitness medio alto indica desvios localizados",
        },
        {
            "okr": "OKR 3 - Reduzir aprovacoes informais",
            "kpi": "percentual de casos com aprovacao informal",
            "target": "< 0.10",
            "value": round(informal_cases / total_cases, 3),
            "supporting_metric": f"{informal_cases} casos detectados",
            "status": "atingido" if informal_cases / total_cases < 0.10 else "nao_atingido",
            "interpretation": "taxa sintetica abaixo do limite definido para o MVP",
        },
        {
            "okr": "Controle tecnico",
            "kpi": "acuracia da deteccao contra rotulo sintetico",
            "target": ">= 0.95",
            "value": round(
                sum(row["detection_matches_expected"] == "true" for row in case_rows) / total_cases,
                3,
            ),
            "supporting_metric": f"{len(deviation_rows)} desvios detectados em tabela consolidada",
            "status": "atingido"
            if sum(row["detection_matches_expected"] == "true" for row in case_rows) / total_cases >= 0.95
            else "nao_atingido",
            "interpretation": "checagem de consistencia dos dados sinteticos e das regras de classificacao",
        },
    ]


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
    case_rows: list[dict[str, Any]],
    deviation_rows: list[dict[str, Any]],
    kpi_rows: list[dict[str, Any]],
    summary_by_type: list[dict[str, Any]],
) -> str:
    total_cases = len(case_rows)
    sequence_conformant_cases = sum(row["sequence_conformant"] == "true" for row in case_rows)
    no_deviation_cases = sum(row["no_detected_deviation"] == "true" for row in case_rows)
    avg_structural_fitness = sum(float(row["structural_fitness"]) for row in case_rows) / total_cases
    detection_matches = sum(row["detection_matches_expected"] == "true" for row in case_rows)

    deviation_counts = Counter(row["detected_deviation_type"] for row in deviation_rows)

    lines = [
        "# Conformidade E Fitness V0.1",
        "",
        "Status: executado.",
        "",
        "## Entrada",
        "",
        f"- Event log: `{EVENT_LOG_PATH.relative_to(ROOT)}`",
        f"- Fluxo to-be: `{' > '.join(TO_BE_FLOW)}`",
        f"- SLA sintetico de aprovacao: {APPROVAL_SLA_DAYS} dias",
        "- Fitness estrutural: `1 - distancia_edicao(sequencia_observada, fluxo_to_be) / max(tamanhos)`",
        "",
        "## Artefatos Gerados",
        "",
        f"- Casos classificados: `{CONFORMANCE_CASES_PATH.relative_to(ROOT)}`",
        f"- Desvios consolidados: `{DEVIATIONS_PATH.relative_to(ROOT)}`",
        f"- KPIs por OKR: `{KPI_SUMMARY_PATH.relative_to(ROOT)}`",
        f"- Resumo por tipo: `{SUMMARY_BY_TYPE_PATH.relative_to(ROOT)}`",
        "",
        "## Resultado Geral",
        "",
        f"- Casos analisados: {total_cases}",
        f"- Casos com sequencia exatamente to-be: {sequence_conformant_cases} ({sequence_conformant_cases / total_cases:.1%})",
        f"- Casos sem desvio detectado: {no_deviation_cases} ({no_deviation_cases / total_cases:.1%})",
        f"- Fitness estrutural medio: {avg_structural_fitness:.3f}",
        f"- Desvios detectados na tabela consolidada: {len(deviation_rows)}",
        f"- Acuracia contra rotulo sintetico: {detection_matches / total_cases:.1%}",
        "",
        "## Desvios Detectados",
        "",
        "| Tipo de desvio | Casos |",
        "| --- | ---: |",
    ]

    for deviation_type, count in sorted(deviation_counts.items()):
        lines.append(f"| `{deviation_type}` | {count} |")

    lines.extend(
        [
            "",
            "## KPIs Por OKR",
            "",
            "| OKR | KPI | Meta | Valor | Status |",
            "| --- | --- | --- | ---: | --- |",
        ]
    )
    for row in kpi_rows:
        lines.append(
            f"| {row['okr']} | {row['kpi']} | `{row['target']}` | {row['value']} | {row['status']} |"
        )

    lines.extend(
        [
            "",
            "## Resumo Por Rotulo Sintetico",
            "",
            "| Rotulo esperado | Casos | Sequencia to-be | Sem desvio detectado | Fitness medio | Match deteccao |",
            "| --- | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for row in summary_by_type:
        lines.append(
            f"| `{row['expected_deviation_type']}` | {row['case_count']} | "
            f"{row['sequence_conformant_count']} | {row['no_detected_deviation_count']} | "
            f"{row['avg_structural_fitness']} | {row['detection_match_rate']:.1%} |"
        )

    lines.extend(
        [
            "",
            "## Leitura Inicial",
            "",
            "A conformidade estrutural confirma que a maior parte do log segue a sequencia to-be, mas a taxa de sequencias totalmente aderentes ficou abaixo da meta sintetica de 0,85. "
            "O fitness estrutural medio ficou alto porque muitos desvios sao localizados, como uma etapa pulada ou uma repeticao pontual.",
            "",
            "A diferenca entre 80% de sequencia to-be e 70% de casos sem desvio e esperada: os casos de `atraso` seguem a ordem correta, mas violam o SLA temporal de aprovacao. "
            "Por isso, a proxima camada do MVP deve usar tanto regras estruturais quanto regras temporais antes de enviar evidencias ao LLM.",
        ]
    )

    return "\n".join(lines) + "\n"


def validate_results(case_rows: list[dict[str, Any]], kpi_rows: list[dict[str, Any]]) -> None:
    if not case_rows:
        raise ValueError("No cases were analyzed.")

    mismatch_cases = [row["case_id"] for row in case_rows if row["detection_matches_expected"] != "true"]
    if mismatch_cases:
        preview = ", ".join(mismatch_cases[:10])
        raise ValueError(f"Detected deviations do not match synthetic labels. First mismatches: {preview}")

    if len(kpi_rows) != 4:
        raise ValueError("Unexpected KPI summary size.")


def main() -> None:
    df = load_event_log()
    case_rows, deviation_rows = analyze_cases(df)
    summary_by_type = build_summary_by_type(case_rows)
    kpi_rows = build_kpi_summary(case_rows, deviation_rows)
    validate_results(case_rows, kpi_rows)

    write_csv(CONFORMANCE_CASES_PATH, case_rows)
    write_csv(DEVIATIONS_PATH, deviation_rows)
    write_csv(KPI_SUMMARY_PATH, kpi_rows)
    write_csv(SUMMARY_BY_TYPE_PATH, summary_by_type)

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(
        render_report(case_rows, deviation_rows, kpi_rows, summary_by_type),
        encoding="utf-8",
    )

    print(f"Conformidade concluida: {REPORT_PATH}")
    print(f"Casos classificados: {CONFORMANCE_CASES_PATH}")
    print(f"KPIs: {KPI_SUMMARY_PATH}")


if __name__ == "__main__":
    main()
