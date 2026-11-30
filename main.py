import streamlit as st
import time
import pandas as pd

from datetime import datetime, timezone
from groq import Groq

from pipeline import (
    DAYS_WINDOW, RSS_FEEDS, analyze_startup, choose_default_model,
    fetch_article_content, fetch_rss_entries, make_lead,
)
from workbook import build_workbook
from sources import EXTRA_SOURCES, read_funding_export


# =============================================================================
# PAGE CONFIG
# =============================================================================

st.set_page_config(
    page_title="Startup Signal Tracker",
    page_icon="🚀",
    layout="wide",
)


# =============================================================================
# STYLING
# =============================================================================

st.markdown(
    """
    <style>
        html, body, [class*="css"] {
            font-family: Arial, sans-serif;
        }

        section[data-testid="stSidebar"] {
            background-color: #24428f;
        }

        section[data-testid="stSidebar"] * {
            color: white;
        }

        .startup-card {
            background: white;
            border: 1px solid #e5e7eb;
            border-radius: 12px;
            padding: 18px;
            margin-bottom: 14px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.05);
        }

        .startup-title {
            font-size: 22px;
            font-weight: 700;
            margin-bottom: 8px;
        }

        .startup-meta {
            font-size: 14px;
            color: #4b5563;
            margin-bottom: 7px;
        }

        .score {
            font-weight: 700;
        }
    </style>
    """,
    unsafe_allow_html=True,
)


# =============================================================================
# CONFIG
# =============================================================================

# =============================================================================
# GROQ
# =============================================================================

@st.cache_resource
def get_groq_client():
    """
    Creates Groq client from Streamlit secrets.
    """

    if "GROQ_API_KEY" not in st.secrets:
        raise ValueError(
            "GROQ_API_KEY is missing from Streamlit secrets."
        )

    api_key = st.secrets["GROQ_API_KEY"]

    if not api_key:
        raise ValueError(
            "GROQ_API_KEY exists but is empty."
        )

    return Groq(
        api_key=api_key
    )


@st.cache_data(ttl=600)
def fetch_available_model_ids():
    """
    Ask Groq which models are available to this API key.

    Cached for 10 minutes.
    """

    try:
        client = get_groq_client()

        response = client.models.list()

        model_ids = []

        for model in response.data:
            model_id = getattr(
                model,
                "id",
                None
            )

            if model_id:
                model_ids.append(
                    model_id
                )

        return sorted(
            list(set(model_ids))
        ), None

    except Exception as e:
        return [], str(e)


