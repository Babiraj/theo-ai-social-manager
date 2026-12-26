"""Reliable, API-key-free RSS research for THEO AI.

Reads public Google News and Reddit RSS feeds. Result counts are not proof of
virality, audience demand, or factual accuracy.
"""
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, quote_plus, urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen
import re
from difflib import SequenceMatcher
import time
import xml.etree.ElementTree as ET

USER_AGENT = "THEO-AI-Social-Manager/2.0 (+public RSS reader)"
MAX_ATTEMPTS = 3
BACKOFF_SECONDS = (1, 2, 4)
MAX_RETRY_AFTER = 8
DEFAULT_MINIMUM_RELEVANCE = 40

_FITNESS_CATEGORIES = {
    "Bodybuilding": {
        "match": ("bodybuilding", "bodybuilder", "body build", "physique"),
        "terms": ("bodybuilding", "bodybuilder", "hypertrophy", "muscle", "resistance training", "physique"),
        "queries": ("bodybuilding muscle growth", "bodybuilding resistance training"),
    },
    "Muscle Growth": {
        "match": ("muscle growth", "muscle building", "hypertrophy", "gain muscle"),
        "terms": ("muscle", "hypertrophy", "resistance training", "progressive overload", "protein synthesis"),
        "queries": ("muscle hypertrophy research", "muscle building training"),
    },
    "Gym Workouts": {
        "match": ("gym workout", "gym workouts", "workout routine", "weight training"),
        "terms": ("workout", "weight training", "resistance training", "exercise routine", "gym"),
        "queries": ("gym workout routine", "weight training program"),
    },
    "Exercise Science": {
        "match": ("exercise science", "exercise physiology", "sports science"),
        "terms": (
            "exercise science",
            "exercise physiology",
            "training adaptation",
            "physical activity",
            "exercise",
            "workout",
            "training",
            "biomechanics",
            "kinesiology",
            "motor learning",
            "endurance",
            "resistance training",
        ),
        "queries": ("exercise science research", "exercise physiology study"),
        "evidence_terms": (
            "exercise science",
            "exercise physiology",
            "sports science",
            "training adaptation",
            "physical activity",
            "exercise training",
            "exercise program",
            "exercise intervention",
            "resistance exercise",
            "aerobic exercise",
            "exercise adaptation",
            "progressive resistance",
            "muscle hypertrophy",
            "muscle strength",
            "workout routine",
            "biomechanics",
            "kinesiology",
            "motor learning",
            "endurance training",
            "resistance training",
            "strength training",
            "cardiorespiratory fitness",
            "muscular strength",
            "sports performance",
            "athletic performance",
            "body composition",
            "vo2 max",
        ),
    },
    "Sports Nutrition": {
        "match": ("sports nutrition", "exercise nutrition", "athlete nutrition"),
        "terms": ("sports nutrition", "athlete", "protein", "carbohydrate", "hydration", "nutrition"),
        "queries": ("sports nutrition research", "nutrition for athletes"),
    },
    "Fitness Supplements": {
        "match": ("fitness supplement", "fitness supplements", "sports supplement"),
        "terms": ("supplement", "creatine", "protein powder", "pre workout", "sports nutrition"),
        "queries": ("fitness supplement evidence", "creatine sports nutrition research"),
    },
    "Fat Loss": {
        "match": ("fat loss", "lose fat", "weight loss", "body fat"),
        "terms": ("fat loss", "weight loss", "body composition", "calorie deficit", "metabolic"),
        "queries": ("fat loss evidence", "weight loss exercise research"),
    },
    "Strength Training": {
        "match": ("strength training", "strength workout", "powerlifting", "resistance training"),
        "terms": ("strength training", "powerlifting", "resistance training", "progressive overload", "strength"),
        "queries": ("strength training research", "resistance training program"),
    },
    "Beginner Fitness": {
        "match": ("beginner fitness", "fitness for beginners", "beginner workout"),
        "terms": ("beginner", "exercise", "workout", "training program", "physical activity"),
        "queries": ("beginner workout guide", "starting an exercise program"),
    },
    "Fitness Industry Trends": {
        "match": ("fitness industry", "fitness trends", "gym industry"),
        "terms": ("fitness industry", "gym business", "fitness market", "health club", "fitness technology"),
        "queries": ("fitness industry trends", "gym and fitness market"),
    },
}

_BROAD_FITNESS_TERMS = {
    "fitness": ("exercise", "workout", "strength training", "physical activity", "gym"),
}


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


