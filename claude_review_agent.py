#!/usr/bin/env python3
"""
claude-review : Agent CLI qui analyse une Pull Request GitHub et génère
une review structurée en Markdown.

Usage:
    claude-review --pr https://github.com/owner/repo/pull/123
    python claude_review_agent.py --pr https://github.com/owner/repo/pull/123 --output review.md
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any


GITHUB_API_BASE = "https://api.github.com"

SECRET_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"(?i)(api[_-]?key|secret|token|password)\s*=\s*['\"][A-Za-z0-9_\-]{12,}['\"]", "Clé ou secret potentiellement codé en dur"),
    (r"sk_(live|test)_[A-Za-z0-9]{16,}", "Clé Stripe détectée dans le diff"),
    (r"ghp_[A-Za-z0-9]{20,}", "Jeton personnel GitHub (ghp_) détecté"),
)

UNSAFE_CODE_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\beval\s*\(", "Appel `eval()` détecté — risque d'exécution de code arbitraire"),
    (r"\bexec\s*\(", "Appel `exec()` détecté — risque d'exécution de code arbitraire"),
    (r"subprocess\.[a-zA-Z_]+\([^)]*shell\s*=\s*True", "Exécution `subprocess` avec `shell=True` — risque d'injection shell"),
    (r"verify\s*=\s*False", "Désactivation de la vérification TLS (`verify=False`)"),
    (r"(?i)\bTODO\b|\bFIXME\b", "Marqueur `TODO`/`FIXME` introduit dans le diff"),
)


@dataclass
class PRInfo:
    """Données extraites d'une Pull Request GitHub."""

    repo_owner: str = ""
    repo_name: str = ""
    pr_number: int = 0
    title: str = ""
    body: str = ""
    author: str = ""
    state: str = ""
    base_branch: str = ""
    head_branch: str = ""
    files_changed: list[dict[str, Any]] = field(default_factory=list)
    diff_summary: str = ""
    additions: int = 0
    deletions: int = 0


def parse_pr_url(url: str) -> tuple[str, str, int]:
    """Extrait owner, repo et numéro de PR depuis une URL GitHub Pull Request."""
    pattern = r"github\.com/([^/]+)/([^/]+)/pull/(\d+)"
    match = re.search(pattern, (url or "").strip())
    if not match:
        raise ValueError(f"URL GitHub PR invalide : {url}")
    return match.group(1), match.group(2), int(match.group(3))


def fetch_json(url: str, token: str | None = None) -> Any:
    """Récupère une ressource JSON depuis l'API GitHub."""
    headers = {
        "Accept": "application/vnd.github.v3+json",
        "User-Agent": "claude-review-agent/1.1",
    }
    gh_token = (token or os.environ.get("GITHUB_TOKEN") or "").strip()
    if gh_token:
        headers["Authorization"] = f"Bearer {gh_token}"

    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")[:300]
        raise RuntimeError(f"Erreur API GitHub HTTP {exc.code} sur {url} : {body}") from exc


def get_pr_info(pr_url: str, token: str | None = None) -> PRInfo:
    """Récupère les métadonnées et fichiers modifiés d'une PR GitHub."""
    owner, repo, number = parse_pr_url(pr_url)
    info = PRInfo(repo_owner=owner, repo_name=repo, pr_number=number)

    pr_data = fetch_json(f"{GITHUB_API_BASE}/repos/{owner}/{repo}/pulls/{number}", token=token)
    info.title = str(pr_data.get("title") or "")
    info.body = str(pr_data.get("body") or "")
    info.state = str(pr_data.get("state") or "")
    info.author = str((pr_data.get("user") or {}).get("login") or "")
    info.base_branch = str((pr_data.get("base") or {}).get("ref") or "")
    info.head_branch = str((pr_data.get("head") or {}).get("ref") or "")
    info.additions = int(pr_data.get("additions") or 0)
    info.deletions = int(pr_data.get("deletions") or 0)

    files = fetch_json(f"{GITHUB_API_BASE}/repos/{owner}/{repo}/pulls/{number}/files?per_page=100", token=token)
    info.files_changed = [
        {
            "filename": str(f.get("filename") or ""),
            "status": str(f.get("status") or ""),
            "additions": int(f.get("additions") or 0),
            "deletions": int(f.get("deletions") or 0),
            "patch": str(f.get("patch") or "")[:4000],
        }
        for f in (files if isinstance(files, list) else [])
    ]

    info.diff_summary = (
        f"{len(info.files_changed)} fichier(s) modifié(s), "
        f"+{info.additions} ajout(s), -{info.deletions} suppression(s)"
    )
    return info