def run_pipeline(
    model_id,
    use_jina=False,
):

    results = []

    success_count = 0
    failure_count = 0
    non_funding_count = 0
    unknown_company_count = 0

    error_messages = []

    try:

        client = get_groq_client()

    except Exception as e:

        st.error(
            f"Groq connection error: {e}"
        )

        return []

    entries = []

    # -------------------------------------------------------------
    # STATUS
    # -------------------------------------------------------------

    with st.status(
        "🔍 Scanning RSS feeds...",
        expanded=True,
    ) as status:

        entries = fetch_rss_entries()

        st.write(
            f"Found **{len(entries)}** "
            f"articles matching signals "
            f"in the last "
            f"{DAYS_WINDOW} days."
        )

        if not entries:

            status.update(
                label=(
                    "No matching articles found."
                ),
                state="complete",
            )

            return []

        st.write(
            f"Using Groq model: "
            f"**{model_id}**"
        )

        status.update(
            label=(
                "🤖 Analyzing funding signals..."
            )
        )

        progress_bar = st.progress(
            0
        )

        for index, entry in enumerate(
            entries
        ):

            article_content = ""

            if (
                use_jina
                and entry.get("link")
            ):

                article_content = (
                    fetch_article_content(
                        entry["link"]
                    )
                )

            analysis, error = (
                analyze_startup(
                    client=client,
                    model_id=model_id,
                    entry=entry,
                    article_content=
                        article_content,
                )
            )

            if error:

                failure_count += 1

                error_messages.append(
                    {
                        "title":
                            entry.get(
                                "title",
                                "",
                            ),
                        "source":
                            entry.get(
                                "source",
                                "",
                            ),
                        "error":
                            error,
                    }
                )

            elif entry.get("signal_type") != "YC launch" and not analysis.get(
                "is_funding_event",
                False,
            ):

                non_funding_count += 1

            else:

                company = str(
                    analysis.get(
                        "company",
                        "Unknown",
                    )
                ).strip()

                if (
                    not company
                    or company.lower()
                    == "unknown"
                ):

                    unknown_company_count += 1

                else:

                    success_count += 1

                    results.append(make_lead(analysis, entry, article_content))

            progress_bar.progress(
                (
                    index + 1
                )
                / len(entries)
            )

            # Small delay between model calls.
            time.sleep(
                0.4
            )

        # ---------------------------------------------------------
        # RESULTS SUMMARY
        # ---------------------------------------------------------

        st.write("---")

        st.write(
            "✅ Successfully analyzed: "
            f"**{success_count}**"
        )

        st.write(
            "⚠️ API / parsing failures: "
            f"**{failure_count}**"
        )

        st.write(
            "📰 Not actual funding events: "
            f"**{non_funding_count}**"
        )

        st.write(
            "❓ Company could not be identified: "
            f"**{unknown_company_count}**"
        )

        # Do NOT use st.expander here.
        # This is already inside st.status.

        if error_messages:

            st.warning(
                f"Groq encountered "
                f"{len(error_messages)} "
                f"error(s). Details below."
            )

            for error_item in error_messages:

                st.markdown(
                    "**Article:** "
                    + error_item[
                        "title"
                    ]
                )

                st.caption(
                    "Source: "
                    + error_item[
                        "source"
                    ]
                )

                st.code(
                    error_item[
                        "error"
                    ]
                )

                st.markdown(
                    "---"
                )

        if results:

            status.update(
                label=(
                    f"Done — "
                    f"{len(results)} "
                    f"startups scored"
                ),
                state="complete",
            )

        elif failure_count > 0:

            status.update(
                label=(
                    "Pipeline finished "
                    "with API errors."
                ),
                state="error",
            )

        else:

            status.update(
                label=(
                    "Pipeline finished — "
                    "no valid startup "
                    "funding events found."
                ),
                state="complete",
            )

    return sorted(
        results,
        key=lambda result:
            result.get(
                "fit_score",
                0,
            ),
        reverse=True,
    )


# =============================================================================
# RESULT CARD
# =============================================================================

def render_startup_card(result):
    with st.container(border=True):
        st.subheader(result["company"])
        score = f'{result["fit_score"]}/10' if result["fit_score"] is not None else "Unscored"
        st.caption(
            f'{score} · {result["action"]} · '
            f'{result["amount"]} · {result["stage"]} · {result["sector"]}'
        )
        st.write(result["reason"])
        for person in result["people"]:
            st.write(f'{person["name"]} · {person["role"]}')
            st.link_button(
                "LinkedIn profile" if person["linkedin"] else "Search LinkedIn",
                person["linkedin"] or person["search_url"],
            )
        if result["link"]:
            st.link_button(result["source"], result["link"])


# =============================================================================
# LOAD AVAILABLE GROQ MODELS
# =============================================================================

available_models, model_error = (
    fetch_available_model_ids()
)

default_model = (
    choose_default_model(
        available_models
    )
)


# =============================================================================
# SIDEBAR
# =============================================================================

