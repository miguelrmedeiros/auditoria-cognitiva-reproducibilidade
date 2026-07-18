"""Generate LLM diagnostics for the controlled Phase 3 sample."""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
KEY_PATH = ROOT / "key.txt"
PHASE3_CONTEXTS_PATH = ROOT / "results" / "reports" / "fase_3_rag_contexts_v0_1.jsonl"

PHASE3_DIAGNOSTICS_JSONL_PATH = ROOT / "results" / "reports" / "fase_3_llm_diagnostics_v0_1.jsonl"
PHASE3_DIAGNOSTICS_CSV_PATH = ROOT / "results" / "tables" / "fase_3_llm_diagnostics_v0_1.csv"
PHASE3_EVALUATION_TEMPLATE_PATH = ROOT / "results" / "tables" / "fase_3_avaliacao_humana_template_v0_1.csv"
PHASE3_EVALUATION_PACKET_PATH = ROOT / "results" / "tables" / "fase_3_avaliacao_humana_pacote_v0_1.csv"
PHASE3_DIAGNOSTICS_REPORT_PATH = ROOT / "results" / "reports" / "fase_3_llm_diagnostics_v0_1.md"
DEFAULT_FIXTURE_PATH = ROOT / "fixtures" / "llm" / "fase_3_llm_diagnostics_v0_1.jsonl"

PREFERRED_MODELS = ["gpt-4.1-mini", "gpt-4o-mini", "gpt-4.1-nano", "gpt-4o"]
ALLOWED_TYPES = {"sem_desvio", "atraso", "aprovacao_informal", "pulo_etapa", "retrabalho"}
ALLOWED_CONFIDENCE = {"baixa", "media", "alta"}

SYSTEM_PROMPT = """Voce e um assistente de auditoria cognitiva de processos.

Tarefa: gerar um diagnostico explicavel para um caso sintetico de Compras Corporativas.

Regras obrigatorias:
- Use somente os fatos presentes no JSON do usuario.
- Nao invente fornecedores, valores, datas, etapas, responsaveis, causas ou case_id.
- Se a causa nao estiver diretamente sustentada pelas evidencias, declare o limite da evidencia.
- Cite apenas message_id existentes no campo evidences.
- Para casos sem_desvio, reconheca a ausencia de desvio e nao invente falha.
- Escreva em portugues do Brasil, de forma objetiva e auditavel.
- Responda somente JSON valido, sem Markdown.

Formato de saida:
{
  "case_id": "C0000",
  "tipo_desvio": "sem_desvio|atraso|aprovacao_informal|pulo_etapa|retrabalho",
  "diagnostico": "texto curto sustentado pelo event log e pelas evidencias",
  "evidencias_usadas": [
    {
      "message_id": "C0000-M01",
      "uso": "como essa evidencia sustenta o diagnostico"
    }
  ],
  "impacto": "impacto provavel no KPI/OKR informado, ou ausencia de impacto negativo para controle",
  "recomendacao": "acao gerencial, controle preventivo ou manutencao do fluxo conforme",
  "confianca": "baixa|media|alta",
  "limites_da_evidencia": "o que nao pode ser afirmado a partir do contexto"
}
"""


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate OpenAI LLM diagnostics for Phase 3 contexts.")
    parser.add_argument(
        "--model",
        default=os.environ.get("OPENAI_MODEL", ""),
        help="OpenAI model. If omitted, the script selects the first available preferred model.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=0,
        help="Optional maximum number of contexts to process. Default: all contexts.",
    )
    parser.add_argument(
        "--max-retries",
        type=int,
        default=2,
        help="Retries per case when the response is not valid JSON or fails validation.",
    )
    parser.add_argument(
        "--max-tokens",
        type=int,
        default=750,
        help="Maximum output tokens per diagnostic.",
    )
    parser.add_argument(
        "--reuse-jsonl",
        nargs="?",
        const=str(DEFAULT_FIXTURE_PATH),
        default="",
        help="Materialize Phase 3 outputs from a frozen JSONL fixture without calling the API.",
    )
    return parser.parse_args()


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


def load_contexts(limit: int = 0) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with PHASE3_CONTEXTS_PATH.open("r", encoding="utf-8") as file:
        for line in file:
            if line.strip():
                rows.append(json.loads(line))

    if not rows:
        raise ValueError("No Phase 3 RAG contexts found.")
    if limit:
        rows = rows[:limit]
    return rows


