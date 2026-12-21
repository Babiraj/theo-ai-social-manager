"""Reliable, API-key-free RSS research for THEO AI.

Reads public Google News and Reddit RSS feeds. Result counts are not proof of
virality, audience demand, or factual accuracy.
"""
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from urllib.error import HTTPError, URLError
from urllib.parse import quote_plus
from urllib.request import Request, urlopen
import re
import time
import xml.etree.ElementTree as ET

USER_AGENT = "THEO-AI-Social-Manager/1.7 (+public RSS reader)"
MAX_ATTEMPTS = 3
BACKOFF_SECONDS = (1, 3, 6)
MAX_RETRY_AFTER = 8


def _clean_text(value):
    value = unescape(value or "")
    value = re.sub(r"<[^>]+>", " ", value)
    return re.sub(r"\\s+", " ", value).strip()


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
        try:
            parsed = datetime.fromisoformat(raw_date.replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            parsed = parsed.astimezone(timezone.utc)
            return parsed.strftime("%Y-%m-%d %H:%M UTC"), parsed.timestamp()
        except (TypeError, ValueError, OverflowError):
            return raw_date.strip(), None


def _retry_delay(exc, attempt):
    if isinstance(exc, HTTPError):
        retry_after = exc.headers.get("Retry-After") if exc.headers else None
        if retry_after:
            try:
                return min(MAX_RETRY_AFTER, max(0, int(retry_after)))
            except (TypeError, ValueError):
                try:
                    retry_at = parsedate_to_datetime(retry_after)
                    if retry_at.tzinfo is None:
                        retry_at = retry_at.replace(tzinfo=timezone.utc)
                    seconds = (retry_at - datetime.now(timezone.utc)).total_seconds()
                    return min(MAX_RETRY_AFTER, max(0, int(seconds)))
                except (TypeError, ValueError, OverflowError):
                    pass
    return BACKOFF_SECONDS[min(attempt, len(BACKOFF_SECONDS) - 1)]


def _fetch_feed(url, source_name, timeout=12, limit=12):
    last_error = None
    payload = None
    for attempt in range(MAX_ATTEMPTS):
        request = Request(
            url,
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml",
            },
        )
        try:
            with urlopen(request, timeout=timeout) as response:
                payload = response.read(2_000_000)
            break
        except HTTPError as exc:
            last_error = exc
            transient = exc.code == 429 or 500 <= exc.code <= 599
            if not transient or attempt == MAX_ATTEMPTS - 1:
                raise
        except (URLError, TimeoutError, OSError) as exc:
            last_error = exc
            if attempt == MAX_ATTEMPTS - 1:
                raise
        time.sleep(_retry_delay(last_error, attempt))

    if payload is None:
        raise last_error or RuntimeError("RSS request returned no data")

    root = ET.fromstring(payload)
    nodes = root.findall(".//item")
    if not nodes:
        nodes = root.findall(".//{http://www.w3.org/2005/Atom}entry")

    items = []
    for node in nodes[:limit]:
        title = _clean_text(
            node.findtext("title") or node.findtext("{http://www.w3.org/2005/Atom}title")
        )
        link = (node.findtext("link") or "").strip()
        if not link:
            atom_link = node.find("{http://www.w3.org/2005/Atom}link")
            if atom_link is not None:
                link = (atom_link.attrib.get("href") or "").strip()
        description = _clean_text(
            node.findtext("description")
            or node.findtext("{http://www.w3.org/2005/Atom}summary")
            or node.findtext("{http://www.w3.org/2005/Atom}content")
        )
        raw_date = (
            node.findtext("pubDate")
            or node.findtext("{http://www.w3.org/2005/Atom}published")
            or node.findtext("{http://www.w3.org/2005/Atom}updated")
            or ""
        ).strip()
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
        return (
            "https://news.google.com/rss/search?q=" + encoded_query
            + "&hl=en-IN&gl=IN&ceid=IN:en"
        )
    return (
        "https://news.google.com/rss/search?q=" + encoded_query
        + "&hl=en-US&gl=US&ceid=US:en"
    )


def research_web_sources(
    topic,
    region="India",
    platform="All platforms",
    freshness_days=30,
    limit=15,
):
    """Search public RSS sources and retain only verifiably recent items."""
    topic = " ".join((topic or "").split())
    if not topic:
        return {
            "results": [],
            "errors": ["Enter a research topic."],
            "source_status": [],
            "query": "",
        }

    try:
        freshness_days = int(freshness_days)
    except (TypeError, ValueError):
        freshness_days = 30
    if freshness_days not in (7, 30, 90):
        freshness_days = 30

    query = topic
    if platform and platform != "All platforms":
        query = f"{topic} {platform}"
    queries = [query]
    if query != topic:
        queries.append(topic)

    if region == "India + Global":
        news_regions = [
            ("Google News RSS — India", "IN"),
            ("Google News RSS — Global", "US"),
        ]
    elif region == "Global":
        news_regions = [("Google News RSS — Global", "US")]
    else:
        news_regions = [("Google News RSS — India", "IN")]

    # Use a one-year provider window for 90-day research; exact local filtering
    # below still limits results to the selected 90 days.
    reddit_window = "year" if freshness_days == 90 else "month"
    source_specs = [
        (name, lambda q, country=country: _google_news_url(quote_plus(q), country))
        for name, country in news_regions
    ]
    source_specs.append((
        "Reddit public RSS",
        lambda q: f"https://www.reddit.com/search.rss?q={quote_plus(q)}&sort=new&t={reddit_window}",
    ))

    all_items, errors, source_status = [], [], []
    seen = set()
    per_feed_limit = max(1, min(int(limit), 20))

    for source_name, url_builder in source_specs:
        source_items = []
        used_query = queries[0]
        failure = None
        for query_index, candidate in enumerate(queries):
            used_query = candidate
            try:
                source_items = _fetch_feed(
                    url_builder(candidate),
                    source_name,
                    limit=per_feed_limit,
                )
                if source_items or query_index == len(queries) - 1:
                    break
            except Exception as exc:
                failure = f"{type(exc).__name__}: {exc}"
                break

        added = 0
        for item in source_items:
            key = item["url"]
            if key not in seen:
                seen.add(key)
                all_items.append(item)
                added += 1

        status = {
            "source": source_name,
            "status": "error" if failure else ("success" if source_items else "empty"),
            "items_received": len(source_items),
            "unique_items_added": added,
            "query_used": used_query,
        }
        if failure:
            status["error"] = failure
            errors.append(f"{source_name}: {failure}")
        source_status.append(status)

    now = datetime.now(timezone.utc).timestamp()
    cutoff = (datetime.now(timezone.utc) - timedelta(days=freshness_days)).timestamp()
    results = [
        item for item in all_items
        if item["_sort_timestamp"] is not None
        and cutoff <= item["_sort_timestamp"] <= now + 86400
    ]
    results.sort(key=lambda item: item["_sort_timestamp"], reverse=True)

    for item in results:
        item.pop("_sort_timestamp", None)

    return {
        "results": results[:max(1, int(limit))],
        "errors": errors,
        "source_status": source_status,
        "query": query,
        "freshness_days": freshness_days,
    }
