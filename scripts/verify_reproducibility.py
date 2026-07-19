"""Write and verify the clean reproducibility package manifest.

Only the Python standard library is used so integrity and privacy controls can
run before third-party dependencies are installed.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
VERSION_PATH = ROOT / "VERSION"
MANIFEST_JSON_PATH = ROOT / "reproducibility" / "manifest-sha256.json"
MANIFEST_TEXT_PATH = ROOT / "reproducibility" / "manifest-sha256.txt"

PAYLOAD_PATTERNS = [
    ".gitattributes",
    ".gitignore",
    "LICENSE",
    "LICENSE-DATA-DOCS.md",
    "README.md",
    "VERSION",
    "requirements.txt",
    "data/synthetic/*",
    "docs/*",
    "fixtures/llm/*.jsonl",
    "src/*.py",
    "scripts/*.py",
    "scripts/*.ps1",
    "reproducibility/README.md",
    "reproducibility/MANUAL_REPRODUCAO_OUTRA_MAQUINA.md",
    "reproducibility/ARTIFACTS.md",
    "reproducibility/environment.json",
]

EXCLUDED_NAMES = {MANIFEST_JSON_PATH.name, MANIFEST_TEXT_PATH.name}
FORBIDDEN_SUFFIXES = {".do" + "cx", ".doc", ".pdf", ".pptx", ".xlsx"}
PRIVATE_PATTERNS = {
    "personal email": re.compile(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", re.I),
    "absolute Windows user path": re.compile(r"[A-Z]:\\Users\\", re.I),
    "cloud-synced personal path": re.compile("One" + "Drive", re.I),
    "academic manuscript material": re.compile("mono" + r"grafia|\.do" + "cx", re.I),
    "editorial workspace": re.compile("Over" + "leaf|PROJECT" + "_STATE|diario" + "_tecnico", re.I),
}
SECRET_PATTERNS = {
    "OpenAI-style secret": re.compile(r"sk-[A-Za-z0-9_-]{20,}"),
    "GitHub token": re.compile(r"(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{20,})"),
    "private key": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Write or verify the clean SHA-256 manifest.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true", help="Regenerate both manifest files.")
    mode.add_argument("--check", action="store_true", help="Verify hashes, scope and semantic controls.")
    return parser.parse_args()


def relative(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def is_excluded(path: Path) -> bool:
    if path.name in EXCLUDED_NAMES:
        return True
    return any(part in {".venv", "__pycache__", ".git", "results"} for part in path.parts)


def discover_payload() -> list[Path]:
    paths: set[Path] = set()
    for pattern in PAYLOAD_PATTERNS:
        for path in ROOT.glob(pattern):
            if path.is_file() and not is_excluded(path):
                paths.add(path.resolve())
    return sorted(paths, key=relative)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def category(path: Path) -> str:
    rel = relative(path)
    if rel.startswith("data/synthetic/"):
        return "synthetic_data"
    if rel.startswith("fixtures/llm/"):
        return "frozen_llm_fixture"
    if rel == "docs/prompts.md":
        return "prompt_documentation"
    if rel.startswith(("src/", "scripts/")):
        return "code"
    if rel.startswith("docs/"):
        return "method_documentation"
    if rel.startswith("reproducibility/"):
        return "reproducibility_control"
    return "project_control"


def build_manifest() -> dict[str, Any]:
    files = [
        {
            "path": relative(path),
            "category": category(path),
            "size_bytes": path.stat().st_size,
            "sha256": sha256(path),
        }
        for path in discover_payload()
    ]
    return {
        "schema_version": "2.0",
        "package_version": VERSION_PATH.read_text(encoding="utf-8").strip(),
        "algorithm": "SHA-256",
        "file_count": len(files),
        "files": files,
    }


def write_manifest() -> None:
    manifest = build_manifest()
    MANIFEST_JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST_JSON_PATH.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    MANIFEST_TEXT_PATH.write_text(
        "\n".join(f"{item['sha256']}  {item['path']}" for item in manifest["files"]) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print("MANIFEST_WRITTEN")
    print(f"package_version={manifest['package_version']}")
    print(f"files={manifest['file_count']}")


def load_csv(relative_path: str) -> list[dict[str, str]]:
    with (ROOT / relative_path).open("r", encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def load_json(relative_path: str) -> Any:
    return json.loads((ROOT / relative_path).read_text(encoding="utf-8"))


def load_jsonl(relative_path: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with (ROOT / relative_path).open("r", encoding="utf-8") as file:
        for line in file:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def validate_fixture(rows: list[dict[str, Any]], label: str) -> list[str]:
    errors: list[str] = []
    for index, row in enumerate(rows, start=1):
        metadata = row.get("_metadata", {})
        if metadata.get("validation_status") != "ok":
            errors.append(f"{label} row {index} does not have validation_status=ok")
        if row.get("case_id") != metadata.get("input_case_id"):
            errors.append(f"{label} row {index} has inconsistent case_id")
        available = set(metadata.get("evidence_ids_available", []))
        used = set(metadata.get("evidence_ids_used", []))
        if not used.issubset(available):
            errors.append(f"{label} row {index} cites evidence outside the supplied context")
    return errors


def semantic_metrics() -> tuple[dict[str, int], list[str]]:
    errors: list[str] = []
    events = load_csv("data/synthetic/event_log_v0_1.csv")
    communications = load_json("data/synthetic/comunicacoes_v0_1.json")
    phase3_communications = load_json("data/synthetic/comunicacoes_fase_3_v0_1.json")
    core = load_jsonl("fixtures/llm/llm_diagnostics_v0_1.jsonl")
    phase3 = load_jsonl("fixtures/llm/fase_3_llm_diagnostics_v0_1.jsonl")

    deviating_case_ids = {
        row["case_id"] for row in events if row.get("deviation_type") != "sem_desvio"
    }
    metrics = {
        "synthetic_events": len(events),
        "synthetic_cases": len({row["case_id"] for row in events}),
        "deviating_cases": len(deviating_case_ids),
        "core_communications": len(communications),
        "phase3_communications": len(phase3_communications),
        "core_llm_fixture": len(core),
        "phase3_llm_fixture": len(phase3),
        "core_llm_validated": sum(
            row.get("_metadata", {}).get("validation_status") == "ok" for row in core
        ),
        "phase3_llm_validated": sum(
            row.get("_metadata", {}).get("validation_status") == "ok" for row in phase3
        ),
    }
    expected = {
        "synthetic_events": 2995,
        "synthetic_cases": 500,
        "deviating_cases": 150,
        "core_communications": 50,
        "phase3_communications": 100,
        "core_llm_fixture": 15,
        "phase3_llm_fixture": 40,
        "core_llm_validated": 15,
        "phase3_llm_validated": 40,
    }
    for name, expected_value in expected.items():
        if metrics[name] != expected_value:
            errors.append(f"{name}: expected {expected_value}, found {metrics[name]}")

    if {row.get("_metadata", {}).get("model") for row in core} != {"gpt-4.1-mini"}:
        errors.append("unexpected model in core LLM fixture")
    if {row.get("_metadata", {}).get("model") for row in phase3} != {"gpt-4.1-mini"}:
        errors.append("unexpected model in Phase 3 LLM fixture")
    errors.extend(validate_fixture(core, "core fixture"))
    errors.extend(validate_fixture(phase3, "Phase 3 fixture"))
    return metrics, errors


def prompt_controls() -> list[str]:
    errors: list[str] = []
    prompt_doc = (ROOT / "docs" / "prompts.md").read_text(encoding="utf-8")
    for marker in [
        "Prompt de sistema v0.1 — pipeline principal",
        "Prompt de sistema v0.1 — Fase 3",
        "Template do usuário v0.1 — pipeline principal",
        "Template do usuário v0.1 — Fase 3",
        "Regra Anti-Alucinacao",
        "sem_desvio",
    ]:
        if marker not in prompt_doc:
            errors.append(f"missing prompt documentation marker: {marker}")
    for script_name in ["generate_llm_diagnostics.py", "generate_phase3_llm_diagnostics.py"]:
        code = (ROOT / "src" / script_name).read_text(encoding="utf-8")
        for marker in ["SYSTEM_PROMPT", "case_id", "evidence_ids", "--reuse-jsonl"]:
            if marker not in code:
                errors.append(f"missing {marker} in {script_name}")
    return errors


def privacy_controls(paths: list[Path]) -> list[str]:
    errors: list[str] = []
    for path in paths:
        rel = relative(path)
        if path.suffix.lower() in FORBIDDEN_SUFFIXES:
            errors.append(f"forbidden publication format: {rel}")
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            errors.append(f"unexpected binary payload: {rel}")
            continue
        for label, pattern in PRIVATE_PATTERNS.items():
            if pattern.search(text):
                errors.append(f"privacy control '{label}' triggered in {rel}")
        for label, pattern in SECRET_PATTERNS.items():
            if pattern.search(text):
                errors.append(f"secret control '{label}' triggered in {rel}")
    return errors


def verify_manifest() -> None:
    errors: list[str] = []
    if not MANIFEST_JSON_PATH.exists() or not MANIFEST_TEXT_PATH.exists():
        raise SystemExit("Manifest files are missing. Run with --write first.")

    manifest = json.loads(MANIFEST_JSON_PATH.read_text(encoding="utf-8"))
    version = VERSION_PATH.read_text(encoding="utf-8").strip()
    if manifest.get("package_version") != version:
        errors.append("manifest package_version differs from VERSION")
    entries = manifest.get("files", [])
    if manifest.get("file_count") != len(entries):
        errors.append("manifest file_count is inconsistent")

    paths = discover_payload()
    manifest_paths = {entry.get("path") for entry in entries}
    discovered_paths = {relative(path) for path in paths}
    errors.extend(
        f"payload file missing from manifest: {path}"
        for path in sorted(discovered_paths - manifest_paths)
    )
    errors.extend(
        f"manifest path missing from payload: {path}"
        for path in sorted(manifest_paths - discovered_paths)
    )

    for entry in entries:
        rel = entry["path"]
        path = ROOT / rel
        if not path.exists():
            errors.append(f"missing file: {rel}")
            continue
        if path.stat().st_size != entry.get("size_bytes"):
            errors.append(f"size mismatch: {rel}")
        if sha256(path) != entry.get("sha256"):
            errors.append(f"hash mismatch: {rel}")

    expected_lines = [f"{entry['sha256']}  {entry['path']}" for entry in entries]
    actual_lines = MANIFEST_TEXT_PATH.read_text(encoding="utf-8").splitlines()
    if expected_lines != actual_lines:
        errors.append("text manifest differs from JSON manifest")

    ignore_text = (ROOT / ".gitignore").read_text(encoding="utf-8")
    for protected in ["key.txt", ".env", "results/"]:
        if protected not in ignore_text:
            errors.append(f"{protected} is not protected by .gitignore")

    metrics, semantic_errors = semantic_metrics()
    errors.extend(semantic_errors)
    errors.extend(prompt_controls())
    errors.extend(privacy_controls(paths))

    if errors:
        print("REPRODUCIBILITY_FAILED")
        for error in errors:
            print(f"- {error}")
        raise SystemExit(1)

    print("REPRODUCIBILITY_OK")
    print(f"package_version={version}")
    print(f"files={len(entries)}")
    for name, value in metrics.items():
        print(f"{name}={value}")


def main() -> None:
    args = parse_args()
    if args.write:
        write_manifest()
    else:
        verify_manifest()


if __name__ == "__main__":
    try:
        main()
    except (FileNotFoundError, KeyError, csv.Error, json.JSONDecodeError, ValueError) as exc:
        print("REPRODUCIBILITY_FAILED")
        print(f"- {type(exc).__name__}: {exc}")
        sys.exit(1)