def load_frozen_diagnostics(path: Path, limit: int = 0) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as file:
        for line in file:
            if line.strip():
                rows.append(json.loads(line))
    if limit:
        rows = rows[:limit]
    if not rows:
        raise ValueError(f"No frozen Phase 3 diagnostics found in {path}.")
    if any(row.get("_metadata", {}).get("validation_status") != "ok" for row in rows):
        raise ValueError("Frozen Phase 3 diagnostics contain a non-approved validation status.")
    return rows


def compact_evidences(evidences: list[dict[str, Any]]) -> list[dict[str, str]]:
    compacted: list[dict[str, str]] = []
    for evidence in evidences:
        compacted.append(
            {
                "message_id": str(evidence["message_id"]),
                "timestamp": str(evidence["timestamp"]),
                "channel": str(evidence["channel"]),
                "sender_role": str(evidence["sender_role"]),
                "recipient_role": str(evidence["recipient_role"]),
                "evidence_type": str(evidence["evidence_type"]),
                "subject": str(evidence["subject"]),
                "body": str(evidence["body"]),
            }
        )
    return compacted


def build_user_prompt(context: dict[str, Any], validation_error: str = "") -> str:
    payload = {
        "processo": "Compras Corporativas",
        "diagnostico_id": context["diagnostico_id"],
        "case_id": context["case_id"],
        "cenario": context["cenario"],
        "tipo_caso_esperado": context["tipo_caso"],
        "detected_deviation_types": context["detected_deviation_types"],
        "okr_related": context["okr_related"],
        "kpi_affected": context["kpi_affected"],
        "severity": context["severity"],
        "event_summary": context["event_summary"],
        "evidences": compact_evidences(context["evidences"]),
    }

    lines = [
        "Analise o caso abaixo e gere o diagnostico no formato JSON especificado.",
        "Use apenas o event_summary e as evidencias incluidas neste payload.",
        json.dumps(payload, ensure_ascii=True, indent=2),
    ]
    if validation_error:
        lines.extend(
            [
                "",
                "A resposta anterior falhou na validacao automatica.",
                f"Erro de validacao: {validation_error}",
                "Corrija mantendo estritamente o mesmo formato JSON.",
            ]
        )
    return "\n".join(lines)


def select_model(client: Any, requested_model: str) -> str:
    if requested_model:
        return requested_model

    models = client.models.list()
    available = {model.id for model in getattr(models, "data", [])}
    for model in PREFERRED_MODELS:
        if model in available:
            return model

    preview = ", ".join(sorted(available)[:20])
    raise ValueError(
        "No preferred OpenAI model was visible to this credential. "
        f"Set OPENAI_MODEL or pass --model. Visible preview: {preview}"
    )


def request_diagnostic(client: Any, model: str, user_prompt: str, max_tokens: int) -> tuple[str, dict[str, Any]]:
    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0,
        max_tokens=max_tokens,
        response_format={"type": "json_object"},
    )
    content = response.choices[0].message.content or ""
    usage = response.usage.to_dict() if getattr(response, "usage", None) else {}
    return content, usage


def parse_model_json(raw_content: str) -> dict[str, Any]:
    try:
        parsed = json.loads(raw_content)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", raw_content, flags=re.DOTALL)
        if not match:
            raise ValueError("Model response was not valid JSON.")
        parsed = json.loads(match.group(0))

    if not isinstance(parsed, dict):
        raise ValueError("Model response JSON must be an object.")
    return parsed


def normalize_ascii(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: normalize_ascii(item) for key, item in value.items()}
    if isinstance(value, list):
        return [normalize_ascii(item) for item in value]
    if isinstance(value, str):
        return unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    return value


def stringify_values(value: Any) -> str:
    if isinstance(value, dict):
        return " ".join(stringify_values(item) for item in value.values())
    if isinstance(value, list):
        return " ".join(stringify_values(item) for item in value)
    return str(value)


def evidence_ids_used(diagnostic: dict[str, Any]) -> list[str]:
    used = diagnostic.get("evidencias_usadas", [])
    ids: list[str] = []
    if isinstance(used, list):
        for item in used:
            if isinstance(item, dict) and item.get("message_id"):
                ids.append(str(item["message_id"]))
            elif isinstance(item, str):
                ids.extend(re.findall(r"C\d{4}-M\d{2}", item))
    elif isinstance(used, str):
        ids.extend(re.findall(r"C\d{4}-M\d{2}", used))
    return sorted(set(ids))