with st.sidebar:

    st.markdown(
        "## Abhishek Singh"
    )

    st.markdown(
        "Senior PM | AI Products | "
        "MBA UC Davis 2026"
    )

    st.markdown(
        "[LinkedIn]"
        "(https://www.linkedin.com/"
        "in/aabhishek-singh/) "
        "| "
        "[Portfolio]"
        "(https://abhishek-s-portfolio--"
        "abhisheksngh180.replit.app/)"
    )

    st.markdown(
        "---"
    )

    st.markdown(
        "## 🚀 Startup Signal Tracker"
    )

    st.markdown(
        "Monitors recent funding news "
        "and ranks startups by PM fit."
    )

    st.markdown(
        "---"
    )

    st.markdown(
        "### AI Model"
    )

    if model_error:

        st.error(
            "Could not retrieve Groq "
            f"models: {model_error}"
        )

        selected_model = None

    elif not available_models:

        st.error(
            "Groq returned no "
            "available models."
        )

        selected_model = None

    else:

        default_index = 0

        if (
            default_model
            in available_models
        ):

            default_index = (
                available_models
                .index(
                    default_model
                )
            )

        selected_model = (
            st.selectbox(
                "Groq model",
                available_models,
                index=
                    default_index,
                help=(
                    "This list comes "
                    "directly from your "
                    "Groq API key."
                ),
            )
        )

        st.success(
            f"Using: {selected_model}"
        )

    st.markdown(
        "---"
    )

    use_jina = st.toggle(
        "Deep article scan (Jina AI)",
        value=False,
        help=(
            "Fetch more article text "
            "before asking Groq to "
            "analyze it."
        ),
    )

    st.markdown(
        "---"
    )

    filter_action = (
        st.multiselect(
            "Action",
            [
                "reach out now",
                "monitor",
                "skip",
            ],
            default=[
                "reach out now",
                "monitor",
            ],
        )
    )

    filter_stage = (
        st.multiselect(
            "Stage",
            [
                "Pre-seed",
                "Seed",
                "Series A",
                "Series B",
                "Series C",
                "Series D",
                "Growth",
                "Unknown",
            ],
            default=[],
        )
    )

    filter_source = (
        st.multiselect(
            "Source",
            [
                name
                for name, _
                in RSS_FEEDS
            ] + list(EXTRA_SOURCES) + ["Revli", "Dealroom"],
            default=[],
        )
    )


# =============================================================================
# MAIN PAGE
# =============================================================================

st.title(
    "🚀 Startup Signal Tracker"
)

st.write(
    f"Funding and launch signals from "
    f"{len(RSS_FEEDS) + len(EXTRA_SOURCES)} sources, "
    f"last {DAYS_WINDOW} days only."
)


# =============================================================================
# MODEL INFORMATION
# =============================================================================

if model_error:

    st.error(
        "Groq model discovery failed."
    )

    st.code(
        model_error
    )

elif available_models:

    st.caption(
        f"Groq API reports "
        f"{len(available_models)} "
        f"model(s) available to "
        f"this API key."
    )


# =============================================================================
# BUTTONS
# =============================================================================

col1, col2, col3 = (
    st.columns(
        [1, 1, 1]
    )
)


with col1:

    run_btn = st.button(
        "▶ Run Pipeline",
        type="primary",
        use_container_width=True,
    )


with col3:

    models_btn = st.button(
        "🔍 Show Groq Models",
        use_container_width=True,
    )


# =============================================================================
# SHOW MODELS
# =============================================================================

if models_btn:

    if model_error:

        st.error(
            model_error
        )

    elif not available_models:

        st.warning(
            "Groq returned no models."
        )

    else:

        st.subheader(
            "Models Available "
            "to Your Groq API Key"
        )

        for model_id in (
            available_models
        ):

            st.code(
                model_id
            )


# =============================================================================
# RUN PIPELINE
# =============================================================================

if run_btn:

    if not selected_model:

        st.error(
            "No Groq model is "
            "available. Click "
            "'Show Groq Models' "
            "and inspect the result."
        )

    else:

        pipeline_results = (
            run_pipeline(
                model_id=
                    selected_model,
                use_jina=
                    use_jina,
            )
        )

        st.session_state[
            "results"
        ] = pipeline_results

        st.session_state[
            "run_time"
        ] = (
            datetime
            .now(timezone.utc)
            .strftime(
                "%Y-%m-%d %H:%M UTC"
            )
        )

        st.session_state[
            "last_model"
        ] = selected_model


