# THEO AI Social Media Manager

Streamlit-based social content workspace for THEOLOGY0.

## Current modules
- Dashboard and six-agent status view
- Content Studio (Gemini API; requires `GEMINI_API_KEY` in Streamlit Secrets)
- Researcher Agent (public Google News and Reddit RSS; no Gemini Search Grounding key required)
- Approval Center, Analytics placeholder, and Settings

## Run locally

```bash
python -m pip install -r requirements.txt
python -m pip install streamlit
streamlit run app.py
```

Add the Gemini key only through Streamlit Secrets (never commit it):

```toml
GEMINI_API_KEY = "your_key_here"
```

## Research limitations
The Researcher Agent collects public RSS items. RSS search results are not proof of virality, audience demand, or factual accuracy. Check original links and dates before using claims in published content. RSS availability depends on the external providers and network access; no paid API is required by this module.

## Research quality intelligence (v1.9)
- Explainable 0–100 lexical relevance score with High / Medium / Low labels.
- Source-channel descriptions distinguish community discussions from news aggregators; they do not certify credibility.
- Likely duplicate headlines are flagged while independent source URLs are retained.
- 7/30/90-day freshness filtering, timezone normalization and bounded RSS retry handling.
- Reddit search tries `www.reddit.com` and then `old.reddit.com` independently; a failure on one source does not stop another source.
- Pipeline diagnostics show received, URL-unique, dated, fresh, relevance-scored and returned item counts. Items without a verifiable date are excluded from freshness-qualified results and counted explicitly.
- When no results qualify, the Researcher Agent distinguishes an all-source failure from a successfully fetched but empty or freshness-filtered search.

Scores are prioritization aids, not evidence of truth, publisher quality, audience demand, engagement or virality. Review original publishers and verify claims independently.

## v1.9 reliability investigation
The v1.8 pipeline counted parsed feed items as received and unique before applying a strict date-window filter. Records without a recognized publication date, or outside the selected window, were silently removed; consequently a non-empty source response could produce zero final results without identifying the filtering stage. Relevance was not the cause: it annotates results and does not remove them. v1.9 keeps the verifiable-date requirement, recognizes RSS, Dublin Core and Atom date fields, normalizes timestamps to UTC, and reports counts and exclusion reasons.

Reddit had one hard-coded `www.reddit.com/search.rss` URL and no host fallback. v1.9 tries the equivalent `old.reddit.com` search feed after an endpoint request fails, while retaining per-request retries and timeouts. Source failures are reported as failures, never as connected. Live endpoint reachability depends on provider/network access and is not asserted by the offline test suite.

## Version
1.9 — Adds RSS endpoint fallback, explicit research pipeline diagnostics, robust date extraction and honest empty/failure reporting.