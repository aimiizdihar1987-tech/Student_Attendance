"""
Voice Attendance — Streamlit app
================================
Call out a student's roll number and/or name. The app transcribes your
voice, marks that student PRESENT, and auto-marks everyone else ABSENT.

Run:  streamlit run app.py
"""

from __future__ import annotations

import os
from datetime import datetime
from io import StringIO

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

from voice_engine import match_against_roster, transcribe_from_microphone

load_dotenv()  # pull SECRET_KEY / SPEECH_ENGINE / API keys from .env

ROSTER_FILE = "students.csv"
OUTPUT_DIR = "attendance_records"

st.set_page_config(page_title="Voice Attendance", page_icon="🎙️", layout="wide")


# --------------------------------------------------------------------------- #
# Data loading
# --------------------------------------------------------------------------- #
@st.cache_data
def load_roster(path: str) -> pd.DataFrame:
    df = pd.read_csv(path)
    df.columns = [c.strip().lower() for c in df.columns]
    if not {"roll_number", "name"}.issubset(df.columns):
        raise ValueError("students.csv must have 'roll_number' and 'name' columns")
    df["roll_number"] = df["roll_number"].astype(int)
    df["name"] = df["name"].astype(str).str.strip()
    return df.sort_values("roll_number").reset_index(drop=True)


def init_state(roster: pd.DataFrame) -> None:
    """Set up attendance state: every student starts PRESENT (auto-fill).
    You call out the absentees; everyone uncalled stays Present automatically."""
    if "attendance" not in st.session_state:
        st.session_state.attendance = {
            int(r.roll_number): True for r in roster.itertuples()
        }
    if "log" not in st.session_state:
        st.session_state.log = []


def mark_absent(rolls: list[int]) -> None:
    """A student whose roll number / name you call out is marked ABSENT."""
    for r in rolls:
        if r in st.session_state.attendance:
            st.session_state.attendance[r] = False


# --------------------------------------------------------------------------- #
# UI
# --------------------------------------------------------------------------- #
def main() -> None:
    st.title("🎙️ Voice-Based Student Attendance")

    try:
        roster = load_roster(ROSTER_FILE)
    except (FileNotFoundError, ValueError) as exc:
        st.error(f"Could not load `{ROSTER_FILE}`: {exc}")
        st.stop()

    init_state(roster)
    roster_dict = {int(r.roll_number): r.name for r in roster.itertuples()}

    # ---- Sidebar -------------------------------------------------------- #
    with st.sidebar:
        st.header("⚙️ Settings")
        engine = os.getenv("SPEECH_ENGINE", "google")
        st.caption(f"Speech engine: **{engine}**")
        st.caption(f"Students loaded: **{len(roster)}**")
        threshold = st.slider(
            "Name match sensitivity", min_value=60, max_value=100, value=80,
            help="Higher = stricter name matching.",
        )
        st.divider()
        if st.button("🔄 Reset attendance (all present)", use_container_width=True):
            st.session_state.attendance = {r: True for r in roster_dict}
            st.session_state.log = []
            st.rerun()

    # ---- Voice capture -------------------------------------------------- #
    st.subheader("1 · Take attendance by voice")
    st.info(
        "Everyone is **Present by default**. Call out only the **absentees** "
        "— their roll number and/or name, e.g. *“Roll number five, Sneha Reddy”*. "
        "Each student you call is marked **Absent**; everyone you don't call stays "
        "Present automatically. You can call several absentees in one go."
    )

    col_a, col_b = st.columns([1, 3])
    with col_a:
        listen = st.button("🎧 Listen", type="primary", use_container_width=True)
    with col_b:
        manual = st.text_input(
            "…or type the absentees called out (fallback if no mic)",
            placeholder="e.g. roll number 5 Sneha, number 2 Rahul",
        )

    transcript = None
    if listen:
        with st.spinner("Listening… speak now"):
            try:
                transcript = transcribe_from_microphone(engine=engine)
            except RuntimeError as exc:
                st.error(str(exc))
    elif manual.strip():
        transcript = manual.strip()

    if transcript:
        result = match_against_roster(transcript, roster_dict, name_threshold=threshold)
        mark_absent(result.matched_roll_numbers)

        st.success(f"Heard: “{result.transcript}”")
        if result.matched_names:
            names = ", ".join(
                f"#{r} {roster_dict[r]}" for r in result.matched_roll_numbers
            )
            st.warning(f"❌ Marked absent: {names}")
            st.session_state.log.append(
                f"{datetime.now():%H:%M:%S} — absent: {names}"
            )
        else:
            st.warning("No student confidently matched. Try again or use manual entry.")

    # ---- Live attendance table ----------------------------------------- #
    st.subheader("2 · Attendance sheet (auto-filled)")

    rows = []
    for r in roster.itertuples():
        roll = int(r.roll_number)
        rows.append(
            {
                "Roll No": roll,
                "Name": r.name,
                "Status": "✅ Present" if st.session_state.attendance[roll] else "❌ Absent",
                "Present": st.session_state.attendance[roll],
            }
        )
    table = pd.DataFrame(rows)

    edited = st.data_editor(
        table,
        column_config={
            "Present": st.column_config.CheckboxColumn(
                "Mark present", help="Tick/untick to correct manually"
            ),
            "Status": st.column_config.TextColumn(disabled=True),
            "Roll No": st.column_config.NumberColumn(disabled=True),
            "Name": st.column_config.TextColumn(disabled=True),
        },
        hide_index=True,
        use_container_width=True,
        key="editor",
    )

    # Sync manual checkbox edits back into state
    for row in edited.itertuples():
        st.session_state.attendance[int(row._1)] = bool(row.Present)

    # ---- Summary -------------------------------------------------------- #
    present_count = sum(st.session_state.attendance.values())
    absent_count = len(roster_dict) - present_count
    m1, m2, m3 = st.columns(3)
    m1.metric("Total", len(roster_dict))
    m2.metric("Present", present_count)
    m3.metric("Absent", absent_count)

    absentees = [
        f"#{r} {roster_dict[r]}"
        for r, present in st.session_state.attendance.items()
        if not present
    ]
    if absentees:
        st.warning("Absentees (auto-detected): " + ", ".join(absentees))
    else:
        st.success("Everyone is present 🎉")

    # ---- Save / download ------------------------------------------------ #
    st.subheader("3 · Save the record")
    final = pd.DataFrame(
        {
            "roll_number": list(roster_dict.keys()),
            "name": list(roster_dict.values()),
            "status": [
                "Present" if st.session_state.attendance[r] else "Absent"
                for r in roster_dict
            ],
            "date": datetime.now().strftime("%Y-%m-%d"),
            "time": datetime.now().strftime("%H:%M:%S"),
        }
    )

    buf = StringIO()
    final.to_csv(buf, index=False)
    fname = f"attendance_{datetime.now():%Y%m%d_%H%M%S}.csv"

    c1, c2 = st.columns(2)
    with c1:
        st.download_button(
            "⬇️ Download CSV", buf.getvalue(), file_name=fname,
            mime="text/csv", use_container_width=True,
        )
    with c2:
        if st.button("💾 Save to attendance_records/", use_container_width=True):
            os.makedirs(OUTPUT_DIR, exist_ok=True)
            path = os.path.join(OUTPUT_DIR, fname)
            final.to_csv(path, index=False)
            st.success(f"Saved to `{path}`")

    if st.session_state.log:
        with st.expander("📜 Voice log this session"):
            for line in reversed(st.session_state.log):
                st.text(line)


if __name__ == "__main__":
    main()
