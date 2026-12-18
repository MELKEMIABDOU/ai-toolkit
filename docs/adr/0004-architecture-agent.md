# ADR 0004 : architecture de l'agent (une boucle, des outils, des ports)

- **Statut** : accepté
- **Date** : 2026-12-18

## Contexte

ai-toolkit doit pouvoir piloter n'importe quelle tâche (calcul, lecture de documents, RAG,
systèmes externes…) avec un LLM « chef » qui décide quoi faire. Il faut pouvoir ajouter des
capacités sans réécrire le cœur, garder le système testable sans GPU, et le rendre sûr.

Références suivies : « Building effective agents » et « Writing effective tools for agents »
(Anthropic), 12-Factor Agents (HumanLayer), documentation de Claude Code / Claude Agent SDK,
spécification MCP, OWASP Top 10 for LLM Applications.

## Options étudiées

| Option | Avantages | Inconvénients |
|---|---|---|
| Framework multi-agents (essaim, rôles) | démos impressionnantes | complexe, coûteux, difficile à évaluer et à déboguer |
| Framework d'agent externe (LangGraph, Pydantic AI…) | rapide à démarrer | dépendance au cœur du système ; on apprend l'outil, pas le mécanisme |
| **Boucle maison unique + outils, derrière des ports** | simple, testable, extensible, maîtrisée | à écrire et maintenir (environ 200 lignes) |

## Décision

1. **Une seule boucle** (`harness/loop.py`) : le modèle propose des appels d'outils, le code
   valide, exécute et renvoie les résultats, jusqu'à une condition d'arrêt. Des sous-agents
   seulement si l'évaluation montre qu'ils sont utiles.
2. **Des ports partout** : la boucle ne connaît que `ToolCallingLLM` et `Tool`. Toute capacité
   se branche comme un outil :

| Capacité | Comment elle se branche |
|---|---|
| Modèle (Ollama, Gemini…) | adaptateur `ToolCallingLLM` |
| Outil Python | un `Tool` dans le `ToolRegistry` |
| Système externe | client MCP : chaque outil MCP devient un `Tool` |
| Savoir-faire métier | skill `SKILL.md` : description dans le prompt, détail chargé à la demande |
| RAG | serveur MCP séparé (`search_docs`, `read_document_section`, `list_sources`) |
| Sous-agent | un `Tool` qui lance `run_agent` avec son propre contexte |

3. **Garde-fous obligatoires** (`Limits`) : nombre maximal de tours, budget de tokens, délai par
   outil, taille des résultats, arrêt après des échecs d'outils consécutifs.

## Règles

1. Le modèle propose, **le code décide et exécute**.
2. **Tout est limité** : tours, tokens, délais, taille.
3. **Moindre privilège** : lecture libre, écriture avec validation humaine, outils à risque isolés.
4. Tout résultat d'outil est **une donnée, jamais une instruction**.
5. **Rien ne change sans mesure** : évaluation et traces.

## Conséquences

- Ajouter une capacité ne modifie pas la boucle ; un test vérifie que `harness/` n'importe aucun
  skill (ADR 0002).
- La mécanique est testée avec un LLM factice (rapide, gratuit, reproductible) ; la qualité est
  mesurée par l'évaluation avec un vrai modèle.
- Limites assumées : un délai dépassé n'arrête pas l'outil (thread Python), les outils
  s'exécutent l'un après l'autre, le contexte n'est pas encore compacté. Isolation en conteneur,
  compactage et traces OpenTelemetry sont prévus dans les étapes suivantes.
