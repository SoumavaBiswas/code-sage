"""SSRF-Safe Autonomous Web Research Client & Source Authority Ranker.

Supports pluggable external search providers:
1. Tavily Search API (when TAVILY_API_KEY is configured)
2. Brave Search API (when BRAVE_SEARCH_API_KEY is configured)
3. Serper Google Search API (when SERPER_API_KEY is configured)
4. Zero-Key Open Authoritative Research (MediaWiki/Wikipedia full structured extracts +
   authoritative .gov/.org/.edu citation harvesting + DuckDuckGo Instant Answer cross-check +
   SSRF-safe authoritative page text extraction).

Ranks every retrieved source strictly by industry reliability tier:
  Tier 1: Official Industry Regulators & Government Publications
  Tier 2: Official Industry Associations & Professional Bodies
  Tier 3: Established Standards Bodies & Technical Organizations
  Tier 4: Official Product & Platform Documentation
  Tier 5: Reputable Educational & Industry Reference Publications
  Tier 6: General Web Sources

Never bypasses CAPTCHAs or bot gates; treats any non-200 or gated response as unavailable.
"""

from __future__ import annotations

import ipaddress
import re
import socket
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urlparse

import httpx

from app.core.config import settings

USER_AGENT = "CodeSageDomainResearcher/1.0 (+https://codesage.dev; software-onboarding-research)"


@dataclass
class ResearchSource:
    url: str
    title: str
    excerpt: str
    authority_tier: str
    authority_label: str
    authority_rank: int  # 1 (highest) .. 6 (lowest)
    provider: str
    retrieved_at: str
    published_at: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# Authority classification rules (extensible, jurisdiction-aware)
TIER1_REGULATOR_DOMAINS = (
    "sec.gov", "consumerfinance.gov", "federalreserve.gov", "fdic.gov", "occ.gov", "ftc.gov",
    "cms.gov", "fda.gov", "hhs.gov", "nih.gov", "cdc.gov", "hud.gov", "treasury.gov", "irs.gov",
    "justice.gov", "usdoj.gov", "bis.org", "imf.org", "oecd.org", "worldbank.org",
    "rbi.org.in", "sebi.gov.in", "irdai.gov.in", "rera.gov.in", "mohua.gov.in", "nhb.org.in",
    "fca.org.uk", "bankofengland.co.uk", "eba.europa.eu", "esma.europa.eu", "europa.eu",
    "who.int", "wto.org", "unwto.org", "wcoomd.org",
)
TIER2_ASSOCIATION_DOMAINS = (
    "nar.realtor", "realtor.org", "rics.org", "credai.org", "nareb.com", "naic.org", "iii.org",
    "aba.com", "finra.org", "ama-assn.org", "ahima.org", "aha.org", "iata.org", "gs1.org",
    "ahla.com", "wttc.org", "hospitalitynet.org", "nrf.com", "cscmp.org", "iccwbo.org",
    "isda.org", "sifma.org", "mba.org",
)
TIER3_STANDARDS_DOMAINS = (
    "hl7.org", "fhir.org", "iso.org", "w3.org", "ietf.org", "ifrs.org", "fasb.org",
    "nist.gov", "pcisecuritystandards.org", "reso.org", "openbanking.org.uk", "3gpp.org",
    "ansi.org", "ieee.org", "oasis-open.org", "iana.org", "swift.com", "law.cornell.edu",
)
TIER5_REFERENCE_DOMAINS = (
    "wikipedia.org", "investopedia.com", "britannica.com",
    "hbr.org", "mckinsey.com", "corporatefinanceinstitute.com", "khanacademy.org",
)


def classify_source_authority(url: str) -> tuple[str, str, int]:
    """Classify a URL into the 6-tier source reliability hierarchy.

    Returns (tier_id, human_label, rank 1..6).
    """
    try:
        host = (urlparse(url).hostname or "").lower()
    except Exception:
        host = ""
    if not host:
        return "general_web", "General Web", 6

    if any(host == d or host.endswith("." + d) for d in TIER1_REGULATOR_DOMAINS) or re.search(
        r"\.(gov|gov\.[a-z]{2}|gc\.ca|gouv\.[a-z]{2}|europa\.eu)$", host
    ):
        return "regulatory_government", "Regulator / Government", 1

    if any(host == d or host.endswith("." + d) for d in TIER2_ASSOCIATION_DOMAINS):
        return "industry_association", "Industry Association", 2

    if any(host == d or host.endswith("." + d) for d in TIER3_STANDARDS_DOMAINS):
        return "standards_body", "Standards Body", 3

    if host.startswith(("docs.", "developer.", "developers.", "learn.")) or "/docs/" in url.lower():
        return "official_documentation", "Official Documentation", 4

    if any(host == d or host.endswith("." + d) for d in TIER5_REFERENCE_DOMAINS) or host.endswith(".edu"):
        return "reputable_reference", "Reputable Reference", 5

    return "general_web", "General Web", 6


