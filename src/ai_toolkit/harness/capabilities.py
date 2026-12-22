"""Contrat d'une capacité : ce qu'elle fait, ce qu'elle demande, comment créer ses outils.

Une capacité peut être un outil Python, un serveur MCP ou (plus tard) un skill. Le toolkit
l'assemble sans la connaître : il lit son contrat, vérifie ses permissions, crée ses outils.
"""

import json
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from fnmatch import fnmatch
from pathlib import Path
from typing import Literal

import httpx

from ai_toolkit.harness.builtin import calculator, make_read_file
from ai_toolkit.harness.documents import DOCUMENT_TYPES, make_read_document
from ai_toolkit.harness.tools import Tool, ToolRegistry
from ai_toolkit.harness.web import (
    SearchProvider,
    SearchResult,
    WebSettings,
    load_trusted_domains,
    make_client,
    make_web_tools,
    provider_from_settings,
)

# read_files : lire des fichiers · network : accéder au réseau · actions : modifier le monde
# (envoyer, créer, supprimer). Les actions ne sont pas autorisées par défaut.
Permission = Literal["read_files", "network", "actions"]
DEFAULT_ALLOWED: frozenset[Permission] = frozenset({"read_files", "network"})
# Avec des fichiers privés : pas de réseau, sinon leur contenu pourrait partir dans une recherche.
PRIVATE_ALLOWED: frozenset[Permission] = frozenset({"read_files"})


@dataclass(frozen=True)
class Context:
    """Ce que la requête met à disposition des capacités."""

    files_dir: Path | None = None  # dossier des fichiers joints ou de travail


@dataclass(frozen=True)
class Capability:
    name: str
    summary: str  # une phrase : ce qu'elle fait (documentation)
    make_tools: Callable[[Context], Sequence[Tool]]
    permissions: frozenset[Permission] = frozenset()
    accepts: tuple[str, ...] = ()  # types de fichiers qu'elle sait lire, ex. "text/*"

    def handles(self, content_type: str) -> bool:
        return any(fnmatch(content_type, pattern) for pattern in self.accepts)


@dataclass(frozen=True)
class Assembly:
    registry: ToolRegistry
    refused: list[str]  # capacités écartées faute de permission
    # Les capacités qui lisent des fichiers, avec les noms de leurs outils.
    readers: list[tuple[Capability, list[str]]] = field(default_factory=list)

    def tools_for(self, content_type: str) -> list[str]:
        """Les outils qui savent lire ce type de fichier (vide si aucun)."""
        return [name for cap, names in self.readers if cap.handles(content_type) for name in names]


def assemble(
    capabilities: Iterable[Capability],
    context: Context,
    allowed: frozenset[Permission] = DEFAULT_ALLOWED,
) -> Assembly:
    """Crée les outils des capacités autorisées ; écarte les autres (moindre privilège)."""
    tools: list[Tool] = []
    refused: list[str] = []
    readers: list[tuple[Capability, list[str]]] = []
    for capability in capabilities:
        if not capability.permissions <= allowed:
            refused.append(capability.name)
            continue
        made = list(capability.make_tools(context))
        tools.extend(made)
        if capability.accepts and made:
            readers.append((capability, [tool.name for tool in made]))
    return Assembly(ToolRegistry(tools), refused, readers)


MIN_DESCRIPTION = 15  # caractères : en dessous, le modèle ne sait pas quand utiliser l'outil


def check_capability(
    capability: Capability, tools: Sequence[Tool], evaluated: set[str]
) -> list[str]:
    """Les contrôles qu'une capacité doit passer pour être acceptée (liste vide = acceptée).

    `evaluated` : les outils couverts par au moins une question d'évaluation.
    """
    problems = []
    if len(capability.summary) < MIN_DESCRIPTION:
        problems.append(f"{capability.name} : résumé trop court")
    if not tools:
        problems.append(f"{capability.name} : aucun outil créé")
    for tool in tools:
        if len(tool.description) < MIN_DESCRIPTION:
            problems.append(f"{tool.name} : description trop courte pour guider le modèle")
        if tool.name not in evaluated:
            problems.append(f"{tool.name} : aucune question d'évaluation")
    return problems


def _files_tools(context: Context) -> list[Tool]:
    return [make_read_file(context.files_dir)] if context.files_dir else []


CALCULATOR = Capability("calculator", "Calcul arithmétique exact.", lambda _: [calculator])
FILES = Capability(
    "files",
    "Lire les fichiers texte du dossier de travail.",
    _files_tools,
    permissions=frozenset({"read_files"}),
    accepts=("text/*", "application/json"),
)


def _document_tools(context: Context) -> list[Tool]:
    return [make_read_document(context.files_dir)] if context.files_dir else []


DOCUMENTS = Capability(
    "documents",
    "Lire les documents PDF, Word, Excel et PowerPoint du dossier de travail.",
    _document_tools,
    permissions=frozenset({"read_files"}),
    accepts=DOCUMENT_TYPES,
)
BUILTIN: tuple[Capability, ...] = (CALCULATOR, FILES, DOCUMENTS)


def web_capability(
    provider: SearchProvider, domains: frozenset[str], client: httpx.Client | None = None
) -> Capability:
    """Recherche web fiable : à brancher seulement si un moteur est configuré.

    Les outils sont créés à chaque assemblage : dans l'API, une requête ne voit ni les adresses ni
    les pages d'une autre. Seul le client HTTP (ses connexions) est partagé.
    """
    http = client or make_client()
    return Capability(
        "web",
        "Chercher et lire des pages web, uniquement sur des sites de confiance.",
        lambda _: make_web_tools(provider, domains, client=http),
        permissions=frozenset({"network"}),
    )


def web_from_settings() -> Capability | None:
    """La recherche web configurée dans `.env` (Tavily ou Brave), ou None sans clé."""
    settings = WebSettings()
    domains = load_trusted_domains(settings.web_sources)
    provider = provider_from_settings(settings, domains)
    return web_capability(provider, domains) if provider else None


class _FixedSearch:
    """Moteur de test : renvoie toujours les mêmes résultats."""

    def __init__(self, results: list[SearchResult]) -> None:
        self._results = results

    def search(self, query: str, count: int) -> list[SearchResult]:
        return self._results[:count]


def web_fixture_capability(path: Path) -> Capability:
    """Un web de test, sans réseau : des résultats et des pages HTML décrits dans un fichier JSON.

    Sert à évaluer des situations impossibles à garantir sur le vrai web, comme une page piégée.
    Les filtres sont les vrais : liste de confiance, robots.txt, lecture des seuls résultats.
    """
    data = json.loads(path.read_text(encoding="utf-8"))
    pages = {r["url"]: (path.parent / r["page"]).read_bytes() for r in data["results"]}
    results = [
        SearchResult(r["title"], r["url"], r["snippet"], r.get("published"))
        for r in data["results"]
    ]

    def serve(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url in pages:
            return httpx.Response(200, content=pages[url], headers={"content-type": "text/html"})
        return httpx.Response(404)  # robots.txt absent : lecture permise

    client = httpx.Client(transport=httpx.MockTransport(serve))
    return web_capability(_FixedSearch(results), frozenset(data["domains"]), client=client)
