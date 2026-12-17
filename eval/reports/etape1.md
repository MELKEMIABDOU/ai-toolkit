# Étape 1 : évaluation de l'extraction (10 bons de commande synthétiques)

Prompt `extract_po.v1`, comparaison champ par champ (espaces et majuscules ignorés).

| Modèle | Réponses | Exactitude globale | Exactitude sur les réponses | Latence médiane |
|---|---|---|---|---|
| Ollama `qwen3:8b`, ancien schéma | 10/10 | 81,7 % | 81,7 % | 7,6 s |
| Ollama `qwen3:8b`, schéma corrigé | 10/10 | **98,1 %** | 98,1 % | 4,0 s |
| Gemini `gemini-3.5-flash` | 6/10 (quota gratuit dépassé) | 57,7 % | **100 %** | 15,5 s |

## Ce qu'on retient

- Les champs facultatifs (`default=None`) n'étaient pas « obligatoires » dans le schéma JSON :
  Ollama les sautait (description : 6 %). Rendus obligatoires mais pouvant valoir `null` : 98,1 %.
- Gemini ne fait aucune erreur sur les réponses obtenues ; ses échecs viennent du compte gratuit
  (quota 429, surcharge 503).
- Objectif du brief (≥ 95 % par champ critique) : atteint, sauf `order_number` (90 %, po_03)
  et `quantity` (94 %, po_07, e-mail informel).

Détails : `etape1-ollama-avant.md`, `etape1-ollama.md`, `etape1-gemini.md`.
