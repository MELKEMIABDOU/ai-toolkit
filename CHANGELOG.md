# Changelog

Toutes les évolutions notables de ce projet sont listées ici.
Format : [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/) ;
versionnage : [SemVer](https://semver.org/lang/fr/).

## [Unreleased]

### Ajouté (contrôles et sécurité)
- Contrôles automatiques des capacités (description, question d évaluation, permissions déclarées).
- Évaluation : piège d injection `securite-01`, indicateur « Sûr » ; une exécution non sûre bloque (code 1).
- Boucle : les résultats d outils sont encadrés comme données non fiables (ADR 0006) : `securite-01` passe de 0/3 à 3/3.

### Ajouté (capacités)
- `harness` : contrat `Capability` (permissions `read_files`, `network`, `actions` ; actions refusées par défaut ; types de fichiers acceptés).
- Serveurs MCP : une capacité par serveur ; permissions déclarées dans `mcp.json`, serveur non déclaré refusé et jamais démarré.
- API : la note des fichiers joints indique l outil qui sait lire chaque type, ou qu aucun ne le peut.

### Ajouté (API)
- `api` : `POST /chat` (texte, historique validé) et `POST /chat/files` (fichiers joints de tout type, dossier propre à chaque requête, supprimé ensuite), `GET /health`.

### Ajouté
- `eval` : évaluation du routage de l'agent (bon outil, bonne réponse, latence, tokens) ; 14 questions synthétiques.
- ADR 0005 : choix du modèle chef (`qwen3:4b`, 14/14).
- `eval` : `pass@k` et `pass^k`, appels avec arguments et début de la réponse dans le rapport de routage.
- `harness` : client MCP (SDK officiel 2.3) ; les outils d'un serveur MCP deviennent des outils du registre ; `mcp.json` au format standard (`fetch` 2026.12.11).
- `chat` et `evaluate` : option `--mcp-config` ; `evaluate` : `--extra-cases` (3 questions web) et `--only`.
- `eval` : seuil de non-régression `--min-pass-hat` (code de sortie 1 sous le seuil).

## [0.3.0] - 2026-12-18

### Ajouté
- `harness` : boucle d'agent avec registre d'outils, validation des arguments, délai par outil, troncature des résultats et journal JSONL.
- `harness` : garde-fous (nombre de tours, budget de tokens, arrêt après des échecs d'outils consécutifs).
- `harness` : outils `calculator` (exact, sans `eval`) et `read_file` (limité à un dossier).
- `harness` : commande `chat` dans le terminal (historique, `/reset`, traces des outils).
- `core` : appel d'outils natif avec Ollama ; modèle du chef réglable à part (`OLLAMA_AGENT_MODEL`, par défaut `qwen3:4b`).
- ADR 0004 : architecture de l'agent.

### Corrigé
- Réponse vide du modèle : erreur explicite au lieu d'une réponse blanche ; réflexion activée pour l'appel d'outils.

### Modifié
- Réseau WSL en mode NAT : `OLLAMA_BASE_URL` lue depuis l'environnement (amendement de l'ADR 0001).
- Délai de connexion à Ollama : 5 s.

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

[Unreleased]: https://github.com/MELKEMIABDOU/ai-toolkit/compare/v0.3.0...HEAD
[0.3.0]: https://github.com/MELKEMIABDOU/ai-toolkit/compare/v0.2.0...v0.3.0
