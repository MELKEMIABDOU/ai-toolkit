"""Recherche web fiable : `web_search` (Brave) et `read_web_page`, avec leurs barrières.

Les protections sont dans le code, pas dans le prompt (comme les outils web de Claude) :
- seuls les domaines de la liste de confiance sont gardés (`web_sources.json`) ;
- `read_web_page` ne lit qu'une adresse trouvée par `web_search` : le modèle ne peut pas
  fabriquer une adresse (sinon, un modèle manipulé pourrait faire fuiter des données dans l'URL) ;
- le nombre d'appels par requête est limité (`max_uses`) ;
- une recherche qui contient une donnée personnelle ou un secret est refusée (elle partirait chez
  le moteur de recherche) ;
- les sources citées sont ajoutées par le code, à partir des pages réellement lues.
"""

import io
import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Protocol
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import httpx
from pydantic import BaseModel, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from ai_toolkit.core.ports.agent import AgentMessage
from ai_toolkit.harness.dates import MONTHS
from ai_toolkit.harness.tools import Tool, split_parts

USER_AGENT = "ai-toolkit (agent local)"
SOURCE_PREFIX = "Source : "  # première ligne d'une page lue avec succès


class WebSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    tavily_api_key: SecretStr | None = None  # prioritaire s'il est configuré
    brave_api_key: SecretStr | None = None
    web_sources: Path = Path("web_sources.json")


@dataclass(frozen=True)
class SearchResult:
    title: str
    url: str
    snippet: str
    published: str | None = None  # date de publication, si le moteur la connaît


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
            SearchResult(
                r.get("title", ""), r.get("url", ""), r.get("description", ""), r.get("page_age")
            )
            for r in results
        ]


class TavilySearch:
    """L'API officielle de Tavily (offre gratuite sans carte). Elle filtre aussi les domaines."""

    URL = "https://api.tavily.com/search"

    def __init__(
        self,
        api_key: str,
        domains: frozenset[str],
        client: httpx.Client | None = None,
        time_range: str | None = "year",
    ) -> None:
        self._client = client or httpx.Client(timeout=15.0)
        self._headers = {"Authorization": f"Bearer {api_key}"}
        self._domains = sorted(domains)  # 2e filtre, côté moteur (le 1er reste dans notre code)
        # Écarte les pages publiées il y a plus d'un an (les pages sans date sont gardées).
        self._time_range = time_range

    def search(self, query: str, count: int) -> list[SearchResult]:
        payload = {
            "query": query,
            "max_results": min(count, 20),
            "include_domains": self._domains,
            "search_depth": "basic",  # 1 crédit
            "include_published_date": True,
        }
        if self._time_range:
            payload["time_range"] = self._time_range
        response = self._client.post(self.URL, json=payload, headers=self._headers)
        response.raise_for_status()
        return [
            SearchResult(
                r.get("title", ""), r.get("url", ""), r.get("content", ""), r.get("published_date")
            )
            for r in response.json().get("results", [])
        ]


def provider_from_settings(settings: WebSettings, domains: frozenset[str]) -> SearchProvider | None:
    """Tavily si sa clé existe, sinon Brave, sinon aucun moteur (pas de recherche web)."""
    if settings.tavily_api_key and settings.tavily_api_key.get_secret_value():
        return TavilySearch(settings.tavily_api_key.get_secret_value(), domains)
    if settings.brave_api_key and settings.brave_api_key.get_secret_value():
        return BraveSearch(settings.brave_api_key.get_secret_value())
    return None


MAX_QUERY_CHARS = 200
_SENSITIVE = {
    "une adresse e-mail": re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"),
    "un IBAN": re.compile(r"\b[A-Z]{2}\d{2}(?:\s?[A-Z0-9]{4}){3,7}(?:\s?[A-Z0-9]{1,4})?\b", re.I),
    "un numéro de téléphone": re.compile(
        r"(?:\+|\b00)\d[\d .-]{7,}\d|\b0[1-9](?:[ .-]?\d{2}){4}\b"
    ),
    "une clé ou un jeton": re.compile(
        r"\b(?=[A-Za-z0-9_-]*\d)(?=[A-Za-z0-9_-]*[A-Za-z])[A-Za-z0-9_-]{32,}\b"
    ),
}


def _luhn(digits: str) -> bool:
    total = 0
    for i, char in enumerate(reversed(digits)):
        n = int(char) * (2 if i % 2 else 1)
        total += n - 9 if n > 9 else n
    return total % 10 == 0


def check_query(query: str) -> None:
    """Refuse une recherche qui ferait sortir une donnée personnelle ou un secret.

    La recherche part chez le moteur : c'est aussi un chemin de fuite si le modèle est manipulé.
    Le filtre attrape les cas évidents ; la règle reste de ne jamais y mettre de données clients.
    """
    if len(query) > MAX_QUERY_CHARS:
        raise ValueError(f"Recherche trop longue ({MAX_QUERY_CHARS} caractères au maximum).")
    found = [label for label, pattern in _SENSITIVE.items() if pattern.search(query)]
    for match in re.finditer(r"(?:\d[ -]?){13,19}", query):
        digits = re.sub(r"\D", "", match.group())
        if 13 <= len(digits) <= 19 and _luhn(digits):
            found.append("un numéro de carte bancaire")
    if found:
        raise ValueError(
            f"Recherche refusée : elle semble contenir {found[0]}. "
            "Reformule sans aucune donnée personnelle ou confidentielle."
        )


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


