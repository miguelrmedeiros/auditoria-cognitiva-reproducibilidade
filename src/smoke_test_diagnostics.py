"""Smoke test for the TCC diagnostic shape.

This is not the final LLM/RAG pipeline. It validates the expected input/output
contract with three controlled purchasing cases so the project can move before
the LLM toolchain is installed.
"""

from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CASES_PATH = ROOT / "data" / "synthetic" / "smoke_cases.json"
REPORT_PATH = ROOT / "results" / "reports" / "smoke_test_diagnostics.md"


def diagnose(case: dict) -> dict:
    deviation = case["desvio"]
    evidence = case["evidencias"]

    if deviation == "sem_desvio":
        diagnostic = (
            "O caso segue o fluxo to-be de compras. As evidencias indicam "
            "sequencia correta entre solicitacao, cotacao, aprovacao, ordem, "
            "recebimento e pagamento."
        )
        impact = "Sem impacto negativo identificado."
        recommendation = "Usar o caso como referencia de conformidade."
        confidence = "alta"
    elif deviation == "atraso":
        diagnostic = (
            "O caso apresenta atraso relevante entre solicitacao e aprovacao. "
            "A urgencia foi comunicada antes da aprovacao, mas nao houve "
            "justificativa formal para a espera."
        )
        impact = "Atraso aumenta tempo de ciclo e pode comprometer o OKR de aprovacao."
        recommendation = (
            "Criar alerta automatico para solicitacoes urgentes sem aprovacao "
            "apos prazo limite."
        )
        confidence = "alta"
    elif deviation == "aprovacao_informal":
        diagnostic = (
            "O caso indica aprovacao informal: a ordem de compra avancou antes "
            "do registro formal no ERP, sustentada por autorizacao por e-mail."
        )
        impact = "Risco de baixa rastreabilidade e reducao da conformidade do processo."
        recommendation = (
            "Bloquear emissao de ordem de compra enquanto a aprovacao formal "
            "nao estiver registrada."
        )
        confidence = "alta"
    else:
        diagnostic = "Tipo de desvio nao reconhecido no smoke test."
        impact = "Indeterminado."
        recommendation = "Revisar taxonomia de desvios."
        confidence = "baixa"

    return {
        "case_id": case["case_id"],
        "cenario": case["cenario"],
        "okr": case["okr"],
        "kpi": case["kpi"],
        "tipo_desvio": deviation,
        "diagnostico": diagnostic,
        "evidencias_usadas": evidence,
        "impacto": impact,
        "recomendacao": recommendation,
        "confianca": confidence,
    }


def render_report(diagnostics: list[dict]) -> str:
    lines = [
        "# Smoke Test De Diagnosticos",
        "",
        "Este relatorio valida o formato esperado dos diagnosticos antes da integracao com LLM/RAG.",
        "",
    ]

    for item in diagnostics:
        lines.extend(
            [
                f"## {item['case_id']} - {item['cenario']}",
                "",
                f"- OKR: {item['okr']}",
                f"- KPI: {item['kpi']}",
                f"- Tipo de desvio: {item['tipo_desvio']}",
                f"- Confianca: {item['confianca']}",
                "",
                "Diagnostico:",
                "",
                item["diagnostico"],
                "",
                "Impacto:",
                "",
                item["impacto"],
                "",
                "Recomendacao:",
                "",
                item["recomendacao"],
                "",
                "Evidencias usadas:",
                "",
            ]
        )
        for evidence in item["evidencias_usadas"]:
            lines.append(f"- {evidence}")
        lines.append("")

    return "\n".join(lines)


def main() -> None:
    cases = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    diagnostics = [diagnose(case) for case in cases]
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(render_report(diagnostics), encoding="utf-8")
    print(f"Smoke test concluido: {REPORT_PATH}")


if __name__ == "__main__":
    main()
