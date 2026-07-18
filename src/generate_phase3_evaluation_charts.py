"""Generate Phase 3 charts from a human-validated evaluation package."""

from __future__ import annotations

import csv
import os
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("MPLCONFIGDIR", str(ROOT / "results" / ".matplotlib"))

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

SUMMARY_PATH = ROOT / "results" / "tables" / "fase_3_avaliacao_humana_resumo_v0_1.csv"
VALIDATED_PACKET_PATH = ROOT / "results" / "tables" / "fase_3_avaliacao_validacao_humana_pacote_v0_1.csv"

FIGURES_DIR = Path(os.environ.get("TCC_FIGURES_DIR", ROOT / "results" / "figures"))
REPORT_PATH = Path(
    os.environ.get(
        "TCC_REPORT_PATH",
        ROOT / "results" / "reports" / "fase_3_graficos_avaliacao_v0_2.md",
    )
)

CRITERIA_FIGURE = FIGURES_DIR / "fase_3_media_por_criterio_v0_2.png"
SCENARIO_FIGURE = FIGURES_DIR / "fase_3_media_por_cenario_v0_2.png"
CLASSIFICATION_FIGURE = FIGURES_DIR / "fase_3_classificacao_diagnosticos_v0_2.png"

TEXT_COLOR = "#111827"
GRID_COLOR = "#E5E7EB"
BAR_BLUE = "#2563EB"
BAR_GREEN = "#059669"
BAR_AMBER = "#D97706"
BAR_RED = "#DC2626"


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def as_float(row: dict[str, str], key: str) -> float:
    return float(str(row[key]).replace(",", "."))


def as_int(row: dict[str, str], key: str) -> int:
    return int(float(str(row[key]).replace(",", ".")))


def setup_style() -> None:
    plt.rcParams.update(
        {
            "figure.dpi": 160,
            "savefig.dpi": 220,
            "font.family": "DejaVu Sans",
            "font.size": 10,
            "axes.titlesize": 13,
            "axes.titleweight": "bold",
            "axes.labelcolor": TEXT_COLOR,
            "xtick.color": TEXT_COLOR,
            "ytick.color": TEXT_COLOR,
            "text.color": TEXT_COLOR,
        }
    )


def add_value_labels(ax: Any, values: list[float], *, fmt: str = "{:.2f}") -> None:
    for index, value in enumerate(values):
        label = fmt.format(value).replace(".", ",")
        ax.text(
            index,
            value + 0.04,
            label,
            ha="center",
            va="bottom",
            fontsize=9,
            color=TEXT_COLOR,
        )


def save_bar_chart(
    path: Path,
    title: str,
    labels: list[str],
    values: list[float],
    colors: list[str] | str,
    *,
    y_label: str,
    y_max: float,
    value_format: str = "{:.2f}",
) -> None:
    fig, ax = plt.subplots(figsize=(8.6, 4.9))
    ax.bar(labels, values, color=colors, width=0.62)
    ax.set_title(title, pad=14)
    ax.set_ylabel(y_label)
    ax.set_ylim(0, y_max)
    ax.grid(axis="y", color=GRID_COLOR, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color("#D1D5DB")
    ax.spines["bottom"].set_color("#D1D5DB")
    ax.tick_params(axis="x", labelrotation=0)
    add_value_labels(ax, values, fmt=value_format)
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)


def generate_criteria_chart(summary_rows: list[dict[str, str]]) -> None:
    general = next(row for row in summary_rows if row["grupo"] == "GERAL")
    labels = [
        "Correção\ntécnica",
        "Aderência\nàs evidências",
        "Rastreabilidade",
        "Utilidade\ngerencial",
        "Clareza\ne cautela",
    ]
    keys = [
        "media_correcao_tecnica",
        "media_aderencia_evidencias",
        "media_rastreabilidade",
        "media_utilidade_gerencial",
        "media_clareza_cautela",
    ]
    values = [as_float(general, key) for key in keys]
    save_bar_chart(
        CRITERIA_FIGURE,
        "Média por critério da avaliação",
        labels,
        values,
        BAR_BLUE,
        y_label="Nota média (1 a 5)",
        y_max=5.4,
    )