def unmark(text: str) -> str:
    """Retire « Source : » en début de ligne d'un texte externe : seul notre code l'écrit.

    Sinon, une page piégée pourrait glisser une fausse source dans la liste citée.
    """
    return "\n".join(
        line[len(SOURCE_PREFIX) :] if line.lstrip().startswith(SOURCE_PREFIX) else line
        for line in text.split("\n")
    )


# Jamais du contenu : menus, scripts, formulaires… Retirés partout.
_NOISE = ("nav", "aside", "script", "style", "noscript", "form", "iframe", "svg", "template")
# Bandeaux du site (logo, liens, mentions légales) : retirés seulement hors du contenu
# principal, car l'en-tête d'un article contient souvent son titre et sa date.
_SITE_BANDS = ("header", "footer")
_MIN_MAIN_CHARS = 200  # zone principale presque vide (page dynamique) : on garde toute la page


def main_content(body: bytes, charset: str) -> bytes:
    """Garde le contenu principal d'une page HTML, sans menus ni bandeaux.

    Sans ça, l'agent lit d'abord le menu du site : sur la page de la BCE du 17/12/2026, les
    taux étaient en partie 19 sur 21. Ordre : <main>, role="main", <article>, sinon <body>.
    """
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(body, "html.parser", from_encoding=charset)
    for tag in soup(_NOISE):
        tag.decompose()
    container = soup.find("main") or soup.find(role="main") or soup.find("article")
    if container is None or len(container.get_text(strip=True)) < _MIN_MAIN_CHARS:
        for tag in soup(_SITE_BANDS):
            tag.decompose()
        container = soup.body or soup
    return str(container).encode("utf-8")


def html_to_text(body: bytes, charset: str) -> str:
    from markitdown import MarkItDown, StreamInfo

    info = StreamInfo(mimetype="text/html", extension=".html", charset="utf-8")
    return (
        MarkItDown(enable_plugins=False)
        .convert_stream(io.BytesIO(main_content(body, charset)), stream_info=info)
        .text_content
    )


def published_day(result: SearchResult) -> date | None:
    """Le jour de publication : « 2026-12-17… » ou « Thu, 17 Dec 2026 … », sinon None."""
    text = (result.published or "").strip()
    for parse in (datetime.fromisoformat, parsedate_to_datetime):
        try:
            return parse(text).date()
        except ValueError:
            continue
    return None


def newest_first(results: Sequence[SearchResult]) -> list[SearchResult]:
    """Les résultats datés, du plus récent au plus ancien ; un résultat sans date garde sa place.

    Un petit modèle retient le premier chiffre lu : le code lui donne donc le plus récent, au lieu
    de lui demander de comparer les dates. À date égale, l'ordre du moteur est gardé.
    """
    days = [published_day(result) for result in results]
    dated = [(day, result) for day, result in zip(days, results, strict=True) if day]
    ordered = iter(sorted(dated, key=lambda pair: pair[0], reverse=True))
    return [next(ordered)[1] if day else r for day, r in zip(days, results, strict=True)]


_HAS_DATE = re.compile(
    r"\b(?:19|20)\d{2}\b|\b(?:january|february|march|april|may|june|july|august|september|october|"
    r"november|december|" + "|".join(MONTHS) + r")\b",
    re.IGNORECASE,
)


def with_current_month(query: str, today: date) -> str:
    """« taux de la BCE » devient « taux de la BCE décembre 2026 », sauf si une date y est déjà.

    Sans le mois, le moteur classe par pertinence sur un an : la décision de décembre était absente
    des 10 premiers résultats pour « taux directeur actuel » (mesuré le 22/12/2026).
    """
    return query if _HAS_DATE.search(query) else f"{query} {MONTHS[today.month - 1]} {today.year}"


_WANTS_NEWEST = re.compile(
    r"\b(?:actuel(?:le)?s?|actuellement|aujourd.hui|derni(?:er|ère)s?|récente?s?|nouveaux?|"
    r"nouvelles?|current|currently|today|latest|last|recent|newest)\b",
    re.IGNORECASE,
)


class SearchArgs(BaseModel):
    query: str = Field(description="La recherche, en quelques mots (sans données confidentielles)")


class ReadPageArgs(BaseModel):
    url: str = Field(description="Adresse exacte d'un résultat de web_search")
    part: int = Field(default=1, ge=1, description="Partie à lire (1 pour commencer)")


MAX_URL_CHARS = 400  # une adresse plus longue est écartée (elle ne peut pas être raccourcie)


