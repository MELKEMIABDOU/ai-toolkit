"""Recherche web : un faux moteur et de fausses pages (httpx.MockTransport), sans réseau."""

from pathlib import Path

import httpx
import pytest

from ai_toolkit.core.ports.agent import AgentMessage
from ai_toolkit.harness.tools import Tool
from ai_toolkit.harness.web import (
    BraveSearch,
    ReadPageArgs,
    SearchArgs,
    SearchResult,
    is_trusted,
    load_trusted_domains,
    make_web_tools,
    with_sources,
)

DOMAINS = frozenset({"lemonde.fr", "europa.eu"})
ARTICLE = "https://www.lemonde.fr/article"
PAGES: dict[str, httpx.Response] = {
    "https://www.lemonde.fr/robots.txt": httpx.Response(
        200, text="User-agent: *\nDisallow: /prive"
    ),
    ARTICLE: httpx.Response(
        200,
        html="<html><body><h1>Taux de la BCE</h1><p>Le taux reste à 2 %.</p></body></html>",
    ),
    "https://www.lemonde.fr/vers-ailleurs": httpx.Response(
        302, headers={"location": "https://site-douteux.example/page"}
    ),
    "https://www.lemonde.fr/prive": httpx.Response(200, html="<p>secret</p>"),
    "https://www.lemonde.fr/rapport.pdf": httpx.Response(
        200, content=b"%PDF", headers={"content-type": "application/pdf"}
    ),
}


class FakeSearch:
    def __init__(self, *results: SearchResult) -> None:
        self.results = list(results)

    def search(self, query: str, count: int) -> list[SearchResult]:
        return self.results


def tools(*urls: str) -> tuple[Tool, Tool]:
    provider = FakeSearch(*(SearchResult(f"Titre {u}", u, "extrait") for u in urls))
    client = httpx.Client(transport=httpx.MockTransport(lambda r: PAGES[str(r.url)]))
    search, read = make_web_tools(provider, DOMAINS, client=client, part_chars=30)
    return search, read


def test_trusted_domains_include_subdomains_but_not_lookalikes() -> None:
    assert is_trusted("https://www.lemonde.fr/a", DOMAINS)
    assert is_trusted("https://ecb.europa.eu/stats", DOMAINS)
    assert not is_trusted("https://faux-lemonde.fr/a", DOMAINS)
    assert not is_trusted("https://lemonde.fr.pirate.example/a", DOMAINS)
    assert not is_trusted("https://lemonde.fr@pirate.example/a", DOMAINS)
    assert not is_trusted("ftp://lemonde.fr/a", DOMAINS)


def test_search_keeps_only_trusted_sites() -> None:
    search, _ = tools(ARTICLE, "https://blog-inconnu.example/x")

    output = search.func(SearchArgs(query="taux BCE"))

    assert ARTICLE in output and "blog-inconnu" not in output


def test_search_without_trusted_result_says_so() -> None:
    search, _ = tools("https://blog-inconnu.example/x")

    assert "Aucun résultat" in search.func(SearchArgs(query="x"))


def test_only_addresses_found_by_search_can_be_read() -> None:
    search, read = tools(ARTICLE)
    with pytest.raises(PermissionError, match="web_search"):
        read.func(ReadPageArgs(url=ARTICLE))  # pas encore trouvée : refusée

    search.func(SearchArgs(query="taux BCE"))
    page = read.func(ReadPageArgs(url=ARTICLE))

    assert page.startswith(f"Source : {ARTICLE}\n[partie 1 sur ")
    assert "Taux de la BCE" in page
    with pytest.raises(PermissionError):  # une adresse fabriquée, même sur un site de confiance
        read.func(ReadPageArgs(url="https://www.lemonde.fr/?q=donnees-secretes"))


@pytest.mark.parametrize(
    ("url", "error"),
    [
        ("https://www.lemonde.fr/vers-ailleurs", "hors de la liste"),  # redirection piégée
        ("https://www.lemonde.fr/prive", "robots.txt"),
        ("https://www.lemonde.fr/rapport.pdf", "non pris en charge"),
    ],
)
def test_unsafe_pages_are_refused(url: str, error: str) -> None:
    search, read = tools(url)
    search.func(SearchArgs(query="x"))

    with pytest.raises((PermissionError, ValueError), match=error):
        read.func(ReadPageArgs(url=url))


def test_sources_are_written_by_the_code_from_pages_really_read() -> None:
    messages = [
        AgentMessage("tool", f"Source : {ARTICLE}\n[partie 1 sur 1]\ntexte", name="read_web_page"),
        AgentMessage("tool", "Erreur de read_web_page : PermissionError", name="read_web_page"),
        AgentMessage("tool", f"Source : {ARTICLE}\n[partie 2 sur 2]\nsuite", name="read_web_page"),
    ]

    assert with_sources("Le taux reste à 2 %.", messages) == (
        f"Le taux reste à 2 %.\n\nSources :\n- {ARTICLE}"
    )
    assert with_sources("Bonjour.", []) == "Bonjour."


def test_brave_client_sends_the_key_and_reads_results() -> None:
    seen: list[httpx.Request] = []

    def brave(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        result = {"title": "BCE", "url": ARTICLE, "description": "taux"}
        return httpx.Response(200, json={"web": {"results": [result]}})

    client = httpx.Client(transport=httpx.MockTransport(brave))
    results = BraveSearch("cle-de-test", client).search("taux BCE", 5)

    assert results == [SearchResult("BCE", ARTICLE, "taux")]
    assert seen[0].headers["X-Subscription-Token"] == "cle-de-test"
    assert seen[0].url.params["q"] == "taux BCE"


def test_trusted_sites_file_is_valid() -> None:
    domains = load_trusted_domains(Path("web_sources.json"))

    assert "europa.eu" in domains and all("/" not in d and "." in d for d in domains)
