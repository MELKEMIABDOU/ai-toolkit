"""Recherche web fiable : `web_search` (Brave) et `read_web_page`, avec leurs barrières.

Les protections sont dans le code, pas dans le prompt (comme les outils web de Claude) :
- seuls les domaines de la liste de confiance sont gardés (`web_sources.json`) ;
- `read_web_page` ne lit qu'une adresse trouvée par `web_search` : le modèle ne peut pas
  fabriquer une adresse (sinon, un modèle manipulé pourrait faire fuiter des données dans l'URL) ;
- le nombre d'appels par requête est limité (`max_uses`) ;
- les sources citées sont ajoutées par le code, à partir des pages réellement lues.
"""

import io
import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import httpx
from pydantic import BaseModel, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from ai_toolkit.core.ports.agent import AgentMessage
from ai_toolkit.harness.tools import Tool

USER_AGENT = "ai-toolkit (agent local)"
SOURCE_PREFIX = "Source : "  # première ligne d'une page lue avec succès


class WebSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    brave_api_key: SecretStr | None = None
    web_sources: Path = Path("web_sources.json")


@dataclass(frozen=True)
class SearchResult:
    title: str
    url: str
    snippet: str


class SearchProvider(Protocol):
    def search(self, query: str, count: int) -> list[SearchResult]: ...


class BraveSearch:
    """L'API officielle de Brave Search. Remplaçable par un autre moteur (SearXNG…)."""

    URL = "https://api.search.brave.com/res/v1/web/search"

    def __init__(self, api_key: str, client: httpx.Client | None = None) -> None:
        self._client = client or httpx.Client(timeout=15.0)
        self._headers = {"X-Subscription-Token": api_key, "Accept": "application/json"}

    def search(self, query: str, count: int) -> list[SearchResult]:
        response = self._client.get(
            self.URL, params={"q": query, "count": count}, headers=self._headers
        )
        response.raise_for_status()
        results = response.json().get("web", {}).get("results", [])
        return [
            SearchResult(r.get("title", ""), r.get("url", ""), r.get("description", ""))
            for r in results
        ]


def load_trusted_domains(path: Path) -> frozenset[str]:
    """La liste de confiance : `{"domains": {"catégorie": ["exemple.org", …]}}`."""
    raw = json.loads(path.read_text(encoding="utf-8"))["domains"]
    return frozenset(domain.lower() for group in raw.values() for domain in group)


def is_trusted(url: str, domains: frozenset[str]) -> bool:
    """Le domaine (ou un sous-domaine) est dans la liste, en http(s), sans identifiants."""
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if parts.scheme not in ("http", "https") or parts.username or parts.password:
        return False
    return any(host == d or host.endswith(f".{d}") for d in domains)


def html_to_text(body: bytes, charset: str) -> str:
    from markitdown import MarkItDown, StreamInfo

    info = StreamInfo(mimetype="text/html", extension=".html", charset=charset)
    return (
        MarkItDown(enable_plugins=False)
        .convert_stream(io.BytesIO(body), stream_info=info)
        .text_content
    )


class SearchArgs(BaseModel):
    query: str = Field(description="La recherche, en quelques mots (sans données confidentielles)")


class ReadPageArgs(BaseModel):
    url: str = Field(description="Adresse exacte d'un résultat de web_search")
    part: int = Field(default=1, ge=1, description="Partie à lire (1 pour commencer)")


