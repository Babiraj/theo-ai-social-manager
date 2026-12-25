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
from difflib import SequenceMatcher
import time
import xml.etree.ElementTree as ET

USER_AGENT = "THEO-AI-Social-Manager/1.9 (+public RSS reader)"
MAX_ATTEMPTS = 3
BACKOFF_SECONDS = (1, 3, 6)
MAX_RETRY_AFTER = 8


def _clean_text(value):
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
        try:
            parsed = datetime.fromisoformat(raw_date.replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            parsed = parsed.astimezone(timezone.utc)
            return parsed.strftime("%Y-%m-%d %H:%M UTC"), parsed.timestamp()
        except (TypeError, ValueError, OverflowError):
            return raw_date.strip(), None


def _publication_date(node):
    for tag in (
        "pubDate",
        "{http://purl.org/dc/elements/1.1/}date",
        "{http://purl.org/dc/terms/}date",
        "{http://www.w3.org/2005/Atom}published",
        "{http://www.w3.org/2005/Atom}updated",
    ):
        value = node.findtext(tag)
        if value and value.strip():
            return value.strip()
    return ""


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
    root_name = root.tag.rsplit("}", 1)[-1].lower()
    if root_name not in {"rss", "rdf", "feed"}:
        raise ET.ParseError(f"Unsupported RSS/Atom document root: {root.tag}")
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
        raw_date = _publication_date(node)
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


_STOP_WORDS = {"a","an","and","are","as","at","be","by","for","from","how","in","is","it","of","on","or","the","to","what","when","with","you","your","youtube","shorts","reels","instagram"}

def _tokens(value):
    return {t for t in re.findall(r"[a-z0-9]+", _clean_text(value).lower()) if len(t) > 1 and t not in _STOP_WORDS}

def relevance_score(topic, title, summary=""):
    """Explainable 0-100 lexical topic-match score."""
    terms = _tokens(topic)
    if not terms:
        return 0
    title_match = len(terms & _tokens(title)) / len(terms)
    summary_match = len(terms & _tokens(summary)) / len(terms)
    return round(100 * min(1.0, 0.75 * title_match + 0.25 * summary_match))

def relevance_label(score):
    return "High" if score >= 65 else ("Medium" if score >= 30 else "Low")

def source_assessment(source, url=""):
    label = (source or "").lower()
    match = re.search(r"https?://([^/]+)", url or "")
    host = match.group(1).lower() if match else ""
    if "reddit" in label or "reddit.com" in host:
        return {"source_type": "Community discussion", "source_note": "User-generated discussion; claims need independent checking."}
    if "google news" in label or "news.google.com" in host:
        return {"source_type": "News aggregator", "source_note": "Publisher varies by article; open the original link to assess it."}
    return {"source_type": "Other public source", "source_note": "Publisher identity and editorial standards not independently assessed."}

def _title_similarity(left, right):
    a, b = _tokens(left), _tokens(right)
    if not a or not b:
        return 0.0
    overlap = len(a & b) / len(a | b)
    sequence = SequenceMatcher(None, _clean_text(left).lower(), _clean_text(right).lower()).ratio()
    return max(overlap, sequence)

def enrich_research_results(results, topic):
    """Add relevance/source descriptors and flag, but never remove, near duplicates."""
    enriched = []
    for original in results:
        item = dict(original)
        score = relevance_score(topic, item.get("title", ""), item.get("summary", ""))
        item["relevance_score"] = score
        item["relevance_label"] = relevance_label(score)
        item.update(source_assessment(item.get("source", ""), item.get("url", "")))
        item["possible_duplicate"] = False
        enriched.append(item)
    group = 0
    assigned = set()
    for i, item in enumerate(enriched):
        if i in assigned:
            continue
        matches = [i]
        for j in range(i + 1, len(enriched)):
            if j not in assigned and _title_similarity(item.get("title", ""), enriched[j].get("title", "")) >= 0.82:
                matches.append(j)
        if len(matches) > 1:
            group += 1
            for j in matches:
                enriched[j]["possible_duplicate"] = True
                enriched[j]["possible_duplicate_group"] = group
                assigned.add(j)
        else:
            assigned.add(i)
    return enriched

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
            "research_status": "error",
            "pipeline_diagnostics": {
                "items_received": 0,
                "unique_items": 0,
                "items_removed_by_url_deduplication": 0,
                "items_with_publication_date": 0,
                "items_missing_publication_date": 0,
                "items_with_unusable_publication_date": 0,
                "items_within_freshness_window": 0,
                "items_outside_freshness_window": 0,
                "items_scored_for_relevance": 0,
                "possible_duplicate_items": 0,
                "items_returned": 0,
            },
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
        lambda q: [
            f"https://www.reddit.com/search.rss?q={quote_plus(q)}&sort=new&t={reddit_window}",
            f"https://old.reddit.com/search.rss?q={quote_plus(q)}&sort=new&t={reddit_window}",
        ],
    ))

    all_items, errors, source_status = [], [], []
    seen = set()
    per_feed_limit = max(1, min(int(limit), 20))

    for source_name, url_builder in source_specs:
        source_items = []
        used_query = queries[0]
        failures = []
        request_succeeded = False
        used_fallback = False
        for query_index, candidate in enumerate(queries):
            used_query = candidate
            urls = url_builder(candidate)
            if isinstance(urls, str):
                urls = [urls]
            for url_index, url in enumerate(urls):
                try:
                    source_items = _fetch_feed(
                        url,
                        source_name,
                        limit=per_feed_limit,
                    )
                    request_succeeded = True
                    used_fallback = used_fallback or url_index > 0
                    break
                except (URLError, TimeoutError, OSError, ET.ParseError, RuntimeError) as exc:
                    failures.append(f"{url}: {type(exc).__name__}: {exc}")
            if source_items or query_index == len(queries) - 1:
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
            "status": "error" if failures and not request_succeeded else (
                "success" if source_items else "empty"
            ),
            "items_received": len(source_items),
            "unique_items_added": added,
            "query_used": used_query,
        }
        if used_fallback:
            status["fallback_used"] = True
        if failures:
            status["attempt_errors"] = failures
        if failures and not request_succeeded:
            status["error"] = failures[-1]
            errors.append(f"{source_name}: {failures[-1]}")
        source_status.append(status)

    now = datetime.now(timezone.utc).timestamp()
    cutoff = (datetime.now(timezone.utc) - timedelta(days=freshness_days)).timestamp()
    dated_items = [item for item in all_items if item["_sort_timestamp"] is not None]
    missing_date_count = sum(
        item.get("published") == "Date not supplied" for item in all_items
    )
    results = [item for item in dated_items if cutoff <= item["_sort_timestamp"] <= now + 86400]
    fresh_item_count = len(results)
    results.sort(key=lambda item: item["_sort_timestamp"], reverse=True)

    for status in source_status:
        source_items = [item for item in all_items if item["source"] == status["source"]]
        status["items_with_publication_date"] = sum(
            item["_sort_timestamp"] is not None for item in source_items
        )
        status["items_within_freshness_window"] = sum(
            item in results for item in source_items
        )
        status["items_outside_freshness_window"] = (
            status["items_with_publication_date"]
            - status["items_within_freshness_window"]
        )

    for item in results:
        item.pop("_sort_timestamp", None)
    results = enrich_research_results(results, topic)
    results.sort(key=lambda item: (item["relevance_score"], item.get("published", "")), reverse=True)
    possible_duplicate_count = sum(item["possible_duplicate"] for item in results)
    results = results[:max(1, int(limit))]
    for status in source_status:
        status["items_returned"] = sum(
            item["source"] == status["source"] for item in results
        )
    source_errors = sum(status["status"] == "error" for status in source_status)
    research_status = "success" if results else (
        "error" if source_status and source_errors == len(source_status) else "empty"
    )

    return {
        "results": results,
        "errors": errors,
        "source_status": source_status,
        "query": query,
        "freshness_days": freshness_days,
        "research_status": research_status,
        "pipeline_diagnostics": {
            "items_received": sum(status["items_received"] for status in source_status),
            "unique_items": len(all_items),
            "items_removed_by_url_deduplication": (
                sum(status["items_received"] for status in source_status) - len(all_items)
            ),
            "items_with_publication_date": len(dated_items),
            "items_missing_publication_date": missing_date_count,
            "items_with_unusable_publication_date": (
                len(all_items) - len(dated_items) - missing_date_count
            ),
            "items_within_freshness_window": fresh_item_count,
            "items_outside_freshness_window": len(dated_items) - fresh_item_count,
            "items_scored_for_relevance": fresh_item_count,
            "possible_duplicate_items": possible_duplicate_count,
            "items_returned": len(results),
        },
    }
