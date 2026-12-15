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

st.title("🤖 THEO AI SOCIAL MEDIA MANAGER")
st.caption("Your AI-powered content command center | THEOLOGY0")

st.sidebar.title("THEO CONTROL")

page = st.sidebar.radio(
    "Navigation",
    [
        "Dashboard",
        "Content Studio",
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

            if agent == "Script Writer" and gemini_ready:
                st.success("Status: Connected to Gemini API")
                st.write("Can generate scripts, hooks, captions and hashtags.")
            else:
                st.write("Status: Not Connected")
                st.write("Integration: Pending")
                st.write("Configuration: Awaiting Setup")

    st.caption(
        "Only the Script Writer is connected in this phase. "
        "Other agents will be integrated in later development phases."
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

    st.write("Version: 1.2")

st.divider()

st.caption(
    "THEO AI SOCIAL MEDIA MANAGER | "
    + datetime.now().strftime("%d-%m-%Y")
)
