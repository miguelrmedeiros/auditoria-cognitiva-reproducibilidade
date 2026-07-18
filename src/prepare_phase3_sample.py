"""Prepare the controlled Phase 3 diagnostic sample.

This script keeps the approved v0.1 pipeline artifacts intact. It creates a
separate Phase 3 sample with 40 cases, synthetic textual evidence for every
selected case, and RAG contexts ready for the LLM diagnostic step.
"""

from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]

EVENT_LOG_PATH = ROOT / "data" / "synthetic" / "event_log_v0_1.csv"
COMMUNICATIONS_V01_PATH = ROOT / "data" / "synthetic" / "comunicacoes_v0_1.json"
CONFORMANCE_CASES_PATH = ROOT / "results" / "tables" / "conformance_cases_v0_1.csv"
DEVIATIONS_PATH = ROOT / "results" / "tables" / "deviations_consolidated_v0_1.csv"

PHASE3_COMMUNICATIONS_PATH = ROOT / "data" / "synthetic" / "comunicacoes_fase_3_v0_1.json"
PHASE3_SAMPLE_PATH = ROOT / "results" / "tables" / "fase_3_sample_cases_v0_1.csv"
PHASE3_CONTEXTS_CSV_PATH = ROOT / "results" / "tables" / "fase_3_rag_contexts_v0_1.csv"
PHASE3_CONTEXTS_JSONL_PATH = ROOT / "results" / "reports" / "fase_3_rag_contexts_v0_1.jsonl"
PHASE3_REPORT_PATH = ROOT / "results" / "reports" / "fase_3_sample_preparation_v0_1.md"

STANDARD_FLOW = [
    "solicitacao_criada",
    "cotacao_realizada",
    "aprovacao_gerencial",
    "ordem_compra_emitida",
    "recebimento_registrado",
    "pagamento_registrado",
]

SAMPLE_PLAN = [
    ("sem_desvio", "C0", 5),
    ("atraso", "C1", 10),
    ("aprovacao_informal", "C2", 10),
    ("pulo_etapa", "C3", 10),
    ("retrabalho", "C4", 5),
]

OKR_BY_TYPE = {
    "sem_desvio": "OKR 2 - Aumentar conformidade do processo de compras",
    "atraso": "OKR 1 - Reduzir tempo de ciclo de aprovacao",
    "aprovacao_informal": "OKR 3 - Reduzir aprovacoes informais",
    "pulo_etapa": "OKR 2 - Aumentar conformidade do processo de compras",
    "retrabalho": "OKR 1; OKR 2",
}

KPI_BY_TYPE = {
    "sem_desvio": "percentual de casos com sequencia aderente ao fluxo to-be",
    "atraso": "dias entre solicitacao_criada e aprovacao_gerencial",
    "aprovacao_informal": "percentual de casos com aprovacao informal",
    "pulo_etapa": "percentual de casos aderentes ao fluxo to-be",
    "retrabalho": "tempo de aprovacao e conformidade do fluxo",
}

SEVERITY_BY_TYPE = {
    "sem_desvio": "controle",
    "atraso": "media",
    "aprovacao_informal": "alta",
    "pulo_etapa": "alta",
    "retrabalho": "media",
}

COMMUNICATION_FIELDS = [
    "message_id",
    "case_id",
    "timestamp",
    "channel",
    "sender_role",
    "recipient_role",
    "subject",
    "body",
    "evidence_type",
    "deviation_hint",
]


def iso(ts: datetime) -> str:
    return ts.strftime("%Y-%m-%d %H:%M:%S")


def parse_ts(value: str) -> datetime:
    return datetime.strptime(str(value), "%Y-%m-%d %H:%M:%S")


