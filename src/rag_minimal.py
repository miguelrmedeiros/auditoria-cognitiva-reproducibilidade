"""Build the minimal case_id-based RAG context for deviating purchasing cases.

The MVP retrieval strategy is intentionally deterministic: communications are
retrieved only by exact case_id. The OpenAI API key is loaded from key.txt only
to validate that the next LLM-backed step can run; the key is never printed or
written to any artifact.
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
KEY_PATH = ROOT / "key.txt"
DEVIATIONS_PATH = ROOT / "results" / "tables" / "deviations_consolidated_v0_1.csv"
COMMUNICATIONS_PATH = ROOT / "data" / "synthetic" / "comunicacoes_v0_1.json"

RAG_CONTEXTS_CSV_PATH = ROOT / "results" / "tables" / "rag_contexts_v0_1.csv"
RAG_EVIDENCE_LINKS_PATH = ROOT / "results" / "tables" / "rag_evidence_links_v0_1.csv"
RAG_CONTEXTS_JSONL_PATH = ROOT / "results" / "reports" / "rag_contexts_v0_1.jsonl"
RAG_REPORT_PATH = ROOT / "results" / "reports" / "rag_minimal_v0_1.md"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build minimal RAG contexts by case_id.")
    parser.add_argument(
        "--check-openai",
        action="store_true",
        help="Load key.txt and validate the OpenAI client without printing the key.",
    )
    return parser.parse_args()


def load_deviations() -> pd.DataFrame:
    deviations = pd.read_csv(DEVIATIONS_PATH)
    if deviations.empty:
        raise ValueError("No deviations found for retrieval.")
    return deviations.sort_values(["case_id", "detected_deviation_type"]).reset_index(drop=True)


def load_communications() -> list[dict[str, Any]]:
    messages = json.loads(COMMUNICATIONS_PATH.read_text(encoding="utf-8"))
    if not isinstance(messages, list):
        raise ValueError("Communications file must contain a list of messages.")
    return messages


def group_messages_by_case(messages: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for message in messages:
        grouped[message["case_id"]].append(message)

    for case_messages in grouped.values():
        case_messages.sort(key=lambda item: (item["timestamp"], item["message_id"]))

    return grouped


def compact_message(message: dict[str, Any]) -> str:
    return (
        f"[{message['message_id']} | {message['timestamp']} | {message['channel']} | "
        f"{message['sender_role']} -> {message['recipient_role']} | {message['evidence_type']}] "
        f"{message['subject']}: {message['body']}"
    )


def build_prompt_context(deviation: dict[str, Any], messages: list[dict[str, Any]]) -> str:
    evidence_lines = [compact_message(message) for message in messages]
    return "\n".join(
        [
            "Processo: Compras Corporativas.",
            f"Case ID: {deviation['case_id']}.",
            f"Desvio detectado: {deviation['detected_deviation_type']}.",
            f"OKR relacionado: {deviation['okr_related']}.",
            f"KPI afetado: {deviation['kpi_affected']}.",
            f"Severidade sintetica: {deviation['severity']}.",
            "Evidencias textuais recuperadas por case_id:",
            *evidence_lines,
            "Instrucao para etapa LLM: usar apenas as evidencias acima e nao inventar fatos.",
        ]
    )


def build_rag_contexts(
    deviations: pd.DataFrame,
    messages_by_case: dict[str, list[dict[str, Any]]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    context_rows: list[dict[str, Any]] = []
    evidence_link_rows: list[dict[str, Any]] = []
    jsonl_rows: list[dict[str, Any]] = []

    for case_id, case_deviations in deviations.groupby("case_id", sort=True):
        deviation = case_deviations.iloc[0].to_dict()
        detected_types = ";".join(case_deviations["detected_deviation_type"].tolist())
        messages = messages_by_case.get(case_id, [])
        evidence_ids = [message["message_id"] for message in messages]
        evidence_text = "\n".join(compact_message(message) for message in messages)
        retrieval_status = "evidence_found" if messages else "no_textual_evidence"

        context_row = {
            "case_id": case_id,
            "expected_deviation_type": deviation["expected_deviation_type"],
            "detected_deviation_types": detected_types,
            "okr_related": deviation["okr_related"],
            "kpi_affected": deviation["kpi_affected"],
            "severity": deviation["severity"],
            "retrieval_status": retrieval_status,
            "evidence_count": len(messages),
            "evidence_ids": ";".join(evidence_ids),
            "prompt_context": build_prompt_context(deviation, messages) if messages else "",
            "evidence_text": evidence_text,
        }
        context_rows.append(context_row)

        for message in messages:
            evidence_link_rows.append(
                {
                    "case_id": case_id,
                    "detected_deviation_types": detected_types,
                    "message_id": message["message_id"],
                    "message_case_id": message["case_id"],
                    "timestamp": message["timestamp"],
                    "channel": message["channel"],
                    "sender_role": message["sender_role"],
                    "recipient_role": message["recipient_role"],
                    "evidence_type": message["evidence_type"],
                    "deviation_hint": message["deviation_hint"],
                    "subject": message["subject"],
                    "body": message["body"],
                }
            )

        if messages:
            jsonl_rows.append(
                {
                    "case_id": case_id,
                    "detected_deviation_types": detected_types,
                    "okr_related": deviation["okr_related"],
                    "kpi_affected": deviation["kpi_affected"],
                    "evidences": messages,
                    "prompt_context": context_row["prompt_context"],
                }
            )

    return context_rows, evidence_link_rows, jsonl_rows


def validate_rag_outputs(
    deviations: pd.DataFrame,
    context_rows: list[dict[str, Any]],
    evidence_link_rows: list[dict[str, Any]],
) -> None:
    deviation_case_ids = set(deviations["case_id"])
    context_case_ids = {row["case_id"] for row in context_rows}
    if deviation_case_ids != context_case_ids:
        missing = sorted(deviation_case_ids - context_case_ids)
        extra = sorted(context_case_ids - deviation_case_ids)
        raise ValueError(f"Context case mismatch. Missing={missing}; extra={extra}")

    mixed = [
        row
        for row in evidence_link_rows
        if row["case_id"] != row["message_case_id"]
    ]
    if mixed:
        preview = ", ".join(row["case_id"] for row in mixed[:5])
        raise ValueError(f"Evidence from another case was linked. First cases: {preview}")

    duplicate_links = Counter((row["case_id"], row["message_id"]) for row in evidence_link_rows)
    duplicated = [key for key, count in duplicate_links.items() if count > 1]
    if duplicated:
        raise ValueError(f"Duplicate evidence links detected: {duplicated[:5]}")


def read_openai_key() -> str:
    if not KEY_PATH.exists():
        raise FileNotFoundError("key.txt was not found.")

    lines = [
        line.strip()
        for line in KEY_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    if not lines:
        raise ValueError("key.txt is empty.")

    for line in lines:
        if line.startswith("OPENAI_API_KEY="):
            key = line.split("=", 1)[1].strip().strip("\"'")
            break
    else:
        key = lines[0].strip().strip("\"'")

    if len(key) < 20:
        raise ValueError("OpenAI key in key.txt looks too short.")
    return key


def check_openai_key() -> dict[str, Any]:
    from openai import OpenAI
    import openai

    api_key = read_openai_key()
    client = OpenAI(api_key=api_key)
    models = client.models.list()
    model_count = len(getattr(models, "data", []) or [])
    return {
        "status": "ok",
        "sdk_version": getattr(openai, "__version__", "unknown"),
        "key_source": "key.txt",
        "models_seen": model_count,
    }


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return

    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as file:
        for row in rows:
            file.write(json.dumps(row, ensure_ascii=True) + "\n")


def render_report(
    context_rows: list[dict[str, Any]],
    evidence_link_rows: list[dict[str, Any]],
    messages: list[dict[str, Any]],
    openai_status: dict[str, Any],
) -> str:
    total_contexts = len(context_rows)
    contexts_with_evidence = sum(row["retrieval_status"] == "evidence_found" for row in context_rows)
    contexts_without_evidence = total_contexts - contexts_with_evidence
    total_links = len(evidence_link_rows)
    message_case_count = len({message["case_id"] for message in messages})

    by_deviation = Counter(
        row["expected_deviation_type"]
        for row in context_rows
        if row["retrieval_status"] == "evidence_found"
    )

    lines = [
        "# RAG Minimo Por Case ID V0.1",
        "",
        "Status: executado.",
        "",
        "## Entrada",
        "",
        f"- Desvios consolidados: `{DEVIATIONS_PATH.relative_to(ROOT)}`",
        f"- Comunicacoes textuais: `{COMMUNICATIONS_PATH.relative_to(ROOT)}`",
        "- Metodo de recuperacao: igualdade exata por `case_id`.",
        "- Chave OpenAI: carregada de `key.txt` apenas para validacao de cliente; segredo nao foi gravado.",
        "",
        "## Artefatos Gerados",
        "",
        f"- Contextos RAG: `{RAG_CONTEXTS_CSV_PATH.relative_to(ROOT)}`",
        f"- Links evidencia-caso: `{RAG_EVIDENCE_LINKS_PATH.relative_to(ROOT)}`",
        f"- Contextos JSONL para proxima etapa: `{RAG_CONTEXTS_JSONL_PATH.relative_to(ROOT)}`",
        "",
        "## Resultado Geral",
        "",
        f"- Casos desviantes analisados: {total_contexts}",
        f"- Casos desviantes com evidencia textual: {contexts_with_evidence}",
        f"- Casos desviantes sem evidencia textual na v0.1: {contexts_without_evidence}",
        f"- Links evidencia-caso gerados: {total_links}",
        f"- Casos totais com comunicacoes no corpus: {message_case_count}",
        f"- Validacao de isolamento por `case_id`: aprovada",
        "",
        "## Validacao OpenAI",
        "",
        f"- Status: {openai_status['status']}",
        f"- SDK: `{openai_status.get('sdk_version', 'nao_verificado')}`",
        f"- Fonte da chave: `{openai_status.get('key_source', 'nao_usada')}`",
        f"- Modelos visiveis pela credencial: {openai_status.get('models_seen', 'nao_verificado')}",
        "",
        "## Cobertura Textual Dos Casos Desviantes",
        "",
        "| Tipo de desvio esperado | Casos com evidencia |",
        "| --- | ---: |",
    ]

    for deviation_type, count in sorted(by_deviation.items()):
        lines.append(f"| `{deviation_type}` | {count} |")

    lines.extend(
        [
            "",
            "## Leitura Inicial",
            "",
            "O RAG minimo esta funcionando como recuperacao controlada por `case_id`. "
            "Ele nao usa busca semantica nesta versao, porque o MVP definiu o identificador do caso como vinculo obrigatorio entre log estruturado e comunicacoes textuais.",
            "",
            "A cobertura textual e parcial de proposito: o corpus v0.1 contem comunicacoes para uma amostra de casos, suficiente para validar isolamento e preparar a proxima etapa de diagnostico por LLM. "
            "Os casos sem evidencia textual permanecem marcados como `no_textual_evidence`, evitando que a etapa LLM invente contexto.",
        ]
    )

    return "\n".join(lines) + "\n"


def main() -> None:
    args = parse_args()
    deviations = load_deviations()
    messages = load_communications()
    messages_by_case = group_messages_by_case(messages)
    context_rows, evidence_link_rows, jsonl_rows = build_rag_contexts(deviations, messages_by_case)
    validate_rag_outputs(deviations, context_rows, evidence_link_rows)

    if args.check_openai:
        openai_status = check_openai_key()
    else:
        openai_status = {"status": "skipped", "sdk_version": "nao_verificado", "key_source": "nao_usada"}

    write_csv(RAG_CONTEXTS_CSV_PATH, context_rows)
    write_csv(RAG_EVIDENCE_LINKS_PATH, evidence_link_rows)
    write_jsonl(RAG_CONTEXTS_JSONL_PATH, jsonl_rows)

    RAG_REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    RAG_REPORT_PATH.write_text(
        render_report(context_rows, evidence_link_rows, messages, openai_status),
        encoding="utf-8",
    )

    print(f"RAG minimo concluido: {RAG_REPORT_PATH}")
    print(f"Contextos: {RAG_CONTEXTS_CSV_PATH}")
    print(f"JSONL: {RAG_CONTEXTS_JSONL_PATH}")


if __name__ == "__main__":
    main()