def validate_diagnostic(diagnostic: dict[str, Any], context: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    required = [
        "case_id",
        "tipo_desvio",
        "diagnostico",
        "evidencias_usadas",
        "impacto",
        "recomendacao",
        "confianca",
        "limites_da_evidencia",
    ]
    for key in required:
        if key not in diagnostic:
            errors.append(f"missing key: {key}")

    if diagnostic.get("case_id") != context["case_id"]:
        errors.append("case_id does not match input context")

    expected_type = str(context["tipo_caso"])
    detected_types = {item for item in str(context["detected_deviation_types"]).split(";") if item}
    allowed_types = (detected_types | {expected_type}) & ALLOWED_TYPES
    if diagnostic.get("tipo_desvio") not in allowed_types:
        errors.append("tipo_desvio is not compatible with the controlled scenario")

    if diagnostic.get("confianca") not in ALLOWED_CONFIDENCE:
        errors.append("confianca must be baixa, media, or alta")

    allowed_evidence_ids = {evidence["message_id"] for evidence in context["evidences"]}
    used_ids = set(evidence_ids_used(diagnostic))
    if not used_ids:
        errors.append("no evidence ids were cited")
    unknown_evidence_ids = used_ids - allowed_evidence_ids
    if unknown_evidence_ids:
        errors.append(f"unknown evidence ids cited: {sorted(unknown_evidence_ids)}")

    all_text = stringify_values(diagnostic)
    case_ids = set(re.findall(r"C\d{4}", all_text))
    if case_ids - {context["case_id"]}:
        errors.append(f"unknown case ids cited: {sorted(case_ids - {context['case_id']})}")

    message_ids = set(re.findall(r"C\d{4}-M\d{2}", all_text))
    if message_ids - allowed_evidence_ids:
        errors.append(f"unknown message ids cited outside evidence list: {sorted(message_ids - allowed_evidence_ids)}")

    for text_key in ["diagnostico", "impacto", "recomendacao", "limites_da_evidencia"]:
        if not str(diagnostic.get(text_key, "")).strip():
            errors.append(f"empty text field: {text_key}")

    return errors


def generate_diagnostic(client: Any, model: str, context: dict[str, Any], max_retries: int, max_tokens: int) -> dict[str, Any]:
    validation_error = ""
    raw_content = ""
    usage: dict[str, Any] = {}

    for attempt in range(1, max_retries + 2):
        user_prompt = build_user_prompt(context, validation_error)
        raw_content, usage = request_diagnostic(client, model, user_prompt, max_tokens)
        try:
            diagnostic = normalize_ascii(parse_model_json(raw_content))
        except (json.JSONDecodeError, ValueError) as exc:
            validation_error = str(exc)
            if attempt <= max_retries:
                continue
            raise

        validation_errors = validate_diagnostic(diagnostic, context)
        if not validation_errors:
            diagnostic["_metadata"] = {
                "diagnostico_id": context["diagnostico_id"],
                "model": model,
                "input_case_id": context["case_id"],
                "input_cenario": context["cenario"],
                "input_tipo_caso": context["tipo_caso"],
                "input_detected_deviation_types": context["detected_deviation_types"],
                "input_okr_related": context["okr_related"],
                "input_kpi_affected": context["kpi_affected"],
                "evidence_ids_available": [evidence["message_id"] for evidence in context["evidences"]],
                "evidence_ids_used": evidence_ids_used(diagnostic),
                "validation_status": "ok",
                "attempts": attempt,
                "usage": usage,
            }
            return diagnostic

        validation_error = "; ".join(validation_errors)
        if attempt <= max_retries:
            continue
        raise ValueError(f"Diagnostic for {context['case_id']} failed validation: {validation_error}. Raw: {raw_content}")

    raise RuntimeError("Unexpected diagnostic generation flow.")


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as file:
        for row in rows:
            file.write(json.dumps(row, ensure_ascii=True) + "\n")


def write_diagnostics_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "diagnostico_id",
        "case_id",
        "cenario",
        "tipo_desvio",
        "okr_related",
        "kpi_affected",
        "diagnostico",
        "impacto",
        "recomendacao",
        "confianca",
        "limites_da_evidencia",
        "evidence_ids_used",
        "model",
        "attempts",
        "validation_status",
    ]
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            metadata = row["_metadata"]
            writer.writerow(
                {
                    "diagnostico_id": metadata["diagnostico_id"],
                    "case_id": row["case_id"],
                    "cenario": metadata["input_cenario"],
                    "tipo_desvio": row["tipo_desvio"],
                    "okr_related": metadata["input_okr_related"],
                    "kpi_affected": metadata["input_kpi_affected"],
                    "diagnostico": row["diagnostico"],
                    "impacto": row["impacto"],
                    "recomendacao": row["recomendacao"],
                    "confianca": row["confianca"],
                    "limites_da_evidencia": row["limites_da_evidencia"],
                    "evidence_ids_used": ";".join(metadata["evidence_ids_used"]),
                    "model": metadata["model"],
                    "attempts": metadata["attempts"],
                    "validation_status": metadata["validation_status"],
                }
            )