def analyze_pr(info: PRInfo) -> dict[str, Any]:
    """Analyse statique du diff et calcul des risques, suggestions et score de confiance."""
    risks: list[str] = []
    suggestions: list[str] = []

    filenames = [f["filename"] for f in info.files_changed]
    has_tests = any("test" in fn.lower() or "spec" in fn.lower() for fn in filenames)
    has_docs = any(fn.lower().endswith(".md") or "doc" in fn.lower() for fn in filenames)
    has_workflows = any(".github/workflows" in fn for fn in filenames)
    has_deps = any(
        fn.endswith(("package.json", "package-lock.json", "requirements.txt", "pyproject.toml", "Cargo.toml"))
        for fn in filenames
    )

    for f in info.files_changed:
        fn = f["filename"]
        patch = f.get("patch") or ""
        added_lines = [
            line[1:]
            for line in patch.splitlines()
            if line.startswith("+") and not line.startswith("+++")
        ]
        added_text = "\n".join(added_lines)

        for pattern, label in SECRET_PATTERNS:
            if re.search(pattern, added_text):
                risks.append(f"**Sécurité** dans `{fn}` : {label}.")

        for pattern, label in UNSAFE_CODE_PATTERNS:
            if re.search(pattern, added_text):
                risks.append(f"**Qualité / Sécurité** dans `{fn}` : {label}.")

        if f["deletions"] > 80 and f["additions"] < 15:
            risks.append(
                f"Suppression importante dans `{fn}` (-{f['deletions']}/+{f['additions']}) : vérifier qu'aucune logique critique n'est retirée."
            )
        if f["additions"] > 250:
            risks.append(
                f"Patch volumineux dans `{fn}` (+{f['additions']} lignes) : augmente le risque de régression."
            )

    if has_workflows:
        risks.append("Modification de workflow CI/CD (`.github/workflows`) : vérifier les permissions et secrets exposés.")
    if has_deps:
        risks.append("Modification des dépendances projet : vérifier la compatibilité et l'absence de CVE connues.")
    if not (info.body or "").strip():
        risks.append("Description de PR absente : le contexte fonctionnel et les cas limites ne sont pas documentés.")
    if not has_tests and (info.additions > 15 or any(fn.endswith((".py", ".ts", ".js", ".go", ".rs")) for fn in filenames)):
        risks.append("Aucun fichier de test modifié ou ajouté malgré des changements de code applicatif.")

    if not risks:
        risks.append("Aucun risque critique détecté par l'analyse statique des diffs.")

    # Suggestions ciblées
    if not has_tests:
        suggestions.append("Ajouter des tests unitaires ciblant les nouveaux comportements et les cas d'erreur.")
    if not has_docs and info.additions > 40:
        suggestions.append("Mettre à jour la documentation (`README.md` ou docstrings) si l'interface publique évolue.")
    if len(info.files_changed) > 12 or (info.additions + info.deletions) > 600:
        suggestions.append("Envisager de découper cette PR en sous-PR plus petites pour faciliter la relecture.")
    if not (info.body or "").strip():
        suggestions.append("Renseigner une description claire expliquant le pourquoi du changement et comment le tester.")
    suggestions.append("Vérifier que l'ensemble de la suite de tests et le linter passent avant le merge.")

    # Calcul du score de confiance (Low / Medium / High)
    total_changes = info.additions + info.deletions
    critical_risks = sum(1 for r in risks if "**Sécurité**" in r or "Suppression importante" in r)
    if critical_risks > 0 or total_changes > 800 or len(info.files_changed) > 20:
        confidence = "Low"
    elif has_tests and (info.body or "").strip() and total_changes <= 350 and len(risks) <= 2:
        confidence = "High"
    else:
        confidence = "Medium"

    return {
        "risks": risks,
        "suggestions": suggestions,
        "confidence": confidence,
    }


def generate_review_markdown(info: PRInfo) -> str:
    """Génère une review Markdown structurée conforme aux critères d'acceptation."""
    analysis = analyze_pr(info)
    file_count = len(info.files_changed)
    sample_files = ", ".join(f"`{f['filename']}`" for f in info.files_changed[:4])
    if file_count > 4:
        sample_files += f" (et {file_count - 4} autre(s))"

    sentence_1 = (
        f"La PR #{info.pr_number} (« {info.title} ») sur `{info.repo_owner}/{info.repo_name}` "
        f"modifie {file_count} fichier(s) ({sample_files or 'aucun fichier'}) pour un total de +{info.additions}/-{info.deletions} lignes."
    )
    if info.base_branch and info.head_branch:
        sentence_2 = (
            f"Elle propose de fusionner `{info.head_branch}` vers `{info.base_branch}`"
            + (f" (auteur : @{info.author})." if info.author else ".")
        )
    else:
        sentence_2 = f"État actuel de la PR : {info.state or 'inconnu'}."

    body_clean = " ".join((info.body or "").split())
    if body_clean:
        sentence_3 = f"Contexte décrit : {body_clean[:220]}{'...' if len(body_clean) > 220 else ''}"
    else:
        sentence_3 = "Aucune description détaillée n'a été fournie par l'auteur."

    lines = [
        f"# 🤖 Claude Review — PR #{info.pr_number} ({info.repo_owner}/{info.repo_name})",
        "",
        "## Summary of changes",
        f"{sentence_1} {sentence_2} {sentence_3}",
        "",
        "## Identified risks",
    ]
    for risk in analysis["risks"]:
        lines.append(f"- {risk}")

    lines.extend(["", "## Improvement suggestions"])
    for suggestion in analysis["suggestions"]:
        lines.append(f"- {suggestion}")

    lines.extend(
        [
            "",
            "## Confidence score",
            f"**{analysis['confidence']}**",
            "",
            "---",
            "_Review générée automatiquement par `claude-review` v1.1_",
        ]
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="claude-review",
        description="Analyse une Pull Request GitHub et génère une review Markdown structurée.",
    )
    parser.add_argument(
        "--pr",
        required=True,
        help="URL de la Pull Request GitHub (ex: https://github.com/owner/repo/pull/123)",
    )
    parser.add_argument(
        "--output",
        default=None,
        help="Fichier Markdown de sortie (défaut : stdout)",
    )
    parser.add_argument(
        "--token",
        default=None,
        help="Jeton GitHub optionnel (ou variable d'environnement GITHUB_TOKEN)",
    )
    args = parser.parse_args(argv)

    try:
        info = get_pr_info(args.pr, token=args.token)
        review_md = generate_review_markdown(info)
        if args.output:
            with open(args.output, "w", encoding="utf-8") as fh:
                fh.write(review_md + "\n")
            print(f"✅ Review écrite dans {args.output}")
        else:
            print(review_md)
        return 0
    except Exception as exc:
        print(f"❌ Erreur: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