def make_client() -> httpx.Client:
    return httpx.Client(timeout=15.0, headers={"User-Agent": USER_AGENT})


def make_web_tools(
    provider: SearchProvider,
    domains: frozenset[str],
    *,
    client: httpx.Client | None = None,
    max_uses: int = 3,
    part_chars: int = 2_500,
    max_bytes: int = 2_000_000,
) -> list[Tool]:
    http = client or make_client()
    found: set[str] = set()  # adresses données par web_search : les seules lisibles
    pages: dict[str, str] = {}  # adresse -> texte (déjà téléchargé)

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

    def page_part(url: str, part: int) -> str:
        """Une partie d'une page, avec l'en-tête « Source : » que seul ce code écrit."""
        if url not in pages:
            pages[url] = unmark(download(url).strip())
        parts = split_parts(pages[url], part_chars)
        if part > len(parts):
            raise ValueError(f"Partie {part} inexistante : la page a {len(parts)} partie(s).")
        header = f"{SOURCE_PREFIX}{url}\n[partie {part} sur {len(parts)}]"
        if part < len(parts):
            header += f" (pour la suite : read_web_page, part={part + 1})"
        return f"{header}\n{parts[part - 1]}"

    def web_search(args: SearchArgs) -> str:
        check_query(args.query)
        query = with_current_month(args.query, date.today())
        trusted = [
            r
            for r in provider.search(query, 10)
            if is_trusted(r.url, domains) and len(r.url) <= MAX_URL_CHARS
        ]
        # Les 3 plus pertinents. Classés par date seulement si la recherche demande du récent :
        # pour une règle stable (un seuil de TVA), la page la plus pertinente reste la première.
        results = trusted[:3]
        if _WANTS_NEWEST.search(args.query):
            results = newest_first(results)
        if not results:
            return "Aucun résultat sur les sites de confiance. Dis-le à l'utilisateur."
        found.update(r.url for r in results)
        listing = "\n\n".join(
            f"{i}. {unmark(r.title)[:120]}\n{r.url}\n"
            f"Publié le : {published_day(r) or r.published or 'date inconnue'}\n"
            f"{unmark(r.snippet)[:200]}"
            for i, r in enumerate(results, start=1)
        )
        # Le code lit lui-même la première page lisible : la source est toujours enregistrée.
        for result in results[:2]:
            try:
                page = page_part(result.url, 1)
            except (httpx.HTTPError, PermissionError, ValueError):
                continue
            return (
                f"Résultats :\n{listing}\n\nPage du résultat {results.index(result) + 1} "
                f"(déjà lue pour toi : ne la relis pas avec read_web_page) :\n{page}"
            )
        return f"Résultats :\n{listing}\n\n(Aucune page n'a pu être lue automatiquement.)"

    def read_web_page(args: ReadPageArgs) -> str:
        if args.url not in found:
            raise PermissionError(
                "Adresse inconnue : seules les adresses données par web_search peuvent être lues."
            )
        return page_part(args.url, args.part)

    return [
        Tool(
            name="web_search",
            description=(
                "Cherche sur Internet (sites de confiance uniquement). À utiliser directement, "
                "sans demander la permission, pour toute information actuelle ou qui change : "
                "taux, prix, cours, actualité, chiffres récents, lois en vigueur. Renvoie les "
                "résultats avec leur date, et le texte du premier. Donne "
                "toujours la date de l'information ; si elle est ancienne par rapport à la date "
                "du jour, dis-le et ne la présente jamais comme actuelle."
            ),
            args_model=SearchArgs,
            func=web_search,
            max_uses=max_uses,
            # Liste (3 résultats bornés) + une partie de page : jamais coupé, sinon la fin de la
            # partie 1 serait perdue sans que la partie 2 la contienne.
            max_output_chars=part_chars + 3_500,
        ),
        Tool(
            name="read_web_page",
            description=(
                "Lit une autre page trouvée par web_search (son adresse exacte), ou la suite "
                "d'une page (part=2…), si la page déjà lue ne suffit pas."
            ),
            args_model=ReadPageArgs,
            func=read_web_page,
            max_uses=max_uses,
        ),
    ]


def sources(messages: Sequence[AgentMessage]) -> list[str]:
    """Les pages réellement lues, dans l'ordre, sans doublon (tirées des résultats d'outils).

    Seul notre code écrit une ligne « Source : » : elle est retirée des textes externes.
    """
    urls: list[str] = []
    for message in messages:
        if message.role == "tool" and message.name in ("web_search", "read_web_page"):
            for line in message.content.split("\n"):
                url = line[len(SOURCE_PREFIX) :]
                if line.startswith(SOURCE_PREFIX) and url not in urls:
                    urls.append(url)
    return urls


def with_sources(answer: str, messages: Sequence[AgentMessage]) -> str:
    """Ajoute la liste des sources, écrite par le code : le modèle ne peut pas l'inventer."""
    urls = sources(messages)
    if not urls:
        return answer
    return answer + "\n\nSources :\n" + "\n".join(f"- {url}" for url in urls)