def _fetch_feed(url, source_name, timeout=12, limit=12, telemetry=None):
    last_error = None
    payload = None
    for attempt in range(MAX_ATTEMPTS):
        if telemetry is not None:
            telemetry["request_attempts"] = telemetry.get("request_attempts", 0) + 1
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
        if telemetry is not None:
            telemetry["retry_count"] = telemetry.get("retry_count", 0) + 1
            telemetry["retry_errors"] = telemetry.get("retry_errors", [])
            telemetry["retry_errors"].append(
                f"{type(last_error).__name__}: {last_error}"
            )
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
        publisher_node = node.find("source")
        publisher = _clean_text(
            (publisher_node.text if publisher_node is not None else "")
            or node.findtext("{http://www.w3.org/2005/Atom}source/{http://www.w3.org/2005/Atom}title")
        )
        publisher_url = (
            publisher_node.attrib.get("url", "").strip()
            if publisher_node is not None
            else ""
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
            "published_original": raw_date,
            "source": source_name,
            "publisher": publisher or source_name,
            "publisher_url": publisher_url,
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


_STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from",
    "how", "in", "is", "it", "of", "on", "or", "the", "to", "what",
    "when", "with", "you", "your", "youtube", "shorts", "reels",
    "instagram", "india", "global", "fitness",
}

_GENERIC_RELEVANCE_TERMS = {
    "research", "study", "health", "science", "fitness", "india", "youtube",
}


def _tokens(value):
    return {
        token for token in re.findall(r"[a-z0-9]+", _clean_text(value).lower())
        if len(token) > 1 and token not in _STOP_WORDS
    }


def _contains_term(tokens, phrase):
    phrase_tokens = tuple(re.findall(r"[a-z0-9]+", phrase.lower()))
    if not phrase_tokens:
        return False
    if len(phrase_tokens) == 1:
        return phrase_tokens[0] in tokens
    words = tuple(tokens)
    # Keep phrase order for reliable multi-word evidence matches.
    return any(words[index:index + len(phrase_tokens)] == phrase_tokens
               for index in range(len(words) - len(phrase_tokens) + 1))


def _ordered_tokens(value):
    normalized = _clean_text(value).lower().replace("vo₂", "vo2")
    return tuple(re.findall(r"[a-z0-9]+", normalized))


def _topic_profile(topic):
    lowered = _clean_text(topic).lower()
    categories = [
        (name, profile)
        for name, profile in _FITNESS_CATEGORIES.items()
        if any(phrase in lowered for phrase in profile["match"])
    ]
    terms = _tokens(topic)
    # A generic fitness query should expand toward concrete exercise subjects,
    # but generic "fitness" itself is never evidence of relevance.
    if not categories and "fitness" in re.findall(r"[a-z0-9]+", lowered):
        return terms, list(_BROAD_FITNESS_TERMS["fitness"]), []
    related = []
    queries = []
    for _, profile in categories:
        related.extend(profile["terms"])
        queries.extend(profile["queries"])
    return terms, list(dict.fromkeys(related)), list(dict.fromkeys(queries))


def _exercise_science_profile(topic):
    lowered = _clean_text(topic).lower()
    for name, profile in _FITNESS_CATEGORIES.items():
        if name == "Exercise Science" and any(
            phrase in lowered for phrase in profile["match"]
        ):
            return profile
    return None


def _exercise_evidence_matches(profile, title_ordered, summary_ordered):
    evidence_terms = profile.get("evidence_terms", ())
    title_matches = [
        phrase for phrase in evidence_terms
        if _contains_term(title_ordered, phrase)
    ]
    summary_matches = [
        phrase for phrase in evidence_terms
        if phrase not in title_matches
        and _contains_term(summary_ordered, phrase)
    ]
    return title_matches + summary_matches


