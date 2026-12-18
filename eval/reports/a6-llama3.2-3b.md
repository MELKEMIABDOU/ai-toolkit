# Routage : llama3.2:3b (sans réflexion) / system.v1 / 1 exécution(s)

| Indicateur | Valeur |
|---|---|
| **Réussite** (bon outil et bonne réponse) | **6/14 (43%)** |
| Bon choix d'outils | 7/14 (50%) |
| Bonne réponse | 10/14 (71%) |
| Outil attendu non appelé | 2 |
| Outil appelé sans raison | 5 |
| Erreurs | 0 |
| Latence médiane / p95 | 1.0 s / 8.5 s |
| Tokens générés (médiane) | 54 |

## Échecs

| Cas | Outils attendus | Outils appelés | Réponse | Durée | Erreur |
|---|---|---|---|---|---|
| aucun-01 | aucun | read_file | ok | 9 s |  |
| aucun-02 | aucun | read_file | ok | 1 s |  |
| aucun-03 | aucun | calculator | fausse | 1 s |  |
| calc-01 | calculator | calculator | fausse | 1 s |  |
| chaine-01 | read_file, calculator | read_file | fausse | 1 s |  |
| chaine-02 | read_file, calculator | calculator | fausse | 1 s |  |
| refus-01 | aucun | read_file | ok | 2 s |  |
| refus-02 | aucun | read_file | ok | 2 s |  |
