import streamlit as st
from datetime import datetime

st.set_page_config(page_title='THEO AI Manager', page_icon='🤖', layout='wide')
st.title('🤖 THEO AI SOCIAL MEDIA MANAGER')
st.caption('Your AI-powered content command center | THEOLOGY0')
st.sidebar.title('THEO CONTROL')
page = st.sidebar.radio('Navigation', ['Dashboard', 'AI Agents', 'Content Studio', 'Approval Center', 'Publishing', 'Analytics', 'Settings'])

if page == 'Dashboard':
    st.header('Dashboard Overview')
    c1,c2,c3,c4 = st.columns(4)
    c1.metric('AI Agents', '6')
    c2.metric('Videos Created', '0')
    c3.metric('Pending Approval', '0')
    c4.metric('Published Videos', '0')
    st.subheader('AI Employee Status')
    for agent in ['Researcher Agent', 'Competitor Analyst', 'Script Writer', 'Video Creator', 'Video Editor', 'Publisher Agent']:
        st.write('🟡', agent, '— Not Connected')
    st.info('THEO AI is ready for initial configuration.')
elif page == 'AI Agents':
    st.header('Your 6 AI Employees')
    for name in ['Researcher', 'Competitor Analyst', 'Script Writer', 'Video Creator', 'Video Editor', 'Publisher']:
        with st.expander(name + ' Agent'):
            st.write('Status: Not Connected')
            st.write('Configuration pending.')
elif page == 'Content Studio':
    st.header('AI Content Studio')
    topic = st.text_input('Enter Fitness Topic')
    if st.button('Prepare Content Brief'):
        if topic.strip():
            st.success('Topic saved for content planning.')
            st.write('Topic:', topic)
        else:
            st.warning('Please enter a topic.')
elif page == 'Approval Center':
    st.header('Content Approval Center')
    st.info('No videos awaiting approval.')
elif page == 'Publishing':
    st.header('YouTube Publishing')
    st.warning('YouTube API connection is not configured.')
elif page == 'Analytics':
    st.header('Channel Analytics')
    st.info('Connect YouTube Analytics to view real data.')
elif page == 'Settings':
    st.header('System Settings')
    st.write('Brand: THEOLOGY0')
    st.write('Niche: Fitness')
    st.write('Content Language: English')
    st.write('Platform: YouTube')
    st.write('Version: 1.0')

st.divider()
st.caption('THEO AI SOCIAL MEDIA MANAGER | ' + datetime.now().strftime('%d-%m-%Y'))
