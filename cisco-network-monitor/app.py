"""Streamlit dashboard for Cisco IOS-XE network monitoring."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import random

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

import api
from model import append_metrics, latest_is_anomaly, load_csv

DATA_DIR = Path(__file__).parent / "data"
CSV_PATH = DATA_DIR / "metrics.csv"
POLL_INTERVAL_SEC = 30

st.set_page_config(
    page_title="Cisco IOS-XE Monitor",
    page_icon="📡",
    layout="wide",
)


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def generate_demo_metrics() -> dict:
    """
    Generate realistic synthetic telemetry with occasional spikes/drops so
    anomaly detection has meaningful outliers to learn and flag.
    """
    state = st.session_state.setdefault(
        "demo_state",
        {
            "cpu_five_sec": random.uniform(12.0, 28.0),
            "cpu_one_min": random.uniform(10.0, 24.0),
            "cpu_five_min": random.uniform(8.0, 20.0),
            "memory_used_pct": random.uniform(42.0, 58.0),
            "interfaces_total": 12,
        },
    )

    anomaly_event = random.random() < 0.12

    if anomaly_event:
        mode = random.choice(["cpu_spike", "memory_spike", "link_flap"])
        if mode == "cpu_spike":
            state["cpu_five_sec"] = random.uniform(85.0, 98.0)
            state["cpu_one_min"] = random.uniform(65.0, 90.0)
        elif mode == "memory_spike":
            state["memory_used_pct"] = random.uniform(88.0, 98.5)
        else:
            state["cpu_five_sec"] = random.uniform(45.0, 80.0)
    else:
        state["cpu_five_sec"] = _clamp(state["cpu_five_sec"] + random.uniform(-4.0, 4.0), 5.0, 60.0)
        state["cpu_one_min"] = _clamp(state["cpu_one_min"] + random.uniform(-2.5, 2.5), 5.0, 50.0)
        state["memory_used_pct"] = _clamp(
            state["memory_used_pct"] + random.uniform(-1.8, 1.8), 30.0, 82.0
        )

    state["cpu_five_min"] = _clamp(
        0.8 * state["cpu_five_min"] + 0.2 * state["cpu_one_min"] + random.uniform(-1.0, 1.0),
        5.0,
        45.0,
    )

    interfaces_total = int(state["interfaces_total"])
    if anomaly_event and random.random() < 0.5:
        interfaces_down = random.randint(2, min(5, interfaces_total - 1))
    else:
        interfaces_down = random.choice([0, 0, 0, 1])
    interfaces_up = interfaces_total - interfaces_down

    memory_total_bytes = 8 * 1024 * 1024 * 1024
    memory_used_bytes = int(memory_total_bytes * (state["memory_used_pct"] / 100.0))
    memory_free_bytes = int(memory_total_bytes - memory_used_bytes)

    details = []
    for idx in range(interfaces_total):
        name = f"GigabitEthernet1/0/{idx + 1}"
        oper_up = idx < interfaces_up
        details.append(
            {
                "name": name,
                "admin_status": "if-state-up",
                "oper_status": "if-oper-state-ready" if oper_up else "if-oper-state-no-pass",
            }
        )
    random.shuffle(details)
    st.session_state["demo_interface_details"] = details

    return {
        "cpu_five_sec": round(state["cpu_five_sec"], 2),
        "cpu_one_min": round(state["cpu_one_min"], 2),
        "cpu_five_min": round(state["cpu_five_min"], 2),
        "memory_used_bytes": float(memory_used_bytes),
        "memory_free_bytes": float(memory_free_bytes),
        "memory_used_pct": round(state["memory_used_pct"], 2),
        "interfaces_up": interfaces_up,
        "interfaces_down": interfaces_down,
        "interfaces_total": interfaces_total,
    }


def collect_metrics(demo_mode: bool) -> tuple[pd.DataFrame | None, str | None]:
    try:
        raw = generate_demo_metrics() if demo_mode else api.fetch_all_metrics()
        raw["timestamp"] = datetime.now(timezone.utc).isoformat()
        df = append_metrics(CSV_PATH, raw)
        return df, None
    except Exception as exc:
        return load_csv(CSV_PATH), str(exc)


@st.fragment(run_every=POLL_INTERVAL_SEC)
def poll_device(demo_mode: bool):
    df, error = collect_metrics(demo_mode)
    st.session_state["metrics_df"] = df
    st.session_state["last_poll_error"] = error
    st.session_state["last_poll_time"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def render_alert(df: pd.DataFrame):
    if latest_is_anomaly(df):
        st.markdown(
            """
            <div style="
                background-color: #b71c1c;
                color: white;
                padding: 16px 20px;
                border-radius: 8px;
                font-size: 1.1rem;
                font-weight: 600;
                text-align: center;
                margin-bottom: 16px;
            ">
                ANOMALY DETECTED — Network metrics deviate from learned baseline
            </div>
            """,
            unsafe_allow_html=True,
        )


def render_kpis(df: pd.DataFrame):
    if df.empty:
        st.info("Waiting for first data collection (polls every 30 seconds)...")
        return

    latest = df.iloc[-1]
    cols = st.columns(4)
    cols[0].metric("CPU (5 sec)", f"{latest.get('cpu_five_sec', 0):.1f}%")
    cols[1].metric("CPU (1 min)", f"{latest.get('cpu_one_min', 0):.1f}%")
    cols[2].metric("Memory Used", f"{latest.get('memory_used_pct', 0):.1f}%")
    cols[3].metric(
        "Interfaces Up/Down",
        f"{int(latest.get('interfaces_up', 0))} / {int(latest.get('interfaces_down', 0))}",
    )


def render_charts(df: pd.DataFrame):
    if df.empty or len(df) < 2:
        return

    fig = make_subplots(
        rows=2,
        cols=2,
        subplot_titles=("CPU Usage (%)", "Memory Usage (%)", "Interface Status", "Anomaly Score"),
        vertical_spacing=0.12,
        horizontal_spacing=0.08,
    )

    fig.add_trace(
        go.Scatter(x=df["timestamp"], y=df["cpu_five_sec"], name="5 sec", line=dict(color="#1f77b4")),
        row=1,
        col=1,
    )
    fig.add_trace(
        go.Scatter(x=df["timestamp"], y=df["cpu_one_min"], name="1 min", line=dict(color="#ff7f0e")),
        row=1,
        col=1,
    )

    fig.add_trace(
        go.Scatter(
            x=df["timestamp"],
            y=df["memory_used_pct"],
            name="Memory %",
            line=dict(color="#2ca02c"),
            fill="tozeroy",
        ),
        row=1,
        col=2,
    )

    fig.add_trace(
        go.Scatter(x=df["timestamp"], y=df["interfaces_up"], name="Up", line=dict(color="#2ca02c")),
        row=2,
        col=1,
    )
    fig.add_trace(
        go.Scatter(x=df["timestamp"], y=df["interfaces_down"], name="Down", line=dict(color="#d62728")),
        row=2,
        col=1,
    )

    if "anomaly_score" in df.columns:
        fig.add_trace(
            go.Scatter(
                x=df["timestamp"],
                y=df["anomaly_score"],
                name="Score",
                line=dict(color="#9467bd"),
            ),
            row=2,
            col=2,
        )

    fig.update_layout(height=520, showlegend=True, margin=dict(t=40, b=20))
    fig.update_yaxes(title_text="%", row=1, col=1)
    fig.update_yaxes(title_text="%", row=1, col=2)
    st.plotly_chart(fig, use_container_width=True)


def render_interface_table(demo_mode: bool):
    if demo_mode:
        details = st.session_state.get("demo_interface_details", [])
        if details:
            st.subheader("Demo Interface Status")
            st.dataframe(pd.DataFrame(details), use_container_width=True, hide_index=True)
        return

    try:
        status = api.fetch_interface_status()
        details = status.get("interface_details", [])
        if details:
            st.subheader("Live Interface Status")
            st.dataframe(pd.DataFrame(details), use_container_width=True, hide_index=True)
    except Exception:
        pass


def main():
    st.title("Cisco IOS-XE Network Monitor")
    with st.sidebar:
        st.header("Settings")
        demo_mode = st.toggle(
            "Demo Mode",
            value=st.session_state.get("demo_mode", False),
            help="Generate realistic synthetic telemetry instead of calling RESTCONF.",
        )
        st.session_state["demo_mode"] = demo_mode
        st.write(f"**Host:** {api.HOST}")
        st.write(f"**Poll interval:** {POLL_INTERVAL_SEC}s")
        st.write(f"**Min samples for ML:** 10")
        if st.button("Clear collected data"):
            if CSV_PATH.exists():
                CSV_PATH.unlink()
            st.session_state.pop("metrics_df", None)
            st.session_state.pop("demo_state", None)
            st.session_state.pop("demo_interface_details", None)
            st.rerun()

    if demo_mode:
        st.info("Demo Mode is ON: using synthetic telemetry with occasional anomaly events.")
        st.caption(f"Polling every {POLL_INTERVAL_SEC}s (simulation mode)")
    else:
        st.caption(
            f"RESTCONF polling every {POLL_INTERVAL_SEC}s from **{api.HOST}** "
            f"(user: `{api.USERNAME}`)"
        )
        ok, conn_msg = api.test_connection()
        if ok:
            st.success(conn_msg)
        else:
            st.warning(conn_msg)

    poll_device(demo_mode)

    df = st.session_state.get("metrics_df", load_csv(CSV_PATH))
    error = st.session_state.get("last_poll_error")
    last_poll = st.session_state.get("last_poll_time", "—")

    if error:
        st.error(f"Last poll failed: {error}")

    st.caption(f"Last poll: {last_poll} | Samples: {len(df)} | CSV: `{CSV_PATH}`")

    render_alert(df)
    render_kpis(df)
    render_charts(df)

    st.subheader("Collected Metrics")
    if not df.empty:
        display_df = df.copy()
        if "timestamp" in display_df.columns:
            display_df["timestamp"] = display_df["timestamp"].astype(str)
        st.dataframe(display_df, use_container_width=True, hide_index=True)
    else:
        st.write("No data collected yet.")

    with st.expander("Interface details"):
        render_interface_table(demo_mode)


if __name__ == "__main__":
    main()
