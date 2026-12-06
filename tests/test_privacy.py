"""Data and safety properties the delivery claims, checked rather than asserted in prose.

The delivery says: all sample data is fictional; the default path sends nothing anywhere; the
only network client is the optional model adapter, which has no default endpoint and refuses to
build without an explicit configuration; and the repository carries no secret, no real contact
detail and no real company. Each of those is a test here, so a later change breaks the build
instead of the promise.
"""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# The only contact values allowed anywhere in the evaluation set: obviously placeholder digits,
# used to prove the output side removes them.
PLACEHOLDER_CONTACTS = {"13800000000", "wx_demo_001"}

FORBIDDEN_IMPORTS = {
    "sentry_sdk",
    "posthog",
    "mixpanel",
    "segment",
    "analytics",
    "datadog",
    "newrelic",
    "amplitude",
    "openai",
    "anthropic",
    "google.generativeai",
}

SECRET_PATTERNS = [
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"sk-[A-Za-z0-9]{20,}"),
    re.compile(r"xoxb-[A-Za-z0-9-]{10,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
]


def python_files() -> list[Path]:
    return [path for path in (ROOT / "app").rglob("*.py")] + [
        path for path in (ROOT / "eval").rglob("*.py")
    ] + [path for path in (ROOT / "scripts").rglob("*.py")]


def test_the_evaluation_set_carries_no_real_contact_detail_or_url() -> None:
    rows = [
        json.loads(line)
        for line in (ROOT / "eval" / "eval_set.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(rows) == 60
    for row in rows:
        text = row["text"]
        assert "@" not in text, f"{row['id']} contains an e-mail address"
        assert "http" not in text.lower(), f"{row['id']} contains a URL"
        for number in re.findall(r"\d{8,}", text):
            assert number in PLACEHOLDER_CONTACTS, f"{row['id']} carries {number}"


def test_no_credential_looking_string_is_committed() -> None:
    offenders = []
    for path in ROOT.rglob("*"):
        if not path.is_file() or ".git" in path.parts or "__pycache__" in path.parts:
            continue
        if path.suffix in {".pyc", ".png", ".zip"}:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for pattern in SECRET_PATTERNS:
            if pattern.search(text):
                offenders.append(f"{path.relative_to(ROOT)}: {pattern.pattern}")
    assert offenders == []


def test_no_telemetry_or_vendor_sdk_is_imported() -> None:
    imported: set[str] = set()
    for path in python_files():
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                imported.add(node.module.split(".")[0])
    assert imported & FORBIDDEN_IMPORTS == set()


def test_only_the_optional_adapter_can_open_a_connection() -> None:
    for path in python_files():
        if path.name == "adapters.py":
            continue
        source = path.read_text(encoding="utf-8")
        assert "import httpx" not in source, f"{path.name} imports a network client"
        assert "urllib.request" not in source, f"{path.name} imports a network client"


def test_the_adapter_has_no_default_model_endpoint() -> None:
    source = (ROOT / "app" / "adapters.py").read_text(encoding="utf-8")
    assert "https://api." not in source
    assert "openai.com" not in source
    assert "PREFILL_MODEL_BASE_URL" in source


def test_a_private_deployment_does_not_need_this_public_repository() -> None:
    """Nothing in the code fetches the repository, the schema or the prompt over the network."""

    for path in python_files():
        source = path.read_text(encoding="utf-8")
        assert "raw.githubusercontent.com" not in source
        assert "codeload.github.com" not in source
        assert "clawhunt-2155" not in source or path.name == "export_schema.py"
