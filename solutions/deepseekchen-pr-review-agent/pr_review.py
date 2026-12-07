#!/usr/bin/env python3
"""Structured PR review agent: unified diff in, schema-valid JSON out.

The model is asked for JSON, then every answer is validated against
`schema/review.schema.json`. An invalid answer is retried once with the
validator's errors pasted back into the prompt; after that the CLI fails
instead of printing prose a CI job would have to parse.

Examples:
    git diff main...HEAD | python3 pr_review.py
    python3 pr_review.py --diff pr.diff --output review.json
    python3 pr_review.py --pr https://github.com/owner/repo/pull/123 --format markdown
    claude-review --pr https://github.com/owner/repo/pull/123 --provider anthropic

`--provider stub` runs the deterministic heuristic reviewer, so the schema
path and the tests work with no API key and no network.

Exit codes: 0 valid review, 1 model output never validated, 2 bad input.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_SCHEMA = HERE / "schema" / "review.schema.json"
DEFAULT_PROMPT = HERE / "prompts" / "system.md"

SEVERITY_RANK = {"blocker": 0, "major": 1, "minor": 2, "nit": 3}


class ReviewError(Exception):
    def __init__(self, message: str, errors: list[str] | None = None):
        super().__init__(message)
        self.errors = errors or []


# --------------------------------------------------------------------------- #
# diff parsing
# --------------------------------------------------------------------------- #

HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def added_lines(diff: str) -> list[dict]:
    """Every added line as {file, line, text}; `line` is the NEW file number.

    Hunk counters decide what is a hunk body, so an added line whose text
    begins with "+++ " (Hugo front matter, stray markers) is data, not a file
    header.  File headers are only recognised outside a hunk.
    """
    out: list[dict] = []
    current: str | None = None
    lineno = 0
    old_left = new_left = 0
    for raw in diff.splitlines():
        match = HUNK.match(raw)
        if match:
            old_left = int(match.group(2) or 1)
            new_left = int(match.group(4) or 1)
            lineno = int(match.group(3))
            continue
        if old_left or new_left:
            # hunk body: '+' adds, '-' removes, '\\' is the no-newline marker
            if raw.startswith("\\"):
                continue
            if raw.startswith("+"):
                out.append({"file": current, "line": lineno, "text": raw[1:]})
                lineno += 1
                new_left -= 1
            elif raw.startswith("-"):
                old_left -= 1
            else:
                lineno += 1
                old_left -= 1
                new_left -= 1
            continue
        if raw.startswith("+++ "):
            target = raw[4:].strip()
            current = None if target == "/dev/null" else re.sub(r"^b/", "", target)
    return out


# --------------------------------------------------------------------------- #
# a deliberately small JSON-schema subset: enough for review.schema.json
# --------------------------------------------------------------------------- #

def _type_ok(value, expected: str) -> bool:
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "string":
        return isinstance(value, str)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "null":
        return value is None
    return True


def validate(instance, schema: dict, path: str = "$") -> list[str]:
    """Return human-readable violations; empty list means valid."""
    if not isinstance(schema, dict):
        return []

    if "type" in schema:
        allowed = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        if not any(_type_ok(instance, kind) for kind in allowed):
            return [f"{path}: expected {'/'.join(allowed)}, got {type(instance).__name__}"]

    errors: list[str] = []

    if "enum" in schema and instance not in schema["enum"]:
        errors.append(f"{path}: {instance!r} is not one of {schema['enum']}")
    if "const" in schema and instance != schema["const"]:
        errors.append(f"{path}: expected {schema['const']!r}")

    if isinstance(instance, str):
        if "minLength" in schema and len(instance) < schema["minLength"]:
            errors.append(f"{path}: shorter than {schema['minLength']} characters")
        if "maxLength" in schema and len(instance) > schema["maxLength"]:
            errors.append(f"{path}: longer than {schema['maxLength']} characters")
        if "pattern" in schema and not re.search(schema["pattern"], instance):
            errors.append(f"{path}: does not match {schema['pattern']}")

    if isinstance(instance, int) and not isinstance(instance, bool):
        if "minimum" in schema and instance < schema["minimum"]:
            errors.append(f"{path}: {instance} < minimum {schema['minimum']}")
        if "maximum" in schema and instance > schema["maximum"]:
            errors.append(f"{path}: {instance} > maximum {schema['maximum']}")

    if isinstance(instance, list):
        if "minItems" in schema and len(instance) < schema["minItems"]:
            errors.append(f"{path}: fewer than {schema['minItems']} items")
        if "maxItems" in schema and len(instance) > schema["maxItems"]:
            errors.append(f"{path}: more than {schema['maxItems']} items")
        if "items" in schema:
            for index, item in enumerate(instance):
                errors.extend(validate(item, schema["items"], f"{path}[{index}]"))

    if isinstance(instance, dict):
        required = schema.get("required", [])
        for key in required:
            if key not in instance:
                errors.append(f"{path}: missing required property {key!r}")
        properties = schema.get("properties", {})
        for key, value in instance.items():
            if key in properties:
                errors.extend(validate(value, properties[key], f"{path}.{key}"))
            elif schema.get("additionalProperties") is False:
                errors.append(f"{path}: unexpected property {key!r}")

    return errors


# --------------------------------------------------------------------------- #
# model output -> JSON
# --------------------------------------------------------------------------- #

FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.S)


def extract_json(text: str):
    """Accept bare JSON, fenced JSON, or JSON wrapped in prose."""
    fenced = FENCE.search(text or "")
    candidate = (fenced.group(1) if fenced else text or "").strip()
    try:
        return json.loads(candidate)
    except json.JSONDecodeError:
        pass

    start = candidate.find("{")
    if start == -1:
        raise ReviewError("model output contains no JSON object")
    depth = 0
    in_string = False
    escaped = False
    for index in range(start, len(candidate)):
        char = candidate[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(candidate[start : index + 1])
                except json.JSONDecodeError as exc:
                    raise ReviewError(f"model output is not valid JSON: {exc}") from exc
    raise ReviewError("model output has an unbalanced JSON object")


# --------------------------------------------------------------------------- #
# deterministic reviewer (provider=stub): no key, no network, still useful
# --------------------------------------------------------------------------- #

STUB_RULES = [
    (re.compile(r"\beval\s*\("), "blocker", "security",
     "eval() runs attacker-controlled code", "Use ast.literal_eval() or an explicit parser."),
    (re.compile(r"\bexec\s*\("), "major", "security",
     "exec() runs arbitrary code", "Call a function or use a dispatch table."),
    (re.compile(r"shell\s*=\s*True"), "blocker", "security",
     "shell=True lets untrusted input reach a shell", "Pass an argument list and keep shell=False."),
    (re.compile(r"(?i)\b(password|secret|api[_-]?key|token)\s*=\s*[\"'][^\"']{8,}"),
     "blocker", "security", "hardcoded credential in the diff",
     "Read it from the environment and rotate the leaked value."),
    (re.compile(r"except\s*:"), "major", "correctness",
     "bare except swallows KeyboardInterrupt and real bugs", "Catch the specific exception."),
    (re.compile(r"\bprint\s*\("), "nit", "style",
     "print() left in library code", "Use logging."),
    (re.compile(r"\b(TODO|FIXME|XXX)\b"), "minor", "docs",
     "unfinished marker in new code", "Track it in an issue or finish it."),
    (re.compile(r"requests\.(?:get|post|put|delete)\((?![^)]*timeout)"), "minor", "performance",
     "request has no timeout and can hang the caller", "Pass timeout="),
    (re.compile(r"\bassert\s+(?!.*\bself\.assert)"), "nit", "tests",
     "assert is stripped under python -O", "Use self.assert* in tests, or an explicit raise."),
]

SECRET_FILES = re.compile(r"(^|/)(\.env(\..*)?|id_rsa|credentials\.json)$")


def stub_review(diff: str) -> dict:
    """Heuristic review with the same shape the model must produce."""
    lines = added_lines(diff)
    findings: list[dict] = []
    seen: set[tuple] = set()

    for item in lines:
        if SECRET_FILES.search(item["file"]):
            key = (item["file"], item["line"], "secret-file")
            if key not in seen:
                seen.add(key)
                findings.append({
                    "severity": "blocker", "file": item["file"], "line": item["line"],
                    "category": "security", "message": "environment/credential file is committed",
                    "suggestion": "Add it to .gitignore and rotate anything it contains.",
                })
        for pattern, severity, category, message, suggestion in STUB_RULES:
            # pytest test files use bare assert by design; that rule only
            # makes sense outside a tests/ directory (python -O stripping).
            if (
                category == "tests"
                and "assert is stripped" in message
                and "test" in item["file"].lower()
            ):
                continue
            if pattern.search(item["text"]):
                key = (item["file"], item["line"], message)
                if key in seen:
                    continue
                seen.add(key)
                findings.append({
                    "severity": severity, "file": item["file"], "line": item["line"],
                    "category": category, "message": message, "suggestion": suggestion,
                })

    findings.sort(key=lambda f: (SEVERITY_RANK[f["severity"]], f["file"], f["line"]))
    findings = findings[:50]

    has_blocking = any(f["severity"] in ("blocker", "major") for f in findings)
    if has_blocking:
        verdict = "request_changes"
    elif findings:
        verdict = "comment"
    else:
        verdict = "approve"

    files = len({item["file"] for item in lines})
    summary = (
        f"{len(findings)} finding(s) across {files} changed file(s) "
        f"({len(lines)} added line(s))."
    )
    if has_blocking:
        worst = next(f for f in findings if f["severity"] in ("blocker", "major"))
        summary += f" Worst: {worst['severity']} in {worst['file']}:{worst['line']} — {worst['message']}."
    elif not findings:
        summary += " No blocking issue found by the heuristic reviewer."

    return {"verdict": verdict, "summary": summary, "findings": findings}


# --------------------------------------------------------------------------- #
# providers
# --------------------------------------------------------------------------- #

def anthropic_provider(prompt: str, model: str) -> str:
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise ReviewError("ANTHROPIC_API_KEY is not set; use --provider stub for offline runs")
    body = json.dumps({
        "model": model,
        "max_tokens": 4000,
        "messages": [{"role": "user", "content": prompt}],
    }).encode("utf-8")
    request = urllib.request.Request(
        "https://api.anthropic.com/v1/messages",
        data=body,
        headers={
            "content-type": "application/json",
            "x-api-key": key,
            "anthropic-version": "2023-06-01",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise ReviewError(f"anthropic API returned {exc.code}: {exc.read()[:400]!r}") from exc
    except urllib.error.URLError as exc:
        raise ReviewError(f"cannot reach api.anthropic.com: {exc.reason}") from exc

    blocks = payload.get("content") or []
    text = "".join(block.get("text", "") for block in blocks if block.get("type") == "text")
    if not text.strip():
        raise ReviewError("anthropic API returned no text")
    return text


# --------------------------------------------------------------------------- #
# the loop that makes the output trustworthy
# --------------------------------------------------------------------------- #

def build_prompt(diff: str, system: str, max_chars: int) -> str:
    if len(diff) > max_chars:
        head = diff[: max_chars // 2]
        tail = diff[-max_chars // 2 :]
        diff = f"{head}\n\n[... {len(diff) - max_chars} characters omitted ...]\n\n{tail}"
    return f"{system}\n\nReview this diff:\n\n```diff\n{diff}\n```\n"


def enforce_verdict(review: dict) -> dict:
    """The prompt asks for this, but do not trust it: fix the label if needed."""
    blocking = any(f["severity"] in ("blocker", "major") for f in review["findings"])
    if blocking and review["verdict"] != "request_changes":
        review["verdict"] = "request_changes"
    return review


def review(diff: str, provider, schema: dict, system: str, max_chars: int = 120_000,
           attempts: int = 2) -> dict:
    if len(diff) > max_chars:
        sys.stderr.write(
            f"warning: diff is {len(diff)} characters; the prompt keeps the "
            f"first and last {max_chars // 2} characters\n"
        )
    base = build_prompt(diff, system, max_chars)
    problems: list[str] = []

    for _ in range(attempts):
        prompt = base
        if problems:
            prompt += (
                "\n\nYour previous answer was rejected by the schema validator:\n"
                + "\n".join(f"- {problem}" for problem in problems)
                + "\nReturn the corrected JSON object only."
            )
        raw = provider(prompt)
        data = extract_json(raw)
        problems = validate(data, schema)
        if not problems:
            return enforce_verdict(data)

    raise ReviewError("model output failed schema validation", problems)


# --------------------------------------------------------------------------- #
# rendering + PR fetching
# --------------------------------------------------------------------------- #

VERDICT_BADGE = {
    "approve": "✅ Approve",
    "comment": "💬 Comment",
    "request_changes": "❌ Request changes",
}


def confidence(review: dict) -> str:
    """High / Medium / Low from the worst finding, not from the model's mood."""
    severities = {finding["severity"] for finding in review["findings"]}
    if "blocker" in severities:
        return "Low"
    if "major" in severities:
        return "Medium"
    return "High"