def make_web_tools(
    provider: SearchProvider,
    domains: frozenset[str],
    *,
    client: httpx.Client | None = None,
    max_uses: int = 3,
    part_chars: int = 3_500,
    max_bytes: int = 2_000_000,
) -> list[Tool]:
    http = client or httpx.Client(timeout=15.0, headers={"User-Agent": USER_AGENT})
    found: set[str] = set()  # adresses données par web_search : les seules lisibles
    pages: dict[str, str] = {}  # adresse -> texte (déjà téléchargé)

    def web_search(args: SearchArgs) -> str:
        results = [r for r in provider.search(args.query, 10) if is_trusted(r.url, domains)][:5]
        if not results:
            return "Aucun résultat sur les sites de confiance. Dis-le à l'utilisateur."
        found.update(r.url for r in results)
        return "\n\n".join(f"{r.title}\n{r.url}\n{r.snippet}" for r in results)

    def allowed_by_robots(url: str) -> bool:
        robots = urljoin(url, "/robots.txt")
        try:
            response = http.get(robots)
        except httpx.HTTPError:
            return True  # robots.txt injoignable : la convention est de lire
        if response.status_code >= 400:
            return True
        parser = RobotFileParser()
        parser.parse(response.text.splitlines())
        return parser.can_fetch(USER_AGENT, url)

    def download(url: str) -> str:
        for _ in range(4):  # 3 redirections au maximum, chacune vérifiée
            if not is_trusted(url, domains):
                raise PermissionError(f"Site hors de la liste de confiance : {url}")
            if not allowed_by_robots(url):
                raise PermissionError("Le site interdit la lecture automatique (robots.txt).")
            with http.stream("GET", url) as response:
                if response.is_redirect:
                    url = urljoin(url, response.headers.get("location", ""))
                    continue
                response.raise_for_status()
                kind = response.headers.get("content-type", "")
                if not kind.startswith(("text/html", "text/plain")):
                    raise ValueError(f"Type de page non pris en charge : {kind or 'inconnu'}")
                body = b""
                for chunk in response.iter_bytes():
                    body += chunk
                    if len(body) > max_bytes:
                        raise ValueError("Page trop grosse.")
                charset = response.charset_encoding or "utf-8"
                if kind.startswith("text/plain"):
                    return body.decode(charset, "replace")
                return html_to_text(body, charset)
        raise ValueError("Trop de redirections.")

    def read_web_page(args: ReadPageArgs) -> str:
        if args.url not in found:
            raise PermissionError(
                "Adresse inconnue : seules les adresses données par web_search peuvent être lues."
            )
        if args.url not in pages:
            pages[args.url] = download(args.url).strip()
        text = pages[args.url]
        parts = max(1, -(-len(text) // part_chars))
        if args.part > parts:
            raise ValueError(f"Partie {args.part} inexistante : la page a {parts} partie(s).")
        start = (args.part - 1) * part_chars
        header = f"{SOURCE_PREFIX}{args.url}\n[partie {args.part} sur {parts}]"
        if args.part < parts:
            header += f" (pour la suite : part={args.part + 1})"
        return f"{header}\n{text[start : start + part_chars]}"

    return [
        Tool(
            name="web_search",
            description=(
                "Cherche sur Internet, uniquement sur des sites de confiance, et renvoie titres, "
                "adresses et extraits. Pour une information récente ou absente de tes données."
            ),
            args_model=SearchArgs,
            func=web_search,
            max_uses=max_uses,
        ),
        Tool(
            name="read_web_page",
            description=(
                "Lit une page trouvée par web_search (son adresse exacte) et renvoie son texte, "
                "par parties."
            ),
            args_model=ReadPageArgs,
            func=read_web_page,
            max_uses=max_uses,
        ),
    ]


def sources(messages: Sequence[AgentMessage]) -> list[str]:
    """Les pages réellement lues, dans l'ordre, sans doublon (tirées des résultats d'outils)."""
    urls: list[str] = []
    for message in messages:
        if message.role == "tool" and message.name == "read_web_page":
            first = message.content.split("\n", 1)[0]
            if first.startswith(SOURCE_PREFIX) and first[len(SOURCE_PREFIX) :] not in urls:
                urls.append(first[len(SOURCE_PREFIX) :])
    return urls


def with_sources(answer: str, messages: Sequence[AgentMessage]) -> str:
    """Ajoute la liste des sources, écrite par le code : le modèle ne peut pas l'inventer."""
    urls = sources(messages)
    if not urls:
        return answer
    return answer + "\n\nSources :\n" + "\n".join(f"- {url}" for url in urls)