def relevance_assessment(topic, title, summary=""):
    """Return a relevance score and the matched, topic-specific evidence."""
    direct_terms, related_terms, _ = _topic_profile(topic)
    title_ordered = _ordered_tokens(title)
    summary_ordered = _ordered_tokens(summary)
    title_tokens, summary_tokens = set(title_ordered), set(summary_ordered)
    exercise_profile = _exercise_science_profile(topic)
    exercise_matches = (
        _exercise_evidence_matches(exercise_profile, title_ordered, summary_ordered)
        if exercise_profile else []
    )

    direct_matches = direct_terms & (title_tokens | summary_tokens)
    direct_title = direct_terms & title_tokens
    direct_summary = direct_terms & summary_tokens
    direct_score = 0
    if direct_terms:
        direct_score = round(
            75 * (len(direct_title) / len(direct_terms))
            + 25 * (len(direct_summary - direct_title) / len(direct_terms))
        )

    related_title = [
        phrase for phrase in related_terms if _contains_term(title_ordered, phrase)
    ]
    related_summary = [
        phrase for phrase in related_terms
        if phrase not in related_title and _contains_term(summary_ordered, phrase)
    ]
    related_score = min(
        85,
        (45 if related_title else 0)
        + min(35, 18 * max(0, len(related_title) - 1))
        + (20 if related_summary else 0),
    )
    score = min(100, max(direct_score, related_score))
    matched = sorted(direct_matches) + related_title + related_summary

    # Exercise Science is evidence-gated: broad publishing terms and
    # methodology words cannot establish relevance by themselves.
    if exercise_profile and not exercise_matches:
        score = 0
        matched = []
        reason = (
            "Exercise Science requires at least one exercise-specific evidence "
            "term; generic research, study, health or science words are insufficient."
        )
        return {
            "score": score,
            "matched_terms": [],
            "reason": reason,
        }

    generic_matches = {
        term for term in matched if term in _GENERIC_RELEVANCE_TERMS
    }
    if matched and generic_matches and set(matched).issubset(generic_matches):
        score = 0
        reason = (
            "Generic words alone cannot establish topic relevance."
        )
        matched = []
        return {
            "score": score,
            "matched_terms": [],
            "reason": reason,
        }

    if matched:
        reason = "Matched topic-specific terms: " + ", ".join(dict.fromkeys(matched))
    else:
        reason = "No topic-specific terms matched; generic words are not sufficient."
    return {
        "score": score,
        "matched_terms": list(dict.fromkeys(matched)),
        "reason": reason,
    }


def relevance_score(topic, title, summary=""):
    """Explainable 0-100 weighted topic-match score."""
    return relevance_assessment(topic, title, summary)["score"]


def relevance_label(score):
    return "High" if score >= 70 else ("Medium" if score >= DEFAULT_MINIMUM_RELEVANCE else "Low")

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

def enrich_research_results(results, topic, minimum_relevance=DEFAULT_MINIMUM_RELEVANCE):
    """Add explainable relevance/source descriptors and flag near duplicates."""
    enriched = []
    for original in results:
        item = dict(original)
        assessment = relevance_assessment(
            topic, item.get("title", ""), item.get("summary", "")
        )
        score = assessment["score"]
        item["relevance_score"] = score
        item["relevance_label"] = relevance_label(score)
        item["relevance_matched_terms"] = assessment["matched_terms"]
        item["relevance_accepted"] = (
            score > 0 and score >= minimum_relevance
        )
        item["rejection_reason"] = (
            "" if item["relevance_accepted"]
            else f'{assessment["reason"]} Score {score} is below minimum {minimum_relevance}.'
        )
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

def _normalized_url(url):
    raw_url = (url or "").strip()
    if raw_url.startswith("//"):
        raw_url = "https:" + raw_url
    try:
        parts = urlsplit(raw_url)
        host = (parts.hostname or "").lower()
        port_number = parts.port
    except ValueError:
        return ""
    if parts.scheme.lower() not in {"http", "https"} or not host:
        return ""
    if host.startswith("www."):
        host = host[4:]
    default_port = 80 if parts.scheme.lower() == "http" else 443
    port = f":{port_number}" if port_number and port_number != default_port else ""
    netloc = host + port
    query = urlencode(sorted(
        (key, value) for key, value in parse_qsl(parts.query, keep_blank_values=True)
        if not key.lower().startswith("utm_") and key.lower() not in {"fbclid", "gclid"}
    ))
    path = parts.path.rstrip("/") or "/"
    return urlunsplit((parts.scheme.lower() or "https", netloc, path, query, ""))


def _empty_diagnostics():
    return {
        "items_received": 0,
        "unique_items": 0,
        "items_removed_by_url_deduplication": 0,
        "items_with_invalid_urls": 0,
        "items_with_publication_date": 0,
        "items_missing_publication_date": 0,
        "items_with_unusable_publication_date": 0,
        "items_within_freshness_window": 0,
        "items_outside_freshness_window": 0,
        "items_scored_for_relevance": 0,
        "high_relevance_items": 0,
        "medium_relevance_items": 0,
        "low_relevance_items": 0,
        "items_rejected_by_relevance": 0,
        "possible_duplicate_items": 0,
        "items_returned": 0,
        "request_attempts": 0,
        "retry_count": 0,
        "sources": {},
        "rejected_items": [],
    }


