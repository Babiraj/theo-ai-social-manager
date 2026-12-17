"""API-key-free RSS research engine with transparent relevance scoring.

This module collects public Google News and Reddit RSS items. Scores indicate
text overlap with the requested topic only; they are not popularity, quality,
credibility, or virality scores.
"""
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html import unescape
import re
from urllib.parse import quote_plus
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET


STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from",
    "how", "in", "is", "it", "of", "on", "or", "the", "to", "what",
    "when", "with", "your", "you", "latest", "best"
}


def _clean_text(value):
    value = unescape(value or "")
    value = re.sub(r"<[^>]+>", " ", value)
    return re.sub(r"\\s+", " ", value).strip()


def _tokens(value):
    return {
        token for token in re.findall(r"[a-z0-9]+", (value or "").lower())
        if len(token) > 1 and token not in STOP_WORDS
    }


def _relevance(topic, title, summary):
    """Return a simple, explainable topic-overlap score from 0 to 100."""
    topic_terms = _tokens(topic)
    if not topic_terms:
        return 0
    text_terms = _tokens((title or "") + " " + (summary or ""))
    matched = topic_terms.intersection(text_terms)
    return round(100 * len(matched) / len(topic_terms))


def _parse_date(value):
    if not value:
        return None, "Date not supplied"
    try:
        parsed = parsedate_to_datetime(value)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        parsed = parsed.astimezone(timezone.utc)
        return parsed, parsed.strftime("%Y-%m-%d %H:%M UTC")
    except (TypeError, ValueError, OverflowError):
        return None, value


def _fetch_feed(url, source_name, timeout=12, limit=20):
    request = Request(
        url,
        headers={"User-Agent": "THEO-AI-Social-Manager/1.5 (public RSS reader)"}
    )
    with urlopen(request, timeout=timeout) as response:
        payload = response.read()
    root = ET.fromstring(payload)
    items = []
    for node in root.findall(".//item")[:limit]:
        title = _clean_text(node.findtext("title"))
        link = (node.findtext("link") or "").strip()
        summary = _clean_text(node.findtext("description"))
        raw_date = (node.findtext("pubDate") or "").strip()
        parsed_date, published = _parse_date(raw_date)
        if not title or not link:
            continue
        items.append({
            "title": title,
            "url": link,
            "summary": summary,
            "published": published,
            "published_at": parsed_date,
            "source": source_name,
        })
    return items


def _google_news_url(encoded_query, market):
    if market == "India":
        return (
            f"https://news.google.com/rss/search?q={encoded_query}"
            "&hl=en-IN&gl=IN&ceid=IN:en"
        )
    return (
        f"https://news.google.com/rss/search?q={encoded_query}"
        "&hl=en-US&gl=US&ceid=US:en"
    )


def research_web_sources(topic, region="India", platform="All platforms", limit=15):
    """Search public Google News and Reddit RSS feeds without an API key."""
    topic = (topic or "").strip()
    if not topic:
        return {"results": [], "errors": ["Research topic is empty."], "query": ""}

    query = topic
    if platform and platform != "All platforms":
        query = f"{query} {platform}"
    encoded = quote_plus(query)

    markets = ["India", "Global"] if region == "India + Global" else [
        "India" if region == "India" else "Global"
    ]
    feeds = [
        ("Google News RSS (" + market + ")", _google_news_url(encoded, market))
        for market in markets
    ]
    feeds.append((
        "Reddit public RSS",
        f"https://www.reddit.com/search.rss?q={encoded}&sort=new&t=month"
    ))

    results, errors, seen = [], [], set()
    for source_name, url in feeds:
        try:
            for item in _fetch_feed(url, source_name, limit=max(limit, 20)):
                canonical_url = item["url"].split("?")[0].rstrip("/")
                normalized_title = re.sub(r"\\W+", "", item["title"].lower())
                key = canonical_url or normalized_title
                if key in seen:
                    continue
                seen.add(key)
                item["relevance_score"] = _relevance(
                    topic, item["title"], item["summary"]
                )
                if item["relevance_score"] >= 1:
                    score = item["relevance_score"]
                    item["relevance_label"] = (
                        "High" if score >= 60 else
                        "Medium" if score >= 30 else "Low"
                    )
                    results.append(item)
        except Exception as exc:
            errors.append(f"{source_name}: {type(exc).__name__}: {exc}")

    results.sort(
        key=lambda item: (
            item["relevance_score"],
            item["published_at"] or datetime.min.replace(tzinfo=timezone.utc)
        ),
        reverse=True
    )
    for item in results:
        item.pop("published_at", None)

    return {
        "results": results[:max(1, min(int(limit), 50))],
        "errors": errors,
        "query": query,
        "scoring_note": (
            "Relevance is a simple title/summary keyword-overlap score. "
            "It is not a popularity, credibility, or virality metric."
        )
    }
