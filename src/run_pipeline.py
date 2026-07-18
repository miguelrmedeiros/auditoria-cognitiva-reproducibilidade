"""Execute and validate the complete MVP pipeline v0.1.

The orchestrator deliberately runs each existing script as a separate process.
This preserves the command-line behavior already validated for every stage and
creates an auditable execution record with timings, failures, and artifact
checks.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.metadata
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
REPORT_PATH = ROOT / "results" / "reports" / "pipeline_execution_v0_1.md"
EXECUTION_JSON_PATH = ROOT / "results" / "reports" / "pipeline_execution_v0_1.json"
CORE_LLM_FIXTURE_PATH = ROOT / "fixtures" / "llm" / "llm_diagnostics_v0_1.jsonl"

STEP_DEFINITIONS = [
    {
        "id": "discovery",
        "name": "Descoberta de processo",
        "script": "discover_process.py",
        "artifacts": [
            "results/reports/process_discovery_v0_1.md",
            "results/reports/process_tree_inductive_v0_1.txt",
            "results/figures/process_dfg_v0_1.svg",
            "results/tables/dfg_edges_v0_1.csv",
            "results/tables/process_variants_v0_1.csv",
            "results/tables/case_metrics_v0_1.csv",
        ],
    },
    {
        "id": "conformance",
        "name": "Conformidade e fitness",
        "script": "analyze_conformance.py",
        "artifacts": [
            "results/reports/conformance_fitness_v0_1.md",
            "results/tables/conformance_cases_v0_1.csv",
            "results/tables/deviations_consolidated_v0_1.csv",
            "results/tables/kpi_summary_v0_1.csv",
            "results/tables/conformance_summary_by_type_v0_1.csv",
        ],
    },
    {
        "id": "rag",
        "name": "RAG minimo por case_id",
        "script": "rag_minimal.py",
        "artifacts": [
            "results/reports/rag_minimal_v0_1.md",
            "results/reports/rag_contexts_v0_1.jsonl",
            "results/tables/rag_contexts_v0_1.csv",
            "results/tables/rag_evidence_links_v0_1.csv",
        ],
    },
    {
        "id": "llm",
        "name": "Diagnosticos LLM",
        "script": "generate_llm_diagnostics.py",
        "artifacts": [
            "results/reports/llm_diagnostics_v0_1.md",
            "results/reports/llm_diagnostics_v0_1.jsonl",
            "results/tables/llm_diagnostics_v0_1.csv",
        ],
    },
    {
        "id": "triangulation",
        "name": "Triangulacao OKR x KPI x diagnostico",
        "script": "triangulate_okr_kpi_diagnostics.py",
        "artifacts": [
            "results/reports/okr_kpi_diagnostics_v0_1.md",
            "results/tables/okr_kpi_diagnostics_v0_1.csv",
            "results/tables/okr_kpi_diagnostic_summary_v0_1.csv",
        ],
    },
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the complete audit-cognition MVP pipeline.")
    parser.add_argument(
        "--model",
        default="",
        help="Optional OpenAI model forwarded to the LLM stage.",
    )
    parser.add_argument(
        "--llm-limit",
        type=int,
        default=0,
        help="Optional number of RAG contexts sent to the LLM. Default: all.",
    )
    parser.add_argument(
        "--reuse-llm",
        action="store_true",
        help="Materialize the frozen LLM fixture instead of making new API calls.",
    )
    return parser.parse_args()


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def package_versions() -> dict[str, str]:
    versions: dict[str, str] = {}
    for package in ["pandas", "pm4py", "openai"]:
        try:
            versions[package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            versions[package] = "not_installed"
    return versions


def artifact_state(relative_paths: list[str]) -> dict[str, int | None]:
    state: dict[str, int | None] = {}
    for relative_path in relative_paths:
        path = ROOT / relative_path
        state[relative_path] = path.stat().st_mtime_ns if path.exists() else None
    return state


def validate_artifacts(
    relative_paths: list[str],
    previous_state: dict[str, int | None],
    require_updated: bool,
) -> list[str]:
    errors: list[str] = []
    for relative_path in relative_paths:
        path = ROOT / relative_path
        if not path.exists():
            errors.append(f"artefato ausente: {relative_path}")
            continue
        if path.stat().st_size == 0:
            errors.append(f"artefato vazio: {relative_path}")
        previous_mtime = previous_state.get(relative_path)
        if require_updated and previous_mtime is not None and path.stat().st_mtime_ns <= previous_mtime:
            errors.append(f"artefato nao foi atualizado: {relative_path}")
    return errors


def command_for_step(step: dict[str, Any], args: argparse.Namespace) -> list[str]:
    command = [sys.executable, str(ROOT / "src" / step["script"])]
    if step["id"] == "llm":
        if args.reuse_llm:
            command.extend(["--reuse-jsonl", str(CORE_LLM_FIXTURE_PATH)])
        if args.model:
            command.extend(["--model", args.model])
        if args.llm_limit:
            command.extend(["--limit", str(args.llm_limit)])
    return command


def run_step(step: dict[str, Any], args: argparse.Namespace) -> dict[str, Any]:
    started_at = now_iso()
    started_clock = time.perf_counter()
    previous_state = artifact_state(step["artifacts"])

    command = command_for_step(step, args)
    environment = os.environ.copy()
    environment["PYTHONUTF8"] = "1"

    try:
        completed = subprocess.run(
            command,
            cwd=ROOT,
            env=environment,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        artifact_errors = validate_artifacts(
            step["artifacts"],
            previous_state,
            require_updated=completed.returncode == 0,
        )
        status = "ok" if completed.returncode == 0 and not artifact_errors else "failed"
        return_code = completed.returncode if completed.returncode else (1 if artifact_errors else 0)
        stdout = completed.stdout.strip()
        stderr = completed.stderr.strip()
    except Exception as exc:
        status = "failed"
        return_code = 1
        stdout = ""
        stderr = f"{type(exc).__name__}: {exc}"
        artifact_errors = []

    return {
        "id": step["id"],
        "name": step["name"],
        "status": status,
        "started_at": started_at,
        "finished_at": now_iso(),
        "duration_seconds": round(time.perf_counter() - started_clock, 3),
        "command": " ".join(command),
        "return_code": return_code,
        "stdout": stdout,
        "stderr": stderr,
        "artifact_errors": artifact_errors,
        "artifacts": step["artifacts"],
    }


def read_csv_rows(relative_path: str) -> list[dict[str, str]]:
    path = ROOT / relative_path
    with path.open("r", newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def semantic_validation(args: argparse.Namespace) -> tuple[dict[str, Any], list[str]]:
    errors: list[str] = []

    variants = read_csv_rows("results/tables/process_variants_v0_1.csv")
    conformance = read_csv_rows("results/tables/conformance_cases_v0_1.csv")
    deviations = read_csv_rows("results/tables/deviations_consolidated_v0_1.csv")
    rag_contexts = read_csv_rows("results/tables/rag_contexts_v0_1.csv")
    evidence_links = read_csv_rows("results/tables/rag_evidence_links_v0_1.csv")
    diagnostics = read_csv_rows("results/tables/llm_diagnostics_v0_1.csv")
    triangulation = read_csv_rows("results/tables/okr_kpi_diagnostics_v0_1.csv")
    okr_summary = read_csv_rows("results/tables/okr_kpi_diagnostic_summary_v0_1.csv")

    metrics = {
        "process_variants": len(variants),
        "conformance_cases": len(conformance),
        "deviations": len(deviations),
        "rag_contexts": len(rag_contexts),
        "rag_contexts_with_evidence": sum(
            row.get("retrieval_status") == "evidence_found" for row in rag_contexts
        ),
        "evidence_links": len(evidence_links),
        "llm_diagnostics": len(diagnostics),
        "llm_diagnostics_validated": sum(
            row.get("validation_status") == "ok" for row in diagnostics
        ),
        "triangulated_diagnostics": len(triangulation),
        "okr_summaries": len(okr_summary),
    }

    expected_exact = {
        "process_variants": 9,
        "conformance_cases": 500,
        "deviations": 150,
        "rag_contexts": 150,
        "rag_contexts_with_evidence": 15,
        "evidence_links": 40,
        "okr_summaries": 3,
    }
    for metric, expected in expected_exact.items():
        if metrics[metric] != expected:
            errors.append(f"{metric}: esperado {expected}, obtido {metrics[metric]}")

    expected_llm_count = args.llm_limit if args.llm_limit else 15
    if metrics["llm_diagnostics"] != expected_llm_count:
        errors.append(
            f"llm_diagnostics: esperado {expected_llm_count}, obtido {metrics['llm_diagnostics']}"
        )
    if metrics["llm_diagnostics_validated"] != metrics["llm_diagnostics"]:
        errors.append("nem todos os diagnosticos LLM possuem validation_status=ok")
    if metrics["triangulated_diagnostics"] != metrics["llm_diagnostics"]:
        errors.append("a quantidade triangulada difere da quantidade de diagnosticos LLM")

    return metrics, errors


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def artifact_manifest(step_results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    relative_paths = sorted(
        {
            relative_path
            for result in step_results
            for relative_path in result.get("artifacts", [])
        }
    )
    manifest: list[dict[str, Any]] = []
    for relative_path in relative_paths:
        path = ROOT / relative_path
        if path.exists():
            manifest.append(
                {
                    "path": relative_path,
                    "size_bytes": path.stat().st_size,
                    "sha256": file_sha256(path),
                }
            )
    return manifest


def truncate_log(value: str, limit: int = 1800) -> str:
    if len(value) <= limit:
        return value
    return value[:limit] + "\n...[log truncated]"


def render_report(execution: dict[str, Any]) -> str:
    status_label = "APROVADO" if execution["status"] == "ok" else "FALHOU"
    lines = [
        "# Execucao End-To-End Do MVP Tecnico V0.1",
        "",
        f"Status final: **{status_label}**.",
        "",
        "## Identificacao",
        "",
        f"- Inicio: `{execution['started_at']}`",
        f"- Fim: `{execution['finished_at']}`",
        f"- Duracao total: {execution['duration_seconds']:.2f} segundos",
        f"- Python: `{execution['python_executable']}`",
        f"- Versao Python: `{execution['python_version']}`",
        f"- Reutilizacao de diagnosticos LLM: `{str(execution['reuse_llm']).lower()}`",
        "",
        "## Dependencias",
        "",
        "| Pacote | Versao |",
        "| --- | --- |",
    ]
    for package, version in execution["package_versions"].items():
        lines.append(f"| `{package}` | `{version}` |")

    lines.extend(
        [
            "",
            "## Etapas",
            "",
            "| Etapa | Status | Duracao (s) | Codigo de retorno |",
            "| --- | --- | ---: | ---: |",
        ]
    )
    for result in execution["steps"]:
        lines.append(
            f"| {result['name']} | `{result['status']}` | "
            f"{result['duration_seconds']:.3f} | {result['return_code']} |"
        )

    lines.extend(
        [
            "",
            "## Validacao Semantica",
            "",
            "| Metrica | Valor |",
            "| --- | ---: |",
        ]
    )
    for metric, value in execution.get("metrics", {}).items():
        lines.append(f"| `{metric}` | {value} |")

    validation_errors = execution.get("validation_errors", [])
    lines.extend(["", "## Falhas, Dependencias E Pontos Manuais", ""])
    if execution["status"] == "ok":
        lines.extend(
            [
                "- Nenhuma falha bloqueante foi observada na execucao.",
                "- Dependencias obrigatorias: Python, `pandas`, `pm4py` e SDK `openai`.",
                "- Ponto manual: manter uma credencial OpenAI valida em `key.txt` para regenerar os diagnosticos.",
                "- Ponto externo: a etapa LLM depende de conectividade com a API e pode variar em latencia/custo.",
                "- Limitacao controlada: somente 15 dos 150 casos desviantes possuem evidencia textual e seguem para o LLM.",
                "- Graphviz continua opcional; o DFG e renderizado diretamente em SVG.",
            ]
        )
    else:
        failed_steps = [result for result in execution["steps"] if result["status"] == "failed"]
        for result in failed_steps:
            lines.append(f"- Etapa com falha: {result['name']}.")
            for error in result.get("artifact_errors", []):
                lines.append(f"  - {error}")
        for error in validation_errors:
            lines.append(f"- Validacao: {error}")

    lines.extend(["", "## Registros De Execucao", ""])
    for result in execution["steps"]:
        lines.extend(
            [
                f"### {result['name']}",
                "",
                f"- Comando: `{result['command']}`",
                f"- Status: `{result['status']}`",
            ]
        )
        if result.get("stdout"):
            lines.extend(["", "Saida:", "", "```text", truncate_log(result["stdout"]), "```"])
        if result.get("stderr"):
            lines.extend(["", "Erro:", "", "```text", truncate_log(result["stderr"]), "```"])
        lines.append("")

    lines.extend(
        [
            "## Conclusao",
            "",
            (
                "O pipeline minimo foi executado integralmente e os artefatos finais passaram "
                "nas validacoes estruturais e semanticas previstas para a v0.1."
                if execution["status"] == "ok"
                else "A execucao nao atingiu o estado aprovado; as falhas acima devem ser corrigidas."
            ),
            "",
            f"Registro estruturado: `{EXECUTION_JSON_PATH.relative_to(ROOT)}`.",
        ]
    )
    return "\n".join(lines) + "\n"


def write_execution_files(execution: dict[str, Any]) -> None:
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    EXECUTION_JSON_PATH.write_text(
        json.dumps(execution, ensure_ascii=True, indent=2) + "\n",
        encoding="utf-8",
    )
    REPORT_PATH.write_text(render_report(execution), encoding="utf-8")


def main() -> None:
    args = parse_args()
    started_at = now_iso()
    started_clock = time.perf_counter()
    step_results: list[dict[str, Any]] = []

    for step in STEP_DEFINITIONS:
        if any(result["status"] == "failed" for result in step_results):
            step_results.append(
                {
                    "id": step["id"],
                    "name": step["name"],
                    "status": "not_run",
                    "started_at": "",
                    "finished_at": "",
                    "duration_seconds": 0.0,
                    "command": "not run because a previous stage failed",
                    "return_code": 1,
                    "stdout": "",
                    "stderr": "",
                    "artifact_errors": [],
                    "artifacts": step["artifacts"],
                }
            )
            continue

        print(f"[pipeline] Starting: {step['name']}", flush=True)
        result = run_step(step, args)
        step_results.append(result)
        print(
            f"[pipeline] Finished: {step['name']} "
            f"status={result['status']} duration={result['duration_seconds']:.3f}s",
            flush=True,
        )

    validation_errors: list[str] = []
    metrics: dict[str, Any] = {}
    if all(result["status"] in {"ok", "reused"} for result in step_results):
        try:
            metrics, validation_errors = semantic_validation(args)
        except Exception as exc:
            validation_errors = [f"{type(exc).__name__}: {exc}"]

    status = (
        "ok"
        if all(result["status"] in {"ok", "reused"} for result in step_results)
        and not validation_errors
        else "failed"
    )
    execution = {
        "pipeline_version": "v0.1",
        "status": status,
        "started_at": started_at,
        "finished_at": now_iso(),
        "duration_seconds": round(time.perf_counter() - started_clock, 3),
        "python_executable": sys.executable,
        "python_version": sys.version.split()[0],
        "package_versions": package_versions(),
        "reuse_llm": args.reuse_llm,
        "requested_model": args.model,
        "llm_limit": args.llm_limit,
        "steps": step_results,
        "metrics": metrics,
        "validation_errors": validation_errors,
        "artifact_manifest": artifact_manifest(step_results),
    }
    write_execution_files(execution)

    print(f"[pipeline] Final status: {status}", flush=True)
    print(f"[pipeline] Report: {REPORT_PATH}", flush=True)
    if status != "ok":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