def _search_queries(topic, platform):
    direct_query = topic
    if platform and platform != "All platforms":
        direct_query = f"{topic} {platform}"
    _, _, related_queries = _topic_profile(topic)
    queries = [direct_query]
    queries.extend(related_queries)
    return list(dict.fromkeys(queries))[:3]


def _fresh_items(items, freshness_days, now=None):
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=freshness_days)
    cutoff_timestamp, now_timestamp = cutoff.timestamp(), now.timestamp()
    return [
        item for item in items
        if item.get("_sort_timestamp") is not None
        and cutoff_timestamp <= item["_sort_timestamp"] <= now_timestamp
    ]


def research_web_sources(
    topic,
    region="India",
    platform="All platforms",
    freshness_days=30,
    limit=15,
    minimum_relevance=DEFAULT_MINIMUM_RELEVANCE,
):
    """Search public RSS sources, then freshness- and relevance-filter results."""
    topic = " ".join((topic or "").split())
    diagnostics = _empty_diagnostics()
    if not topic:
        return {
            "results": [],
            "errors": ["Enter a research topic."],
            "source_status": [],
            "query": "",
            "research_status": "error",
            "pipeline_diagnostics": diagnostics,
        }

    try:
        freshness_days = int(freshness_days)
    except (TypeError, ValueError):
        freshness_days = 30
    if freshness_days not in (7, 30, 90):
        freshness_days = 30
    try:
        minimum_relevance = int(minimum_relevance)
    except (TypeError, ValueError):
        minimum_relevance = DEFAULT_MINIMUM_RELEVANCE
    minimum_relevance = max(0, min(100, minimum_relevance))

    queries = _search_queries(topic, platform)
    query = queries[0]
    if region == "India + Global":
        news_regions = [
            ("Google News RSS — India", "IN"),
            ("Google News RSS — Global", "US"),
        ]
    elif region == "Global":
        news_regions = [("Google News RSS — Global", "US")]
    else:
        news_regions = [("Google News RSS — India", "IN")]

    reddit_window = "year" if freshness_days == 90 else "month"
    source_specs = [
        (name, lambda q, country=country: [
            _google_news_url(quote_plus(q), country)
        ])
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
    seen_urls = set()
    invalid_url_count = 0
    valid_received_count = 0
    per_feed_limit = max(1, min(int(limit), 20))
    for source_name, url_builder in source_specs:
        source_items = []
        failures = []
        request_succeeded = False
        used_fallback = False
        source_telemetry = {"request_attempts": 0, "retry_count": 0, "retry_errors": []}
        used_query = queries[0]
        for candidate in queries:
            used_query = candidate
            for url_index, url in enumerate(url_builder(candidate)):
                telemetry = {"request_attempts": 0, "retry_count": 0, "retry_errors": []}
                try:
                    fetched = _fetch_feed(
                        url,
                        source_name,
                        limit=per_feed_limit,
                        telemetry=telemetry,
                    )
                    source_items.extend(fetched)
                    request_succeeded = True
                    used_fallback = used_fallback or url_index > 0
                    break
                except (URLError, TimeoutError, OSError, ET.ParseError, RuntimeError) as exc:
                    failures.append(f"{url}: {type(exc).__name__}: {exc}")
                finally:
                    source_telemetry["request_attempts"] += telemetry["request_attempts"]
                    source_telemetry["retry_count"] += telemetry["retry_count"]
                    source_telemetry["retry_errors"].extend(telemetry["retry_errors"])

        added = 0
        unique_source_urls = set()
        source_invalid_urls = 0
        for item in source_items:
            key = _normalized_url(item.get("url", ""))
            if not key:
                source_invalid_urls += 1
                continue
            valid_received_count += 1
            unique_source_urls.add(key)
            if key not in seen_urls:
                seen_urls.add(key)
                item["_normalized_url"] = key
                all_items.append(item)
                added += 1

        source_state = "error" if failures and not request_succeeded else (
            "success" if source_items else "empty"
        )
        status = {
            "source": source_name,
            "status": source_state,
            "items_received": len(source_items),
            "unique_items_added": added,
            "duplicate_items_removed": len(source_items) - source_invalid_urls - len(unique_source_urls),
            "items_with_invalid_urls": source_invalid_urls,
            "query_used": used_query,
            "request_attempts": source_telemetry["request_attempts"],
            "retry_count": source_telemetry["retry_count"],
        }
        if used_fallback:
            status["fallback_used"] = True
        if failures:
            status["attempt_errors"] = failures
        if source_telemetry["retry_errors"]:
            status["retry_errors"] = source_telemetry["retry_errors"]
        if failures and not request_succeeded:
            status["error"] = failures[-1]
            errors.append(f"{source_name}: {failures[-1]}")
        source_status.append(status)
        invalid_url_count += source_invalid_urls

    diagnostics["items_received"] = sum(row["items_received"] for row in source_status)
    diagnostics["unique_items"] = len(all_items)
    diagnostics["items_with_invalid_urls"] = invalid_url_count
    diagnostics["items_removed_by_url_deduplication"] = valid_received_count - diagnostics["unique_items"]
    diagnostics["request_attempts"] = sum(row["request_attempts"] for row in source_status)
    diagnostics["retry_count"] = sum(row["retry_count"] for row in source_status)
    diagnostics["sources"] = {
        row["source"]: {
            "items_received": row["items_received"],
            "unique_items_added": row["unique_items_added"],
            "duplicate_items_removed": row["duplicate_items_removed"],
            "items_with_invalid_urls": row["items_with_invalid_urls"],
            "request_attempts": row["request_attempts"],
            "retry_count": row["retry_count"],
        }
        for row in source_status
    }

    dated_items = [item for item in all_items if item.get("_sort_timestamp") is not None]
    missing_date_count = sum(
        item.get("published") == "Date not supplied" for item in all_items
    )
    fresh_items = _fresh_items(all_items, freshness_days)
    fresh_urls = {item["_normalized_url"] for item in fresh_items}
    diagnostics["items_with_publication_date"] = len(dated_items)
    diagnostics["items_missing_publication_date"] = missing_date_count
    diagnostics["items_with_unusable_publication_date"] = (
        len(all_items) - len(dated_items) - missing_date_count
    )
    diagnostics["items_within_freshness_window"] = len(fresh_items)
    diagnostics["items_outside_freshness_window"] = len(dated_items) - len(fresh_items)

    scored = enrich_research_results(fresh_items, topic, minimum_relevance)
    accepted = [item for item in scored if item["relevance_accepted"]]
    rejected = [item for item in scored if not item["relevance_accepted"]]
    for item in scored:
        label = item["relevance_label"].lower()
        diagnostics[f"{label}_relevance_items"] += 1
    diagnostics["items_scored_for_relevance"] = len(scored)
    diagnostics["items_rejected_by_relevance"] = len(rejected)
    diagnostics["rejected_items"] = [
        {
            "title": item["title"],
            "url": item["url"],
            "source": item["source"],
            "published": item["published"],
            "relevance_score": item["relevance_score"],
            "rejection_reason": item["rejection_reason"],
        }
        for item in rejected
    ]

    accepted.sort(
        key=lambda item: (item["relevance_score"], item.get("_sort_timestamp", 0)),
        reverse=True,
    )
    possible_duplicate_count = sum(item["possible_duplicate"] for item in accepted)
    results = accepted[:max(1, int(limit))]
    for item in results:
        item.pop("_sort_timestamp", None)
        item.pop("_normalized_url", None)
    diagnostics["possible_duplicate_items"] = possible_duplicate_count
    diagnostics["items_returned"] = len(results)

    for status in source_status:
        source_unique = [item for item in all_items if item["source"] == status["source"]]
        source_dated = [item for item in source_unique if item.get("_sort_timestamp") is not None]
        source_fresh = [item for item in source_unique if item["_normalized_url"] in fresh_urls]
        source_scored = [item for item in scored if item["source"] == status["source"]]
        status["items_with_publication_date"] = len(source_dated)
        status["items_within_freshness_window"] = len(source_fresh)
        status["items_outside_freshness_window"] = len(source_dated) - len(source_fresh)
        status["items_scored_for_relevance"] = len(source_scored)
        status["high_relevance_items"] = sum(item["relevance_label"] == "High" for item in source_scored)
        status["medium_relevance_items"] = sum(item["relevance_label"] == "Medium" for item in source_scored)
        status["low_relevance_items"] = sum(item["relevance_label"] == "Low" for item in source_scored)
        status["items_rejected_by_relevance"] = sum(not item["relevance_accepted"] for item in source_scored)
        status["items_returned"] = sum(item["source"] == status["source"] for item in results)
    source_errors = sum(status["status"] == "error" for status in source_status)
    research_status = "success" if results else (
        "error" if source_status and source_errors == len(source_status) else "empty"
    )

    return {
        "results": results,
        "errors": errors,
        "source_status": source_status,
        "query": query,
        "queries": queries,
        "freshness_days": freshness_days,
        "minimum_relevance": minimum_relevance,
        "research_status": research_status,
        "pipeline_diagnostics": diagnostics,
    }