def load_inputs() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, list[dict[str, str]]]:
    events = pd.read_csv(EVENT_LOG_PATH).fillna("")
    conformance = pd.read_csv(CONFORMANCE_CASES_PATH).fillna("")
    deviations = pd.read_csv(DEVIATIONS_PATH).fillna("")
    messages = json.loads(COMMUNICATIONS_V01_PATH.read_text(encoding="utf-8"))

    if events.empty:
        raise ValueError("Event log is empty.")
    if conformance.empty:
        raise ValueError("Conformance table is empty.")
    if deviations.empty:
        raise ValueError("Deviations table is empty.")
    if not isinstance(messages, list):
        raise ValueError("v0.1 communications file must contain a list.")

    return events, conformance, deviations, messages


def group_messages(messages: list[dict[str, str]]) -> dict[str, list[dict[str, str]]]:
    grouped: dict[str, list[dict[str, str]]] = defaultdict(list)
    for message in messages:
        grouped[message["case_id"]].append({field: str(message[field]) for field in COMMUNICATION_FIELDS})

    for case_messages in grouped.values():
        case_messages.sort(key=lambda item: (item["timestamp"], item["message_id"]))
    return grouped


def select_sample(conformance: pd.DataFrame, deviations: pd.DataFrame) -> list[dict[str, str]]:
    conformance_lookup = {
        str(row["case_id"]): {key: str(value) for key, value in row.to_dict().items()}
        for _, row in conformance.iterrows()
    }
    selected: list[dict[str, str]] = []

    for tipo_caso, cenario, quantity in SAMPLE_PLAN:
        if tipo_caso == "sem_desvio":
            candidates = conformance.loc[
                (conformance["expected_deviation_type"] == tipo_caso)
                & (conformance["no_detected_deviation"].astype(str).str.lower() == "true")
            ].sort_values("case_id")
            candidate_rows = candidates.head(quantity).to_dict("records")
            for candidate in candidate_rows:
                case_id = str(candidate["case_id"])
                selected.append(
                    {
                        **{key: str(value) for key, value in candidate.items()},
                        "case_id": case_id,
                        "cenario": cenario,
                        "tipo_caso": tipo_caso,
                        "severity": SEVERITY_BY_TYPE[tipo_caso],
                        "okr_related": OKR_BY_TYPE[tipo_caso],
                        "kpi_affected": KPI_BY_TYPE[tipo_caso],
                    }
                )
            continue

        candidates = deviations.loc[
            (deviations["expected_deviation_type"] == tipo_caso)
            & (deviations["detected_deviation_type"] == tipo_caso)
        ].sort_values("case_id")
        candidate_rows = candidates.drop_duplicates("case_id").head(quantity).to_dict("records")
        for candidate in candidate_rows:
            case_id = str(candidate["case_id"])
            conformance_row = conformance_lookup[case_id]
            selected.append(
                {
                    **conformance_row,
                    "case_id": case_id,
                    "cenario": cenario,
                    "tipo_caso": tipo_caso,
                    "severity": str(candidate.get("severity", SEVERITY_BY_TYPE[tipo_caso])),
                    "okr_related": str(candidate.get("okr_related", OKR_BY_TYPE[tipo_caso])),
                    "kpi_affected": str(candidate.get("kpi_affected", KPI_BY_TYPE[tipo_caso])),
                }
            )

    return selected


def group_events(events: pd.DataFrame) -> dict[str, pd.DataFrame]:
    grouped: dict[str, pd.DataFrame] = {}
    for case_id, case_events in events.groupby("case_id"):
        grouped[str(case_id)] = case_events.sort_values("event_order").reset_index(drop=True)
    return grouped


def first_event_time(case_events: pd.DataFrame, activity: str) -> datetime | None:
    rows = case_events.loc[case_events["activity"] == activity]
    if rows.empty:
        return None
    return parse_ts(str(rows.iloc[0]["timestamp"]))


def activity_second_time(case_events: pd.DataFrame, activity: str) -> datetime | None:
    rows = case_events.loc[case_events["activity"] == activity].sort_values("event_order")
    if len(rows) < 2:
        return None
    return parse_ts(str(rows.iloc[1]["timestamp"]))


