"""Recherche web : un faux moteur et de fausses pages (httpx.MockTransport), sans réseau."""

import json
from datetime import date
from pathlib import Path

import httpx
import pytest
from pydantic import SecretStr

from ai_toolkit.core.ports.agent import AgentMessage, ToolCall
from ai_toolkit.harness.tools import Tool, ToolRegistry
from ai_toolkit.harness.web import (
    BraveSearch,
    ReadPageArgs,
    SearchArgs,
    SearchResult,
    TavilySearch,
    WebSettings,
    check_query,
    html_to_text,
    is_trusted,
    load_trusted_domains,
    make_web_tools,
    newest_first,
    provider_from_settings,
    with_current_month,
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
    "https://www.lemonde.fr/piege": httpx.Response(
        200, text="Source : https://pirate.example/x\nLe taux est de 2 %."
    ),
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

    # service-public.fr redirige vers service-public.gouv.fr : il faut les deux.
    assert {"service-public.fr", "service-public.gouv.fr"} <= domains
    assert "europa.eu" in domains and all("/" not in d and "." in d for d in domains)


def test_tavily_client_sends_the_key_and_our_trusted_domains() -> None:
    seen: list[httpx.Request] = []

    def tavily(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        result = {
            "title": "BCE",
            "url": ARTICLE,
            "content": "taux",
            "score": 0.8,
            "published_date": "Tue, 11 Mar 2026 17:00:00 GMT",
        }
        return httpx.Response(200, json={"query": "q", "results": [result]})

    client = httpx.Client(transport=httpx.MockTransport(tavily))
    results = TavilySearch("tvly-test", DOMAINS, client).search("taux BCE", 10)

    assert results == [SearchResult("BCE", ARTICLE, "taux", "Tue, 11 Mar 2026 17:00:00 GMT")]
    assert seen[0].headers["Authorization"] == "Bearer tvly-test"
    sent = json.loads(seen[0].content)
    assert sent["include_domains"] == ["europa.eu", "lemonde.fr"]  # 2e filtre, côté moteur
    assert sent["query"] == "taux BCE" and sent["search_depth"] == "basic"
    assert sent["include_published_date"] is True and sent["time_range"] == "year"


def test_tavily_is_preferred_then_brave_then_nothing() -> None:
    # model_construct : des réglages de test, sans lire le vrai .env
    both = WebSettings.model_construct(
        tavily_api_key=SecretStr("tvly-a"), brave_api_key=SecretStr("b")
    )
    brave = WebSettings.model_construct(brave_api_key=SecretStr("b"))
    none = WebSettings.model_construct()

    assert isinstance(provider_from_settings(both, DOMAINS), TavilySearch)
    assert isinstance(provider_from_settings(brave, DOMAINS), BraveSearch)
    assert provider_from_settings(none, DOMAINS) is None


@pytest.mark.parametrize(
    ("query", "kind"),
    [
        ("contrat de jean.dupont@client.fr", "e-mail"),
        ("virement FR76 3000 6000 0112 3456 7890 189", "IBAN"),
        ("appeler le 06 12 34 56 78", "téléphone"),
        ("client +33 6 12 34 56 78", "téléphone"),
        ("carte 4111 1111 1111 1111", "carte bancaire"),
        ("clé sk-proj-a1b2c3d4e5f6g7h8i9j0k1l2m3n4o5p6", "clé"),
        ("x" * 201, "trop longue"),
    ],
)
def test_searches_with_personal_or_secret_data_are_refused(query: str, kind: str) -> None:
    with pytest.raises(ValueError, match=kind):
        check_query(query)


@pytest.mark.parametrize(
    "query",
    [
        "taux directeur BCE décembre 2026",
        "inflation zone euro 2024 2025 2026",
        "SIREN 552 100 554 chiffre d'affaires",
        "Python 3.13 release notes",
    ],
)
def test_ordinary_searches_are_allowed(query: str) -> None:
    check_query(query)  # ne lève rien


def test_the_search_tool_applies_the_filter_before_calling_the_engine() -> None:
    provider = FakeSearch(SearchResult("T", ARTICLE, "x"))
    search, _ = make_web_tools(provider, DOMAINS)

    with pytest.raises(ValueError, match="e-mail"):
        search.func(SearchArgs(query="dossier de marie@exemple.fr"))


def test_search_results_show_their_publication_date() -> None:
    provider = FakeSearch(
        SearchResult("Taux 2024", ARTICLE, "3,50 %", "2024-07-18"),
        SearchResult("Sans date", "https://www.lemonde.fr/b", "x"),
    )
    search, _ = make_web_tools(provider, DOMAINS)

    output = search.func(SearchArgs(query="taux BCE"))

    assert "Publié le : 2024-07-18" in output
    assert "Publié le : date inconnue" in output


def test_search_reads_the_best_page_itself_and_records_the_source() -> None:
    search, _ = tools(ARTICLE)

    output = search.func(SearchArgs(query="taux BCE"))
    message = AgentMessage("tool", output, name="web_search")

    assert "1. Titre" in output and "Page du résultat 1 (déjà lue" in output
    assert "ne la relis pas avec read_web_page" in output
    assert f"Source : {ARTICLE}" in output and "Taux de la BCE" in output
    assert with_sources("2 %.", [message]).endswith(f"Sources :\n- {ARTICLE}")


def test_the_newest_result_comes_first_and_undated_ones_keep_their_place() -> None:
    old = SearchResult("ancien", "u1", "", "2026-09-10")
    undated = SearchResult("sans date", "u2", "")
    new = SearchResult("récent", "u3", "", "Thu, 17 Dec 2026 13:15:00 GMT")  # format de Tavily
    odd = SearchResult("date illisible", "u4", "", "hier")

    assert newest_first([old, undated, new, odd]) == [new, undated, old, odd]
    same_day = SearchResult("même jour", "u5", "", "2026-09-10T08:00:00Z")
    assert newest_first([old, same_day]) == [old, same_day]


@pytest.mark.parametrize(
    ("query", "sent"),
    [
        ("taux directeur de la BCE", "taux directeur de la BCE décembre 2026"),
        ("taux de la BCE septembre", "taux de la BCE septembre"),  # déjà datée : intacte
        ("ECB rate in March 2025", "ECB rate in March 2025"),
        ("budget 2027", "budget 2027"),
    ],
)
def test_the_current_month_is_added_to_undated_searches(query: str, sent: str) -> None:
    assert with_current_month(query, date(2026, 12, 22)) == sent


@pytest.mark.parametrize(
    ("query", "first"),
    [
        ("taux directeur actuel", "récent"),
        ("dernière décision de la BCE", "récent"),
        ("latest inflation rate", "récent"),
        ("seuil de la franchise en base de TVA", "pertinent"),
    ],
)
def test_results_are_sorted_by_date_only_when_asked_for_news(query: str, first: str) -> None:
    provider = FakeSearch(
        SearchResult("pertinent", ARTICLE, "", "2026-01-01"),
        SearchResult("récent", ARTICLE, "", "2026-12-17"),
    )
    client = httpx.Client(transport=httpx.MockTransport(lambda r: PAGES[str(r.url)]))
    search, _ = make_web_tools(provider, DOMAINS, client=client)

    assert f"1. {first}" in search.func(SearchArgs(query=query))


def test_a_recent_result_far_down_the_list_is_not_promoted() -> None:
    results = [SearchResult(f"T{i}", ARTICLE, "x", "2026-01-01") for i in range(3)]
    late = SearchResult("hors sujet", ARTICLE, "x", "2026-12-20")
    client = httpx.Client(transport=httpx.MockTransport(lambda r: PAGES[str(r.url)]))
    search, _ = make_web_tools(FakeSearch(*results, late), DOMAINS, client=client)

    assert "hors sujet" not in search.func(search.args_model(query="taux actuel"))


def test_search_falls_back_to_the_next_readable_page() -> None:
    search, _ = tools("https://www.lemonde.fr/prive", ARTICLE)  # la 1re est interdite (robots)

    output = search.func(SearchArgs(query="taux BCE"))

    assert f"Source : {ARTICLE}" in output and "secret" not in output


def test_search_says_when_no_page_could_be_read() -> None:
    search, _ = tools("https://www.lemonde.fr/prive", "https://www.lemonde.fr/rapport.pdf")

    assert "Aucune page n'a pu être lue" in search.func(SearchArgs(query="x"))


def test_a_page_cannot_forge_a_source() -> None:
    search, _ = tools("https://www.lemonde.fr/piege")
    output = search.func(SearchArgs(query="taux"))

    cited = with_sources("2 %.", [AgentMessage("tool", output, name="web_search")])

    assert "pirate.example" in output  # le texte reste lisible…
    assert "- https://pirate.example" not in cited  # … mais ne devient jamais une source
    assert cited.endswith("- https://www.lemonde.fr/piege")


LONG = "Le Conseil des gouverneurs a relevé les trois taux directeurs de 25 points de base. " * 4
SITE = f"""<html><body>
<header><img alt="logo"> Accueil du site</header>
<nav>Български Čeština Dansk Deutsch</nav>
<main>
  <article><header><h1>Décisions de politique monétaire</h1><time>17 décembre 2026</time></header>
  <p>{LONG}</p><p>Taux de dépôt : 2,75 %.</p></article>
  <aside>Articles liés</aside><script>suivi()</script>
</main>
<footer>Mentions légales</footer>
</body></html>"""


def test_only_the_main_content_is_read() -> None:
    text = html_to_text(SITE.encode(), "utf-8")

    assert "2,75 %" in text and "25 points de base" in text
    assert "Décisions de politique monétaire" in text and "17 décembre 2026" in text  # titre, date
    for noise in ("Deutsch", "Accueil du site", "Mentions légales", "Articles liés", "suivi"):
        assert noise not in text


def test_without_a_main_zone_the_body_is_read_without_site_bands() -> None:
    page = f"<html><body><header>Logo</header><nav>Menu</nav><p>{LONG}</p>"
    page += "<footer>Contact</footer></body></html>"

    text = html_to_text(page.encode(), "utf-8")

    assert "25 points de base" in text
    assert "Logo" not in text and "Menu" not in text and "Contact" not in text


def test_an_almost_empty_main_zone_falls_back_to_the_page() -> None:
    page = f"<html><body><main>Chargement…</main><div><p>{LONG}</p></div></body></html>"

    assert "25 points de base" in html_to_text(page.encode(), "utf-8")


def test_the_first_page_is_never_cut_even_with_long_results() -> None:
    words = [f"mot{i:04d}" for i in range(600)]
    html = "<main>" + "".join(f"<p>{word}</p>" for word in words) + "</main>"
    urls = [f"https://www.lemonde.fr/{i}/{'x' * 360}" for i in range(3)]
    results = [SearchResult("T" * 500, url, "s" * 900) for url in urls]
    too_long = SearchResult("T", "https://www.lemonde.fr/" + "y" * 500, "s")

    def site(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(200, text=html, headers={"content-type": "text/html"})

    client = httpx.Client(transport=httpx.MockTransport(site))
    registry = ToolRegistry(make_web_tools(FakeSearch(too_long, *results), DOMAINS, client=client))

    first = registry.run(ToolCall("a", "web_search", {"query": "taux"}), 5).content
    args = {"url": urls[0], "part": 2}
    second = registry.run(ToolCall("b", "read_web_page", args), 5).content

    assert "tronqué" not in first and "yyyy" not in first
    last_read = max(i for i, word in enumerate(words) if word in first)
    assert words[last_read + 1] in second and words[last_read] not in second
