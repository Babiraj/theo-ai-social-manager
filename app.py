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
        if agent == "Script Writer" and gemini_ready:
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
                st.error(
                    "Gemini request failed. Check your API key, API access, "
                    "model availability and quota. Technical detail: "
                    + str(e)
                )


elif page == "Researcher Agent":

    st.header("🔎 Researcher Agent")
    st.caption("Live web-grounded research for fitness content ideas, trends and audience questions.")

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

    st.info("Research uses Gemini with Google Search grounding. Results depend on available public web sources and your Gemini API access.")

    if st.button("🌐 Research trending content ideas", type="primary"):
        if not gemini_ready:
            st.error("Gemini API key missing. Check Streamlit Secrets.")
        elif not research_topic.strip():
            st.warning("Enter a topic to research.")
        else:
            research_prompt = f"""
You are the Researcher Agent for THEOLOGY0, a fitness and bodybuilding social media brand.
Use Google Search to research current, publicly available information.
Research topic: {research_topic}
Target market: {research_region}
Target platform: {research_platform}

Return:
1. Five timely content opportunities. For each, explain the audience question or content gap and why it may be useful.
2. Five short-video ideas with a strong but honest hook.
3. Common questions beginners are asking about this topic.
4. A short section called "What to verify" for claims that need checking.

Rules:
- Distinguish observed information from your own content suggestions.
- Do not invent view counts, engagement statistics, viral rankings or dates.
- Do not promise that any idea will go viral.
- Avoid unsafe fitness advice and unsupported health claims.
- Prefer recent and reputable sources; include dates when available.
- Be concise and practical for a creator.
"""
            try:
                with st.spinner("Researcher Agent is searching the web..."):
                    client = genai.Client(api_key=GEMINI_API_KEY)
                    from google.genai import types
                    response = client.models.generate_content(
                        model="gemini-3.5-flash-lite",
                        contents=research_prompt,
                        config=types.GenerateContentConfig(
                            tools=[types.Tool(google_search=types.GoogleSearch())]
                        )
                    )
                    research_text = (response.text or "").strip()
                    if not research_text:
                        st.error("No research text returned. Please try again.")
                    else:
                        sources = []
                        try:
                            metadata = response.candidates[0].grounding_metadata
                            for chunk in (metadata.grounding_chunks or []):
                                web_source = getattr(chunk, "web", None)
                                if web_source and getattr(web_source, "uri", None):
                                    source = {
                                        "title": getattr(web_source, "title", None) or web_source.uri,
                                        "url": web_source.uri
                                    }
                                    if source not in sources:
                                        sources.append(source)
                        except Exception:
                            sources = []

                        st.session_state.research = {
                            "topic": research_topic,
                            "region": research_region,
                            "platform": research_platform,
                            "text": research_text,
                            "sources": sources,
                            "date": datetime.now().strftime("%d-%m-%Y")
                        }
                        st.success("Research completed. You can use these notes in Content Studio.")
                        st.markdown(research_text)
                        if sources:
                            st.subheader("🔗 Web sources")
                            for source in sources:
                                st.markdown(f"- [{source['title']}]({source['url']})")
                        else:
                            st.caption("No source links were returned in metadata. Verify important claims independently.")
                        st.download_button(
                            "⬇️ Download Research",
                            research_text,
                            file_name="theo_ai_research.txt",
                            mime="text/plain"
                        )
            except Exception as e:
                st.error(
                    "Research request failed. Check model support, API access, quota and Google Search grounding availability. Technical detail: "
                    + str(e)
                )

    if st.session_state.research:
        st.divider()
        st.subheader("Latest saved research")
        st.caption(
            f"{st.session_state.research['topic']} · "
            f"{st.session_state.research['platform']} · "
            f"{st.session_state.research['date']}"
        )
        st.write("This research will be added as context when you generate content in Content Studio.")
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

            if agent == "Researcher Agent" and gemini_ready:
                st.success("Status: Ready — Gemini + Google Search grounding")
                st.write("Can research current fitness topics, content opportunities and audience questions.")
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

    st.write("Version: 1.3")

st.divider()

st.caption(
    "THEO AI SOCIAL MEDIA MANAGER | "
    + datetime.now().strftime("%d-%m-%Y")
)
