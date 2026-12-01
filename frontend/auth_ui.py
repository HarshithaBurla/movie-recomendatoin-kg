
import streamlit as st

from src.auth.auth_service import (
    register_user,
    authenticate_user,
)


def render_auth_page():
    """
    Display the CineGraph login and registration interface.
    Returns True when a user is authenticated.
    """

    if st.session_state.get("authenticated", False):
        return True

    st.markdown("""
    <div style="
        text-align:center;
        padding:35px 20px;
        border-radius:18px;
        background:linear-gradient(120deg,#172554,#312e81,#581c87);
        color:white;
        margin-bottom:25px;
    ">
        <h1 style="color:white;">🎬 CineGraph</h1>
        <p style="color:#e0e7ff;">
            Discover movies. Explore connections.
            Find recommendations you'll love.
        </p>
    </div>
    """, unsafe_allow_html=True)

    _, center, _ = st.columns([1, 1.5, 1])

    with center:
        login_tab, signup_tab = st.tabs(
            ["🔐 Login", "✨ Create Account"]
        )

        with login_tab:
            st.subheader("Welcome back")

            with st.form("cinegraph_login_form"):
                email = st.text_input(
                    "Email address",
                    placeholder="Enter your email",
                )
                password = st.text_input(
                    "Password",
                    type="password",
                    placeholder="Enter your password",
                )

                login_button = st.form_submit_button(
                    "Login",
                    use_container_width=True,
                    type="primary",
                )

            if login_button:
                user, message = authenticate_user(email, password)

                if user:
                    st.session_state["authenticated"] = True
                    st.session_state["user"] = user
                    st.success("Login successful!")
                    st.rerun()
                else:
                    st.error(message)

        with signup_tab:
            st.subheader("Join CineGraph")

            with st.form("cinegraph_signup_form"):
                name = st.text_input(
                    "Full name",
                    placeholder="Enter your name",
                )
                new_email = st.text_input(
                    "Email address",
                    placeholder="Enter your email",
                    key="signup_email",
                )
                new_password = st.text_input(
                    "Password",
                    type="password",
                    placeholder="At least 8 characters",
                    key="signup_password",
                )
                confirm_password = st.text_input(
                    "Confirm password",
                    type="password",
                    key="confirm_password",
                )

                signup_button = st.form_submit_button(
                    "Create Account",
                    use_container_width=True,
                    type="primary",
                )

            if signup_button:
                if new_password != confirm_password:
                    st.error("Passwords do not match.")
                else:
                    success, message = register_user(
                        name,
                        new_email,
                        new_password,
                    )

                    if success:
                        st.success(
                            "Account created successfully! "
                            "Please log in using the Login tab."
                        )
                    else:
                        st.error(message)

    st.markdown(
        "<div style='text-align:center;opacity:.65;'>"
        "Your personal movie discovery space"
        "</div>",
        unsafe_allow_html=True,
    )

    return False
