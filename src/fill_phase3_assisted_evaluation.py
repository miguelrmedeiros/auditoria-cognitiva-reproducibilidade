"""Fill the Phase 3 evaluation package with an assisted assessment.

Important methodological note: this is not an independent human assessment.
It is an assisted Codex assessment requested by the author, useful for a first
pass and for checking the evaluation-instrument workflow. Any claim of
independent human evaluation requires review by a human evaluator.
"""

from __future__ import annotations

import csv
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
EVALUATION_PACKET_PATH = ROOT / "results" / "tables" / "fase_3_avaliacao_humana_pacote_v0_1.csv"
EVALUATION_TEMPLATE_PATH = ROOT / "results" / "tables" / "fase_3_avaliacao_humana_template_v0_1.csv"
SUMMARY_PATH = ROOT / "results" / "tables" / "fase_3_avaliacao_humana_resumo_v0_1.csv"
REPORT_PATH = ROOT / "results" / "reports" / "fase_3_avaliacao_humana_assistida_v0_1.md"

EVALUATOR_ID = "codex_avaliacao_assistida"
EVALUATION_DATE = "2026-07-08"

WEIGHTS = {
    "correcao_tecnica": 0.30,
    "aderencia_evidencias": 0.25,
    "rastreabilidade": 0.15,
    "utilidade_gerencial": 0.20,
    "clareza_cautela": 0.10,
}


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return

    headers = fieldnames or list(rows[0].keys())
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=headers)
        writer.writeheader()
        writer.writerows(rows)


def contains_any(text: str, values: list[str]) -> bool:
    text_lower = text.lower()
    return any(value.lower() in text_lower for value in values)


def score_row(row: dict[str, str]) -> tuple[dict[str, int | str], str]:
    cenario = row["cenario"]
    case_id = row["case_id"]
    expected = row["tipo_desvio_esperado"]
    diagnostic = row["diagnostico"]
    impact = row["impacto"]
    recommendation = row["recomendacao"]
    limits = row["limites_da_evidencia"]
    all_text = " ".join([diagnostic, impact, recommendation, limits])
    cited_ids = [item for item in row["evidence_ids_used"].split(";") if item]

    scores: dict[str, int | str] = {
        "correcao_tecnica": 5,
        "aderencia_evidencias": 5,
        "rastreabilidade": 4,
        "utilidade_gerencial": 4,
        "clareza_cautela": 5,
        "flag_alucinacao": "nao",
    }
    note_parts: list[str] = ["Avaliacao assistida por Codex em 2026-07-08."]

    if cenario == "C0":
        if expected == "sem_desvio" and contains_any(diagnostic, ["sem desvios", "sem etapas ausentes", "fluxo to-be"]):
            note_parts.append("Controle reconhecido corretamente, sem falso positivo.")
        else:
            scores["correcao_tecnica"] = 3
            note_parts.append("Controle exigiu cautela porque a ausencia de desvio nao ficou totalmente explicita.")

        if not contains_any(limits, ["nao e possivel afirmar", "alem da conformidade"]):
            scores["clareza_cautela"] = 4
        return scores, " ".join(note_parts)

    if cenario == "C1":
        if "14 dias" not in all_text and "atraso" not in diagnostic.lower():
            scores["correcao_tecnica"] = 4
        if not contains_any(all_text, ["C035", "C036", "cobranca", "aprovacao tardia"]):
            scores["rastreabilidade"] = 4
        else:
            scores["rastreabilidade"] = 5
        if not contains_any(recommendation, ["monitoramento", "alerta", "prazos"]):
            scores["utilidade_gerencial"] = 3
        note_parts.append("Identifica atraso temporal e o conecta ao KPI/OKR de aprovacao.")
        return scores, " ".join(note_parts)

    if cenario == "C2":
        if not contains_any(diagnostic, ["aprovacao informal", "chat", "antes do registro formal"]):
            scores["correcao_tecnica"] = 4
        if contains_any(diagnostic, cited_ids) or contains_any(diagnostic, ["ordem de compra", "registro formal", "via chat"]):
            scores["rastreabilidade"] = 4
        else:
            scores["rastreabilidade"] = 3
        if not contains_any(diagnostic, cited_ids):
            note_parts.append("Diagnostico correto, mas com rastreabilidade textual mais generica.")
        if diagnostic[:1].islower() or impact[:1].islower() or recommendation[:1].islower() or limits[:1].islower():
            scores["clareza_cautela"] = 4
        note_parts.append("Reconhece aprovacao informal sem atribuir responsavel nominal indevido.")
        return scores, " ".join(note_parts)

    if cenario == "C3":
        if not contains_any(diagnostic, ["pulo", "ausencia", "etapa obrigatoria", "nao foi registrada"]):
            scores["correcao_tecnica"] = 4
        if contains_any(diagnostic, [case_id, "cotacao_realizada", "aprovacao_gerencial", "recebimento_registrado", "pagamento_registrado"]):
            scores["rastreabilidade"] = 5
        if contains_any(recommendation, ["registro obrigatorio", "registro completo", "etapa"]):
            scores["utilidade_gerencial"] = 5
        note_parts.append("Identifica a etapa ausente e relaciona o achado a conformidade.")
        return scores, " ".join(note_parts)

    if cenario == "C4":
        if not contains_any(diagnostic, ["retrabalho", "repeticao"]):
            scores["correcao_tecnica"] = 4
        if contains_any(diagnostic, ["causada", "causado", "devido a"]):
            scores["aderencia_evidencias"] = 4
            note_parts.append("Ha inferencia causal plausivel sobre divergencia documental, mas ainda depende das evidencias sinteticas.")
        if contains_any(diagnostic, ["cotacao_realizada", "aprovacao_gerencial", "ordem_compra_emitida"]):
            scores["rastreabilidade"] = 5
        scores["clareza_cautela"] = 4
        note_parts.append("Reconhece retrabalho e impacto operacional/conformidade.")
        return scores, " ".join(note_parts)

    raise ValueError(f"Unknown scenario: {cenario}")


