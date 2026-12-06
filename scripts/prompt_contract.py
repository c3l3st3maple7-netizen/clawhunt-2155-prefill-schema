#!/usr/bin/env python3
"""Check that the prompt file, the dictionary and the JSON Schema agree.

    python3 scripts/prompt_contract.py --check          # exit 1 on any drift
    python3 scripts/prompt_contract.py --dump docs/system-prompt.txt

Why this exists: the prompt is the artifact the task asks for, and a prompt that lists nine
fields while the schema requires ten (or drops a category, or keeps a tag the enum refuses)
would make a compliant model fail validation. `--check` fails the build on that drift, so the
prompt cannot quietly fall out of sync with `docs/schema.json` / `config/taxonomy.yaml`.

`--dump` writes the exact system message `OpenAICompatibleModel` sends — prompt file, tag
dictionary, category keywords and the generated schema — without needing any credentials.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import PROMPT_VERSION  # noqa: E402
from app.adapters import PROMPT_PATH, build_system_prompt  # noqa: E402
from app.schema import build_schema  # noqa: E402
from app.taxonomy import load_taxonomy  # noqa: E402

# Sentences the task requires of the prompt, in the words the prompt uses to state them.
REQUIRED_CONSTRAINTS = {
    "only rewrite, never invent": "不得编造",
    "no contact details in the output": "不生成联系方式",
    "remove contact details found in the source": "删掉",
    "keep a source amount verbatim": "原样保留",
    "tags come from the dictionary": "标签字典",
    "title length": "30",
    "description length": "150",
    "invalid input returns type null": "reject_reason",
    "draft is editable, never published": "草稿",
}


def check() -> list[str]:
    taxonomy = load_taxonomy()
    prompt = PROMPT_PATH.read_text(encoding="utf-8")
    schema = build_schema(taxonomy)
    problems: list[str] = []

    if PROMPT_VERSION not in prompt:
        problems.append(f"prompt version {PROMPT_VERSION} does not appear in {PROMPT_PATH.name}")

    required = schema.get("required", [])
    for field in required:
        if field not in prompt:
            problems.append(f"schema field '{field}' is required but missing from the prompt")

    properties = schema.get("properties", {})
    for name in properties:
        if name not in prompt:
            problems.append(f"schema property '{name}' is not described in the prompt")

    for category in taxonomy.categories:
        if category.key not in prompt:
            problems.append(f"category '{category.key}' is missing from the prompt")

    # The category table in the prompt must list exactly the dictionary's keys.
    table_keys = set()
    in_table = False
    for line in prompt.splitlines():
        if line.startswith("| category |"):
            in_table = True
            continue
        if in_table:
            if not line.startswith("|"):
                break
            cell = line.split("|")[1].strip()
            if cell and set(cell) != {"-"}:
                table_keys.add(cell)
    dictionary_keys = {category.key for category in taxonomy.categories}
    if table_keys != dictionary_keys:
        problems.append(
            "the prompt's category table is "
            f"{sorted(table_keys)}, the dictionary has {sorted(dictionary_keys)}"
        )

    for tag in taxonomy.tag_names():
        if tag not in prompt and tag not in taxonomy.tags:
            problems.append(f"tag '{tag}' is missing from the prompt")

    for label, needle in REQUIRED_CONSTRAINTS.items():
        if needle not in prompt:
            problems.append(f"constraint '{label}' is not stated in the prompt ('{needle}')")

    # The assembled system message must carry the schema itself, not just describe it.
    system_prompt = build_system_prompt(prompt, taxonomy)
    if '"additionalProperties": false' not in system_prompt:
        problems.append("the assembled system prompt does not carry the closed schema")
    for tag in taxonomy.tag_names():
        if tag not in system_prompt:
            problems.append(f"tag '{tag}' is missing from the assembled system prompt")

    # The committed schema file is generated from the same dictionary.
    committed = json.loads((ROOT / "docs" / "schema.json").read_text(encoding="utf-8"))
    if committed != schema:
        problems.append("docs/schema.json is not what build_schema() produces — run scripts/export_schema.py")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--dump", default=None, metavar="PATH")
    arguments = parser.parse_args(argv)

    if arguments.dump:
        taxonomy = load_taxonomy()
        text = build_system_prompt(PROMPT_PATH.read_text(encoding="utf-8"), taxonomy)
        target = Path(arguments.dump)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        print(f"wrote {target} ({len(text)} characters)")

    problems = check()
    for problem in problems:
        print(f"FAIL {problem}")
    if problems:
        return 1
    print(
        f"prompt contract ok: {len(load_taxonomy().categories)} categories, "
        f"{len(load_taxonomy().tags)} tags, {len(build_schema(load_taxonomy()).get('required', []))} "
        f"required fields, version {PROMPT_VERSION}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
