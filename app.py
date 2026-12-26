import streamlit as st
from datetime import datetime
from google import genai

st.set_page_config(
    page_title="THEO AI Manager",
    page_icon="🤖",
    layout="wide"
)

# Read the API key from Streamlit Community Cloud Secrets.
# Never hard-code the key in this file or commit it to GitHub.
try:
    GEMINI_API_KEY = st.secrets.get("GEMINI_API_KEY", "")
except Exception:
    GEMINI_API_KEY = ""

gemini_ready = bool(GEMINI_API_KEY)

if "content" not in st.session_state:
    st.session_state.content = []

if "approved" not in st.session_state:
    st.session_state.approved = []

if "research" not in st.session_state:
    st.session_state.research = None

st.title("🤖 THEO AI SOCIAL MEDIA MANAGER")
st.caption("Your AI-powered content command center | THEOLOGY0")

st.sidebar.title("THEO CONTROL")

page = st.sidebar.radio(
    "Navigation",
    [
        "Dashboard",
        "Content Studio",
        "Researcher Agent",
        "Approval Center",
        "AI Agents",
        "Analytics",
        "Settings"
    ]
)

agents = [
    "Researcher Agent",
    "Competitor Analyst",
    "Script Writer",
    "Video Creator",
    "Video Editor",
    "Publisher Agent"
]

if page == "Dashboard":

    st.header("Dashboard Overview")

    c1, c2, c3, c4 = st.columns(4)

    c1.metric("AI Agents", "6")
    c2.metric("Content Created", len(st.session_state.content))
    c3.metric(
        "Pending Approval",
        len(st.session_state.content) - len(st.session_state.approved)
    )
    c4.metric("Approved", len(st.session_state.approved))

    st.subheader("AI Employee Status")

    for agent in agents:
        if agent == "Researcher Agent":
            st.write("🟢", agent, "— Free RSS Research")
        elif agent == "Script Writer" and gemini_ready:
            st.write("🟢", agent, "— Gemini Connected")
        else:
            st.write("🟡", agent, "— Configuration Pending")

    if gemini_ready:
        st.success("Gemini API key detected. AI Script Writer is ready.")
    else:
        st.warning(
            "Gemini API key not detected. Add GEMINI_API_KEY "
            "in Streamlit app Settings → Secrets."
        )

elif page == "Content Studio":

    st.header("🎬 AI Content Studio")
    st.caption("Generate original content with the Gemini AI model.")

    topic = st.text_input(
        "Enter Content Topic",
        placeholder="Example: Muscle Building for Beginners"
    )

    platform = st.selectbox(
        "Select Platform",
        ["YouTube Shorts", "Instagram Reels", "YouTube"]
    )

    duration = st.selectbox(
        "Video Duration",
        ["15 Seconds", "30 Seconds", "45 Seconds", "60 Seconds"]
    )

    tone = st.selectbox(
        "Content Style",
        ["Motivational", "Educational", "Professional", "Powerful"]
    )

    language = st.selectbox(
        "Content Language",
        ["English", "Hindi", "Hinglish"]
    )

    if not gemini_ready:
        st.info(
            "Gemini is not connected yet. Check that the Streamlit Secret "
            "is named GEMINI_API_KEY."
        )

    if st.button("✨ Generate with Gemini AI", type="primary"):

        if not topic.strip():
            st.warning("Please enter a topic.")

        elif not gemini_ready:
            st.error(
                "Gemini API key is missing. Add GEMINI_API_KEY "
                "in Streamlit Secrets, then reload the app."
            )

        else:
            research_context = ""
            if st.session_state.research:
                research_context = (
                    "\n\nLATEST RESEARCH NOTES (use only relevant points; do not treat unverified trends as facts):\n"
                    + st.session_state.research["text"]
                )

            prompt = f"""
You are the professional AI Script Writer for THEOLOGY0.
Create original, useful and engaging social media content.

Topic: {topic}
Platform: {platform}
Target duration: {duration}
Style: {tone}
Language: {language}

Return the result using these exact sections:
HOOK:
VIDEO SCRIPT:
CAPTION:
HASHTAGS:

Requirements:
- Match the requested platform, duration, style and language.
- Make the opening hook attention-grabbing but not misleading.
- Keep the script suitable for the requested duration.
- Use clear, natural language and practical information.
- Do not invent scientific facts, statistics, or personal testimonials.
- Keep hashtags relevant to the topic.
{research_context}
"""

            try:
                with st.spinner("Gemini is creating your content..."):
                    client = genai.Client(api_key=GEMINI_API_KEY)
                    response = client.models.generate_content(
                        model="gemini-3.5-flash-lite",
                        contents=prompt
                    )

                    generated_text = (response.text or "").strip()

                    if not generated_text:
                        st.error(
                            "Gemini returned an empty response. Please try again."
                        )
                    else:
                        item = {
                            "topic": topic,
                            "platform": platform,
                            "duration": duration,
                            "tone": tone,
                            "language": language,
                            "generated_text": generated_text,
                            "date": datetime.now().strftime("%d-%m-%Y")
                        }

                        st.session_state.content.append(item)
                        st.success("AI content generated successfully!")
                        st.markdown(generated_text)

                        st.download_button(
                            "⬇️ Download Generated Content",
                            generated_text,
                            file_name="theo_ai_content.txt",
                            mime="text/plain"
                        )

            except Exception as e:
                error_text = str(e)
                if "429" in error_text or "RESOURCE_EXHAUSTED" in error_text.upper():
                    st.error(
                        "Gemini quota/rate limit reached (429). This is an API "
                        "usage limit, not a problem with the Researcher Agent. "
                        "Wait for the quota window to reset or use the free RSS "
                        "Researcher Agent while Gemini is unavailable."
                    )
                    with st.expander("Technical details"):
                        st.code(error_text)
                else:
                    st.error(
                        "Gemini request failed. Check your API key, API access "
                        "and model availability. Technical detail: " + error_text
                    )


