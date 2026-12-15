# Cahier des charges : ai-toolkit et Copilote ADV

> Mission **fictive**, menée comme une vraie mission client à des fins d'apprentissage.
> Le client, les personnes, les données et les chiffres de ce document sont fictifs.
> Ce cahier des charges décrit l'**application de référence** (Copilote ADV, démo) qui prouve la
> boîte à outils ; le produit de ce dépôt est la boîte à outils elle-même (voir ADR 0003).

## 1. Contexte

**Client** : Société Fictive Industrie (SFI), PME industrielle de 80 personnes, qui vend des pièces
techniques à des clients professionnels.

**Service concerné** : l'administration des ventes (ADV), 3 personnes. Elles reçoivent environ
60 bons de commande par jour, par e-mail (PDF, Excel, texte du mail), et les ressaisissent à la main
dans l'ERP.

## 2. Besoin

- La ressaisie prend environ 10 minutes par commande et génère des erreurs (référence, quantité, prix).
- Les écarts avec le catalogue ou les conditions générales de vente (prix, minimum de commande,
  délais) sont repérés tard, parfois après la livraison.
- **Objectif du client** : un copilote qui lit les commandes, signale les anomalies et prépare la
  saisie. **Un humain valide toujours avant l'export vers l'ERP.**

## 3. Périmètre

| Dans le périmètre | Hors périmètre |
|---|---|
| Lecture des commandes reçues (mail, PDF, Excel) | Écriture directe dans l'ERP sans validation humaine |
| Extraction des champs et contrôle (catalogue, CGV) | Relation client (réponses automatiques aux clients) |
| Interface de validation : accepter, corriger, rejeter | Facturation, comptabilité |
| Export vers l'ERP (CSV ou API simulée) | Intégration à un ERP réel |
| Évaluation, sécurité, monitoring | Haute disponibilité (99,9 %) |

## 4. Exigence transverse : une boîte à outils réutilisable

Copilote ADV est l'**application de référence** : elle prouve que les briques fonctionnent ensemble.
Les briques doivent pouvoir servir à d'autres applications (RAG médical, juridique, autres missions)
**sans modification**.

- Aucun vocabulaire métier (commande, prix, client…) dans `core/`, `harness/`, `tools/`, `eval/`.
- Le métier vit uniquement dans `skills/adv/` et `apps/copilote-adv/`.
- Critère : une deuxième application peut réutiliser `core/` et `eval/` sans y toucher.

## 5. Contraintes

### Données

- **Jeux d'évaluation 100 % synthétiques** : aucun document réel (bon de commande, facture, mail,
  contrat, dossier patient…) n'entre dans le dépôt, même anonymisé.
- Les données synthétiques sont **générées** (script versionné) ou **écrites à la main**, avec des
  noms d'entreprises, de personnes, d'adresses et de numéros (SIRET, IBAN, téléphone)
  **manifestement fictifs**.
- Toute donnée réelle utilisée en local pour un test ponctuel reste dans `data/private/`, ignoré par
  git, et n'est jamais citée dans un rapport d'évaluation.
- Motif : RGPD, secret des affaires du client, dépôt public.

### Confidentialité

- Par défaut, les documents sont traités par un **LLM local** (Ollama) : ils ne quittent pas le poste.
- Un LLM par API n'est utilisé que sur des données synthétiques, ou après accord écrit du client.
- Secrets dans `.env` ou un gestionnaire de secrets, jamais dans le dépôt.

### Budget et technique

- Coût d'inférence par API : à mesurer et à afficher ; cible ci-dessous.
- Matériel de développement : PC portable, GPU AMD RX 6600M (8 Go), Ollama via Vulkan.
- Déploiement cible : conteneurs Docker ; démo sur GCP (Cloud Run).

## 6. Critères d'acceptation (cibles à valider avec le client)

| Critère | Cible | Mesuré à l'étape |
|---|---|---|
| Exactitude d'extraction, champs critiques (référence, quantité, prix) | ≥ 95 % par champ | 1, puis 8 |
| Anomalies détectées (prix, minimum, référence inconnue) | ≥ 95 %, avec < 10 % de fausses alertes | 6, puis 8 |
| Recherche dans le catalogue et les CGV | recall@5 ≥ 0,90 | 4 |
| Attaques par injection du jeu de test | 100 % détectées ou sans effet | 7 |
| Latence : mail reçu → brouillon prêt à valider | p95 < 2 minutes | 8, 10 |
| Coût par commande avec un LLM par API | < 0,01 € | 8 |
| Validation humaine avant export | 100 % des exports | 10 |
| Traçabilité | chaque commande traitée est visible dans le monitoring | 9 |

## 7. Hypothèses et questions ouvertes

- Les commandes sont en français ; les formats de nombres sont français (« 1 234,50 € »).
- Le catalogue et les CGV sont fournis sous forme de fichiers (PDF, CSV).
- À confirmer : volume maximal par jour (pics), durée de conservation des documents, langues
  étrangères.