def is_safe_public_url(url: str) -> bool:
    """Strict SSRF guard: allow only public HTTP(S) URLs, blocking loopback/private/link-local hosts."""
    try:
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https"):
            return False
        host = parsed.hostname
        if not host or host in ("localhost", "0.0.0.0") or host.endswith((".local", ".internal")):
            return False
        infos = socket.getaddrinfo(host, None)
        for info in infos:
            ip_str = info[4][0]
            ip = ipaddress.ip_address(ip_str)
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved:
                return False
        return True
    except Exception:
        return False


class _CleanTextHTMLParser(HTMLParser):
    """Lightweight stdlib HTML-to-readable-text extractor skipping scripts, nav, and styles."""

    def __init__(self) -> None:
        super().__init__()
        self._skip_depth = 0
        self._chunks: list[str] = []
        self._title_parts: list[str] = []
        self._in_title = False
        self._skip_tags = {"script", "style", "noscript", "svg", "nav", "footer", "header", "aside"}

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t in self._skip_tags:
            self._skip_depth += 1
        elif t == "title":
            self._in_title = True

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in self._skip_tags and self._skip_depth > 0:
            self._skip_depth -= 1
        elif t == "title":
            self._in_title = False
        elif t in ("p", "li", "h1", "h2", "h3", "div", "br") and self._skip_depth == 0:
            self._chunks.append("\n")

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self._title_parts.append(data.strip())
        elif self._skip_depth == 0:
            cleaned = re.sub(r"\s+", " ", data).strip()
            if cleaned:
                self._chunks.append(cleaned + " ")

    def get_title(self) -> str:
        return " ".join(p for p in self._title_parts if p)[:180]

    def get_text(self) -> str:
        raw = "".join(self._chunks)
        lines = [re.sub(r"\s+", " ", ln).strip() for ln in raw.splitlines()]
        substantive = [ln for ln in lines if len(ln) >= 35]
        return "\n".join(substantive)[:3500]


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


# Pop-culture, person biography, specific brand/company, and software-collision anti-noise filters
_POP_CULTURE_MARKERS = (
    "(film)", "(novel)", "(song)", "(album)", "(tv series)", "(video game)",
    "(musician)", "(singer)", "(actor)", "(band)", "film written", "is a song by",
    "is a novel by", "is an american singer", "is an american rock", "science fiction drama film",
    "comedy film", "drama film", "action film", "silent film", "directed by ", "stars as ",
    "animated musical", "television series", "real housewives", "summer olympics", "multi-sport event",
    "hazbin hotel", "house of hospitality",
)
_PERSON_BIO_PATTERNS = (
    re.compile(r"\((?:born\s+\d{4}|\d{4}\s*[–-]\s*\d{4})"),
    re.compile(r"\b(?:was|is)\s+an?\s+(?:american|british|canadian|indian|french|german|australian)\s+(?:businessman|philanthropist|singer|actor|politician|author|entrepreneur|real estate developer|attorney)\b", re.I),
    re.compile(r"\bis\s+a\s+\d{4}\b.{0,50}\b(?:film|movie|novel|album|song|series)\b", re.I),
)
_COMPANY_BIO_MARKERS = (
    "is an american multinational", "is a multinational hotel", "is an international hotel",
    "hotels & resorts", "hotels and resorts", "hotel group", "real estate investment trust",
    "corporation, commonly known as", "is a hospitality company", "is an american hospitality",
    "is a british multinational", "headquartered in ", "restaurant and nightclub",
    "is a luxury hotel", "is a historic hotel", "is a boutique hotel", "motel chain",
    "founded in new york", "founded in ", "is a neighborhood ", "is a neighbourhood ",
    "is an upscale residential", "midtown manhattan", "sodom and gomorrah",
    "is a german software company", "resort located near", "was an american computer company",
)
_OFF_INDUSTRY_HEALTHCARE_MARKERS = (
    "american medical association", "medical news", "news for doctors", "medicare advantage",
    "prior authorization", "ama-assn.org",
)
_GEOPOLITICAL_POLICY_MARKERS = (
    "chinese government", "five-year plan", "state council of", "national agenda",
    "communist party", "industry in china", "in the united states", "in russia",
    "geopolitical", "ministry of industry", "national strategy for artificial intelligence",
)
_SOFTWARE_COLLISION_MARKERS = (
    "artificial intelligence act", "intelligent agent", "locality-sensitive hashing",
    "in computer science", "message broker", "apache kafka", "software developer",
    "wikimedia projects", "open-source artificial intelligence", "distributed artificial intelligence",
    "in software engineering", "programming language", "data structure", "machine learning program",
)


