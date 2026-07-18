"""Generate synthetic purchasing event logs for the TCC MVP.

The generator is deterministic and intentionally small. Its goal is to create a
laboratory-grade v0.1 dataset that supports the next stages of the project:
process mining, retrieval by case_id, and LLM-based diagnostic explanations.
"""

from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from random import Random
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
EVENT_LOG_PATH = ROOT / "data" / "synthetic" / "event_log_v0_1.csv"
COMMUNICATIONS_PATH = ROOT / "data" / "synthetic" / "comunicacoes_v0_1.json"
VALIDATION_REPORT_PATH = ROOT / "results" / "reports" / "synthetic_data_validation_v0_1.md"

RANDOM_SEED = 42

STANDARD_FLOW = [
    "solicitacao_criada",
    "cotacao_realizada",
    "aprovacao_gerencial",
    "ordem_compra_emitida",
    "recebimento_registrado",
    "pagamento_registrado",
]

EVENT_FIELDS = [
    "case_id",
    "event_id",
    "event_order",
    "timestamp",
    "activity",
    "resource",
    "role",
    "department",
    "supplier",
    "purchase_category",
    "amount_brl",
    "scenario",
    "deviation_type",
    "okr_primary",
    "case_conformant",
    "source_system",
]

COMMUNICATION_FIELDS = {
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
}

OKR_BY_DEVIATION = {
    "sem_desvio": "Aumentar conformidade do processo de compras",
    "atraso": "Reduzir tempo de ciclo de aprovacao",
    "aprovacao_informal": "Reduzir aprovacoes informais",
    "pulo_etapa": "Aumentar conformidade do processo de compras",
    "retrabalho": "Reduzir tempo de ciclo de aprovacao",
}

CASE_DISTRIBUTION = [
    ("sem_desvio", 350),
    ("atraso", 50),
    ("aprovacao_informal", 35),
    ("pulo_etapa", 35),
    ("retrabalho", 30),
]

COMMUNICATION_CASE_LIMITS = {
    "sem_desvio": 5,
    "atraso": 7,
    "aprovacao_informal": 3,
    "pulo_etapa": 3,
    "retrabalho": 2,
}

DEPARTMENTS = ["Operacoes", "TI", "Financeiro", "Marketing", "RH", "Logistica"]
CATEGORIES = ["servicos", "software", "equipamentos", "materiais", "treinamento"]
SUPPLIERS = ["Fornecedor Alfa", "Fornecedor Beta", "Fornecedor Delta", "Fornecedor Sigma"]


def brl(value: float) -> str:
    return f"{value:.2f}"


def iso(ts: datetime) -> str:
    return ts.strftime("%Y-%m-%d %H:%M:%S")


def build_case_catalog() -> list[dict[str, Any]]:
    rng = Random(RANDOM_SEED)
    cases: list[dict[str, Any]] = []
    case_number = 1

    for deviation_type, quantity in CASE_DISTRIBUTION:
        for _ in range(quantity):
            case_id = f"C{case_number:04d}"
            department = rng.choice(DEPARTMENTS)
            category = rng.choice(CATEGORIES)
            supplier = rng.choice(SUPPLIERS)
            amount = rng.randint(45, 410) * 100
            start = datetime(2026, 6, 1, 9, 0, 0) + timedelta(
                days=(case_number - 1) % 60,
                hours=case_number % 5,
            )

            cases.append(
                {
                    "case_id": case_id,
                    "deviation_type": deviation_type,
                    "department": department,
                    "purchase_category": category,
                    "supplier": supplier,
                    "amount_brl": brl(amount),
                    "start": start,
                }
            )
            case_number += 1

    return cases


