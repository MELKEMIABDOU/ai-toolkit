# ADR 0001 : LLM local avec Ollama sous Windows (GPU AMD via Vulkan)

- **Statut** : accepté
- **Date** : 2026-12-15

## Contexte

- Le brief impose que les documents soient traités **en local par défaut** (confidentialité).
- Poste de développement : Windows 11 + WSL2 (Ubuntu 24.04), GPU **AMD RX 6600M (8 Go)**.
- Le code et les outils tournent dans WSL ; le GPU AMD n'y est pas utilisable pour l'inférence
  avec cette carte (pas de prise en charge ROCm sous WSL pour ce modèle de GPU, à la date de
  l'installation).

## Options étudiées

| Option | Avantages | Inconvénients |
|---|---|---|
| Ollama dans WSL, sur CPU | tout dans Linux | trop lent pour un modèle de 8 milliards de paramètres |
| **Ollama sous Windows, GPU via Vulkan**, joint depuis WSL (`localhost:11434`, réseau *mirrored*) | utilise le GPU ; installation simple ; API HTTP standard | dépend de Windows ; backend Vulkan moins éprouvé que CUDA |
| llama.cpp compilé à la main | contrôle total | maintenance plus lourde, même dépendance au GPU |
| LLM par API uniquement | pas de matériel | contraire à l'exigence « local par défaut » ; coût |

## Décision

**Ollama sous Windows avec le backend Vulkan**, appelé depuis WSL par HTTP
(`OLLAMA_BASE_URL`, par défaut `http://localhost:11434`).

Modèle principal : `qwen3:8b`. Modèles de comparaison : `qwen3.5:9b-q4_K_M`, `qwen3:4b`,
`llama3.2:3b` et `1b`.

## Conséquences

- Le code ne dépend que d'une **URL** : il fonctionne aussi avec un Ollama dans un conteneur ou sur
  un serveur, sans modification (port `StructuredLLM`, étape 1).
- **8 Go de VRAM** : modèles de 8 à 9 milliards de paramètres maximum, en quantification 4 bits.
- Latence et débit (tokens/s) à **mesurer** à l'étape 8, pour chaque modèle.
- Backend Vulkan **à surveiller** (mises à jour d'Ollama, stabilité).
- La CI n'a pas de GPU : les tests automatiques n'appellent jamais un vrai LLM (LLM factice).

## Amendement 2026-12-17 : réseau WSL en mode NAT

- **Problème** : le mode *mirrored* a cassé l'accès à Internet depuis Ubuntu
  (« Destination Host Unreachable »), ce qui bloquait aussi VS Code.
- **Changement** : retour au mode **NAT** (`.wslconfig` : `memory=8GB`, `processors=4`).
  `localhost:11434` ne joint plus Ollama depuis WSL.
- Ollama sous Windows écoute sur `0.0.0.0:11434` (`OLLAMA_HOST`). Une règle de pare-feu
  n'autorise que la plage `172.16.0.0/12`. Limiter aussi à la carte `vEthernet (WSL)` bloquait
  le trafic venant de WSL : abandonné. Sur un Wi-Fi public, quitter Ollama.
- Dans WSL, `OLLAMA_BASE_URL` est exportée dans `~/.bashrc` avec l'IP de Windows (passerelle par
  défaut). Une variable d'environnement passe avant `.env` (test `test_llm_settings.py`).
- Le code ne change pas : il dépend toujours d'une seule URL.
