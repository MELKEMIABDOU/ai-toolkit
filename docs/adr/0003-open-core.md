# ADR 0003 : modèle « open core », ce qui est public et ce qui est privé

- **Statut** : accepté
- **Date** : 2026-12-15

## Contexte

ai-toolkit a deux objectifs qui tirent dans des sens opposés :

1. **Prouver des compétences** auprès de recruteurs et de clients : le code doit être visible.
2. **Vendre** : certains skills, tools et intégrations ont une valeur commerciale, qui disparaît si
   le code est librement réutilisable.

Le produit de ce dépôt est la **boîte à outils**. Copilote ADV n'en est que l'application de
référence : elle prouve que les briques fonctionnent ensemble, elle n'est pas le produit.

Le dépôt est public sous licence Apache-2.0 depuis l'étape 0 bis. Apache-2.0 autorise n'importe qui
à réutiliser et revendre le code. À cette date, le dépôt ne contient que l'outillage (aucun code
à valeur commerciale) : c'est le moment le moins coûteux pour décider.

## Options étudiées

| Option | Avantages | Inconvénients |
|---|---|---|
| **Tout public** (Apache-2.0) | vitrine maximale ; simple | rien à vendre d'autre que du temps |
| **Tout privé** | tout est protégé | aucune vitrine ; protection de branche payante sur GitHub ; moins de crédibilité |
| **Code visible, usage commercial interdit** (BSL, FSL…) | vitrine + protection | pas « open source » au sens strict ; juridiquement plus complexe |
| **Open core** | vitrine publique + produits privés ; suit la frontière d'architecture déjà décidée | deux dépôts à maintenir ; frontière à surveiller |

## Décision

**Open core**, en deux dépôts.

**Dépôt public `ai-toolkit`** (Apache-2.0) :
- la boîte à outils générique : `core/`, `harness/`, `tools/` (serveurs MCP), RAG agentique,
  `eval/`, sécurité, monitoring, `workflows/` (motifs génériques) ;
- `skills/_template/` et des **skills de démo** (`skills/adv/`, `skills/factures/`) ;
- l'**application de référence** Copilote ADV (`apps/copilote-adv/`), en version démo, avec des
  données 100 % synthétiques.

**Dépôt privé** (nom à définir, créé aux étapes 5 et 10) :
- les skills et tools commerciaux ;
- les connecteurs vers des systèmes clients (ERP…), les configurations clients ;
- les prompts optimisés et les jeux d'évaluation enrichis.

Le dépôt privé utilise `ai-toolkit` comme **dépendance**, épinglée sur une version publiée
(tag `vX.Y.Z`).

**Règle de tri** : si un client paierait pour l'obtenir, c'est privé. Si ça montre comment on
construit, c'est public.

## Conséquences

- **Interdit dans le dépôt public** : données réelles, configurations clients, prompts commerciaux,
  connecteurs vers des systèmes réels de clients.
- **Versionnage sémantique obligatoire** : chaque version publique est un contrat pour le dépôt privé.
  Une rupture d'interface dans `core/` se signale par un changement de version et une entrée dans
  `CHANGELOG.md`.
- **L'application de référence doit rester convaincante** : elle prouve que les briques marchent
  ensemble, sans contenir ce qui se vend.
- **Propriété du code** : tout code repris d'ailleurs doit appartenir à l'auteur ; en cas de doute
  (stage, employeur), il est réécrit de zéro.
- **Contributions externes** : avant d'en accepter, mettre en place un DCO ou un CLA pour garder la
  maîtrise de la licence.
- **Avant de vendre** : faire valider le modèle de licence et les contrats par un juriste.
