import re
import pandas as pd
import streamlit as st

st.set_page_config(page_title="SA Formgrids Analyzer", layout="wide")
st.title("🇿🇦 SA Formline & Lengths Behind Analyzer")


def parse_formgrids_all(raw_text: str) -> pd.DataFrame:
    """Handles Formgrids single-line and multi-line mobile pastes:

    - Formline rows: '· LUCA DA WHEELS   1   LUCA DA WHEELS   4   1.60   4   57.5'
    - Race table rows: '2 WHAT THE FLUFF ... -0.50 87.55'
    - Past race headers: '2026-09-18 Fairview 2000 1 (10) 10%' + 'SECRET ERUPTION'
    """
    lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
    horses = {}
    current_source_horse = None

    def ensure_horse(name: str, no: int = 0):
        name = re.sub(r"\s+", " ", name).strip().upper()
        if len(name) < 3 or name in {
            "COMING OUT TO WIN/2ND",
            "WINS",
            "2ND'S",
            "FORM SOURCE",
            "FIN LBH",
            "DR WGHT",
        }:
            return None
        if name not in horses:
            horses[name] = {
                "No": no,
                "Horse": name,
                "Margins": [],
                "Formline_Winners": 0,
                "Formline_Placers": 0,
            }
        elif no > 0 and horses[name]["No"] == 0:
            horses[name]["No"] = no
        return name

    for i, line in enumerate(lines):
        upper_line = line.upper()

        # 1. Match Race Table Row: "2 WHAT THE FLUFF ... -0.50 87.55"
        race_row = re.match(
            r"^(\d{1,2})\s+([A-Z][A-Z\s\'\-]{2,25}?)\s+(?:[A-Z][a-z]+.*?\s+)?(-?\d{1,2}\.\d{2})\s+\d{2,3}\.\d{2}",
            line,
        )
        if race_row:
            h_no = int(race_row.group(1))
            h_name = ensure_horse(race_row.group(2), h_no)
            lbh = float(race_row.group(3))
            if h_name:
                horses[h_name]["Margins"].append(0.0 if lbh <= 0 else lbh)
                current_source_horse = h_name
            continue

        # 2. Match Single-Line Formline Row from your screenshot:
        # "· LUCA DA WHEELS   1   LUCA DA WHEELS   4   1.60   4   57.5"
        fl_single_line = re.match(
            r"^[·•\-\*]\s*([A-Z][A-Z\s\'\-]{2,25}?)\s+(\d+)\s+([A-Z][A-Z\s\'\-]{2,25}?)\s+(\d+)\s+(-?\d{1,2}\.\d{2})\b",
            upper_line,
        )
        if fl_single_line:
            runner_coming_out = fl_single_line.group(1).strip()
            wins = int(fl_single_line.group(2))
            form_source_horse = fl_single_line.group(3).strip()
            fin_pos = int(fl_single_line.group(4))
            lbh = float(fl_single_line.group(5))

            # Credit the Form Source horse (or current race runner)
            target = ensure_horse(
                current_source_horse
                if current_source_horse
                else form_source_horse
            )
            if target:
                horses[target]["Formline_Winners"] += wins
                if fin_pos in (2, 3):
                    horses[target]["Formline_Placers"] += 1
                horses[target]["Margins"].append(0.0 if lbh <= 0 else lbh)

            # Also record the runner coming out if it's in today's race
            co_name = ensure_horse(runner_coming_out)
            if co_name:
                horses[co_name]["Margins"].append(0.0 if lbh <= 0 else lbh)
            continue

        # 3. Match Past Race Date Header: "2026-09-18 Fairview 2000 1 (10) 10%"
        date_row = re.match(
            r"^\d{4}-\d{2}-\d{2}\s+[A-Za-z\s]+\s+\d{3,4}\s+\d+\s*\(\d+\)",
            line,
        )
        if date_row and i + 1 < len(lines):
            next_name = ensure_horse(lines[i + 1])
            if next_name:
                current_source_horse = next_name
            continue

        # 4. Match Plain Runner Header: "2 WHAT THE FLUFF" or "· SECRET ERUPTION"
        plain_header = re.match(
            r"^(?:(\d{1,2})|[·•\-\*])\s*([A-Z][A-Z\s\'\-]{2,25})$", upper_line
        )
        if plain_header:
            h_no = int(plain_header.group(1)) if plain_header.group(1) else 0
            h_name = ensure_horse(plain_header.group(2), h_no)
            if h_name:
                current_source_horse = h_name

    return pd.DataFrame(list(horses.values()))


def score_runners(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df

    df["Avg_LBH"] = df["Margins"].apply(
        lambda m: round(sum(m) / len(m), 2) if m else 3.0
    )

    df["Model_Score"] = (
        10.0
        - (df["Avg_LBH"] * 1.4)
        + (df["Formline_Winners"] * 2.5)
        + (df["Formline_Placers"] * 1.1)
    ).round(2)

    return df.sort_values(by="Model_Score", ascending=False)


# --- Mobile UI ---
st.markdown(
    "**Ready v3:** Copy Formgrids Race Table (`LBH`) + green `Formlines` tab"
    " and paste below."
)

if "paste_box" not in st.session_state:
    st.session_state["paste_box"] = ""

col1, col2 = st.columns([1, 1])
with col1:
    analyze_clicked = st.button(
        "🚀 Analyze Runners", type="primary", use_container_width=True
    )
with col2:
    if st.button("🗑️ Clear Box", use_container_width=True):
        st.session_state["paste_box"] = ""
        st.rerun()

pasted_data = st.text_area(
    "Tap & hold inside box -> Paste:",
    key="paste_box",
    height=220,
    placeholder="Paste copied Formgrids Race Table + Formlines here...",
)

if analyze_clicked:
    if pasted_data.strip():
        parsed_df = parse_formgrids_all(pasted_data)
        if parsed_df.empty:
            st.warning("No runners detected in pasted text.")
        else:
            scored_df = score_runners(parsed_df)
            st.subheader("🏆 Top Rated Runners")
            st.dataframe(
                scored_df[[
                    "No",
                    "Horse",
                    "Avg_LBH",
                    "Formline_Winners",
                    "Formline_Placers",
                    "Model_Score",
                ]],
                use_container_width=True,
                hide_index=True,
            )
    else:
        st.error("Paste your copied Formgrids text first.")
