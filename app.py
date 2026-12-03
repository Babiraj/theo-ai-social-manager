
import streamlit as st
from datetime import datetime

st.set_page_config(
    page_title="THEO AI Manager",
    page_icon="🤖",
    layout="wide"
)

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
    c3.metric("Pending Approval",
              len(st.session_state.content) - len(st.session_state.approved))
    c4.metric("Approved", len(st.session_state.approved))

    st.subheader("AI Employee Status")

    for agent in agents:
        st.write("🟡", agent, "— Configuration Pending")

    st.info("THEO is ready for initial configuration.")

elif page == "Content Studio":

    st.header("🎬 AI Content Studio")

    topic = st.text_input(
        "Enter Fitness Topic",
        placeholder="Example: Muscle Building"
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

    if st.button("Generate Content", type="primary"):

        if topic.strip():

            hook = f"Want to improve your {topic}? Start here!"

            script = f"""
HOOK:
{hook}

INTRO:
Today we are talking about {topic}.

MAIN CONTENT:
1. Start with the basics.
2. Stay consistent with your training.
3. Focus on proper technique.
4. Track your progress.
5. Give your body enough recovery.

ENDING:
Small steps create big results.
Stay disciplined and keep improving!
"""

            caption = (
                f"Your guide to {topic}! "
                "Stay consistent and keep working."
            )

            hashtags = (
                "#Fitness #Gym #Workout "
                "#MuscleBuilding #Discipline #THEOLOGY0"
            )

            item = {
                "topic": topic,
                "platform": platform,
                "duration": duration,
                "tone": tone,
                "hook": hook,
                "script": script,
                "caption": caption,
                "hashtags": hashtags,
                "date": datetime.now().strftime("%d-%m-%Y")
            }

            st.session_state.content.append(item)

            st.success("Content created successfully!")

            st.subheader("Generated Hook")
            st.write(hook)

            st.subheader("Video Script")
            st.code(script)

            st.subheader("Caption")
            st.write(caption)

            st.subheader("Hashtags")
            st.write(hashtags)

            st.download_button(
                "Download Script",
                script + "\n\n" + caption + "\n\n" + hashtags,
                file_name="theo_script.txt"
            )

        else:
            st.warning("Please enter a topic.")

elif page == "Approval Center":

    st.header("📋 Content Approval Center")

    if not st.session_state.content:
        st.info("No content available for approval.")

    for i, item in enumerate(st.session_state.content):

        with st.expander(item["topic"]):

            st.write(item["script"])
            st.write(item["caption"])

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

            st.write("Status: Not Connected")
            st.write("Integration: Pending")
            st.write("Configuration: Awaiting Setup")

elif page == "Analytics":

    st.header("📊 Channel Analytics")

    st.metric("Content Created", len(st.session_state.content))
    st.metric("Approved Content", len(st.session_state.approved))

    st.info(
        "Real YouTube analytics will be available "
        "after API integration."
    )

elif page == "Settings":

    st.header("⚙️ System Settings")

    st.write("Brand: THEOLOGY0")
    st.write("Niche: Fitness")
    st.write("Language: English")
    st.write("Primary Platform: YouTube")
    st.write("Version: 1.1")

st.divider()

st.caption(
    "THEO AI SOCIAL MEDIA MANAGER | "
    + datetime.now().strftime("%d-%m-%Y")
)
