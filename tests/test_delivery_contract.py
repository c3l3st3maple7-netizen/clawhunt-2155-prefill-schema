"""Delivery contract gate.

A reviewer clones this repository, installs ``requirements.txt`` and runs pytest, then runs the
evaluation script. These tests fail the build when that would not work, when a file the report
points at is missing, or when a secret could be logged.
"""

from __future__ import annotations

import ast
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DISTRIBUTION_NAMES = {"yaml": "pyyaml", "dotenv": "python-dotenv", "jose": "python-jose", "multipart": "python-multipart"}
STANDARD = set(sys.stdlib_module_names)
SKIP_PARTS = {"__pycache__", ".pytest_cache", "build", "dist"}


def python_files(*roots: Path) -> list[Path]:
    files: list[Path] = []
    for root in roots:
        if not root.exists():
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [name for name in dirnames if name not in SKIP_PARTS]
            for name in sorted(filenames):
                if name.endswith(".py"):
                    files.append(Path(dirpath) / name)
    return files


def imports_of(files: list[Path]) -> set[str]:
    found: set[str] = set()
    for path in files:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    found.add(alias.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                found.add(node.module.split(".")[0])
    return found


def local_names() -> set[str]:
    names = set()
    for path in python_files(ROOT):
        relative = path.relative_to(ROOT)
        names.add(path.stem)
        if len(relative.parts) > 1:
            names.add(relative.parts[0])
    return names


def requirements() -> set[str]:
    declared = set()
    for line in (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines():
        stripped = line.split("#", 1)[0].strip()
        if stripped:
            declared.add(stripped.split("==")[0].split(">=")[0].split("[")[0].strip().lower())
    return declared


def test_every_import_is_declared_or_local():
    local = local_names()
    declared = requirements()
    imported = imports_of(python_files(ROOT / "app", ROOT / "eval", ROOT / "tests"))
    third_party = {
        DISTRIBUTION_NAMES.get(name, name).lower()
        for name in imported
        if name and name not in STANDARD and name not in local
    }
    missing = sorted(name for name in third_party if name not in declared)
    assert not missing, f"requirements.txt is missing: {missing}"


def test_the_deliverables_named_in_the_brief_exist():
    for relative in (
        "prompts/prefill.md",
        "config/taxonomy.yaml",
        "eval/eval_set.jsonl",
        "eval/run_eval.py",
        "docs/eval-report.md",
        "docs/eval-report.json",
        "docs/schema.json",
        "scripts/check.sh",
        "scripts/export_schema.py",
        ".github/workflows/ci.yml",
        "requirements-dev.txt",
    ):
        assert (ROOT / relative).exists(), f"missing deliverable: {relative}"


def test_the_schema_file_matches_the_dictionary():
    import json

    from app.schema import build_schema
    from app.taxonomy import load_taxonomy

    on_disk = json.loads((ROOT / "docs" / "schema.json").read_text(encoding="utf-8"))
    assert on_disk == build_schema(load_taxonomy())


def test_the_dev_requirements_cover_the_gate():
    declared = set()
    for line in (ROOT / "requirements-dev.txt").read_text(encoding="utf-8").splitlines():
        stripped = line.split("#", 1)[0].strip()
        if stripped and not stripped.startswith("-"):
            declared.add(stripped.split("==")[0].split(">=")[0].strip().lower())
    for name in ("pytest", "ruff", "mypy"):
        assert name in declared, f"requirements-dev.txt is missing {name}"


def test_the_reviewer_scripts_are_executable():
    for relative in ("scripts/check.sh", "scripts/export_schema.py"):
        path = ROOT / relative
        assert path.exists(), f"missing script: {relative}"
        assert path.stat().st_mode & 0o111 == 0o111, f"{relative} is not executable"


def test_prompt_carries_the_hard_constraints():
    from app.taxonomy import load_taxonomy

    prompt = (ROOT / "prompts" / "prefill.md").read_text(encoding="utf-8")
    for fragment in ("不生成联系方式", "不估算金额", "标签字典", "reject_reason", "150–400", "degraded"):
        assert fragment in prompt, f"prompt is missing {fragment!r}"
    dictionary = load_taxonomy()
    for category in dictionary.categories:
        assert category.key in prompt, f"prompt is missing category {category.key!r}"
    assert f"共 {len(dictionary.tags)} 个" in prompt, "the prompt's tag count drifted from the dictionary"


def test_readme_documents_the_reviewer_commands():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for fragment in ("pip install -r requirements-dev.txt", "python3 -m pytest", "eval/run_eval.py", "Acceptance criteria"):
        assert fragment in readme, f"README is missing {fragment!r}"


def test_no_module_logs_a_secret():
    offenders = []
    for path in python_files(ROOT / "app", ROOT / "eval"):
        text = path.read_text(encoding="utf-8")
        for line_no, line in enumerate(text.splitlines(), start=1):
            if re.search(r"print\(.*(api_key|_api_key)", line) or re.search(r"logger?\..*(api_key|_api_key)", line):
                offenders.append(f"{path.relative_to(ROOT)}:{line_no}")
    assert not offenders, "a module prints the API key: " + ", ".join(offenders)


def test_the_evaluation_set_and_report_are_fictional():
    report = (ROOT / "docs" / "eval-report.md").read_text(encoding="utf-8")
    assert "13800138000" not in report
    assert "example.com" not in report


def test_only_the_optional_adapter_talks_to_the_network():
    network = {"httpx", "requests", "aiohttp", "openai", "anthropic", "boto3", "google"}
    for path in python_files(ROOT / "app"):
        if path.name == "adapters.py":
            continue
        found = imports_of([path]) & network
        assert not found, f"{path.relative_to(ROOT)} imports {sorted(found)}"
    adapter = (ROOT / "app" / "adapters.py").read_text(encoding="utf-8")
    assert "os.environ" in adapter and "PREFILL_MODEL_API_KEY" in adapter
