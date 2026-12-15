# ADR 0002 : une boîte à outils générique, sans vocabulaire métier

- **Statut** : accepté
- **Date** : 2026-12-15

## Contexte

ai-toolkit doit servir à plusieurs applications (application de référence Copilote ADV, puis RAG
médical, juridique, missions clients…). Si le vocabulaire d'un métier entre dans les briques
communes, chaque nouvelle application devra les modifier ou les contourner.

## Options étudiées

| Option | Inconvénient principal |
|---|---|
| Tout dans un seul paquet, métier compris | la boîte à outils ne sert qu'à l'ADV |
| Rendre générique plus tard | coûteux : le métier se diffuse partout dès les premières lignes |
| **Frontière nette dès le départ** | demande de la discipline à chaque PR |

## Décision

**Aucun vocabulaire métier** (commande, prix, client, facture…) dans `core/`, `harness/`,
`tools/`, `eval/` et `workflows/`. Le métier vit uniquement dans `skills/<métier>/` et `apps/`.

| Élément | Emplacement |
|---|---|
| Port `StructuredLLM`, adaptateurs, nouvel essai si JSON invalide | `core/` (accepte n'importe quel schéma) |
| Conversion des nombres au format français (« 1 234,50 » → `Decimal`) | `core/` (format de nombre, pas un prix) |
| Schémas, prompts et jeux de données métier | `skills/<métier>/` |
| Moteur d'évaluation, métriques, rapports | `eval/` (lit les jeux de données là où ils sont) |
| Validateurs (bornes numériques, listes autorisées) | `core/safety` ; les bornes concrètes sont déclarées dans le skill |
| Motifs de workflow (routage, évaluateur-optimiseur) | `workflows/` ; le graphe métier est dans `apps/` |

## Conséquences

- Le modèle de PR rappelle la règle à chaque PR.
- **À automatiser** : un contrôle en CI (recherche de mots métier dans les dossiers génériques,
  puis `import-linter` pour interdire à `core` d'importer `skills` ou `apps`).
- Critère de réussite : une deuxième application réutilise `core/` et `eval/` sans les modifier.
