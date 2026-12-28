
import asyncio
import os
import time

import httpx
import streamlit as st

from dotenv import load_dotenv

load_dotenv()

from genie.agent import TwiggyAgent

BASE_URL = os.getenv(
    "TWIGGY_API_URL",
    "http://127.0.0.1:8000"
).rstrip("/")

st.set_page_config(
    page_title="Twiggy Genie",
    page_icon="🍽️",
    layout="wide"
)

st.markdown("""
<style>
.stApp {
    background-color: #0e1117;
}
.block-container {
    max-width: 1100px;
    padding-top: 2rem;
}
[data-testid="stChatMessage"] {
    border: 1px solid #30363d;
    border-radius: 14px;
    padding: 12px;
    margin-bottom: 10px;
}
.stButton > button {
    border-radius: 9px;
}
</style>
""", unsafe_allow_html=True)


def api_request(method, path, payload=None, token=None):

    headers = {}

    if token:
        headers["Authorization"] = f"Bearer {token}"

    response = httpx.request(
        method,
        f"{BASE_URL}{path}",
        json=payload,
        headers=headers,
        timeout=30
    )

    response.raise_for_status()
    return response.json()


defaults = {
    "token": None,
    "profile": {},
    "agent": None,
    "messages": [],
    "last_trace": [],
    "last_latency": 0,
    "pending_input": None
}

for key, value in defaults.items():
    if key not in st.session_state:
        st.session_state[key] = value


def start_session(token, profile):

    st.session_state.token = token
    st.session_state.profile = profile

    st.session_state.agent = TwiggyAgent(
        token, profile
    )

    st.session_state.messages = []
    st.session_state.last_trace = []
    st.session_state.last_latency = 0
    st.session_state.pending_input = None


st.title("🍽️ Twiggy Genie")
st.caption(
    "Your AI-powered food ordering companion"
    " · Gemini + MCP"
)

if not st.session_state.token:

    st.markdown(
        "### Discover. Customize. Order."
    )

    st.write(
        "Tell Genie what you're craving. "
        "It finds suitable meals, manages your cart "
        "and places orders only after your confirmation."
    )

    login_tab, signup_tab, demo_tab = st.tabs([
        "Login",
        "Create account",
        "Quick demo"
    ])

    with login_tab:

        with st.form("login_form"):

            email = st.text_input("Email")

            password = st.text_input(
                "Password", type="password"
            )

            submitted = st.form_submit_button(
                "Login", use_container_width=True
            )

            if submitted:

                try:
                    result = api_request(
                        "POST",
                        "/auth/login",
                        {
                            "email": email,
                            "password": password
                        }
                    )

                    token = (
                        result.get("token")
                        or result.get("access_token")
                    )

                    profile = api_request(
                        "GET",
                        "/auth/me",
                        token=token
                    )

                    start_session(token, profile)
                    st.rerun()

                except Exception as error:
                    st.error(f"Login failed: {error}")

    with signup_tab:

        with st.form("signup_form"):

            email = st.text_input(
                "Email", key="signup_email"
            )

            password = st.text_input(
                "Password",
                type="password",
                key="signup_password"
            )

            city = st.selectbox(
                "City",
                [
                    "Bengaluru", "Mumbai", "Delhi",
                    "Hyderabad", "Chennai", "Pune"
                ]
            )

            diet = st.selectbox(
                "Dietary preference",
                ["veg", "nonveg", "jain", "eggetarian"]
            )

            allergens = st.multiselect(
                "Allergens",
                [
                    "peanut", "dairy", "gluten",
                    "soy", "egg", "shellfish",
                    "tree nuts", "sesame"
                ]
            )

            budget = st.number_input(
                "Meal budget (INR)",
                min_value=100,
                max_value=10000,
                value=500,
                step=50
            )

            submitted = st.form_submit_button(
                "Create account",
                use_container_width=True
            )

            if submitted:

                try:
                    profile = {
                        "city": city,
                        "diet": diet,
                        "allergens": allergens,
                        "budget": budget
                    }

                    api_request(
                        "POST",
                        "/auth/signup",
                        {
                            "email": email,
                            "password": password,
                            **profile
                        }
                    )

                    result = api_request(
                        "POST",
                        "/auth/login",
                        {
                            "email": email,
                            "password": password
                        }
                    )

                    token = (
                        result.get("token")
                        or result.get("access_token")
                    )

                    start_session(token, profile)
                    st.rerun()

                except Exception as error:
                    st.error(f"Signup failed: {error}")

    with demo_tab:

        st.info(
            "Try Twiggy Genie without creating an account. "
            "All orders are simulated."
        )

        with st.form("demo_form"):

            city = st.selectbox(
                "City",
                [
                    "Bengaluru", "Mumbai", "Delhi",
                    "Hyderabad", "Chennai", "Pune"
                ],
                key="demo_city"
            )

            diet = st.selectbox(
                "Diet",
                ["veg", "nonveg", "jain", "eggetarian"],
                key="demo_diet"
            )

            allergens = st.multiselect(
                "Allergens",
                [
                    "peanut", "dairy", "gluten",
                    "soy", "egg", "shellfish",
                    "tree nuts", "sesame"
                ],
                default=["peanut"],
                key="demo_allergens"
            )

            budget = st.number_input(
                "Budget (INR)",
                min_value=100,
                max_value=10000,
                value=500,
                step=50,
                key="demo_budget"
            )

            submitted = st.form_submit_button(
                "Start ordering",
                use_container_width=True
            )

            if submitted:

                try:
                    profile = {
                        "city": city,
                        "diet": diet,
                        "allergens": allergens,
                        "budget": budget
                    }

                    result = api_request(
                        "POST",
                        "/api/eval/token",
                        profile
                    )

                    start_session(
                        result["token"], profile
                    )

                    st.rerun()

                except Exception as error:
                    st.error(f"Demo failed: {error}")

    st.stop()