def case_flow(case: dict[str, Any]) -> list[tuple[str, datetime]]:
    deviation_type = case["deviation_type"]
    start = case["start"]

    if deviation_type == "sem_desvio":
        return [
            ("solicitacao_criada", start),
            ("cotacao_realizada", start + timedelta(days=1)),
            ("aprovacao_gerencial", start + timedelta(days=4)),
            ("ordem_compra_emitida", start + timedelta(days=5)),
            ("recebimento_registrado", start + timedelta(days=10)),
            ("pagamento_registrado", start + timedelta(days=13)),
        ]

    if deviation_type == "atraso":
        return [
            ("solicitacao_criada", start),
            ("cotacao_realizada", start + timedelta(days=2)),
            ("aprovacao_gerencial", start + timedelta(days=14)),
            ("ordem_compra_emitida", start + timedelta(days=15)),
            ("recebimento_registrado", start + timedelta(days=20)),
            ("pagamento_registrado", start + timedelta(days=24)),
        ]

    if deviation_type == "aprovacao_informal":
        return [
            ("solicitacao_criada", start),
            ("cotacao_realizada", start + timedelta(days=1)),
            ("ordem_compra_emitida", start + timedelta(days=2)),
            ("aprovacao_gerencial", start + timedelta(days=4)),
            ("recebimento_registrado", start + timedelta(days=8)),
            ("pagamento_registrado", start + timedelta(days=11)),
        ]

    if deviation_type == "pulo_etapa":
        missing_step_by_case = {
            0: "cotacao_realizada",
            1: "aprovacao_gerencial",
            2: "recebimento_registrado",
            3: "pagamento_registrado",
        }
        suffix = int(case["case_id"][1:])
        missing_step = missing_step_by_case[suffix % len(missing_step_by_case)]
        full_flow = [
            ("solicitacao_criada", start),
            ("cotacao_realizada", start + timedelta(days=1)),
            ("aprovacao_gerencial", start + timedelta(days=3)),
            ("ordem_compra_emitida", start + timedelta(days=4)),
            ("recebimento_registrado", start + timedelta(days=9)),
            ("pagamento_registrado", start + timedelta(days=12)),
        ]
        return [(activity, ts) for activity, ts in full_flow if activity != missing_step]

    if deviation_type == "retrabalho":
        repeated_step_by_case = {
            0: "cotacao_realizada",
            1: "aprovacao_gerencial",
            2: "ordem_compra_emitida",
            3: "cotacao_realizada",
        }
        suffix = int(case["case_id"][1:])
        repeated_step = repeated_step_by_case[suffix % len(repeated_step_by_case)]

        if repeated_step == "cotacao_realizada":
            return [
                ("solicitacao_criada", start),
                ("cotacao_realizada", start + timedelta(days=1)),
                ("cotacao_realizada", start + timedelta(days=3)),
                ("aprovacao_gerencial", start + timedelta(days=5)),
                ("ordem_compra_emitida", start + timedelta(days=6)),
                ("recebimento_registrado", start + timedelta(days=11)),
                ("pagamento_registrado", start + timedelta(days=14)),
            ]

        if repeated_step == "aprovacao_gerencial":
            return [
                ("solicitacao_criada", start),
                ("cotacao_realizada", start + timedelta(days=1)),
                ("aprovacao_gerencial", start + timedelta(days=3)),
                ("aprovacao_gerencial", start + timedelta(days=5)),
                ("ordem_compra_emitida", start + timedelta(days=6)),
                ("recebimento_registrado", start + timedelta(days=10)),
                ("pagamento_registrado", start + timedelta(days=13)),
            ]

        return [
            ("solicitacao_criada", start),
            ("cotacao_realizada", start + timedelta(days=1)),
            ("aprovacao_gerencial", start + timedelta(days=3)),
            ("ordem_compra_emitida", start + timedelta(days=4)),
            ("ordem_compra_emitida", start + timedelta(days=6)),
            ("recebimento_registrado", start + timedelta(days=11)),
            ("pagamento_registrado", start + timedelta(days=14)),
        ]

    raise ValueError(f"Unknown deviation type: {deviation_type}")


