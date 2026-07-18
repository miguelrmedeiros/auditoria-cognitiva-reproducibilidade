"""Generate LLM diagnostics from controlled RAG contexts.

The script sends only case_id-scoped synthetic evidence to the model and
validates the returned JSON before writing reproducible artifacts. It expects
the OpenAI API key in key.txt, without printing or storing the secret.
"""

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
RAG_CONTEXTS_PATH = ROOT / "results" / "reports" / "rag_contexts_v0_1.jsonl"

LLM_DIAGNOSTICS_JSONL_PATH = ROOT / "results" / "reports" / "llm_diagnostics_v0_1.jsonl"
LLM_DIAGNOSTICS_CSV_PATH = ROOT / "results" / "tables" / "llm_diagnostics_v0_1.csv"
LLM_DIAGNOSTICS_REPORT_PATH = ROOT / "results" / "reports" / "llm_diagnostics_v0_1.md"
DEFAULT_FIXTURE_PATH = ROOT / "fixtures" / "llm" / "llm_diagnostics_v0_1.jsonl"

PREFERRED_MODELS = ["gpt-4.1-mini", "gpt-4o-mini", "gpt-4.1-nano", "gpt-4o"]
ALLOWED_CONFIDENCE = {"baixa", "media", "alta"}

SYSTEM_PROMPT = """Voce e um assistente de auditoria cognitiva de processos.

Tarefa: gerar um diagnostico explicavel para um caso sintetico de Compras Corporativas.

Regras obrigatorias:
- Use somente os fatos presentes no JSON do usuario.
- Nao invente fornecedores, valores, datas, etapas, responsaveis, causas ou case_id.
- Se a causa nao estiver diretamente sustentada pelas evidencias, declare o limite da evidencia.
- Cite apenas message_id existentes no campo evidences.
- Escreva em portugues do Brasil, de forma objetiva e auditavel.
- Responda somente JSON valido, sem Markdown.

Formato de saida:
{
  "case_id": "C0000",
  "tipo_desvio": "atraso|aprovacao_informal|pulo_etapa|retrabalho",
  "diagnostico": "texto curto sustentado pelas evidencias",
  "evidencias_usadas": [
    {
      "message_id": "C0000-M01",
      "uso": "como essa evidencia sustenta o diagnostico"
    }
  ],
  "impacto": "impacto provavel no KPI/OKR informado",
  "recomendacao": "acao gerencial ou controle preventivo",
  "confianca": "baixa|media|alta",
  "limites_da_evidencia": "o que nao pode ser afirmado a partir do contexto"
}
"""


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate OpenAI LLM diagnostics for RAG contexts.")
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
        default=700,
        help="Maximum output tokens per diagnostic.",
    )
    parser.add_argument(
        "--reuse-jsonl",
        nargs="?",
        const=str(DEFAULT_FIXTURE_PATH),
        default="",
        help="Materialize outputs from a frozen JSONL fixture without calling the API.",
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


def load_rag_contexts(limit: int = 0) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with RAG_CONTEXTS_PATH.open("r", encoding="utf-8") as file:
        for line in file:
            if line.strip():
                rows.append(json.loads(line))

    if not rows:
        raise ValueError("No RAG contexts found for LLM diagnostics.")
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
        raise ValueError(f"No frozen diagnostics found in {path}.")
    if any(row.get("_metadata", {}).get("validation_status") != "ok" for row in rows):
        raise ValueError("Frozen diagnostics contain a non-approved validation status.")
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
        "case_id": context["case_id"],
        "detected_deviation_types": context["detected_deviation_types"],
        "okr_related": context["okr_related"],
        "kpi_affected": context["kpi_affected"],
        "evidences": compact_evidences(context["evidences"]),
    }

    lines = [
        "Analise o caso abaixo e gere o diagnostico no formato JSON especificado.",
        "Use apenas as evidencias incluidas neste payload.",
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

    allowed_deviations = set(str(context["detected_deviation_types"]).split(";"))
    if diagnostic.get("tipo_desvio") not in allowed_deviations:
        errors.append("tipo_desvio is not one of the detected deviations")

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
                "model": model,
                "input_case_id": context["case_id"],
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


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return

    fieldnames = [
        "case_id",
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
                    "case_id": row["case_id"],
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


def render_report(diagnostics: list[dict[str, Any]], model: str) -> str:
    by_deviation = Counter(row["tipo_desvio"] for row in diagnostics)
    confidence_counts = Counter(row["confianca"] for row in diagnostics)
    total_prompt_tokens = sum(row["_metadata"].get("usage", {}).get("prompt_tokens", 0) for row in diagnostics)
    total_completion_tokens = sum(row["_metadata"].get("usage", {}).get("completion_tokens", 0) for row in diagnostics)
    total_tokens = sum(row["_metadata"].get("usage", {}).get("total_tokens", 0) for row in diagnostics)

    lines = [
        "# Diagnosticos LLM V0.1",
        "",
        "Status: executado.",
        "",
        "## Entrada",
        "",
        f"- Contextos RAG: `{RAG_CONTEXTS_PATH.relative_to(ROOT)}`",
        "- Metodo: um diagnostico por `case_id`, usando somente evidencias textuais recuperadas.",
        "- Regra anti-alucinacao: validar `case_id` e `message_id` citados contra o contexto de entrada.",
        "",
        "## Artefatos Gerados",
        "",
        f"- Diagnosticos JSONL: `{LLM_DIAGNOSTICS_JSONL_PATH.relative_to(ROOT)}`",
        f"- Diagnosticos CSV: `{LLM_DIAGNOSTICS_CSV_PATH.relative_to(ROOT)}`",
        f"- Relatorio: `{LLM_DIAGNOSTICS_REPORT_PATH.relative_to(ROOT)}`",
        "",
        "## Resultado Geral",
        "",
        f"- Modelo usado: `{model}`",
        f"- Casos diagnosticados: {len(diagnostics)}",
        f"- Validacao automatica: {sum(row['_metadata']['validation_status'] == 'ok' for row in diagnostics)} ok",
        f"- Tokens de prompt: {total_prompt_tokens}",
        f"- Tokens de conclusao: {total_completion_tokens}",
        f"- Tokens totais: {total_tokens}",
        "",
        "## Diagnosticos Por Tipo De Desvio",
        "",
        "| Tipo de desvio | Casos |",
        "| --- | ---: |",
    ]
    for deviation_type, count in sorted(by_deviation.items()):
        lines.append(f"| `{deviation_type}` | {count} |")

    lines.extend(
        [
            "",
            "## Confianca Declarada",
            "",
            "| Confianca | Casos |",
            "| --- | ---: |",
        ]
    )
    for confidence, count in sorted(confidence_counts.items()):
        lines.append(f"| `{confidence}` | {count} |")

    lines.extend(
        [
            "",
            "## Amostra De Diagnosticos",
            "",
        ]
    )
    for row in diagnostics[:5]:
        metadata = row["_metadata"]
        lines.extend(
            [
                f"### {row['case_id']} - {row['tipo_desvio']}",
                "",
                f"- OKR: {metadata['input_okr_related']}",
                f"- KPI: {metadata['input_kpi_affected']}",
                f"- Confianca: {row['confianca']}",
                f"- Evidencias usadas: `{';'.join(metadata['evidence_ids_used'])}`",
                "",
                "Diagnostico:",
                "",
                row["diagnostico"],
                "",
                "Impacto:",
                "",
                row["impacto"],
                "",
                "Recomendacao:",
                "",
                row["recomendacao"],
                "",
                "Limites da evidencia:",
                "",
                row["limites_da_evidencia"],
                "",
            ]
        )

    lines.extend(
        [
            "## Leitura Inicial",
            "",
            "A etapa LLM v0.1 produziu diagnosticos apenas para casos com evidencia textual recuperada por `case_id`. "
            "As validacoes automatizadas verificaram que os identificadores de caso e de mensagens citados existem no contexto enviado ao modelo.",
            "",
            "A proxima etapa deve consolidar esses diagnosticos com OKRs e KPIs, gerando uma visao gerencial por desvio.",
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
        contexts = load_rag_contexts(args.limit)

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

    write_jsonl(LLM_DIAGNOSTICS_JSONL_PATH, diagnostics)
    write_csv(LLM_DIAGNOSTICS_CSV_PATH, diagnostics)
    LLM_DIAGNOSTICS_REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    LLM_DIAGNOSTICS_REPORT_PATH.write_text(render_report(diagnostics, model), encoding="utf-8")

    mode = "fixture congelado" if args.reuse_jsonl else "OpenAI API"
    print(f"Diagnosticos LLM concluidos ({mode}): {LLM_DIAGNOSTICS_REPORT_PATH}")
    print(f"JSONL: {LLM_DIAGNOSTICS_JSONL_PATH}")
    print(f"CSV: {LLM_DIAGNOSTICS_CSV_PATH}")


if __name__ == "__main__":
    main()