def render_markdown(review: dict, meta: dict | None = None) -> str:
    """The review comment the issue asks for: summary, risks, suggestions, confidence."""
    lines = [f"## AI review — {VERDICT_BADGE.get(review['verdict'], review['verdict'])}", ""]
    if meta and meta.get("title"):
        suffix = f" — {meta['title']}"
        if meta.get("url"):
            lines.append(f"**PR:** [{meta['url']}]({meta['url']}){suffix}")
        else:
            lines.append(f"**PR:**{suffix}")
        lines.append("")

    lines += ["### Summary of changes", "", review["summary"].strip(), ""]

    risks = [f for f in review["findings"] if f["severity"] in ("blocker", "major")]
    lines += ["### Risks", ""]
    if risks:
        for finding in risks:
            lines.append(
                f"- **{finding['severity']}** — `{finding['file']}:{finding['line']}` "
                f"({finding['category']}): {finding['message']}"
            )
    else:
        lines.append("- none found")
    lines.append("")

    suggestions = [f for f in review["findings"] if f["severity"] in ("minor", "nit")]
    lines += ["### Suggestions", ""]
    if suggestions:
        for finding in suggestions:
            text = finding.get("suggestion") or finding["message"]
            lines.append(f"- `{finding['file']}:{finding['line']}` — {text}")
    else:
        lines.append("- none")
    lines.append("")

    lines += [
        f"### Confidence: **{confidence(review)}**",
        "",
        f"_{len(review['findings'])} finding(s); verdict `{review['verdict']}`._",
    ]
    return "\n".join(lines) + "\n"