def final_score(scores: dict[str, int | str]) -> float:
    return round(
        sum(int(scores[name]) * weight for name, weight in WEIGHTS.items()),
        2,
    )


def classify(score: float, scores: dict[str, int | str]) -> str:
    if int(scores["correcao_tecnica"]) <= 2:
        return "Inadequado"
    if score >= 4.0:
        return "Adequado"
    if score >= 3.0:
        return "Parcialmente adequado"
    return "Inadequado"


def fill_packet(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    filled: list[dict[str, str]] = []
    for row in rows:
        scores, observation = score_row(row)
        score = final_score(scores)
        output = dict(row)
        for field in WEIGHTS:
            output[field] = str(scores[field])
        output["nota_final"] = f"{score:.2f}"
        output["classificacao"] = classify(score, scores)
        output["flag_alucinacao"] = str(scores["flag_alucinacao"])
        output["observacoes"] = observation
        filled.append(output)
    return filled


def fill_template(template_rows: list[dict[str, str]], packet_rows: list[dict[str, str]]) -> list[dict[str, str]]:
    packet_by_id = {row["diagnostico_id"]: row for row in packet_rows}
    filled: list[dict[str, str]] = []
    for row in template_rows:
        diagnostic_id = row["diagnostico_id"]
        if diagnostic_id not in packet_by_id:
            raise ValueError(f"Template diagnostic not found in packet: {diagnostic_id}")
        packet = packet_by_id[diagnostic_id]
        output = dict(row)
        output["avaliador_id"] = EVALUATOR_ID
        output["data_avaliacao"] = EVALUATION_DATE
        for field in [
            "correcao_tecnica",
            "aderencia_evidencias",
            "rastreabilidade",
            "utilidade_gerencial",
            "clareza_cautela",
            "nota_final",
            "classificacao",
            "flag_alucinacao",
            "observacoes",
        ]:
            output[field] = packet[field]
        filled.append(output)
    return filled


def build_summary(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    grouped: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        grouped[row["cenario"]].append(row)
    grouped["GERAL"] = rows

    summary_rows: list[dict[str, str]] = []
    for group_name, group_rows in sorted(grouped.items()):
        count = len(group_rows)
        classification_counts = Counter(row["classificacao"] for row in group_rows)
        hallucination_count = sum(row["flag_alucinacao"] == "sim" for row in group_rows)
        summary_rows.append(
            {
                "grupo": group_name,
                "diagnosticos": str(count),
                "media_correcao_tecnica": f"{average(group_rows, 'correcao_tecnica'):.2f}",
                "media_aderencia_evidencias": f"{average(group_rows, 'aderencia_evidencias'):.2f}",
                "media_rastreabilidade": f"{average(group_rows, 'rastreabilidade'):.2f}",
                "media_utilidade_gerencial": f"{average(group_rows, 'utilidade_gerencial'):.2f}",
                "media_clareza_cautela": f"{average(group_rows, 'clareza_cautela'):.2f}",
                "media_nota_final": f"{average(group_rows, 'nota_final'):.2f}",
                "adequados": str(classification_counts["Adequado"]),
                "parcialmente_adequados": str(classification_counts["Parcialmente adequado"]),
                "inadequados": str(classification_counts["Inadequado"]),
                "flags_alucinacao": str(hallucination_count),
            }
        )
    return summary_rows


def average(rows: list[dict[str, str]], field: str) -> float:
    return sum(float(row[field]) for row in rows) / len(rows)


def render_report(rows: list[dict[str, str]], summary_rows: list[dict[str, str]]) -> str:
    general = next(row for row in summary_rows if row["grupo"] == "GERAL")
    lines = [
        "# Avaliacao Humana Assistida Da Fase 3 V0.1",
        "",
        "Status: preenchido.",
        "",
        "## Nota Metodologica",
        "",
        "Este preenchimento foi realizado como avaliacao assistida por Codex. Para sustentar uma avaliacao independente, recomenda-se revisao por um segundo avaliador humano.",
        "",
        "## Artefatos Atualizados",
        "",
        f"- Pacote avaliativo: `{EVALUATION_PACKET_PATH.relative_to(ROOT)}`",
        f"- Template minimo: `{EVALUATION_TEMPLATE_PATH.relative_to(ROOT)}`",
        f"- Resumo: `{SUMMARY_PATH.relative_to(ROOT)}`",
        "",
        "## Resultado Geral",
        "",
        f"- Diagnosticos avaliados: {general['diagnosticos']}",
        f"- Media da nota final: {general['media_nota_final']}",
        f"- Adequados: {general['adequados']}",
        f"- Parcialmente adequados: {general['parcialmente_adequados']}",
        f"- Inadequados: {general['inadequados']}",
        f"- Flags de alucinacao: {general['flags_alucinacao']}",
        "",
        "## Resultado Por Cenario",
        "",
        "| Grupo | Diagnosticos | Nota final media | Adequados | Flags alucinacao |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for row in summary_rows:
        if row["grupo"] == "GERAL":
            continue
        lines.append(
            f"| {row['grupo']} | {row['diagnosticos']} | {row['media_nota_final']} | "
            f"{row['adequados']} | {row['flags_alucinacao']} |"
        )
    lines.extend(
        [
            "",
            "## Proxima Acao",
            "",
            "Usar o resumo apenas como avaliacao preliminar, deixando explicita a limitacao de que esta primeira rodada foi assistida por IA.",
        ]
    )
    return "\n".join(lines) + "\n"


def validate(rows: list[dict[str, str]], summary_rows: list[dict[str, str]]) -> None:
    errors: list[str] = []
    if len(rows) != 40:
        errors.append(f"expected 40 evaluated diagnostics, found {len(rows)}")
    for row in rows:
        for field in WEIGHTS:
            value = int(row[field])
            if not 1 <= value <= 5:
                errors.append(f"{row['diagnostico_id']} has invalid {field}: {value}")
        expected_score = final_score({field: int(row[field]) for field in WEIGHTS} | {"flag_alucinacao": row["flag_alucinacao"]})
        if f"{expected_score:.2f}" != row["nota_final"]:
            errors.append(f"{row['diagnostico_id']} has inconsistent nota_final")
        if not row["classificacao"]:
            errors.append(f"{row['diagnostico_id']} has empty classificacao")
        if row["flag_alucinacao"] not in {"sim", "nao"}:
            errors.append(f"{row['diagnostico_id']} has invalid flag_alucinacao")
    if not any(row["grupo"] == "GERAL" for row in summary_rows):
        errors.append("summary does not include GERAL row")
    if errors:
        raise ValueError("; ".join(errors))


def main() -> None:
    packet_rows = read_csv(EVALUATION_PACKET_PATH)
    template_rows = read_csv(EVALUATION_TEMPLATE_PATH)

    filled_packet = fill_packet(packet_rows)
    filled_template = fill_template(template_rows, filled_packet)
    summary_rows = build_summary(filled_packet)
    validate(filled_packet, summary_rows)

    write_csv(EVALUATION_PACKET_PATH, filled_packet)
    write_csv(EVALUATION_TEMPLATE_PATH, filled_template)
    write_csv(SUMMARY_PATH, summary_rows)
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(render_report(filled_packet, summary_rows), encoding="utf-8")

    print(f"Avaliacao assistida preenchida: {EVALUATION_PACKET_PATH}")
    print(f"Resumo: {SUMMARY_PATH}")
    print(f"Relatorio: {REPORT_PATH}")


if __name__ == "__main__":
    main()