elif page == "Researcher Agent":

    from research_engine import research_web_sources

    st.header("🔎 Researcher Agent")
    st.caption("Free public-source research using RSS feeds. No Gemini Search Grounding or API key is required.")

    research_topic = st.text_input(
        "Research topic or niche",
        value="Fitness and bodybuilding",
        placeholder="Example: beginner muscle building"
    )
    research_region = st.selectbox(
        "Audience / market",
        ["India", "Global", "India + Global"]
    )
    research_platform = st.selectbox(
        "Research for platform",
        ["YouTube Shorts", "Instagram Reels", "YouTube", "All platforms"]
    )
    freshness_label = st.selectbox(
        "Freshness",
        ["Last 7 days", "Last 30 days", "Last 90 days"],
        index=1
    )
    freshness_days = {
        "Last 7 days": 7,
        "Last 30 days": 30,
        "Last 90 days": 90
    }[freshness_label]
    minimum_relevance = st.slider(
        "Minimum relevance score",
        min_value=0,
        max_value=100,
        value=40,
        help="Results below this score are excluded. Generic words alone do not count as topic evidence.",
    )

    st.info("This free mode reads public Google News and Reddit RSS search results. Only items with a verifiable publication date inside the selected freshness window are shown. Results are not verified viral rankings or engagement trends.")

    if st.button("🌐 Run free research", type="primary"):
        if not research_topic.strip():
            st.warning("Enter a topic to research.")
        else:
            with st.spinner("Researcher Agent is checking public RSS sources..."):
                research_data = research_web_sources(
                    research_topic.strip(),
                    region=research_region,
                    platform=research_platform,
                    freshness_days=freshness_days,
                    limit=15,
                    minimum_relevance=minimum_relevance,
                )

            results = research_data["results"]
            errors = research_data["errors"]

            if results:
                lines = [
                    f"THEO AI RESEARCH NOTES — {datetime.now().strftime('%d-%m-%Y')}",
                    f"Topic: {research_topic}",
                    f"Audience: {research_region}",
                    f"Platform: {research_platform}",
                    f"Freshness: {freshness_label}",
                    "",
                    "PUBLIC SOURCE FINDINGS (date-filtered RSS items; not a viral ranking):"
                ]
                for index, item in enumerate(results, 1):
                    lines.extend([
                        f"{index}. {item['title']}",
                        f"   Source: {item['source']} | Published: {item['published']}",
                        f"   Link: {item['url']}"
                    ])
                lines.extend([
                    "",
                    "CONTENT OPPORTUNITIES (editorial suggestions, not measured trends):",
                    f"1. Explain the most repeated beginner question related to {research_topic}.",
                    f"2. Create a myth-versus-fact short about {research_topic}; verify every factual claim.",
                    f"3. Make a practical beginner checklist for {research_topic}.",
                    f"4. Answer one specific question found in the linked discussions or articles.",
                    f"5. Compare common beginner mistakes with safer, evidence-based alternatives.",
                    "",
                    "VIDEO IDEA STARTERS:",
                    f"1. '{research_topic}: 3 things beginners should understand'",
                    f"2. 'One common {research_topic} mistake—and how to avoid it'",
                    f"3. '{research_topic}: myth vs fact'",
                    f"4. 'A beginner-friendly step-by-step guide to {research_topic}'",
                    f"5. 'Questions to ask before following {research_topic} advice'",
                    "",
                    "AUDIENCE QUESTION STARTERS (suggested prompts, not measured questions):",
                    f"- How should a beginner start with {research_topic}?",
                    f"- Which common mistakes should beginners avoid?",
                    f"- What should be verified before trying popular advice?",
                    "",
                    "WHAT TO VERIFY:",
                    "- Check the original linked source and publication date.",
                    "- Verify health, nutrition and exercise claims against reputable evidence.",
                    "- Do not treat search result frequency as proof of popularity or virality."
                ])
                research_text = "\n".join(lines)
                st.session_state.research = {
                    "topic": research_topic,
                    "region": research_region,
                    "platform": research_platform,
                    "freshness": freshness_label,
                    "text": research_text,
                    "sources": [{"title": item["title"], "url": item["url"]} for item in results],
                    "date": datetime.now().strftime("%d-%m-%Y")
                }
                st.success(f"Research completed: {len(results)} public items collected.")
                st.markdown("### Public-source findings")
                for item in results:
                    duplicate_note = (
                        f" · Possible duplicate group {item['possible_duplicate_group']}"
                        if item.get("possible_duplicate") else ""
                    )
                    publisher = item.get("publisher")
                    publisher_note = (
                        f" · Publisher: {publisher}"
                        if publisher and publisher != item["source"] else ""
                    )
                    st.markdown(
                        f"- **[{item['title']}]({item['url']})**  \\n"
                        f"  <small>{item['source']}{publisher_note} · {item['published']} · "
                        f"Relevance: {item['relevance_score']}/100 ({item['relevance_label']})"
                        f" · {item['source_type']}{duplicate_note}</small>  \\n"
                        f"  <small>{item['source_note']}</small>",
                        unsafe_allow_html=True
                    )
                st.markdown("### Content opportunities and video starters")
                st.markdown(research_text.split("CONTENT OPPORTUNITIES", 1)[1])
                st.download_button(
                    "⬇️ Download Research Notes",
                    research_text,
                    file_name="theo_ai_research.txt",
                    mime="text/plain"
                )
            else:
                diagnostics = research_data.get("pipeline_diagnostics", {})
                if research_data.get("research_status") == "error":
                    st.error(
                        "Research failed because every RSS source request failed. "
                        "Check provider/network availability and retry."
                    )
                elif diagnostics.get("items_scored_for_relevance", 0):
                    st.warning(
                        "RSS items passed date and freshness checks, but none met "
                        f"the minimum relevance score of {research_data.get('minimum_relevance', minimum_relevance)}. "
                        "Try a more specific topic or lower the threshold."
                    )
                elif diagnostics.get("items_received", 0):
                    st.warning(
                        "RSS items were received, but none passed the publication-date "
                        "and freshness checks. "
                        f'{diagnostics.get("items_missing_publication_date", 0)} had no '
                        "publication date; "
                        f'{diagnostics.get("items_with_unusable_publication_date", 0)} had '
                        "an unusable date; "
                        f'{diagnostics.get("items_outside_freshness_window", 0)} had a '
                        "date outside the selected window. Try a wider window or "
                        "a broader topic."
                    )
                else:
                    st.warning(
                        "No RSS items matched this search. Try a broader topic or retry later."
                    )
            source_status = research_data.get("source_status", [])
            if source_status:
                st.markdown("### Source request status")
                for source in source_status:
                    if source["status"] == "error":
                        st.error(f'{source["source"]}: request failed — {source.get("error", "Unknown error")}')
                    elif source["status"] == "empty":
                        st.warning(f'{source["source"]}: request succeeded, but no RSS items were returned.')
                    else:
                        st.success(
                            f'{source["source"]}: request succeeded; {source["items_received"]} items received; '
                            f'{source["unique_items_added"]} unique items added.'
                        )
                    if source.get("fallback_used"):
                        st.caption("A fallback Reddit RSS endpoint was used.")
            attempt_errors = [
                f'{source["source"]}: {attempt_error}'
                for source in source_status
                for attempt_error in source.get("attempt_errors", [])
            ]
            if errors or attempt_errors:
                with st.expander("Technical source errors"):
                    for error in dict.fromkeys(errors + attempt_errors):
                        st.caption(error)
            diagnostics = research_data.get("pipeline_diagnostics")
            if diagnostics:
                with st.expander("Research pipeline diagnostics"):
                    st.json(diagnostics)
                    if diagnostics.get("rejected_items"):
                        st.caption("Items below the relevance threshold (excluded):")
                        st.dataframe(
                            diagnostics["rejected_items"],
                            use_container_width=True,
                            hide_index=True,
                        )

    if st.session_state.research:
        st.divider()
        st.subheader("Latest saved research")
        st.caption(
            f"{st.session_state.research['topic']} · "
            f"{st.session_state.research['platform']} · "
            f"{st.session_state.research['date']}"
        )
        st.write("These notes are automatically added as context in Content Studio.")
        if st.button("Clear saved research"):
            st.session_state.research = None
            st.rerun()

