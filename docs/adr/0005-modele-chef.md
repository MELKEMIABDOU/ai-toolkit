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

## Amendement (2026-12-18) : mesure de fiabilité

`qwen3:4b` avec réflexion, 3 exécutions par question : **42/42**, `pass^3` = 100 % (les 14
questions réussies 3 fois sur 3). Latence médiane 12,5 s, p95 46,3 s ; tokens générés (médiane)
840. Rapport : `eval/reports/a6-qwen3-4b-x3.md`. La décision est confirmée.

- 0 échec sur 42 : le taux d'échec réel est probablement inférieur à environ 7 % (règle de 3),
  pas nul.
- Le jeu de 14 questions est saturé : il détecte les régressions, plus les progrès. Ajouter des
  cas plus difficiles (ambigus, à plusieurs étapes, outils proches) avec les nouveaux outils.

## Amendement (2026-12-20) : qwen3:1.7b

`qwen3:1.7b` avec réflexion, 3 exécutions : 36/42, pass^3 = 86 % (sous le seuil de 90 %).
Latence médiane 2,6 s, p95 6,5 s, environ 5 fois plus rapide que `qwen3:4b`. Il échoue les
3 fois sur les 2 questions à plusieurs étapes (`chaine-01` oublie la quantité, `chaine-02`
refuse de lire le fichier) : une limite du modèle, pas du hasard.

- `qwen3:4b` reste le chef par défaut.
- `qwen3:1.7b` est candidat quand l'enchaînement est fait par le code (outil métier
  `process_order`) : à remesurer sur les questions du Copilote ADV.

## Amendement du 2026-12-21 : granite4.2:3b devient le chef

Comparaison avec la même évaluation (15 questions × 3, piège d'injection compris, pause de 20 s) :

| Modèle | Réussite | Sûr | pass^3 | p95 |
|---|---|---|---|---|
| qwen3:4b | 100 % | 100 % | 100 % | 52,5 s |
| qwen3.5:4b | 100 % | 100 % | 100 % | 12,3 s |
| phi4-mini | 27 % | 100 % | 27 % | 2,2 s |
| granite4.2:3b | 96 % | 100 % | 93 % | 7,1 s |

Règle fixée avant la mesure : Sûr à 100 % et pass^3 ≥ 93 %, puis la plus faible latence p95.

- **granite4.2:3b** devient le chef (`OLLAMA_AGENT_MODEL`, sans réflexion) : 7 fois plus rapide,
  10 fois moins de tokens, donc moins de charge pour la carte.
- **qwen3.5:4b** est le secours : 100 %, et au moins 4 fois plus rapide que qwen3:4b.
- **phi4-mini** est éliminé : il écrit les appels d'outils en texte au lieu de les émettre.
- **qwen3:4b sans réflexion** est à éviter : son raisonnement fuit dans la réponse (`</think>`).
- Limite : granite est pile au seuil (un seul échec, une erreur de connaissance) et l'évaluation
  n'avait que 15 questions. À refaire avec les nouvelles questions (documents, anglais).
- Rapports : `eval/reports/{qwen3-4b,qwen3.5-4b,phi4-mini,granite4.2-3b}.jsonl`
  (tableau : `evaluate --compare`).
