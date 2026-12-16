"""Free, API-key-free RSS research engine for THEO AI.

This module retrieves public RSS search results. It does not claim that
headlines are viral or statistically trending; creators should verify claims
at the linked source before publishing.
"""
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import quote_plus
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET


def _fetch_feed(url, source_name, timeout=12, limit=12):
    request = Request(
        url,
        headers={"User-Agent": "THEO-AI-Social-Manager/1.4 (public RSS reader)"}
    )
    with urlopen(request, timeout=timeout) as response:
        payload = response.read()
    root = ET.fromstring(payload)
    items = []
    for node in root.findall(".//item")[:limit]:
        title = (node.findtext("title") or "").strip()
        link = (node.findtext("link") or "").strip()
        description = (node.findtext("description") or "").strip()
        pub_date = (node.findtext("pubDate") or "").strip()
        if not title or not link:
            continue
        published = pub_date
        if pub_date:
            try:
                published = parsedate_to_datetime(pub_date).astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
            except (TypeError, ValueError, OverflowError):
                pass
        items.append({
            "title": title,
            "url": link,
            "summary": description,
            "published": published or "Date not supplied",
            "source": source_name,
        })
    return items


def research_web_sources(topic, region="India", platform="All platforms", limit=15):
    """Search public Google News and Reddit RSS feeds without an API key."""
    query = " ".join(part for part in (topic, "fitness bodybuilding" if "fitness" not in topic.lower() else "", platform if platform != "All platforms" else "") if part)
    encoded = quote_plus(query)
    feeds = [
        (
            "Google News RSS",
            f"https://news.google.com/rss/search?q={encoded}&hl=en-IN&gl=IN&ceid=IN:en"
            if region == "India" else
            f"https://news.google.com/rss/search?q={encoded}&hl=en-US&gl=US&ceid=US:en"
        ),
        (
            "Reddit public RSS",
            f"https://www.reddit.com/search.rss?q={encoded}&sort=new&t=month"
        ),
    ]
    results, errors, seen = [], [], set()
    for source_name, url in feeds:
        try:
            for item in _fetch_feed(url, source_name, limit=limit):
                key = item["url"]
                if key not in seen:
                    seen.add(key)
                    results.append(item)
        except Exception as exc:
            errors.append(f"{source_name}: {type(exc).__name__}: {exc}")
    results.sort(key=lambda item: item["published"], reverse=True)
    return {"results": results[:limit], "errors": errors, "query": query}