elif page == "Approval Center":

    st.header("📋 Content Approval Center")

    if not st.session_state.content:
        st.info("No content available for approval.")

    for i, item in enumerate(st.session_state.content):

        with st.expander(item["topic"]):

            st.caption(
                f'{item["platform"]} · {item["duration"]} · {item["date"]}'
            )
            st.write(item["generated_text"])

            if i not in st.session_state.approved:

                if st.button("Approve", key=f"approve_{i}"):

                    st.session_state.approved.append(i)
                    st.rerun()

            else:
                st.success("Approved")

elif page == "AI Agents":

    st.header("🤖 Your 6 AI Employees")

    for agent in agents:

        with st.expander(agent):

            if agent == "Researcher Agent":
                st.success("Status: Free RSS Research Mode")
                st.write("Collects public Google News and Reddit RSS items without Gemini Search Grounding.")
            elif agent == "Script Writer" and gemini_ready:
                st.success("Status: Connected to Gemini API")
                st.write("Can generate scripts, hooks, captions and hashtags.")
            else:
                st.write("Status: Not Connected")
                st.write("Integration: Pending")
                st.write("Configuration: Awaiting Setup")

    st.caption(
        "Researcher Agent and Script Writer are connected in this phase. "
        "Competitor Analyst, Video Creator, Video Editor and Publisher Agent remain pending."
    )

elif page == "Analytics":

    st.header("📊 Channel Analytics")

    st.metric("Content Created", len(st.session_state.content))
    st.metric("Approved Content", len(st.session_state.approved))

    st.info(
        "Real YouTube and social platform analytics will be available "
        "after their respective API integrations."
    )

elif page == "Settings":

    st.header("⚙️ System Settings")

    st.write("Brand: THEOLOGY0")
    st.write("Niche: Fitness")
    st.write("Language: English, Hindi and Hinglish")
    st.write("Primary Platform: YouTube")

    if gemini_ready:
        st.success("Gemini API Secret: Detected")
    else:
        st.error("Gemini API Secret: Not detected")

    st.write("Version: 2.0")

st.divider()

st.caption(
    "THEO AI SOCIAL MEDIA MANAGER v2.0 | "
    + datetime.now().strftime("%d-%m-%Y")
)