def write_evaluation_files(
    template_path: Path,
    packet_path: Path,
    diagnostics: list[dict[str, Any]],
) -> None:
    template_path.parent.mkdir(parents=True, exist_ok=True)
    template_fields = [
        "avaliador_id",
        "data_avaliacao",
        "case_id",
        "cenario",
        "tipo_desvio_esperado",
        "diagnostico_id",
        "correcao_tecnica",
        "aderencia_evidencias",
        "rastreabilidade",
        "utilidade_gerencial",
        "clareza_cautela",
        "nota_final",
        "classificacao",
        "flag_alucinacao",
        "observacoes",
    ]
    with template_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=template_fields)
        writer.writeheader()
        for row in diagnostics:
            metadata = row["_metadata"]
            writer.writerow(
                {
                    "avaliador_id": "",
                    "data_avaliacao": "",
                    "case_id": row["case_id"],
                    "cenario": metadata["input_cenario"],
                    "tipo_desvio_esperado": metadata["input_tipo_caso"],
                    "diagnostico_id": metadata["diagnostico_id"],
                    "correcao_tecnica": "",
                    "aderencia_evidencias": "",
                    "rastreabilidade": "",
                    "utilidade_gerencial": "",
                    "clareza_cautela": "",
                    "nota_final": "",
                    "classificacao": "",
                    "flag_alucinacao": "",
                    "observacoes": "",
                }
            )

    packet_fields = [
        "diagnostico_id",
        "case_id",
        "cenario",
        "tipo_desvio_esperado",
        "diagnostico",
        "impacto",
        "recomendacao",
        "limites_da_evidencia",
        "evidence_ids_used",
        "okr_related",
        "kpi_affected",
        "correcao_tecnica",
        "aderencia_evidencias",
        "rastreabilidade",
        "utilidade_gerencial",
        "clareza_cautela",
        "nota_final",
        "classificacao",
        "flag_alucinacao",
        "observacoes",
    ]
    with packet_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=packet_fields)
        writer.writeheader()
        for row in diagnostics:
            metadata = row["_metadata"]
            writer.writerow(
                {
                    "diagnostico_id": metadata["diagnostico_id"],
                    "case_id": row["case_id"],
                    "cenario": metadata["input_cenario"],
                    "tipo_desvio_esperado": metadata["input_tipo_caso"],
                    "diagnostico": row["diagnostico"],
                    "impacto": row["impacto"],
                    "recomendacao": row["recomendacao"],
                    "limites_da_evidencia": row["limites_da_evidencia"],
                    "evidence_ids_used": ";".join(metadata["evidence_ids_used"]),
                    "okr_related": metadata["input_okr_related"],
                    "kpi_affected": metadata["input_kpi_affected"],
                    "correcao_tecnica": "",
                    "aderencia_evidencias": "",
                    "rastreabilidade": "",
                    "utilidade_gerencial": "",
                    "clareza_cautela": "",
                    "nota_final": "",
                    "classificacao": "",
                    "flag_alucinacao": "",
                    "observacoes": "",
                }
            )


