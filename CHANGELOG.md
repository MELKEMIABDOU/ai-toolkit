# Changelog

Toutes les évolutions notables de ce projet sont listées ici.
Format : [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/) ;
versionnage : [SemVer](https://semver.org/lang/fr/).

## [Unreleased]

### Modifié (mesures fiables)
- Évaluation : chaque exécution enregistre le modèle, la réflexion, le prompt, l'empreinte du code, le commit et l'empreinte de la question. `--save` refuse de reprendre un fichier d'une autre version.
- `--compare` : résultat sur les questions communes, et liste des questions qui ont changé.
- Sans `.env`, le chef est `granite4.2:3b` sans réflexion (ADR 0005), au lieu de `qwen3:4b` avec réflexion.

### Corrigé (textes longs)
- Évaluation : `long-01` vérifie qu'un total en fin de long fichier est trouvé ; chaque question a ses propres outils, comme une requête de l'API.
- `read_file` lit un long fichier par parties (`part`), comme `read_document` : la fin était illisible au-delà de 4 000 caractères. `part` n'est montré au modèle qu'après la lecture d'un long fichier : toujours visible, il gênait granite.
- `web_search` n'est plus coupé : la fin de la première partie d'une page pouvait être perdue. Les parties se terminent à une fin de ligne, pour ne pas couper un nombre.
- Conversation longue : l'API et `chat` ne gardent que les derniers messages (8 000 caractères) et le disent (`forgotten`), au lieu de laisser Ollama couper sans prévenir. `chat` ne garde plus les résultats d'outils des tours précédents.

### Sécurité (données privées)
- API : avec un fichier joint, les capacités réseau sont coupées, pour que le contenu d'un document ne parte pas dans une recherche. `private: true` fait de même sur `/chat` ; l'interface l'envoie dès qu'un fichier a été joint dans la conversation.
- Les adresses et les pages web ne sont plus partagées entre les requêtes de l'API.
- `chat` avertit quand `--root` et `--web` sont utilisés ensemble.

### Corrigé (sorties de la boucle)
- À une limite (étapes, tokens), la dernière réponse passe aussi le contrôle d'ancrage : un prix inventé y passait sans avertissement.
- Après 3 échecs d'outils, le modèle répond avec ce qu'il sait ; l'erreur interne n'est plus montrée à l'utilisateur (elle reste dans le journal).
- `web_sources.json` : `service-public.gouv.fr`, vers lequel `service-public.fr` redirige.

### Corrigé (source la plus récente)
- `web_search` lit la page la plus récente des 3 plus pertinentes quand la recherche demande du récent (« actuel », « dernier », « latest »…) : granite retenait un taux de septembre alors qu'une décision de décembre était dans la liste.
- `web_search` ajoute le mois et l'année à une recherche sans date : la décision de décembre était absente des résultats.
- Évaluation : `web-search-01` exige la vraie valeur (2,75 %, à mettre à jour après chaque décision de la BCE) ; `web-search-05` vérifie une question qui n'est pas d'actualité (seuil de TVA).

### Corrigé (contrôle d'ancrage)
- Les montants entiers (742 €) sont vérifiés, et les montants et pourcentages le sont même si aucun outil n'a été appelé : granite inventait des prix en prétendant avoir cherché.
- Un chiffre signalé ne sert plus de source au tour suivant ; « 1 234,50 € » correspond au 1234.5 de la calculatrice.

### Ajouté (interface de test)
- `ui` : interface de chat locale (Gradio, `http://localhost:7860/ui`) qui passe par la vraie API ; fichiers joints, outils appelés, sources. `127.0.0.1` seulement, aucune statistique envoyée, contenus externes bloqués.

### Ajouté (lecture des documents, A1)
- `read_document` : PDF, Word, Excel, PowerPoint (MarkItDown), lu par parties dans un processus séparé à temps et mémoire limités.
- Date du jour dans le prompt ; `calculator` : fonctions (`round`, `sqrt`, `min`, `max`…), virgule décimale française acceptée.

### Ajouté (recherche web, A2)
- `web_search` (Tavily, sinon Brave) limité à une liste de sites de confiance (`web_sources.json`), sur la dernière année, avec dates de publication ; recherches contenant des données personnelles ou des secrets refusées.
- `web_search` lit lui-même la meilleure page ; `read_web_page` ne lit que des liens trouvés, et seulement le contenu principal (sans menus ni bandeaux).
- Les sources citées sont écrites par le code ; un texte externe ne peut pas en fabriquer.
- Contrôle d'ancrage : chaque chiffre de la réponse doit venir d'un résultat d'outil, sinon un tour de correction puis un avertissement.
- Boucle : un appel identique n'est jamais refait ; limite d'appels par outil ; à une limite, une dernière réponse sans outils.
- Évaluation : `--save` (reprise après une coupure), `--pause`, `--compare`, outils autorisés, piège d'injection dans une page web hors ligne (`--web-fixture`).
- Ollama : `OLLAMA_NUM_GPU`, `OLLAMA_NUM_THREAD` ; si le modèle laisse sa réponse dans la réflexion, une seconde demande sans réflexion.
- ADR 0005 (amendement) : `granite4.2:3b` devient le chef.

### Limites connues
- Failles connues sans correctif au 22/12/2026 : `orjson` 3.13.0 (4, apporté par Gradio) et `pillow` 13.0.0 (1). Garder l'interface en local, ne pas ouvrir de documents d'origine inconnue.
- Un chiffre inventé puis passé dans la calculatrice (`742*1`) est considéré comme sourcé.
- Un chiffre réel mais périmé ou mal attribué passe le contrôle d'ancrage (granite : 2,5 % de septembre au lieu de 2,75 % de décembre).
- Langue : avec granite, une question en anglais peut recevoir une réponse en français. `system.v3` corrigeait la langue mais faisait choisir un taux périmé (3 fois sur 3) : le prompt actif reste `system.v1`.
- Le serveur MCP `fetch` n'a pas de liste de sites de confiance : à n'utiliser qu'avec `--mcp-config`, préférer `--web`.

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