def message(
    case_id: str,
    index: int,
    timestamp: datetime,
    channel: str,
    sender_role: str,
    recipient_role: str,
    subject: str,
    body: str,
    evidence_type: str,
    deviation_hint: str,
) -> dict[str, str]:
    return {
        "message_id": f"{case_id}-M{index:02d}",
        "case_id": case_id,
        "timestamp": iso(timestamp),
        "channel": channel,
        "sender_role": sender_role,
        "recipient_role": recipient_role,
        "subject": subject,
        "body": body,
        "evidence_type": evidence_type,
        "deviation_hint": deviation_hint,
    }


def case_attributes(case_events: pd.DataFrame) -> dict[str, str]:
    first = case_events.iloc[0]
    return {
        "department": str(first.get("department", "")),
        "purchase_category": str(first.get("purchase_category", "")),
        "supplier": str(first.get("supplier", "")),
        "amount_brl": str(first.get("amount_brl", "")),
    }


def build_generated_messages(sample_row: dict[str, str], case_events: pd.DataFrame) -> list[dict[str, str]]:
    case_id = sample_row["case_id"]
    tipo_caso = sample_row["tipo_caso"]
    attrs = case_attributes(case_events)
    start = parse_ts(str(case_events.iloc[0]["timestamp"]))
    subject = f"{case_id} - compra de {attrs['purchase_category']}"

    messages = [
        message(
            case_id=case_id,
            index=1,
            timestamp=start + timedelta(hours=3),
            channel="email",
            sender_role="solicitante",
            recipient_role="compras",
            subject=subject,
            body=(
                "Solicitacao criada no ERP sintetico para o departamento "
                f"{attrs['department']}. Categoria: {attrs['purchase_category']}."
            ),
            evidence_type="contexto",
            deviation_hint=tipo_caso,
        )
    ]

    if tipo_caso == "sem_desvio":
        approval_time = first_event_time(case_events, "aprovacao_gerencial") or start + timedelta(days=4)
        messages.append(
            message(
                case_id,
                2,
                approval_time + timedelta(hours=2),
                "email",
                "gestor",
                "compras",
                f"{subject} - aprovacao formal registrada",
                "Aprovacao formal registrada no ERP antes da emissao da ordem de compra. Fluxo segue conforme previsto.",
                "confirmacao_formal",
                "sem_desvio",
            )
        )
        return messages

    if tipo_caso == "atraso":
        approval_time = first_event_time(case_events, "aprovacao_gerencial") or start + timedelta(days=14)
        messages.extend(
            [
                message(
                    case_id,
                    2,
                    start + timedelta(days=8, hours=1),
                    "email",
                    "solicitante",
                    "gestor",
                    f"{subject} - cobranca de aprovacao",
                    "Pedido segue aguardando aprovacao. A area solicitante reforca urgencia e nao localizou justificativa formal para a espera.",
                    "cobranca",
                    "atraso",
                ),
                message(
                    case_id,
                    3,
                    approval_time + timedelta(hours=2),
                    "email",
                    "gestor",
                    "compras",
                    f"{subject} - aprovacao tardia",
                    "Aprovacao registrada apos o prazo esperado. Prosseguir com a ordem de compra para reduzir novo atraso nas etapas seguintes.",
                    "aprovacao_tardia",
                    "atraso",
                ),
            ]
        )
        return messages

    if tipo_caso == "aprovacao_informal":
        order_time = first_event_time(case_events, "ordem_compra_emitida") or start + timedelta(days=2)
        approval_time = first_event_time(case_events, "aprovacao_gerencial") or start + timedelta(days=4)
        messages.extend(
            [
                message(
                    case_id,
                    2,
                    order_time - timedelta(hours=2),
                    "chat",
                    "gestor",
                    "compras",
                    f"{subject} - pode seguir",
                    "Pode seguir com a ordem de compra. O registro formal da aprovacao sera feito no ERP depois da reuniao.",
                    "autorizacao_informal",
                    "aprovacao_informal",
                ),
                message(
                    case_id,
                    3,
                    approval_time + timedelta(hours=2),
                    "email",
                    "gestor",
                    "compras",
                    f"{subject} - regularizacao",
                    "A aprovacao formal foi registrada no ERP apos a emissao da ordem de compra.",
                    "regularizacao_formal",
                    "aprovacao_informal",
                ),
            ]
        )
        return messages

    if tipo_caso == "pulo_etapa":
        missing_steps = sample_row.get("missing_steps", "") or "etapa obrigatoria"
        last_time = parse_ts(str(case_events.iloc[-1]["timestamp"]))
        messages.append(
            message(
                case_id,
                2,
                last_time + timedelta(hours=1),
                "email",
                "compras",
                "gestor",
                f"{subject} - registro incompleto",
                (
                    "Foi identificado que a etapa obrigatoria "
                    f"{missing_steps} nao ficou registrada no ERP sintetico. "
                    "A area informa urgencia operacional como motivo do avanco."
                ),
                "justificativa_operacional",
                "pulo_etapa",
            )
        )
        return messages

    if tipo_caso == "retrabalho":
        repeated_steps = sample_row.get("repeated_steps", "") or "atividade obrigatoria"
        repeated_time = activity_second_time(case_events, repeated_steps) or start + timedelta(days=3, hours=1)
        messages.append(
            message(
                case_id,
                2,
                repeated_time + timedelta(hours=1),
                "email",
                "compras",
                "solicitante",
                f"{subject} - correcao necessaria",
                (
                    "Documento apresentou divergencia de valor ou fornecedor. "
                    f"Foi necessario repetir a atividade {repeated_steps} antes de concluir a ordem de compra."
                ),
                "solicitacao_correcao",
                "retrabalho",
            )
        )
        return messages

    raise ValueError(f"Unknown case type: {tipo_caso}")


