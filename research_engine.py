"""Free, API-key-free RSS research engine for THEO AI.

Retrieves public Google News and Reddit RSS search items. It does not claim
that results are viral, representative, or statistically trending. Verify
claims and publication dates at the original sources before publishing.
"""
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from urllib.parse import quote_plus
from urllib.request import Request, urlopen
import re
import xml.etree.ElementTree as ET

USER_AGENT = "THEO-AI-Social-Manager/1.6 (public RSS reader)"


def _clean_text(value):
    """Convert RSS text/HTML fragments into readable plain text."""
    value = unescape(value or "")
    value = re.sub(r"<[^>]+>", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def _published_value(raw_date):
    if not raw_date:
        return "Date not supplied", None
    try:
        parsed = parsedate_to_datetime(raw_date)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        parsed = parsed.astimezone(timezone.utc)
        return parsed.strftime("%Y-%m-%d %H:%M UTC"), parsed.timestamp()
    except (TypeError, ValueError, OverflowError):
        return raw_date.strip(), None


def _fetch_feed(url, source_name, timeout=12, limit=12):
    request = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(request, timeout=timeout) as response:
        payload = response.read(2_000_000)
    root = ET.fromstring(payload)
    items = []
    for node in root.findall(".//item")[:limit]:
        title = _clean_text(node.findtext("title"))
        link = (node.findtext("link") or "").strip()
        description = _clean_text(node.findtext("description"))
        raw_date = (node.findtext("pubDate") or "").strip()
        if not title or not link:
            continue
        published, sort_timestamp = _published_value(raw_date)
        items.append({
            "title": title,
            "url": link,
            "summary": description,
            "published": published,
            "source": source_name,
            "_sort_timestamp": sort_timestamp,
        })
    return items


def _google_news_url(encoded_query, country):
    if country == "IN":
        return ("https://news.google.com/rss/search?q=" + encoded_query
                + "&hl=en-IN&gl=IN&ceid=IN:en")
    return ("https://news.google.com/rss/search?q=" + encoded_query
            + "&hl=en-US&gl=US&ceid=US:en")


def research_web_sources(
    topic,
    region="India",
    platform="All platforms",
    freshness_days=30,
    limit=15,
):
    """Search public RSS feeds and retain only verifiably dated recent items.

    India + Global queries both regional Google News feeds. Items without a
    parseable publication date are excluded because their freshness cannot
    be verified.
    """
    topic = " ".join((topic or "").split())
    if not topic:
        return {"results": [], "errors": ["Enter a research topic."], "query": ""}

    # Keep the user's topic intact; do not silently append an unrelated niche.
    query_parts = [topic]
    if platform and platform != "All platforms":
        query_parts.append(platform)
    query = " ".join(query_parts)
    encoded = quote_plus(query)

    if region == "India + Global":
        news_sources = [
            ("Google News RSS — India", _google_news_url(encoded, "IN")),
            ("Google News RSS — Global", _google_news_url(encoded, "US")),
        ]
    elif region == "Global":
        news_sources = [("Google News RSS — Global", _google_news_url(encoded, "US"))]
    else:
        news_sources = [("Google News RSS — India", _google_news_url(encoded, "IN"))]

    feeds = news_sources + [
        ("Reddit public RSS", f"https://www.reddit.com/search.rss?q={encoded}&sort=new&t=month")
    ]
    results, errors, seen = [], [], set()
    per_feed_limit = max(1, min(limit, 20))
    for source_name, url in feeds:
        try:
            for item in _fetch_feed(url, source_name, limit=per_feed_limit):
                key = item["url"]
                if key not in seen:
                    seen.add(key)
                    results.append(item)
        except Exception as exc:
            errors.append(f"{source_name}: {type(exc).__name__}: {exc}")

    # Enforce freshness after retrieval. Undated items are excluded rather
    # than being presented as recent without evidence.
    try:
        freshness_days = int(freshness_days)
    except (TypeError, ValueError):
        freshness_days = 30
    if freshness_days not in (7, 30, 90):
        freshness_days = 30

    now = datetime.now(timezone.utc).timestamp()
    cutoff = (datetime.now(timezone.utc) - timedelta(days=freshness_days)).timestamp()
    results = [
        item for item in results
        if item["_sort_timestamp"] is not None
        and cutoff <= item["_sort_timestamp"] <= now + 86400
    ]

    # Newest verified items first.
    results.sort(
        key=lambda item: item["_sort_timestamp"],
        reverse=True,
    )
    for item in results:
        item.pop("_sort_timestamp", None)
    return {"results": results[:max(1, limit)], "errors": errors, "query": query}
