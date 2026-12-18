# ADR 0005 : choix du modèle chef de l'agent

- **Statut** : accepté
- **Date** : 2026-12-18

## Contexte

Le chef de l'agent (ADR 0004) doit choisir le bon outil, ou aucun, et enchaîner les outils.
Contraintes : local par défaut (ADR 0001), GPU de 8 Go (RX 6600M, Vulkan), Ollama 0.32.

## Mesure

Évaluation du routage (`python -m ai_toolkit.harness.evaluate`) : 14 questions synthétiques
(sans outil, calcul, lecture, enchaînement, refus), 1 exécution par question, prompt `system.v1`.
Une exécution réussit si l'agent appelle exactement les outils attendus **et** donne la bonne réponse.

| Modèle | Réussite | Latence médiane / p95 | Tokens générés (médiane) | Défaut principal |
|---|---|---|---|---|
| **`qwen3:4b`** (avec réflexion) | **14/14 (100 %)** | 11,9 s / 72,1 s | 983 | lent (réflexion) |
| `llama3.2:3b` (sans réflexion) | 6/14 (43 %) | 1,0 s / 8,5 s | 54 | appelle des outils sans raison, n'enchaîne pas |
| `qwen3:8b` (avec réflexion) | 6/14 (43 %) | 6,5 s / 17,9 s | 211 | réponse vide dès qu'il faut `calculator` |

Rapports : `eval/reports/a6-*.md`.

## Décision

- **Chef de l'agent : `qwen3:4b`, avec réflexion** (`OLLAMA_AGENT_MODEL`).
- **Extraction structurée : `qwen3:8b`**, sans réflexion (98 % à l'étape 1).
- Un modèle par tâche, choisi sur une mesure.

## Conséquences

- Qualité d'abord : un agent rapide qui se trompe une fois sur deux est inutilisable.
- Latence élevée (p95 72 s), due aux tokens de réflexion : à réduire par du matériel
  (GPU plus puissant), un autre modèle ou un prompt plus court, **toujours mesuré** avec la même
  évaluation.
- Limites de la mesure : 1 seule exécution par question, 14 questions, un seul prompt ; à refaire
  avec 3 exécutions et plus de cas quand la machine le permet.
- À réévaluer : à chaque nouveau modèle, nouvelle version d'Ollama, nouveau prompt système, ou
  changement de matériel.
