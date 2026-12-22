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

## Research quality intelligence (v1.8)
- Explainable 0–100 lexical relevance score with High / Medium / Low labels.
- Source-channel descriptions distinguish community discussions from news aggregators; they do not certify credibility.
- Likely duplicate headlines are flagged while independent source URLs are retained.
- Existing 7/30/90-day freshness filtering and RSS retry handling are preserved.

Scores are prioritization aids, not evidence of truth, publisher quality, audience demand, engagement or virality. Review original publishers and verify claims independently.

## Version
1.8 — Adds transparent relevance scoring, source-channel assessment and duplicate-title flags.