PR_URL_RE = re.compile(r"^https?://github\.com/([^/]+)/([^/]+)/pull/(\d+)")


def fetch_pr_diff(url: str) -> tuple[str, dict]:
    """Fetch a public PR's diff (GITHUB_TOKEN raises the rate limit / unlocks private)."""
    match = PR_URL_RE.match(url.strip())
    if not match:
        raise ReviewError("--pr expects https://github.com/owner/repo/pull/N")
    owner, repo, number = match.groups()
    api = f"https://api.github.com/repos/{owner}/{repo}/pulls/{number}"
    headers = {"User-Agent": "pr-review-agent", "Accept": "application/vnd.github.v3.diff"}
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"

    try:
        diff_request = urllib.request.Request(api, headers=headers)
        with urllib.request.urlopen(diff_request, timeout=60) as response:
            diff = response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        raise ReviewError(f"GitHub returned {exc.code} for {api}") from exc
    except urllib.error.URLError as exc:
        raise ReviewError(f"cannot reach api.github.com: {exc.reason}") from exc

    meta = {"title": "", "url": url.strip()}
    try:
        meta_request = urllib.request.Request(
            api, headers={**headers, "Accept": "application/vnd.github+json"}
        )
        with urllib.request.urlopen(meta_request, timeout=30) as response:
            payload = json.loads(response.read().decode("utf-8"))
        meta["title"] = payload.get("title") or ""
        meta["url"] = payload.get("html_url") or meta["url"]
    except (urllib.error.URLError, json.JSONDecodeError):
        pass  # the diff is what matters; the title is decoration

    return diff, meta


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def read_diff(path: str) -> str:
    if path == "-":
        return sys.stdin.read()
    return Path(path).read_text(encoding="utf-8", errors="replace")


