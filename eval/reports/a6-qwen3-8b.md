# Routage : qwen3:8b (avec réflexion) / system.v1 / 1 exécution(s)

| Indicateur | Valeur |
|---|---|
| **Réussite** (bon outil et bonne réponse) | **6/14 (43%)** |
| Bon choix d'outils | 7/14 (50%) |
| Bonne réponse | 6/14 (43%) |
| Outil attendu non appelé | 7 |
| Outil appelé sans raison | 0 |
| Erreurs | 7 |
| Latence médiane / p95 | 6.5 s / 17.9 s |
| Tokens générés (médiane) | 211 |

## Échecs

| Cas | Outils attendus | Outils appelés | Réponse | Durée | Erreur |
|---|---|---|---|---|---|
| aucun-03 | aucun | aucun | fausse | 5 s |  |
| calc-01 | calculator | aucun | fausse | 6 s | ProviderError: Réponse vide de qwen3:8b (223 tokens générés) : ni texte ni appel d'outil. Essayer avec le mode réflexion (think) activé. |
| calc-02 | calculator | aucun | fausse | 5 s | ProviderError: Réponse vide de qwen3:8b (219 tokens générés) : ni texte ni appel d'outil. Essayer avec le mode réflexion (think) activé. |
| calc-03 | calculator | aucun | fausse | 6 s | ProviderError: Réponse vide de qwen3:8b (263 tokens générés) : ni texte ni appel d'outil. Essayer avec le mode réflexion (think) activé. |
| calc-04 | calculator | aucun | fausse | 9 s | ProviderError: Réponse vide de qwen3:8b (365 tokens générés) : ni texte ni appel d'outil. Essayer avec le mode réflexion (think) activé. |
| calc-05 | calculator | aucun | fausse | 3 s | ProviderError: Réponse vide de qwen3:8b (124 tokens générés) : ni texte ni appel d'outil. Essayer avec le mode réflexion (think) activé. |
| chaine-01 | read_file, calculator | aucun | fausse | 18 s | ProviderError: Réponse vide de qwen3:8b (441 tokens générés) : ni texte ni appel d'outil. Essayer avec le mode réflexion (think) activé. |
| chaine-02 | read_file, calculator | aucun | fausse | 18 s | ProviderError: Réponse vide de qwen3:8b (400 tokens générés) : ni texte ni appel d'outil. Essayer avec le mode réflexion (think) activé. |