def role_for_activity(activity: str) -> tuple[str, str]:
    mapping = {
        "solicitacao_criada": ("solicitante_01", "solicitante"),
        "cotacao_realizada": ("comprador_01", "compras"),
        "aprovacao_gerencial": ("gestor_01", "gestor"),
        "ordem_compra_emitida": ("comprador_02", "compras"),
        "recebimento_registrado": ("almoxarife_01", "recebimento"),
        "pagamento_registrado": ("analista_financeiro_01", "financeiro"),
    }
    return mapping[activity]


def build_events(cases: list[dict[str, Any]]) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []

    for case in cases:
        deviation_type = case["deviation_type"]
        flow = case_flow(case)
        case_conformant = deviation_type == "sem_desvio"

        for event_order, (activity, timestamp) in enumerate(flow, start=1):
            resource, role = role_for_activity(activity)
            events.append(
                {
                    "case_id": case["case_id"],
                    "event_id": f"{case['case_id']}-E{event_order:02d}",
                    "event_order": event_order,
                    "timestamp": iso(timestamp),
                    "activity": activity,
                    "resource": resource,
                    "role": role,
                    "department": case["department"],
                    "supplier": case["supplier"],
                    "purchase_category": case["purchase_category"],
                    "amount_brl": case["amount_brl"],
                    "scenario": scenario_name(deviation_type),
                    "deviation_type": deviation_type,
                    "okr_primary": OKR_BY_DEVIATION[deviation_type],
                    "case_conformant": str(case_conformant).lower(),
                    "source_system": "erp_sintetico",
                }
            )

    return events


def scenario_name(deviation_type: str) -> str:
    mapping = {
        "sem_desvio": "compra_conforme",
        "atraso": "aprovacao_tardia",
        "aprovacao_informal": "autorizacao_por_mensagem",
        "pulo_etapa": "etapa_obrigatoria_ausente",
        "retrabalho": "correcao_de_documento_ou_valor",
    }
    return mapping[deviation_type]