def load_text_file(path: str, what: str) -> str | None:
    """Read a required UTF-8 file, including Windows files saved with a BOM."""
    try:
        return Path(path).read_text(encoding="utf-8-sig")
    except OSError as exc:
        sys.stderr.write(f"error: cannot read {what} {path}: {exc}\n")
        return None


def load_json_file(path: str, what: str) -> dict | None:
    text = load_text_file(path, what)
    if text is None:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        sys.stderr.write(f"error: {what} {path} is not valid JSON: {exc}\n")
        return None


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Review a diff or a PR into a review comment.")
    parser.add_argument("--pr", metavar="URL",
                        help="review a PR: https://github.com/owner/repo/pull/123")
    parser.add_argument("--diff", default=None, help="diff file, or - for stdin")
    parser.add_argument("--provider", choices=["stub", "anthropic"], default="stub")
    parser.add_argument("--model", default="claude-sonnet-4-5")
    parser.add_argument("--format", choices=["json", "markdown"], default="json")
    parser.add_argument("--schema", default=str(DEFAULT_SCHEMA))
    parser.add_argument("--output", "-o", help="write the review here instead of stdout")
    parser.add_argument("--max-chars", type=int, default=120_000)
    args = parser.parse_args(argv)

    meta = None
    try:
        if args.pr:
            diff, meta = fetch_pr_diff(args.pr)
        else:
            diff = read_diff(args.diff or "-")
    except ReviewError as exc:
        sys.stderr.write(f"{exc}\n")
        return 2
    except OSError as exc:
        sys.stderr.write(f"cannot read diff: {exc}\n")
        return 2
    if not diff.strip():
        sys.stderr.write("empty diff\n")
        return 2

    schema = load_json_file(args.schema, "schema")
    if schema is None:
        return 2
    system = load_text_file(DEFAULT_PROMPT, "system prompt")
    if system is None:
        return 2

    if args.provider == "stub":
        provider = lambda _prompt: json.dumps(stub_review(diff))
    else:
        provider = lambda prompt: anthropic_provider(prompt, args.model)

    try:
        result = review(diff, provider, schema, system, args.max_chars)
    except ReviewError as exc:
        sys.stderr.write(f"{exc}\n")
        for problem in exc.errors:
            sys.stderr.write(f"  - {problem}\n")
        return 1

    text = (
        render_markdown(result, meta)
        if args.format == "markdown"
        else json.dumps(result, indent=2, ensure_ascii=False) + "\n"
    )
    if args.output:
        Path(args.output).write_text(text, encoding="utf-8")
        sys.stderr.write(f"wrote {args.output}\n")
    else:
        # Emit UTF-8 regardless of the console codec: the markdown renderer
        # uses ⚠/✅ badges and cp936 consoles raise UnicodeEncodeError on write.
        try:
            sys.stdout.buffer.write(text.encode("utf-8", "replace"))
            sys.stdout.buffer.flush()
        except (AttributeError, OSError):
            sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
