# Changelog

Toutes les évolutions notables de ce projet sont listées ici.
Format : [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/) ;
versionnage : [SemVer](https://semver.org/lang/fr/).

## [Unreleased]

## [0.2.0] - 2026-12-17

### Ajouté
- `core` : port `StructuredLLM`, nouvel essai si le JSON est invalide, adaptateurs Ollama et Gemini (#10).
- `core` : conversion des nombres au format français en `Decimal` (#11).
- `core` : nouvel essai sur les erreurs temporaires du fournisseur (429, 5xx, réseau), message d'erreur conservé.
- Skill ADV (démo) : schéma `PurchaseOrder` et prompt d'extraction versionné `extract_po.v1` (#12).
- `eval` : exactitude champ par champ, rapport Markdown ; 10 bons de commande synthétiques.

### Corrigé
- Schéma ADV : champs facultatifs rendus obligatoires mais pouvant valoir `null` (Ollama les sautait) : 81,7 % → 98,1 %.

### Modifié
- Méthode de travail en solo : commits directs sur `main`, CI à chaque push.

## [0.1.0] - 2026-12-15

### Ajouté
- Outillage : uv (Python 3.13), Ruff, mypy strict, pytest, pre-commit avec gitleaks.
- CI GitHub Actions : lint, types, tests et scan des secrets, avec badge.
- Licence Apache-2.0 (#1).
- Modèle de PR (définition de « terminé ») et formulaire d'issue « Tâche » (#4).
- Cahier des charges de l'application de référence, données 100 % synthétiques (#9).
- ADR 0001 (LLM local Ollama + Vulkan), ADR 0002 (boîte à outils générique) (#9),
  ADR 0003 (open core) (#7).

### Corrigé
- CI : permission `pull-requests: read` pour le job gitleaks sur les PR (#2).

### Sécurité
- Branche `main` protégée : PR et CI verte obligatoires, pas de force push.
- Secret scanning et push protection, alertes Dependabot, analyse CodeQL.

[Unreleased]: https://github.com/MELKEMIABDOU/ai-toolkit/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/MELKEMIABDOU/ai-toolkit/compare/v0.1.0...v0.2.0