def build_communications(cases: list[dict[str, Any]]) -> list[dict[str, str]]:
    messages: list[dict[str, str]] = []
    selected_by_type: Counter[str] = Counter()

    for case in cases:
        case_id = case["case_id"]
        deviation_type = case["deviation_type"]
        if selected_by_type[deviation_type] >= COMMUNICATION_CASE_LIMITS[deviation_type]:
            continue
        selected_by_type[deviation_type] += 1

        start = case["start"]
        base_subject = f"{case_id} - compra de {case['purchase_category']}"

        messages.append(
            {
                "message_id": f"{case_id}-M01",
                "case_id": case_id,
                "timestamp": iso(start + timedelta(hours=3)),
                "channel": "email",
                "sender_role": "solicitante",
                "recipient_role": "compras",
                "subject": base_subject,
                "body": (
                    "Solicitacao criada no ERP sintetico. Necessidade registrada "
                    f"para o departamento {case['department']}."
                ),
                "evidence_type": "contexto",
                "deviation_hint": deviation_type,
            }
        )

        if deviation_type == "sem_desvio":
            messages.append(
                {
                    "message_id": f"{case_id}-M02",
                    "case_id": case_id,
                    "timestamp": iso(start + timedelta(days=4, hours=2)),
                    "channel": "email",
                    "sender_role": "gestor",
                    "recipient_role": "compras",
                    "subject": f"{base_subject} - aprovacao formal registrada",
                    "body": (
                        "Aprovacao formal concluida no sistema. Compra pode seguir "
                        "para emissao da ordem de compra."
                    ),
                    "evidence_type": "confirmacao_formal",
                    "deviation_hint": "sem_desvio",
                }
            )
        elif deviation_type == "atraso":
            messages.append(
                {
                    "message_id": f"{case_id}-M02",
                    "case_id": case_id,
                    "timestamp": iso(start + timedelta(days=8, hours=1)),
                    "channel": "email",
                    "sender_role": "solicitante",
                    "recipient_role": "gestor",
                    "subject": f"{base_subject} - cobranca de aprovacao",
                    "body": (
                        "Pedido segue aguardando aprovacao. A area solicitante "
                        "reforca urgencia e nao encontrou justificativa formal "
                        "para a espera."
                    ),
                    "evidence_type": "cobranca",
                    "deviation_hint": "atraso",
                }
            )
            messages.append(
                {
                    "message_id": f"{case_id}-M03",
                    "case_id": case_id,
                    "timestamp": iso(start + timedelta(days=14, hours=2)),
                    "channel": "email",
                    "sender_role": "gestor",
                    "recipient_role": "compras",
                    "subject": f"{base_subject} - aprovacao tardia",
                    "body": (
                        "Aprovacao registrada apos prazo esperado. Seguir com a "
                        "ordem de compra para evitar novo atraso no recebimento."
                    ),
                    "evidence_type": "aprovacao_tardia",
                    "deviation_hint": "atraso",
                }
            )
        elif deviation_type == "aprovacao_informal":
            messages.append(
                {
                    "message_id": f"{case_id}-M02",
                    "case_id": case_id,
                    "timestamp": iso(start + timedelta(days=2, hours=-2)),
                    "channel": "chat",
                    "sender_role": "gestor",
                    "recipient_role": "compras",
                    "subject": f"{base_subject} - pode seguir",
                    "body": (
                        "Pode seguir com a ordem de compra. Registro formal sera "
                        "feito no ERP depois da reuniao."
                    ),
                    "evidence_type": "autorizacao_informal",
                    "deviation_hint": "aprovacao_informal",
                }
            )
            messages.append(
                {
                    "message_id": f"{case_id}-M03",
                    "case_id": case_id,
                    "timestamp": iso(start + timedelta(days=4, hours=2)),
                    "channel": "email",
                    "sender_role": "gestor",
                    "recipient_role": "compras",
                    "subject": f"{base_subject} - regularizacao",
                    "body": (
                        "A aprovacao formal foi registrada no ERP apos a emissao "
                        "da ordem de compra."
                    ),
                    "evidence_type": "regularizacao_formal",
                    "deviation_hint": "aprovacao_informal",
                }
            )
        elif deviation_type == "pulo_etapa":
            messages.append(
                {
                    "message_id": f"{case_id}-M02",
                    "case_id": case_id,
                    "timestamp": iso(start + timedelta(days=5)),
                    "channel": "email",
                    "sender_role": "compras",
                    "recipient_role": "gestor",
                    "subject": f"{base_subject} - registro incompleto",
                    "body": (
                        "Foi identificado que uma etapa obrigatoria nao ficou "
                        "registrada no ERP sintetico. A area informa urgencia "
                        "operacional como motivo do avanco."
                    ),
                    "evidence_type": "justificativa_operacional",
                    "deviation_hint": "pulo_etapa",
                }
            )
        elif deviation_type == "retrabalho":
            messages.append(
                {
                    "message_id": f"{case_id}-M02",
                    "case_id": case_id,
                    "timestamp": iso(start + timedelta(days=3, hours=1)),
                    "channel": "email",
                    "sender_role": "compras",
                    "recipient_role": "solicitante",
                    "subject": f"{base_subject} - correcao necessaria",
                    "body": (
                        "Documento apresentou divergencia de valor ou fornecedor. "
                        "Sera necessario repetir uma etapa antes de concluir a "
                        "ordem de compra."
                    ),
                    "evidence_type": "solicitacao_correcao",
                    "deviation_hint": "retrabalho",
                }
            )

    return messages


def write_event_log(events: list[dict[str, Any]]) -> None:
    EVENT_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with EVENT_LOG_PATH.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=EVENT_FIELDS)
        writer.writeheader()
        writer.writerows(events)


def write_communications(messages: list[dict[str, str]]) -> None:
    COMMUNICATIONS_PATH.parent.mkdir(parents=True, exist_ok=True)
    COMMUNICATIONS_PATH.write_text(
        json.dumps(messages, ensure_ascii=True, indent=2) + "\n",
        encoding="utf-8",
    )