def build_phase3_messages(
    selected: list[dict[str, str]],
    events_by_case: dict[str, pd.DataFrame],
    original_messages_by_case: dict[str, list[dict[str, str]]],
) -> tuple[list[dict[str, str]], dict[str, str]]:
    messages: list[dict[str, str]] = []
    evidence_origin_by_case: dict[str, str] = {}

    for sample_row in selected:
        case_id = sample_row["case_id"]
        original = original_messages_by_case.get(case_id, [])
        if original:
            messages.extend(original)
            evidence_origin_by_case[case_id] = "v0_1_original"
        else:
            generated = build_generated_messages(sample_row, events_by_case[case_id])
            messages.extend(generated)
            evidence_origin_by_case[case_id] = "fase_3_generated"

    messages.sort(key=lambda item: (item["case_id"], item["timestamp"], item["message_id"]))
    return messages, evidence_origin_by_case


def compact_message(message_row: dict[str, str]) -> str:
    return (
        f"[{message_row['message_id']} | {message_row['timestamp']} | {message_row['channel']} | "
        f"{message_row['sender_role']} -> {message_row['recipient_role']} | {message_row['evidence_type']}] "
        f"{message_row['subject']}: {message_row['body']}"
    )


def event_summary(sample_row: dict[str, str]) -> str:
    lines = [
        f"Case ID: {sample_row['case_id']}.",
        f"Cenario controlado: {sample_row['cenario']}.",
        f"Tipo esperado: {sample_row['tipo_caso']}.",
        f"Tipos detectados: {sample_row.get('detected_deviation_types', '')}.",
        f"Sequencia aderente ao to-be: {sample_row.get('sequence_conformant', '')}.",
        f"Sem desvio detectado: {sample_row.get('no_detected_deviation', '')}.",
        f"Fitness estrutural: {sample_row.get('structural_fitness', '')}.",
        f"Dias ate aprovacao: {sample_row.get('approval_lag_days', '')}.",
        f"Etapas ausentes: {sample_row.get('missing_steps', '') or 'nenhuma'}.",
        f"Etapas repetidas: {sample_row.get('repeated_steps', '') or 'nenhuma'}.",
        f"Variante: {sample_row.get('variant', '')}.",
    ]
    return "\n".join(lines)


