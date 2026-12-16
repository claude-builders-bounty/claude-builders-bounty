# `claude-review` — Agent CLI de Revue Automatique de Pull Request

Agent léger en Python (zéro dépendance externe) permettant d'analyser n'importe quelle Pull Request GitHub et de produire un commentaire de revue structuré en Markdown.

## Fonctionnalités

- Récupération des métadonnées et du diff par fichier via l'API REST GitHub.
- Analyse statique des risques (secrets potentiels, appels `eval`/`exec`, `subprocess(..., shell=True)`, `verify=False`, suppressions massives, absence de tests ou de description, modifications CI/CD ou dépendances).
- Sortie Markdown normalisée :
  - `## Summary of changes` (2–3 phrases)
  - `## Identified risks` (liste)
  - `## Improvement suggestions` (liste)
  - `## Confidence score` (`Low` / `Medium` / `High`)

## Installation

Python 3.10+ requis (bibliothèque standard uniquement).

```bash
# Exécution directe
python claude_review_agent.py --pr https://github.com/owner/repo/pull/123
```

Pour installer la commande CLI `claude-review` (ou via un lien/alias) :

```bash
# Optionnel : token GitHub pour les dépôts privés ou éviter les limites de débit
export GITHUB_TOKEN=ghp_votre_token
python claude_review_agent.py --pr https://github.com/owner/repo/pull/123 --output review.md
```

## Workflow GitHub Actions (`.github/workflows/claude-review.yml`)

```yaml
name: Claude PR Review
on:
  pull_request:
    types: [opened, synchronize]

jobs:
  review:
    runs-on: ubuntu-latest
    permissions:
      pull-requests: write
      contents: read
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - name: Run claude-review
        env:
          GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}
        run: |
          python claude_review_agent.py \
            --pr "https://github.com/${{ github.repository }}/pull/${{ github.event.pull_request.number }}" \
            --output pr_review.md
      - name: Post PR Comment
        uses: marocchino/sticky-pull-request-comment@v2
        with:
          path: pr_review.md
```

## Tests unitaires

```bash
python -m unittest test_claude_review_agent.py -v
```

## Exemples réels générés

Voir [sample_reviews.md](sample_reviews.md) pour deux sorties réelles exécutées sur des Pull Requests publiques GitHub.