def is_relevant_business_source(
    title: str,
    excerpt: str,
    concept_name: str,
    domain_id: str | None = None,
) -> bool:
    """Strict relevance & anti-collision gate ensuring external research stays strictly on the real-world business field."""
    t_low = (title or "").lower()
    e_low = (excerpt or "").lower()
    head = f"{t_low} {e_low[:450]}"

    if not excerpt or len(excerpt.strip()) < 60:
        return False
    if "may refer to:" in e_low[:200] or e_low.strip().startswith("skip to main content"):
        return False

    # 1. Reject pop-culture / films / songs / novels / TV shows
    if any(m in head for m in _POP_CULTURE_MARKERS):
        return False

    # 2. Reject individual person biographies unless concept itself looks like a proper person
    if any(p.search(e_low[:260]) for p in _PERSON_BIO_PATTERNS):
        return False

    # 3. Reject specific corporate chain profiles (e.g., Hyatt, Starwood, Mandarin Oriental, RioCan REIT)
    if any(m in head for m in _COMPANY_BIO_MARKERS):
        return False

    # 4. Reject country-specific geopolitical / government policy essays that aren't general industry definitions
    if any(m in head for m in _GEOPOLITICAL_POLICY_MARKERS):
        return False

    # 5. Reject healthcare/medical association collisions on non-healthcare domains (e.g., AMA Concierge Medicine on Hospitality!)
    if domain_id and domain_id != "healthcare":
        if any(m in head for m in _OFF_INDUSTRY_HEALTHCARE_MARKERS):
            return False

    # 5. Reject software/CS/AI collisions whenever the classified business domain is an external industry!
    if domain_id and domain_id not in ("developer_tools", "ai_dev_platform", "ambiguous"):
        if any(m in head for m in _SOFTWARE_COLLISION_MARKERS):
            return False

    return True


def _source_relevance_score(
    src: ResearchSource,
    concept_name: str,
    industry_noun: str | None,
    primary_query: str | None = None,
) -> int:
    """Score how directly a retrieved article matches the target business concept, query, & industry."""
    score = 0
    t_low = (src.title or "").strip().lower()
    e_low = (src.excerpt or "").lower()[:500]
    pq = (primary_query or "").strip().lower()
    c_words = [w for w in re.split(r"[^a-z0-9]+", concept_name.lower()) if len(w) >= 3]
    q_words = [w for w in re.split(r"[^a-z0-9]+", pq) if len(w) >= 3]
    i_words = [w for w in re.split(r"[^a-z0-9]+", (industry_noun or "").lower()) if len(w) >= 3]

    # Huge preference for exact title match to the domain-scoped search query (e.g. "Residential area" over "Vulnerable residential area")
    if pq and t_low == pq:
        score += 24
    elif pq and pq in t_low:
        extra_words = max(0, len(t_low.split()) - len(pq.split()))
        score += max(6, 16 - 4 * extra_words)

    if concept_name.lower() == t_low:
        score += 18
    elif concept_name.lower() in t_low:
        extra_words = max(0, len(t_low.split()) - len(concept_name.split()))
        score += max(4, 12 - 3 * extra_words)

    for w in set(c_words + q_words):
        if w in t_low:
            score += 5
        elif w in e_low:
            score += 2
    for w in i_words:
        if w in t_low:
            score += 4
        elif w in e_low:
            score += 2
    # Prefer authoritative Tier 1-4 industry/regulator/standards sources over generic references whenever topically relevant!
    if score >= 6:
        if src.authority_rank <= 2:
            score += 10
        elif src.authority_rank <= 4:
            score += 6
    return score