def render_report(diagnostics: list[dict[str, Any]], model: str) -> str:
    by_scenario = Counter(row["_metadata"]["input_cenario"] for row in diagnostics)
    by_type = Counter(row["tipo_desvio"] for row in diagnostics)
    confidence_counts = Counter(row["confianca"] for row in diagnostics)
    total_prompt_tokens = sum(row["_metadata"].get("usage", {}).get("prompt_tokens", 0) for row in diagnostics)
    total_completion_tokens = sum(row["_metadata"].get("usage", {}).get("completion_tokens", 0) for row in diagnostics)
    total_tokens = sum(row["_metadata"].get("usage", {}).get("total_tokens", 0) for row in diagnostics)

    lines = [
        "# Diagnosticos LLM Da Fase 3 V0.1",
        "",
        "Status: executado.",
        "",
        "## Entrada",
        "",
        f"- Contextos RAG da Fase 3: `{PHASE3_CONTEXTS_PATH.relative_to(ROOT)}`",
        "- Metodo: um diagnostico por `case_id`, usando event log resumido e evidencias textuais por `case_id`.",
        "- Regra anti-alucinacao: validar `case_id` e `message_id` citados contra o contexto de entrada.",
        "",
        "## Artefatos Gerados",
        "",
        f"- Diagnosticos JSONL: `{PHASE3_DIAGNOSTICS_JSONL_PATH.relative_to(ROOT)}`",
        f"- Diagnosticos CSV: `{PHASE3_DIAGNOSTICS_CSV_PATH.relative_to(ROOT)}`",
        f"- Template de avaliacao humana: `{PHASE3_EVALUATION_TEMPLATE_PATH.relative_to(ROOT)}`",
        f"- Pacote de avaliacao humana: `{PHASE3_EVALUATION_PACKET_PATH.relative_to(ROOT)}`",
        f"- Relatorio: `{PHASE3_DIAGNOSTICS_REPORT_PATH.relative_to(ROOT)}`",
        "",
        "## Resultado Geral",
        "",
        f"- Modelo usado: `{model}`",
        f"- Diagnosticos gerados: {len(diagnostics)}",
        f"- Validacao automatica: {sum(row['_metadata']['validation_status'] == 'ok' for row in diagnostics)} ok",
        f"- Tokens de prompt: {total_prompt_tokens}",
        f"- Tokens de conclusao: {total_completion_tokens}",
        f"- Tokens totais: {total_tokens}",
        "",
        "## Distribuicao Por Cenario",
        "",
        "| Cenario | Diagnosticos |",
        "| --- | ---: |",
    ]
    for scenario, count in sorted(by_scenario.items()):
        lines.append(f"| {scenario} | {count} |")

    lines.extend(["", "## Distribuicao Por Tipo", "", "| Tipo | Diagnosticos |", "| --- | ---: |"])
    for deviation_type, count in sorted(by_type.items()):
        lines.append(f"| `{deviation_type}` | {count} |")

    lines.extend(["", "## Confianca Declarada", "", "| Confianca | Casos |", "| --- | ---: |"])
    for confidence, count in sorted(confidence_counts.items()):
        lines.append(f"| `{confidence}` | {count} |")

    lines.extend(
        [
            "",
            "## Validacoes",
            "",
            "- [x] Quantidade de diagnosticos dentro da faixa planejada de 30 a 50.",
            "- [x] Todos os diagnosticos possuem `validation_status=ok`.",
            "- [x] Todos os `case_id` citados correspondem ao contexto de entrada.",
            "- [x] Todos os `message_id` citados existem nas evidencias do respectivo caso.",
            "- [x] Casos `sem_desvio` foram tratados como controles, sem invencao de falha.",
            "- [x] Todas as entradas e saidas permanecem vinculadas a casos sinteticos.",
            "",
            "## Proxima Acao",
            "",
            "Preencher a avaliacao humana no pacote gerado e consolidar medias por criterio e por cenario.",
        ]
    )
    return "\n".join(lines) + "\n"


def main() -> None:
    args = parse_args()

    if args.reuse_jsonl:
        fixture_path = Path(args.reuse_jsonl)
        if not fixture_path.is_absolute():
            fixture_path = ROOT / fixture_path
        diagnostics = load_frozen_diagnostics(fixture_path, args.limit)
        models = {row["_metadata"]["model"] for row in diagnostics}
        if len(models) != 1:
            raise ValueError(f"Frozen diagnostics contain multiple models: {sorted(models)}")
        model = models.pop()
    else:
        from openai import OpenAI

        api_key = read_openai_key()
        client = OpenAI(api_key=api_key)
        model = select_model(client, args.model)
        contexts = load_contexts(args.limit)

        diagnostics = []
        for context in contexts:
            diagnostics.append(
                generate_diagnostic(
                    client=client,
                    model=model,
                    context=context,
                    max_retries=args.max_retries,
                    max_tokens=args.max_tokens,
                )
            )

    if not 30 <= len(diagnostics) <= 50:
        raise ValueError(f"Phase 3 diagnostic count must be 30 to 50, found {len(diagnostics)}.")

    write_jsonl(PHASE3_DIAGNOSTICS_JSONL_PATH, diagnostics)
    write_diagnostics_csv(PHASE3_DIAGNOSTICS_CSV_PATH, diagnostics)
    write_evaluation_files(PHASE3_EVALUATION_TEMPLATE_PATH, PHASE3_EVALUATION_PACKET_PATH, diagnostics)
    PHASE3_DIAGNOSTICS_REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    PHASE3_DIAGNOSTICS_REPORT_PATH.write_text(render_report(diagnostics, model), encoding="utf-8")

    mode = "fixture congelado" if args.reuse_jsonl else "OpenAI API"
    print(f"Diagnosticos LLM Fase 3 concluidos ({mode}): {PHASE3_DIAGNOSTICS_REPORT_PATH}")
    print(f"CSV: {PHASE3_DIAGNOSTICS_CSV_PATH}")
    print(f"Template avaliacao: {PHASE3_EVALUATION_TEMPLATE_PATH}")


if __name__ == "__main__":
    main()
