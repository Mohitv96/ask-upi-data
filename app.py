"""The app screen: type a question, see the answer, a chart and the SQL."""
import altair as alt
import pandas as pd
import streamlit as st

import agent

CHART_COLOR = "#0E7C66"
TIME_COLUMNS = ["quarter_label", "quarter_start", "financial_year", "year"]
EXAMPLES = [
    "Top 10 states by registered merchants",
    "Payment value in each quarter since 2023",
    "Sabse zyada payments kis state mein hote hain?",
    "How is Hamirpur doing?",
]


@st.cache_data(show_spinner=False)
def get_result(question):
    """Ask the agent. A repeated question uses the saved answer and costs nothing."""
    return agent.ask(question)


def clean(table):
    """Turn number columns into real numbers so they can be charted."""
    table = table.copy()
    for col in table.columns:
        try:
            table[col] = pd.to_numeric(table[col])
        except (TypeError, ValueError):
            pass
    return table


def nice(name):
    return str(name).replace("_", " ").capitalize()


def draw_chart(table):
    """Line for time, bars for names. Returns None if a chart would not help."""
    if not 2 <= len(table) <= 40:
        return None
    times = [c for c in TIME_COLUMNS if c in table.columns and table[c].is_unique]
    numbers = [
        c for c in table.select_dtypes("number").columns
        if c not in ("year", "quarter") and not c.endswith("_id")
    ]
    names = [c for c in table.select_dtypes("object").columns if c not in TIME_COLUMNS]
    if not numbers:
        return None

    if times:
        time, value = times[0], numbers[-1]
        base = alt.Chart(table).encode(
            x=alt.X(f"{time}:O", title=None, axis=alt.Axis(labelAngle=-45 if len(table) > 8 else 0)),
            y=alt.Y(f"{value}:Q", title=nice(value), axis=alt.Axis(format=",.0f" if table[value].max() >= 100 else ",.1f")),
            tooltip=[alt.Tooltip(f"{time}:O", title="Period"),
                     alt.Tooltip(f"{value}:Q", title=nice(value), format=",.6~g" if table[value].max() < 100 else ",.0f")],
        )
        return (base.mark_line(color=CHART_COLOR, strokeWidth=2)
                + base.mark_point(color=CHART_COLOR, filled=True, size=70, opacity=1)).properties(height=320)

    if not names:
        return None
    data = table.copy()
    data["label"] = data[names[::-1]].astype(str).agg(", ".join, axis=1)
    if not data["label"].is_unique:
        return None
    # Chart the number that the result is sorted by.
    ranked = [c for c in numbers if data[c].is_monotonic_decreasing or data[c].is_monotonic_increasing]
    value = (ranked or numbers)[-1]
    number_format = ",.0f" if data[value].abs().max() >= 1000 else ",.1f"
    base = alt.Chart(data).encode(
        y=alt.Y("label:N", sort=None, title=None, axis=alt.Axis(labelLimit=240, ticks=False, domain=False)),
        x=alt.X(f"{value}:Q", axis=None, scale=alt.Scale(zero=True)),
        tooltip=[alt.Tooltip("label:N", title="Name"),
                 alt.Tooltip(f"{value}:Q", title=nice(value), format=number_format)],
    )
    bars = base.mark_bar(color=CHART_COLOR, cornerRadiusEnd=4, height=18)
    text = base.mark_text(align="left", dx=6, color="#16241F").encode(
        text=alt.Text(f"{value}:Q", format=number_format))
    title = alt.TitleParams(nice(value), anchor="start", fontSize=13, fontWeight="normal", color="#4A5C56")
    return (bars + text).properties(title=title, height=max(90, 32 * len(data)), padding={"right": 70})


def use_example():
    """Put the chosen example into the question box."""
    if st.session_state.example:
        st.session_state.question = st.session_state.example


def clear_example():
    """Unselect the example when the user asks their own question."""
    if st.session_state.question != st.session_state.example:
        st.session_state.example = None


st.set_page_config(page_title="Ask UPI Data", page_icon="💬", layout="centered")

st.title("Ask UPI Data")
st.write("Ask about PhonePe payments in India, in English or Hinglish.")

st.pills("Try one", EXAMPLES, key="example", on_change=use_example)

with st.form("ask", border=False):
    question = st.text_input("Your question", key="question", placeholder="Which state has the most merchants?")
    st.form_submit_button("Get answer", type="primary", on_click=clear_example)

question = question.strip()
if question:
    result = None
    try:
        with st.spinner("Checking the data..."):
            result = get_result(question)
    except Exception as error:
        print("ERROR:", error)  # the details show in the terminal
        st.error("Could not get an answer. Check that PostgreSQL is running and your API credit is not used up, then try again.")

    if result:
        st.subheader(result["answer"].replace("$", r"\$") if len(result["answer"]) < 160 else "Answer")
        if len(result["answer"]) >= 160:
            st.write(result["answer"].replace("$", r"\$"))

        if result["table"] is not None:
            table = clean(result["table"])
            chart = draw_chart(table)
            if chart is not None:
                st.altair_chart(chart)
            with st.expander("See the data"):
                st.dataframe(table, hide_index=True)
        if result["sql"]:
            with st.expander("See the SQL"):
                st.code(result["sql"], language="sql")

st.divider()
st.caption(
    "Data: PhonePe Pulse, January 2018 to September 2026. PhonePe activity only, not all UPI. "
    "This is an independent project and is not connected to PhonePe."
)