def build_prompt_context(sample_row: dict[str, str], messages: list[dict[str, str]]) -> str:
    evidence_lines = [compact_message(item) for item in messages]
    return "\n".join(
        [
            "Processo: Compras Corporativas.",
            f"Case ID: {sample_row['case_id']}.",
            f"Cenario controlado: {sample_row['cenario']}.",
            f"Tipo de caso esperado: {sample_row['tipo_caso']}.",
            f"Resultado tecnico detectado: {sample_row.get('detected_deviation_types', '')}.",
            f"OKR relacionado: {sample_row['okr_related']}.",
            f"KPI afetado: {sample_row['kpi_affected']}.",
            f"Severidade sintetica: {sample_row['severity']}.",
            "Resumo tecnico do event log:",
            event_summary(sample_row),
            "Evidencias textuais recuperadas por case_id:",
            *evidence_lines,
            "Instrucao para etapa LLM: usar apenas o event log e as evidencias acima; nao inventar fatos.",
        ]
    )


def build_rows(
    selected: list[dict[str, str]],
    phase3_messages: list[dict[str, str]],
    evidence_origin_by_case: dict[str, str],
) -> tuple[list[dict[str, str]], list[dict[str, Any]], list[dict[str, str]]]:
    messages_by_case = group_messages(phase3_messages)
    sample_rows: list[dict[str, str]] = []
    jsonl_rows: list[dict[str, Any]] = []
    context_csv_rows: list[dict[str, str]] = []

    for index, sample_row in enumerate(selected, start=1):
        case_id = sample_row["case_id"]
        messages = messages_by_case[case_id]
        evidence_ids = [item["message_id"] for item in messages]
        diagnostico_id = f"F3-{case_id}"
        prompt_context = build_prompt_context(sample_row, messages)
        summary = event_summary(sample_row)

        sample_rows.append(
            {
                "sample_index": str(index),
                "diagnostico_id": diagnostico_id,
                "case_id": case_id,
                "cenario": sample_row["cenario"],
                "tipo_caso": sample_row["tipo_caso"],
                "expected_deviation_type": sample_row.get("expected_deviation_type", sample_row["tipo_caso"]),
                "detected_deviation_types": sample_row.get("detected_deviation_types", ""),
                "evidence_origin": evidence_origin_by_case[case_id],
                "evidence_count": str(len(messages)),
                "evidence_ids": ";".join(evidence_ids),
                "okr_related": sample_row["okr_related"],
                "kpi_affected": sample_row["kpi_affected"],
                "severity": sample_row["severity"],
                "approval_lag_days": sample_row.get("approval_lag_days", ""),
                "missing_steps": sample_row.get("missing_steps", ""),
                "repeated_steps": sample_row.get("repeated_steps", ""),
                "structural_fitness": sample_row.get("structural_fitness", ""),
                "variant": sample_row.get("variant", ""),
            }
        )

        jsonl_rows.append(
            {
                "diagnostico_id": diagnostico_id,
                "case_id": case_id,
                "cenario": sample_row["cenario"],
                "tipo_caso": sample_row["tipo_caso"],
                "expected_deviation_type": sample_row.get("expected_deviation_type", sample_row["tipo_caso"]),
                "detected_deviation_types": sample_row.get("detected_deviation_types", ""),
                "okr_related": sample_row["okr_related"],
                "kpi_affected": sample_row["kpi_affected"],
                "severity": sample_row["severity"],
                "event_summary": summary,
                "evidences": messages,
                "prompt_context": prompt_context,
            }
        )

        context_csv_rows.append(
            {
                "diagnostico_id": diagnostico_id,
                "case_id": case_id,
                "cenario": sample_row["cenario"],
                "tipo_caso": sample_row["tipo_caso"],
                "detected_deviation_types": sample_row.get("detected_deviation_types", ""),
                "okr_related": sample_row["okr_related"],
                "kpi_affected": sample_row["kpi_affected"],
                "severity": sample_row["severity"],
                "retrieval_status": "evidence_found",
                "evidence_count": str(len(messages)),
                "evidence_ids": ";".join(evidence_ids),
                "event_summary": summary,
                "evidence_text": "\n".join(compact_message(item) for item in messages),
                "prompt_context": prompt_context,
            }
        )

    return sample_rows, jsonl_rows, context_csv_rows


