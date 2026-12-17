"""Appel HTTP d'un fournisseur de LLM, avec nouvel essai sur les erreurs temporaires."""

import time
from typing import Any

import httpx

RETRYABLE_STATUS = frozenset({429, 500, 502, 503, 504})


class ProviderError(Exception):
    """Le fournisseur a refusé ou n'a pas répondu ; le message garde son explication."""


def post_json(
    client: httpx.Client,
    path: str,
    payload: dict[str, Any],
    *,
    attempts: int = 3,
    retry_delay: float = 1.0,
) -> Any:
    """POST JSON. Réessaie 429, 5xx et les pannes réseau (attente 1 s, 2 s, 4 s…).

    Les erreurs définitives (400, 401, 404…) sont levées tout de suite : réessayer n'y change rien.
    """
    for attempt in range(1, attempts + 1):
        try:
            response = client.post(path, json=payload)
        except httpx.TransportError as exc:  # délai dépassé, connexion refusée…
            if attempt == attempts:
                raise ProviderError(f"{type(exc).__name__} après {attempts} essais") from exc
        else:
            if response.is_success:
                return response.json()
            if response.status_code not in RETRYABLE_STATUS or attempt == attempts:
                raise ProviderError(
                    f"{response.status_code} {response.reason_phrase} "
                    f"(essai {attempt}/{attempts}) : {response.text[:300]}"
                )
        time.sleep(retry_delay * 2 ** (attempt - 1))
    raise AssertionError("inaccessible")
