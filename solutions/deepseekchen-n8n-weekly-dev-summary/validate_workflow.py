#!/usr/bin/env python3
"""Structurally validate an n8n workflow JSON without running n8n.

Checks: required node fields, unique names/ids, resolvable connections, every
node reachable from a trigger, non-empty Code nodes, and balanced `{{ }}` in
every expression string. Exit 0 = valid, 1 = problems found, 2 = unreadable.

This is a shape check only. It parses the exported JSON; it does not import the
workflow into n8n or execute it, so it cannot catch runtime semantics such as
HTTP-response item splitting, `executeOnce`, or `alwaysOutputData`. The test
suite asserts those separately.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

TRIGGER_SUFFIXES = ("trigger", "webhook", "scheduleTrigger")
REQUIRED_NODE_FIELDS = ("name", "type", "typeVersion", "position")


def walk_strings(value, path="$"):
    if isinstance(value, str):
        yield path, value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield from walk_strings(item, f"{path}.{key}")
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from walk_strings(item, f"{path}[{index}]")


def validate(workflow: dict) -> list[str]:
    problems: list[str] = []
    nodes = workflow.get("nodes")
    if not isinstance(nodes, list) or not nodes:
        return ["workflow has no nodes"]

    names, ids = [], []
    for index, node in enumerate(nodes):
        label = node.get("name") or f"nodes[{index}]"
        for field in REQUIRED_NODE_FIELDS:
            if field not in node:
                problems.append(f"{label}: missing {field}")
        if node.get("name") in names:
            problems.append(f"duplicate node name {node.get('name')!r}")
        if node.get("id") in ids:
            problems.append(f"{label}: duplicate id {node.get('id')!r}")
        names.append(node.get("name"))
        ids.append(node.get("id"))
        position = node.get("position")
        if position is not None and (
            not isinstance(position, list) or len(position) != 2
        ):
            problems.append(f"{label}: position must be [x, y]")
        if node.get("type") == "n8n-nodes-base.code":
            code = (node.get("parameters") or {}).get("jsCode") or ""
            if not code.strip():
                problems.append(f"{label}: empty jsCode")
            elif "return" not in code:
                problems.append(f"{label}: jsCode never returns items")

    name_set = {name for name in names if isinstance(name, str)}
    adjacency: dict[str, set[str]] = {name: set() for name in name_set}

    connections = workflow.get("connections") or {}
    for source, spec in connections.items():
        if source not in name_set:
            problems.append(f"connection from unknown node {source!r}")
            continue
        for output in (spec or {}).get("main") or []:
            for link in output or []:
                target = (link or {}).get("node")
                if target not in name_set:
                    problems.append(f"{source}: connection to unknown node {target!r}")
                else:
                    adjacency[source].add(target)
                if (link or {}).get("type", "main") != "main":
                    problems.append(f"{source}: unsupported connection type {link.get('type')!r}")

    triggers = [
        name for name, node in zip(names, nodes)
        if isinstance(name, str) and any(str(node.get("type", "")).endswith(s) for s in TRIGGER_SUFFIXES)
    ]
    if not triggers:
        problems.append("workflow has no trigger node")
    else:
        reached: set[str] = set()
        queue = list(triggers)
        while queue:
            current = queue.pop()
            if current in reached:
                continue
            reached.add(current)
            queue.extend(adjacency.get(current, ()))
        for name in sorted(name_set - reached):
            problems.append(f"{name}: unreachable from a trigger")

    for node in nodes:
        for path, text in walk_strings(node, node.get("name") or "$"):
            if not text.startswith("="):
                continue
            opens, closes = text.count("{{"), text.count("}}")
            if opens != closes:
                problems.append(f"{path}: unbalanced expression braces ({opens} vs {closes})")

    return problems


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Validate an n8n workflow JSON file.")
    parser.add_argument("workflow", nargs="?",
                        default=str(Path(__file__).with_name("weekly-dev-summary.json")))
    args = parser.parse_args(argv)

    try:
        workflow = json.loads(Path(args.workflow).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        sys.stderr.write(f"cannot read workflow: {exc}\n")
        return 2

    problems = validate(workflow)
    if problems:
        for problem in problems:
            print(f"- {problem}")
        print(f"invalid: {len(problems)} problem(s)")
        return 1

    links = sum(
        len(output or [])
        for spec in (workflow.get("connections") or {}).values()
        for output in ((spec or {}).get("main") or [])
    )
    print(f"valid: {len(workflow['nodes'])} nodes, {links} links")
    return 0


if __name__ == "__main__":
    sys.exit(main())