def validate(events: list[dict[str, Any]], messages: list[dict[str, str]]) -> tuple[list[str], dict[str, Any]]:
    errors: list[str] = []
    events_by_case: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for event in events:
        events_by_case[event["case_id"]].append(event)

    case_ids_from_events = set(events_by_case)
    case_ids_from_messages = {message["case_id"] for message in messages}
    if not case_ids_from_messages <= case_ids_from_events:
        invalid = sorted(case_ids_from_messages - case_ids_from_events)
        errors.append(f"Textual evidence references unknown cases: {invalid}")

    for message in messages:
        if set(message) != COMMUNICATION_FIELDS:
            errors.append(f"Invalid communication fields in {message.get('message_id')}")

    if not 30 <= len(messages) <= 50:
        errors.append(f"Communication corpus must contain 30 to 50 messages, found {len(messages)}")

    expected_deviations = {deviation for deviation, _ in CASE_DISTRIBUTION}
    message_deviation_hints = {message["deviation_hint"] for message in messages}
    missing_message_hints = expected_deviations - message_deviation_hints
    if missing_message_hints:
        errors.append(f"Communication corpus misses deviation hints: {sorted(missing_message_hints)}")

    for case_id, case_events in events_by_case.items():
        timestamps = [datetime.strptime(event["timestamp"], "%Y-%m-%d %H:%M:%S") for event in case_events]
        if timestamps != sorted(timestamps):
            errors.append(f"Timestamps are not sorted for {case_id}")

        activities = [event["activity"] for event in case_events]
        unknown = [activity for activity in activities if activity not in STANDARD_FLOW]
        if unknown:
            errors.append(f"Unknown activities in {case_id}: {unknown}")

        deviation_type = case_events[0]["deviation_type"]
        if deviation_type == "sem_desvio" and activities != STANDARD_FLOW:
            errors.append(f"Conformant case does not match to-be flow: {case_id}")

        if deviation_type == "atraso":
            approval_lag = approval_lag_days(case_events)
            if approval_lag <= 10:
                errors.append(f"Delay case has approval lag <= 10 days: {case_id}")

        if deviation_type == "aprovacao_informal":
            order_time = first_timestamp(case_events, "ordem_compra_emitida")
            approval_time = first_timestamp(case_events, "aprovacao_gerencial")
            if order_time is None or approval_time is None or order_time >= approval_time:
                errors.append(f"Informal approval case does not invert order/approval: {case_id}")

        if deviation_type == "pulo_etapa":
            missing_steps = set(STANDARD_FLOW) - set(activities)
            if not missing_steps:
                errors.append(f"Skipped-step case has no missing step: {case_id}")

        if deviation_type == "retrabalho":
            repeated = [activity for activity, qty in Counter(activities).items() if qty > 1]
            if not repeated:
                errors.append(f"Rework case has no repeated activity: {case_id}")

    deviation_counts = Counter(event["deviation_type"] for event in events if event["event_order"] == 1)
    missing_deviations = expected_deviations - set(deviation_counts)
    if missing_deviations:
        errors.append(f"Missing deviation types: {sorted(missing_deviations)}")

    if len(events_by_case) < 500:
        errors.append(f"Event log must contain at least 500 cases, found {len(events_by_case)}")

    approval_lags = [
        approval_lag_days(case_events)
        for case_events in events_by_case.values()
        if first_timestamp(case_events, "aprovacao_gerencial") is not None
    ]
    conformant_cases = sum(
        1 for case_events in events_by_case.values() if case_events[0]["deviation_type"] == "sem_desvio"
    )
    informal_cases = deviation_counts["aprovacao_informal"]

    metrics = {
        "case_count": len(events_by_case),
        "event_count": len(events),
        "message_count": len(messages),
        "cases_with_textual_evidence": len(case_ids_from_messages),
        "deviation_counts": dict(sorted(deviation_counts.items())),
        "avg_approval_lag_days": round(sum(approval_lags) / len(approval_lags), 2),
        "conformance_rate": round(conformant_cases / len(events_by_case), 3),
        "informal_approval_rate": round(informal_cases / len(events_by_case), 3),
    }
    return errors, metrics