agent = st.session_state.agent
profile = st.session_state.profile


with st.sidebar:

    st.header("Your profile")

    with st.expander("Edit profile"):

        with st.form("edit_profile_form"):

            address = st.text_input(
                "Delivery address",
                value=profile.get("address") or ""
            )

            new_budget = st.number_input(
                "Meal budget (INR)",
                min_value=1.0,
                max_value=100000.0,
                value=float(profile.get("budget", 500))
            )

            new_diet = st.selectbox(
                "Dietary preference",
                ["veg", "nonveg", "jain", "eggetarian"],
                index=["veg", "nonveg", "jain", "eggetarian"].index(
                    profile.get("diet", "veg")
                )
            )

            new_allergens = st.text_input(
                "Allergens (comma separated)",
                value=", ".join(
                    profile.get("allergens") or []
                )
            )

            if st.form_submit_button("Save preferences"):

                try:
                    updated = api_request(
                        "PATCH",
                        "/auth/profile",
                        {
                            "address": address,
                            "budget": new_budget,
                            "diet": new_diet,
                            "allergens": [
                                a.strip()
                                for a in new_allergens.split(",")
                                if a.strip()
                            ]
                        },
                        token=st.session_state.token
                    )

                    start_session(
                        st.session_state.token,
                        updated
                    )

                    st.rerun()

                except Exception as error:
                    st.error(str(error))


    st.write(
        f"📍 City: {profile.get('city', 'Not set')}"
    )

    st.write(
        f"🥗 Diet: {profile.get('diet', 'Not set')}"
    )

    st.write(
        f"💰 Budget: ₹{profile.get('budget', 500)}"
    )

    allergens = profile.get("allergens") or []

    st.write(
        "⚠️ Allergens: "
        + (", ".join(allergens) if allergens else "None")
    )

    st.divider()

    st.subheader("Session statistics")

    st.metric(
        "MCP tool calls",
        agent.total_tool_calls
    )

    st.metric(
        "Last response time",
        f"{st.session_state.last_latency:.2f}s"
    )

    with st.expander("Latest MCP tool trace"):

        if st.session_state.last_trace:

            for entry in st.session_state.last_trace:

                status = (
                    "✅" if entry["success"] else "❌"
                )

                st.write(
                    f"{status} `{entry['tool']}`"
                    f" — {entry['latency_ms']} ms"
                )

        else:
            st.caption("No tool calls yet.")

    st.divider()

    if st.button(
        "New conversation",
        use_container_width=True
    ):

        start_session(
            st.session_state.token,
            st.session_state.profile
        )

        st.rerun()

    if st.button(
        "Logout",
        use_container_width=True
    ):

        for key in defaults:
            del st.session_state[key]

        st.rerun()

    st.caption(
        "India AI Open · Round 2"
        "\n\nSimulated food ordering"
    )


if not st.session_state.messages:

    st.markdown("### What are you craving today?")

    st.write(
        "Ask me to find a meal, compare dishes, "
        "manage your cart or track your order."
    )

    col1, col2 = st.columns(2)

    with col1:

        if st.button(
            "🌶️ Something spicy under ₹300",
            use_container_width=True
        ):
            st.session_state.pending_input = (
                "Find me something spicy under 300 rupees."
            )

        if st.button(
            "🛒 Show my cart",
            use_container_width=True
        ):
            st.session_state.pending_input = (
                "Show me my cart."
            )

    with col2:

        if st.button(
            "🥗 Find a light lunch",
            use_container_width=True
        ):
            st.session_state.pending_input = (
                "Find me a light lunch suitable for my diet."
            )

        if st.button(
            "📦 Track my order",
            use_container_width=True
        ):
            st.session_state.pending_input = (
                "Track my latest order."
            )


for message in st.session_state.messages:

    with st.chat_message(message["role"]):
        st.markdown(message["content"])


if agent.pending_confirmation:

    st.warning(
        "Your order is awaiting confirmation."
    )

    confirm_col, reject_col = st.columns(2)

    with confirm_col:

        if st.button(
            "Confirm and place order",
            type="primary",
            use_container_width=True
        ):
            st.session_state.pending_input = "yes"

    with reject_col:

        if st.button(
            "Decline confirmation",
            use_container_width=True
        ):
            agent.pending_confirmation = None
            agent.chat_session = None

            st.session_state.messages.append({
                "role": "assistant",
                "content": (
                    "Confirmation declined. "
                    "No order was placed. "
                    "Your items remain in the cart."
                )
            })

            st.rerun()


prompt = st.chat_input(
    "Ask Twiggy Genie anything about food..."
)

if st.session_state.pending_input:

    prompt = st.session_state.pending_input
    st.session_state.pending_input = None


if prompt:

    st.session_state.messages.append({
        "role": "user",
        "content": prompt
    })

    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):

        with st.spinner("Genie is working..."):

            started = time.perf_counter()

            try:
                reply = asyncio.run(
                    agent.chat(prompt)
                )

            except Exception as error:

                agent.pending_confirmation = None
                agent.chat_session = None

                reply = (
                    "Something went wrong. Please try again.\n\n"
                    f"Error type: {type(error).__name__}"
                )

                print("AGENT ERROR:", type(error).__name__, flush=True)

            st.session_state.last_latency = (
                time.perf_counter() - started
            )

            st.session_state.last_trace = (
                agent.tool_trace.copy()
            )

            st.markdown(reply)

    st.session_state.messages.append({
        "role": "assistant",
        "content": reply
    })

    st.rerun()
