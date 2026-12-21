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

## Version
1.6 — Adds 7/30/90-day freshness filtering, excludes undated or out-of-window RSS items, and correctly queries both India and Global Google News feeds when India + Global is selected.