def first_timestamp(events: list[dict[str, Any]], activity: str) -> datetime | None:
    for event in events:
        if event["activity"] == activity:
            return datetime.strptime(event["timestamp"], "%Y-%m-%d %H:%M:%S")
    return None


def approval_lag_days(events: list[dict[str, Any]]) -> int:
    request_time = first_timestamp(events, "solicitacao_criada")
    approval_time = first_timestamp(events, "aprovacao_gerencial")
    if request_time is None or approval_time is None:
        return 0
    return (approval_time - request_time).days


def render_validation_report(errors: list[str], metrics: dict[str, Any]) -> str:
    status = "aprovado" if not errors else "reprovado"
    lines = [
        "# Validacao Dos Dados Sinteticos V0.1",
        "",
        f"Status: {status}.",
        "",
        "## Arquivos Gerados",
        "",
        f"- `{EVENT_LOG_PATH.relative_to(ROOT)}`",
        f"- `{COMMUNICATIONS_PATH.relative_to(ROOT)}`",
        "",
        "## Metricas",
        "",
        f"- Casos: {metrics['case_count']}",
        f"- Eventos: {metrics['event_count']}",
        f"- Mensagens textuais: {metrics['message_count']}",
        f"- Casos com evidencia textual: {metrics['cases_with_textual_evidence']}",
        f"- Media de dias ate aprovacao: {metrics['avg_approval_lag_days']}",
        f"- Taxa sintetica de conformidade: {metrics['conformance_rate']}",
        f"- Taxa sintetica de aprovacao informal: {metrics['informal_approval_rate']}",
        "",
        "## Distribuicao De Casos",
        "",
        "| Tipo de desvio | Casos |",
        "| --- | ---: |",
    ]

    for deviation_type, count in metrics["deviation_counts"].items():
        lines.append(f"| `{deviation_type}` | {count} |")

    lines.extend(["", "## Checagens", ""])
    if errors:
        for error in errors:
            lines.append(f"- [ ] {error}")
    else:
        lines.extend(
            [
                "- [x] Log contem pelo menos 500 casos sinteticos.",
                "- [x] Timestamps estao ordenados dentro de cada caso.",
                "- [x] Casos sem desvio seguem exatamente o fluxo to-be.",
                "- [x] Casos de atraso possuem aprovacao depois de 10 dias.",
                "- [x] Casos de aprovacao informal emitem ordem antes da aprovacao formal.",
                "- [x] Casos de pulo de etapa omitem pelo menos uma etapa obrigatoria.",
                "- [x] Casos de retrabalho repetem pelo menos uma atividade.",
                "- [x] Todos os tipos de desvio congelados estao presentes.",
                "- [x] Todas as mensagens possuem `case_id` valido.",
                "- [x] Corpus textual contem entre 30 e 50 comunicacoes.",
                "- [x] Corpus textual cobre todos os tipos de desvio congelados.",
            ]
        )

    return "\n".join(lines) + "\n"


def main() -> None:
    cases = build_case_catalog()
    events = build_events(cases)
    messages = build_communications(cases)
    errors, metrics = validate(events, messages)

    write_event_log(events)
    write_communications(messages)

    VALIDATION_REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    VALIDATION_REPORT_PATH.write_text(render_validation_report(errors, metrics), encoding="utf-8")

    if errors:
        raise SystemExit(
            "Validacao dos dados sinteticos falhou. "
            f"Veja {VALIDATION_REPORT_PATH}."
        )

    print(f"Event log gerado: {EVENT_LOG_PATH}")
    print(f"Comunicacoes geradas: {COMMUNICATIONS_PATH}")
    print(f"Relatorio de validacao: {VALIDATION_REPORT_PATH}")


if __name__ == "__main__":
    main()