def validate_outputs(
    selected: list[dict[str, str]],
    phase3_messages: list[dict[str, str]],
    sample_rows: list[dict[str, str]],
    jsonl_rows: list[dict[str, Any]],
) -> None:
    errors: list[str] = []
    expected_total = sum(quantity for _, _, quantity in SAMPLE_PLAN)
    if len(selected) != expected_total:
        errors.append(f"sample size must be {expected_total}, found {len(selected)}")
    if not 30 <= len(selected) <= 50:
        errors.append(f"sample size must stay between 30 and 50, found {len(selected)}")

    expected_counts = {tipo: quantity for tipo, _, quantity in SAMPLE_PLAN}
    actual_counts = Counter(row["tipo_caso"] for row in selected)
    if dict(actual_counts) != expected_counts:
        errors.append(f"sample distribution mismatch: expected {expected_counts}, found {dict(actual_counts)}")

    case_ids = {row["case_id"] for row in selected}
    messages_case_ids = {message_row["case_id"] for message_row in phase3_messages}
    if case_ids != messages_case_ids:
        errors.append(f"message coverage mismatch: {sorted(case_ids ^ messages_case_ids)}")

    duplicate_messages = [
        key
        for key, count in Counter((row["case_id"], row["message_id"]) for row in phase3_messages).items()
        if count > 1
    ]
    if duplicate_messages:
        errors.append(f"duplicate message ids: {duplicate_messages[:5]}")

    for row in sample_rows:
        if int(row["evidence_count"]) <= 0:
            errors.append(f"case without textual evidence: {row['case_id']}")

    if len(sample_rows) != len(jsonl_rows):
        errors.append("sample CSV and JSONL context counts differ")

    for message_row in phase3_messages:
        if set(message_row) != set(COMMUNICATION_FIELDS):
            errors.append(f"invalid communication fields in {message_row.get('message_id', '<unknown>')}")

    if errors:
        raise ValueError("; ".join(errors))


def write_csv(path: Path, rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def write_json(path: Path, rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rows, ensure_ascii=True, indent=2) + "\n", encoding="utf-8")


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as file:
        for row in rows:
            file.write(json.dumps(row, ensure_ascii=True) + "\n")