def generate_scenario_chart(summary_rows: list[dict[str, str]]) -> None:
    scenario_rows = [row for row in summary_rows if row["grupo"] != "GERAL"]
    scenario_rows.sort(key=lambda row: row["grupo"])
    labels = [row["grupo"] for row in scenario_rows]
    values = [as_float(row, "media_nota_final") for row in scenario_rows]
    colors = ["#64748B", "#2563EB", "#7C3AED", "#059669", "#D97706"]
    save_bar_chart(
        SCENARIO_FIGURE,
        "Nota final média por cenário",
        labels,
        values,
        colors,
        y_label="Nota final média (1 a 5)",
        y_max=5.4,
    )


def generate_classification_chart(summary_rows: list[dict[str, str]]) -> None:
    general = next(row for row in summary_rows if row["grupo"] == "GERAL")
    labels = ["Adequados", "Parcialmente\nadequados", "Inadequados"]
    values = [
        as_int(general, "adequados"),
        as_int(general, "parcialmente_adequados"),
        as_int(general, "inadequados"),
    ]
    save_bar_chart(
        CLASSIFICATION_FIGURE,
        "Classificação dos diagnósticos avaliados",
        labels,
        [float(value) for value in values],
        [BAR_GREEN, BAR_AMBER, BAR_RED],
        y_label="Quantidade de diagnósticos",
        y_max=max(values + [1]) + 5,
        value_format="{:.0f}",
    )


def validate_inputs(summary_rows: list[dict[str, str]], packet_rows: list[dict[str, str]]) -> None:
    errors: list[str] = []
    if not any(row["grupo"] == "GERAL" for row in summary_rows):
        errors.append("Resumo nao contem linha GERAL.")
    if len(packet_rows) != 40:
        errors.append(f"Pacote validado deveria conter 40 diagnosticos, contem {len(packet_rows)}.")
    if errors:
        raise ValueError("; ".join(errors))


def render_report(summary_rows: list[dict[str, str]], packet_rows: list[dict[str, str]]) -> str:
    general = next(row for row in summary_rows if row["grupo"] == "GERAL")
    lines = [
        "# Gráficos da Avaliação da Fase 3 V0.2",
        "",
        "Status: gerado.",
        "",
        "## Entrada",
        "",
        f"- Resumo quantitativo: `{SUMMARY_PATH.relative_to(ROOT)}`",
        f"- Pacote validado: `{VALIDATED_PACKET_PATH.relative_to(ROOT)}`",
        "",
        "## Figuras Geradas",
        "",
        f"- Média por critério: `results/figures/{CRITERIA_FIGURE.name}`",
        f"- Média por cenário: `results/figures/{SCENARIO_FIGURE.name}`",
        f"- Classificação dos diagnósticos: `results/figures/{CLASSIFICATION_FIGURE.name}`",
        "",
        "## Resultado Consolidado",
        "",
        f"- Diagnósticos avaliados: {len(packet_rows)}",
        f"- Média geral da nota final: {general['media_nota_final']}",
        f"- Diagnósticos adequados: {general['adequados']}",
        f"- Diagnósticos parcialmente adequados: {general['parcialmente_adequados']}",
        f"- Diagnósticos inadequados: {general['inadequados']}",
        f"- Flags de alucinação: {general['flags_alucinacao']}",
        "",
        "## Uso Recomendado",
        "",
        "Usar as figuras para apresentar a qualidade dos diagnósticos por critério, por cenário e por classificação final.",
    ]
    return "\n".join(lines) + "\n"


def validate_outputs() -> None:
    missing = [
        path
        for path in [CRITERIA_FIGURE, SCENARIO_FIGURE, CLASSIFICATION_FIGURE, REPORT_PATH]
        if not path.exists() or path.stat().st_size == 0
    ]
    if missing:
        raise ValueError(f"Artefatos ausentes ou vazios: {missing}")


def main() -> None:
    setup_style()
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)

    summary_rows = read_csv(SUMMARY_PATH)
    packet_rows = read_csv(VALIDATED_PACKET_PATH)
    validate_inputs(summary_rows, packet_rows)

    generate_criteria_chart(summary_rows)
    generate_scenario_chart(summary_rows)
    generate_classification_chart(summary_rows)
    REPORT_PATH.write_text(render_report(summary_rows, packet_rows), encoding="utf-8")
    validate_outputs()

    print(f"Graficos gerados: {FIGURES_DIR}")
    print(f"Relatorio: {REPORT_PATH}")


if __name__ == "__main__":
    main()