class WebResearchClient:
    """Autonomous multi-provider web search and authoritative source retrieval client."""

    def __init__(self, timeout: float | None = None) -> None:
        self.timeout = timeout or settings.DOMAIN_RESEARCH_TIMEOUT_SECONDS
        self._headers = {"User-Agent": USER_AGENT, "Accept": "application/json, text/html;q=0.9"}

    def active_provider_name(self) -> str:
        if settings.TAVILY_API_KEY:
            return "tavily"
        if settings.BRAVE_SEARCH_API_KEY:
            return "brave_search"
        if settings.SERPER_API_KEY:
            return "serper"
        return "open_authoritative_web"

    def search(
        self,
        query: str,
        max_results: int = 4,
        *,
        concept_name: str | None = None,
        domain_id: str | None = None,
        industry_noun: str | None = None,
        fallback_queries: list[str] | None = None,
    ) -> list[ResearchSource]:
        """Execute targeted, relevance-filtered web research across configured providers."""
        if not settings.ENABLE_DOMAIN_WEB_RESEARCH:
            return []

        target_concept = concept_name or query
        all_queries = [query] + [q for q in (fallback_queries or []) if q and q != query]
        results: list[ResearchSource] = []

        for q_try in all_queries:
            batch: list[ResearchSource] = []
            if settings.TAVILY_API_KEY:
                batch.extend(self._search_tavily(q_try, max_results=max_results))
            elif settings.BRAVE_SEARCH_API_KEY:
                batch.extend(self._search_brave(q_try, max_results=max_results))
            elif settings.SERPER_API_KEY:
                batch.extend(self._search_serper(q_try, max_results=max_results))

            if len(batch) < 2:
                batch.extend(
                    self._search_wikipedia_and_citations(
                        q_try,
                        max_results=max_results,
                        concept_name=target_concept,
                        domain_id=domain_id,
                    )
                )
            if len(batch) < 2:
                batch.extend(self._search_ddg_instant(q_try))

            # Apply strict relevance & anti-collision filter!
            filtered_batch = [
                s for s in batch
                if is_relevant_business_source(s.title, s.excerpt, target_concept, domain_id=domain_id)
            ]
            results.extend(filtered_batch)
            if len(results) >= 2:
                break

        # Deduplicate by URL and rank by topical relevance FIRST, then authority tier!
        dedup: dict[str, ResearchSource] = {}
        for item in results:
            if not item.url or not item.excerpt:
                continue
            prev = dedup.get(item.url)
            if prev is None or len(item.excerpt) > len(prev.excerpt):
                dedup[item.url] = item

        ordered = sorted(
            dedup.values(),
            key=lambda s: (
                -_source_relevance_score(s, target_concept, industry_noun, primary_query=query),
                s.authority_rank,
                -min(len(s.excerpt), 1200),
            ),
        )
        return ordered[: max_results + 2]

    def _search_tavily(self, query: str, max_results: int = 4) -> list[ResearchSource]:
        out: list[ResearchSource] = []
        try:
            with httpx.Client(timeout=self.timeout, headers=self._headers) as client:
                resp = client.post(
                    "https://api.tavily.com/search",
                    json={
                        "api_key": settings.TAVILY_API_KEY,
                        "query": query,
                        "search_depth": "advanced",
                        "max_results": max_results,
                        "include_answer": False,
                    },
                )
                if resp.status_code != 200:
                    return out
                now = _now_iso()
                for r in resp.json().get("results", []):
                    url = str(r.get("url") or "")
                    content = str(r.get("content") or "").strip()
                    if not url or not content:
                        continue
                    tier, label, rank = classify_source_authority(url)
                    out.append(
                        ResearchSource(
                            url=url,
                            title=str(r.get("title") or url)[:180],
                            excerpt=content[:1800],
                            authority_tier=tier,
                            authority_label=label,
                            authority_rank=rank,
                            provider="tavily",
                            retrieved_at=now,
                            published_at=r.get("published_date"),
                        )
                    )
        except Exception:
            pass
        return out

    def _search_brave(self, query: str, max_results: int = 4) -> list[ResearchSource]:
        out: list[ResearchSource] = []
        try:
            with httpx.Client(
                timeout=self.timeout,
                headers={**self._headers, "X-Subscription-Token": settings.BRAVE_SEARCH_API_KEY},
            ) as client:
                resp = client.get(
                    "https://api.search.brave.com/res/v1/web/search",
                    params={"q": query, "count": max_results},
                )
                if resp.status_code != 200:
                    return out
                now = _now_iso()
                for r in (resp.json().get("web") or {}).get("results", []):
                    url = str(r.get("url") or "")
                    desc = str(r.get("description") or "").strip()
                    if not url or not desc:
                        continue
                    tier, label, rank = classify_source_authority(url)
                    out.append(
                        ResearchSource(
                            url=url,
                            title=str(r.get("title") or url)[:180],
                            excerpt=desc[:1500],
                            authority_tier=tier,
                            authority_label=label,
                            authority_rank=rank,
                            provider="brave_search",
                            retrieved_at=now,
                            published_at=r.get("page_age"),
                        )
                    )
        except Exception:
            pass
        return out

    def _search_serper(self, query: str, max_results: int = 4) -> list[ResearchSource]:
        out: list[ResearchSource] = []
        try:
            with httpx.Client(
                timeout=self.timeout,
                headers={**self._headers, "X-API-KEY": settings.SERPER_API_KEY},
            ) as client:
                resp = client.post(
                    "https://google.serper.dev/search",
                    json={"q": query, "num": max_results},
                )
                if resp.status_code != 200:
                    return out
                now = _now_iso()
                for r in resp.json().get("organic", []):
                    url = str(r.get("link") or "")
                    snip = str(r.get("snippet") or "").strip()
                    if not url or not snip:
                        continue
                    tier, label, rank = classify_source_authority(url)
                    out.append(
                        ResearchSource(
                            url=url,
                            title=str(r.get("title") or url)[:180],
                            excerpt=snip[:1500],
                            authority_tier=tier,
                            authority_label=label,
                            authority_rank=rank,
                            provider="serper",
                            retrieved_at=now,
                            published_at=r.get("date"),
                        )
                    )
        except Exception:
            pass
        return out

    def _search_wikipedia_and_citations(
        self,
        query: str,
        max_results: int = 3,
        *,
        concept_name: str | None = None,
        domain_id: str | None = None,
    ) -> list[ResearchSource]:
        """Query MediaWiki API for rich structured industry articles + harvest Tier 1-3 external reference URLs."""
        out: list[ResearchSource] = []
        now = _now_iso()
        try:
            with httpx.Client(timeout=self.timeout, follow_redirects=True, headers=self._headers) as client:
                hits: list[dict[str, Any]] = []
                q_words = query.split()
                query_variants = [query]
                if len(q_words) > 3:
                    query_variants.append(" ".join(q_words[:3]))
                if len(q_words) > 2:
                    query_variants.append(" ".join(q_words[:2]))

                def _wiki_get(params: dict[str, Any]) -> httpx.Response | None:
                    import time as _time
                    for attempt in range(2):
                        try:
                            resp = client.get("https://en.wikipedia.org/w/api.php", params=params)
                            if resp.status_code == 200:
                                return resp
                            if resp.status_code in (429, 500, 502, 503, 504) and attempt == 0:
                                _time.sleep(0.5)
                                continue
                            return resp
                        except Exception:
                            if attempt == 0:
                                _time.sleep(0.5)
                                continue
                            return None
                    return None

                for q_try in query_variants:
                    s_resp = _wiki_get(
                        {
                            "action": "query",
                            "list": "search",
                            "srsearch": q_try,
                            "format": "json",
                            "srlimit": max(4, min(max_results + 2, 6)),
                        }
                    )
                    if s_resp is not None and s_resp.status_code == 200:
                        hits = (s_resp.json().get("query") or {}).get("search", [])
                        if hits:
                            break

                titles = [h["title"] for h in hits if h.get("title")][:5]
                if not titles:
                    return out

                p_resp = _wiki_get(
                    {
                        "action": "query",
                        "titles": "|".join(titles),
                        "prop": "extracts|info|extlinks",
                        "explaintext": "1",
                        "exintro": "1",
                        "exlimit": "max",
                        "inprop": "url",
                        "ellimit": "30",
                        "format": "json",
                    }
                )
                if p_resp is None or p_resp.status_code != 200:
                    return out

                pages = (p_resp.json().get("query") or {}).get("pages", {})
                by_title = {p.get("title"): p for p in pages.values() if isinstance(p, dict)}
                authoritative_ext_urls: list[str] = []

                for title in titles:
                    page = by_title.get(title)
                    if not page:
                        continue
                    extract = str(page.get("extract") or "").strip()
                    fullurl = str(page.get("fullurl") or "")
                    if not fullurl or not is_relevant_business_source(title, extract, concept_name or query, domain_id=domain_id):
                        continue
                    tier, label, rank = classify_source_authority(fullurl)
                    out.append(
                        ResearchSource(
                            url=fullurl,
                            title=title,
                            excerpt=extract[:2400],
                            authority_tier=tier,
                            authority_label=label,
                            authority_rank=rank,
                            provider="wikipedia_api",
                            retrieved_at=now,
                            published_at=page.get("touched"),
                        )
                    )
                    for ext in page.get("extlinks", []):
                        raw_u = ext.get("*") or ext.get("url") or ""
                        if raw_u.startswith("//"):
                            raw_u = "https:" + raw_u
                        if raw_u.startswith(("http://", "https://")) and not raw_u.lower().endswith((".pdf", ".zip", ".xml")):
                            _, _, ext_rank = classify_source_authority(raw_u)
                            if ext_rank <= 4 and raw_u not in authoritative_ext_urls:
                                authoritative_ext_urls.append(raw_u)
                    if len(out) >= max_results:
                        break

                fetched_auth = 0
                for auth_url in authoritative_ext_urls[:4]:
                    fetched = self.fetch_page_excerpt(auth_url, timeout=3.5)
                    if fetched and is_relevant_business_source(fetched.title, fetched.excerpt, concept_name or query, domain_id=domain_id):
                        out.append(fetched)
                        fetched_auth += 1
                        if fetched_auth >= 2:
                            break
        except Exception:
            pass
        return out

    def _search_ddg_instant(self, query: str) -> list[ResearchSource]:
        out: list[ResearchSource] = []
        now = _now_iso()
        try:
            with httpx.Client(timeout=min(self.timeout, 5.0), follow_redirects=True, headers=self._headers) as client:
                resp = client.get(
                    "https://api.duckduckgo.com/",
                    params={"q": query, "format": "json", "no_html": "1", "skip_disambig": "1"},
                )
                if resp.status_code != 200:
                    return out
                data = resp.json()
                abstract = str(data.get("AbstractText") or "").strip()
                url = str(data.get("AbstractURL") or "").strip()
                if abstract and url:
                    tier, label, rank = classify_source_authority(url)
                    out.append(
                        ResearchSource(
                            url=url,
                            title=str(data.get("Heading") or query)[:180],
                            excerpt=abstract[:1800],
                            authority_tier=tier,
                            authority_label=label,
                            authority_rank=rank,
                            provider="duckduckgo_instant",
                            retrieved_at=now,
                        )
                    )
        except Exception:
            pass
        return out

    def fetch_page_excerpt(self, url: str, timeout: float = 4.0) -> ResearchSource | None:
        """SSRF-guarded page retrieval for authoritative Tier 1–4 sources (never bypasses bot gates)."""
        if not is_safe_public_url(url):
            return None
        try:
            with httpx.Client(timeout=timeout, follow_redirects=True, headers=self._headers) as client:
                resp = client.get(url)
                if resp.status_code != 200:
                    return None
                ctype = (resp.headers.get("content-type") or "").lower()
                if "text/html" not in ctype and "text/plain" not in ctype:
                    return None
                raw_html = resp.text[:180_000]
                if any(gate in raw_html[:2500].lower() for gate in ("captcha", "cloudflare", "verify you are human", "access denied")):
                    return None
                parser = _CleanTextHTMLParser()
                parser.feed(raw_html)
                text = parser.get_text()
                if len(text) < 120:
                    return None
                tier, label, rank = classify_source_authority(str(resp.url))
                return ResearchSource(
                    url=str(resp.url),
                    title=parser.get_title() or urlparse(url).netloc,
                    excerpt=text[:1800],
                    authority_tier=tier,
                    authority_label=label,
                    authority_rank=rank,
                    provider="authoritative_page_fetch",
                    retrieved_at=_now_iso(),
                )
        except Exception:
            return None