def render_report(
    sample_rows: list[dict[str, str]],
    phase3_messages: list[dict[str, str]],
) -> str:
    by_type = Counter(row["tipo_caso"] for row in sample_rows)
    by_origin = Counter(row["evidence_origin"] for row in sample_rows)
    evidence_total = sum(int(row["evidence_count"]) for row in sample_rows)

    lines = [
        "# Preparacao Da Amostra De Diagnosticos Da Fase 3 V0.1",
        "",
        "Status: executado.",
        "",
        "## Decisao Operacional",
        "",
        "A amostra da Fase 3 foi gerada como artefato separado e vinculada ao pipeline aprovado.",
        "",
        "## Artefatos Gerados",
        "",
        f"- Amostra de casos: `{PHASE3_SAMPLE_PATH.relative_to(ROOT)}`",
        f"- Comunicacoes sinteticas da Fase 3: `{PHASE3_COMMUNICATIONS_PATH.relative_to(ROOT)}`",
        f"- Contextos RAG CSV: `{PHASE3_CONTEXTS_CSV_PATH.relative_to(ROOT)}`",
        f"- Contextos RAG JSONL: `{PHASE3_CONTEXTS_JSONL_PATH.relative_to(ROOT)}`",
        f"- Relatorio: `{PHASE3_REPORT_PATH.relative_to(ROOT)}`",
        "",
        "## Resultado Geral",
        "",
        f"- Casos selecionados: {len(sample_rows)}",
        f"- Mensagens textuais disponiveis para a amostra: {len(phase3_messages)}",
        f"- Evidencias vinculadas a diagnosticos: {evidence_total}",
        "- Metodo de recuperacao: igualdade exata por `case_id`.",
        "- Unidade de avaliacao planejada: um diagnostico por `case_id`.",
        "",
        "## Distribuicao Da Amostra",
        "",
        "| Cenario | Tipo de caso | Casos |",
        "| --- | --- | ---: |",
    ]
    cenario_by_type = {tipo: cenario for tipo, cenario, _ in SAMPLE_PLAN}
    for tipo, _, _ in SAMPLE_PLAN:
        lines.append(f"| {cenario_by_type[tipo]} | `{tipo}` | {by_type[tipo]} |")

    lines.extend(
        [
            "",
            "## Origem Das Evidencias",
            "",
            "| Origem | Casos |",
            "| --- | ---: |",
        ]
    )
    for origin, count in sorted(by_origin.items()):
        lines.append(f"| `{origin}` | {count} |")

    lines.extend(
        [
            "",
            "## Validacoes",
            "",
            "- [x] Amostra contem entre 30 e 50 casos.",
            "- [x] Amostra alvo de 40 casos foi atingida.",
            "- [x] Todos os cenarios C0 a C4 foram cobertos.",
            "- [x] Todos os casos possuem evidencias textuais vinculadas por `case_id`.",
            "- [x] Os artefatos da Fase 2/v0.1 nao foram sobrescritos.",
            "- [x] Nenhuma entrada versionada foi alterada fora do escopo da Fase 3.",
            "",
            "## Proxima Execucao Recomendada",
            "",
            "Gerar os diagnosticos LLM da amostra e exportar o template de avaliacao humana:",
            "",
            "```powershell",
            ".venv\\Scripts\\python.exe src\\generate_phase3_llm_diagnostics.py",
            "```",
        ]
    )
    return "\n".join(lines) + "\n"


def main() -> None:
    events, conformance, deviations, original_messages = load_inputs()
    events_by_case = group_events(events)
    original_messages_by_case = group_messages(original_messages)

    selected = select_sample(conformance, deviations)
    phase3_messages, evidence_origin_by_case = build_phase3_messages(
        selected,
        events_by_case,
        original_messages_by_case,
    )
    sample_rows, jsonl_rows, context_csv_rows = build_rows(
        selected,
        phase3_messages,
        evidence_origin_by_case,
    )
    validate_outputs(selected, phase3_messages, sample_rows, jsonl_rows)

    write_csv(PHASE3_SAMPLE_PATH, sample_rows)
    write_json(PHASE3_COMMUNICATIONS_PATH, phase3_messages)
    write_csv(PHASE3_CONTEXTS_CSV_PATH, context_csv_rows)
    write_jsonl(PHASE3_CONTEXTS_JSONL_PATH, jsonl_rows)
    PHASE3_REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    PHASE3_REPORT_PATH.write_text(render_report(sample_rows, phase3_messages), encoding="utf-8")

    print(f"Amostra Fase 3 preparada: {PHASE3_REPORT_PATH}")
    print(f"Casos: {PHASE3_SAMPLE_PATH}")
    print(f"Contextos JSONL: {PHASE3_CONTEXTS_JSONL_PATH}")


if __name__ == "__main__":
    main()
