
import streamlit as st

from utils import copilot

st.set_page_config(
    page_title="PlanWise",
    page_icon="💊",
    layout="wide",
    initial_sidebar_state="collapsed"
)

# Initialize session state
if "started" not in st.session_state:
    st.session_state.started = False

if "medications" not in st.session_state:
    st.session_state.medications = []

if "zip_code" not in st.session_state:
    st.session_state.zip_code = ""

if "pharmacy" not in st.session_state:
    st.session_state.pharmacy = ""


# Welcome page
def welcome_page():
    st.title("Welcome to PlanWise")
    st.subheader("A Guided Medicare Part D Plan Advisor")

    st.write("""
    Choosing a Medicare Part D plan can feel overwhelming.
    PlanWise helps you compare available prescription drug plans
    based on your medications, pharmacy preferences, and coverage needs.
    """)

    st.divider()

    st.header("Let's find a plan that fits your needs")
    st.write("Answer a few questions to get a personalized comparison of available plans.")

    if st.button("Get Started", use_container_width=True):
        st.session_state.started = True
        st.switch_page("pages/1_About_You.py")


# Register all pages here
welcome = st.Page(welcome_page, title="Welcome", default=True)
about_you = st.Page("pages/1_About_You.py", title="A little about you")
medications = st.Page("pages/2_Medications.py", title="Your medications")
pharmacy = st.Page("pages/3_Pharmacy.py", title="Pharmacy preferences")
plan_preferences = st.Page("pages/4_Plan_Preferences.py", title="Plan preferences")
recommendations = st.Page("pages/5_Recommendations.py", title="Your recommendations")

# Set up navigation
page = st.navigation(
    [welcome, about_you, medications, pharmacy, plan_preferences, recommendations],
    position="hidden"
)

# easier to read for older users. bigger text everywhere (Streamlit sizes things in rem, so this
# scales it all), lines that aren't too long, bigger buttons, and the helper stays in view when
# you scroll
st.html("""<style>
html { font-size: 18px; }
[data-testid="stMainBlockContainer"] { max-width: 1650px; margin: 0 auto; padding-top: 4.5rem; padding-left: 3rem; padding-right: 3rem; }
[data-testid="stCaptionContainer"] { font-size: 0.95rem; }
.stButton button, .stDownloadButton button, [data-testid="stFormSubmitButton"] button { min-height: 2.8rem; }
/* the helper: smaller text and buttons around the chat, the chat itself stays full size */
.st-key-copilot_side [data-testid="stCaptionContainer"], .st-key-copilot_side .stButton button,
.st-key-copilot_side [data-testid="stButtonGroup"] button { font-size: 0.8rem; }
.st-key-copilot_side .stButton button { min-height: 2rem; padding-top: 0.1rem; padding-bottom: 0.1rem; }
/* pinned just under Streamlit's header bar (3.75rem), and the chat box sized to the window so the
   whole helper fits on screen, from the hide button down to where you type */
div[data-testid="stColumn"]:has(.st-key-copilot_side) {
    position: sticky; top: 4.25rem; align-self: flex-start; max-height: calc(100vh - 4.75rem); overflow-y: auto;
}
[data-testid="stLayoutWrapper"]:has(> .st-key-copilot_chat), .st-key-copilot_chat {
    height: clamp(10rem, calc(100vh - 26.5rem), 40rem) !important;
    flex: 0 0 auto !important; min-height: 0 !important; max-height: none !important;
}
</style>""")

# which step they're on, so they know how far along they are
STEPS = ["A little about you", "Your medications", "Pharmacy preferences", "Plan preferences", "Your recommendations"]

# the page on the left, the helper chat on the right (utils/copilot.py). it can be hidden
st.session_state.setdefault("copilot_open", True)
if st.session_state.copilot_open:
    main, side = st.columns([1.9, 1], gap="large")  # helper about 520 px wide on a big screen
else:
    main, side = st.columns([6, 1])
helper = side.container(key="copilot_side")

with helper:
    if st.session_state.copilot_open:
        if st.button("Hide helper", key="copilot_hide", type="tertiary", icon=":material/close:"):
            st.session_state.copilot_open = False
            st.rerun()
    elif st.button("Ask for help", key="copilot_show", icon=":material/chat:"):
        st.session_state.copilot_open = True
        st.rerun()

# Run the selected page. the helper goes after it, so it can see what the page just worked out
# (like the results), and in finally so it still shows when a page stops early
try:
    with main:
        if page.title in STEPS:
            n = STEPS.index(page.title) + 1
            st.progress(n / len(STEPS), text=f"Step {n} of {len(STEPS)}: {page.title}")
        page.run()
finally:
    if st.session_state.copilot_open:
        with helper:
            copilot.panel(page.title)