with st.expander("Import a private funding export"):
    provider = st.selectbox("Provider", ["Revli", "Dealroom"])
    upload = st.file_uploader("CSV export", type="csv")
    st.caption(
        "Columns: company, amount, stage, sector, hq, date, source_url, "
        "company_url, contact_name, contact_title, linkedin_url. "
        "Only company is required."
    )
    if st.button("Review imported leads", disabled=upload is None):
        try:
            imported = read_funding_export(upload.getvalue(), provider, make_lead)
            if not imported:
                raise ValueError("The CSV has no company rows.")
            st.session_state["results"] = imported
            st.session_state["run_time"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
            st.session_state["last_model"] = ""
        except (UnicodeError, ValueError) as error:
            st.error(str(error))


# =============================================================================
# SESSION RESULTS
# =============================================================================

results = (
    st.session_state.get(
        "results",
        [],
    )
)

run_time = (
    st.session_state.get(
        "run_time",
        "",
    )
)

last_model = (
    st.session_state.get(
        "last_model",
        "",
    )
)


# =============================================================================
# EXPORT
# =============================================================================

if results:
    with col2:
        st.download_button(
            "Save run to Excel",
            data=build_workbook(results, run_time),
            file_name="startup-signal-tracker.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )


# =============================================================================
# DISPLAY RESULTS
# =============================================================================

if results:

    reach_count = sum(
        1
        for result in results
        if result.get(
            "action"
        ) == "reach out now"
    )

    monitor_count = sum(
        1
        for result in results
        if result.get(
            "action"
        ) == "monitor"
    )

    skip_count = sum(
        1
        for result in results
        if result.get(
            "action"
        ) == "skip"
    )

    metric1, metric2, metric3, metric4 = (
        st.columns(4)
    )

    metric1.metric(
        "Total Startups",
        len(results),
    )

    metric2.metric(
        "🟢 Reach Out Now",
        reach_count,
    )

    metric3.metric(
        "🟡 Monitor",
        monitor_count,
    )

    metric4.metric(
        "🔴 Skip",
        skip_count,
    )

    if run_time:

        st.caption(
            f"Last run: {run_time}"
        )

    if last_model:

        st.caption(
            f"Model used: {last_model}"
        )

    # -------------------------------------------------------------
    # FILTERS
    # -------------------------------------------------------------

    filtered_results = (
        results.copy()
    )

    if filter_action:

        filtered_results = [
            result
            for result
            in filtered_results
            if result.get(
                "action"
            )
            in filter_action
        ]

    if filter_stage:

        filtered_results = [
            result
            for result
            in filtered_results
            if result.get(
                "stage"
            )
            in filter_stage
        ]

    if filter_source:

        filtered_results = [
            result
            for result
            in filtered_results
            if result.get(
                "source"
            )
            in filter_source
        ]

    st.subheader(
        f"Showing "
        f"{len(filtered_results)} "
        f"startups"
    )

    cards_tab, table_tab = (
        st.tabs(
            [
                "📋 Cards",
                "📊 Table",
            ]
        )
    )

    with cards_tab:

        if not filtered_results:

            st.info(
                "No startups match "
                "the current filters."
            )

        else:

            for result in (
                filtered_results
            ):

                render_startup_card(
                    result
                )

    with table_tab:

        if filtered_results:

            dataframe = pd.DataFrame(
                filtered_results
            )

            display_columns = [
                "company",
                "amount",
                "stage",
                "sector",
                "hq",
                "key_people",
                "fit_score",
                "action",
                "reason",
                "source",
                "link",
            ]

            display_columns = [
                column
                for column
                in display_columns
                if column
                in dataframe.columns
            ]

            st.dataframe(
                dataframe[
                    display_columns
                ],
                use_container_width=True,
                hide_index=True,
                column_config={
                    "link":
                        st.column_config
                        .LinkColumn(
                            "Article"
                        ),
                    "fit_score":
                        st.column_config
                        .NumberColumn(
                            "Fit Score",
                            min_value=1,
                            max_value=10,
                            format="%d/10",
                        ),
                },
            )

else:

    st.info(
        "Click **Run Pipeline** "
        "to scan for funding signals."
    )
