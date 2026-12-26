# THEO AI Social Media Manager

Streamlit-based social content workspace for THEOLOGY0. Includes the Researcher Agent (Google News and Reddit public RSS) and optional Gemini content generation.

## Run locally

```bash
python -m pip install -r requirements.txt
python -m pip install streamlit
streamlit run app.py
```

Gemini content generation requires `GEMINI_API_KEY` in Streamlit Secrets. The RSS researcher does not require an API key or paid service.

## Researcher Agent (v2.0)

- Searches Google News and Reddit RSS with topic/category-specific query variants.
- Includes focused categories for bodybuilding, muscle growth, gym workouts, exercise science, sports nutrition, fitness supplements, fat loss, strength training, beginner fitness, and fitness industry trends.
- Applies explainable weighted lexical matching and a configurable minimum score (default 40/100). Generic terms such as “fitness”, “India”, and platform names do not establish relevance by themselves. Below-threshold articles are excluded, with scores and rejection reasons available in diagnostics.
- Requires a parseable publication date and applies the selected 7/30/90-day window in UTC.
- Normalizes URLs to remove common tracking parameters before deduplication, and preserves publisher/source attribution.
- Uses request timeouts, a bounded three-attempt retry policy with exponential backoff and `Retry-After` support for transient responses, and Reddit's `www` / `old` host fallback. Other sources remain available when one source fails.
- Shows per-source and pipeline counts for received/unique/duplicate items, date handling, freshness, relevance bands, rejected items, requests, retries, source errors, and final results.

### Evidence and limitations

RSS search results are leads, not proof of factual accuracy, popularity, audience demand, or virality. Google News is an aggregator; publisher identity and editorial quality must be assessed at the original link. Reddit is user-generated discussion. Health, nutrition, and exercise claims are not medical advice and require verification against appropriate evidence. When a source is unavailable or no items pass the checks, the researcher reports that condition rather than inventing results.

The relevance engine is lexical and rule-based, not a trained semantic classifier. It can miss relevant stories that use unexpected vocabulary and may need a higher or lower threshold for a particular topic. Reddit can block or rate-limit public RSS requests; retries are bounded and cannot guarantee availability. No live-feed availability or result completeness is guaranteed.

## Tests

All research-engine tests use mocked responses and run without live RSS access:

```bash
python -m unittest discover -s tests -v
```

## Version

2.0 — Topic-aware relevance filtering, fitness research categories, Google News query/publisher improvements, resilient RSS handling, and expanded diagnostics.
