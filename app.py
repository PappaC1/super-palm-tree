import re
import pandas as pd
import streamlit as st

st.set_page_config(page_title="SA Formgrids Analyzer", layout="wide")
st.title("🇿🇦 SA Formline & Lengths Behind Analyzer")


def parse_formgrids_v6(raw_text: str) -> pd.DataFrame:
    lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
    todays_runners = {}
    current_runner = None

    blocked_terms = {
        "COMING OUT TO WIN",
        "COMING OUT TO WIN/2ND",
        "WINS",
        "2ND'S",
        "FORM SOURCE",
        "FIN LBH",
        "DR WGHT",
        "MONTHS",
        "DAYS",
        "WEEKS",
        "GOING BACK",
        "RACECARD",
        "FORMLINES",
        "RESULTS",
        "ENTRIES",
        "BET NOTE",
    }

    def is_valid_name(name: str) -> bool:
        name = name.strip().upper()
        if len(name) < 3 or name in blocked_terms:
            return False
        if any(
            term in name
            for term in ["COMING OUT", "MONTHS", "FORMGRIDS", "COPYRIGHT", "WATCHLIST"]
        ):
            return False
        return True

    # PASS 1: Detect Today's Racecard Runners
    # Matches both:
    # A) "form1.60  7  LUCA DA WHEELS  28 Bet note"
    # B) Standard "7  LUCA DA WHEELS  ..."
    for line in lines:
        # Pattern A: Formgrids mobile racecard row with 'Bet note' or 'form...' prefix
        fg_rc = re.search(
            r"(?:form\d+\.\d+\s+|^\s*)(\d{1,2})\s+([A-Z][A-Z\s\'\-]{2,25}?)\s+(?:\d{1,3}\s+Bet note|\(\d+\)|\d{2}\s*\(\d+\))",
            line,
        )
        if fg_rc:
            h_no = int(fg_rc.group(1))
            h_name = re.sub(r"\s+", " ", fg_rc.group(2)).strip().upper()
            if is_valid_name(h_name) and h_name not in todays_runners:
                todays_runners[h_name] = {
                    "No": h_no,
                    "Horse": h_name,
                    "Margins": [],
                    "Formline_Winners": 0,
                    "Formline_Placers": 0,
                }
            continue

        # Pattern B: Fallback plain numbered row at start of line
        plain_rc = re.match(
            r"^(\d{1,2})\s+([A-Z][A-Z\s\'\-]{2,25}?)(?:\s+\d|\s*$)",
            line,
        )
        if plain_rc:
            h_no = int(plain_rc.group(1))
            h_name = re.sub(r"\s+", " ", plain_rc.group(2)).strip().upper()
            if is_valid_name(h_name) and h_name not in todays_runners:
                todays_runners[h_name] = {
                    "No": h_no,
                    "Horse": h_name,
                    "Margins": [],
                    "Formline_Winners": 0,
                    "Formline_Placers": 0,
                }

    # PASS 2: Attach Lengths Behind & Formlines strictly to Today's Runners
    for i, line in enumerate(lines):
        upper_line = line.upper()

        # Check if this line introduces one of today's runners
        for r_name in todays_runners:
            if re.search(
                rf"(?:^|[·•\-\*]|\b\d{{1,2}})\s*{re.escape(r_name)}\b",
                upper_line,
            ):
                current_runner = r_name
                break

        # Also check date header followed by runner name on next line
        if re.match(r"^\d{4}-\d{2}-\d{2}\s+[A-Za-z\s]+\s+\d{3,4}", line):
            if i + 1 < len(lines):
                next_upper = re.sub(r"\s+", " ", lines[i + 1]).strip().upper()
                if next_upper in todays_runners:
                    current_runner = next_upper

        # Extract LBH from Racecard/Result row for today's runner
        race_lbh = re.search(
            r"\b(\d{1,2})\s+([A-Z][A-Z\s\'\-]{2,25}?)\s+(?:[A-Z][a-z]+.*?\s+)?(-?\d{1,2}\.\d{2})\s+\d{2,3}\.\d{2}",
            line,
        )
        if race_lbh:
            h_name = re.sub(r"\s+", " ", race_lbh.group(2)).strip().upper()
            lbh = float(race_lbh.group(3))
            if h_name in todays_runners:
                todays_runners[h_name]["Margins"].append(0.0 if lbh <= 0 else lbh)
                current_runner = h_name
            continue

        # Extract Formline stats and credit them ONLY to the current runner
        fl_row = re.match(
            r"^[·•\-\*]\s*([A-Z][A-Z\s\'\-]{2,25}?)\s+(\d+)\s+([A-Z][A-Z\s\'\-]{2,25}?)\s+(\d+)\s+(-?\d{1,2}\.\d{2})\b",
            upper_line,
        )
        if fl_row and current_runner in todays_runners:
            wins = int(fl_row.group(2))
            fin_pos = int(fl_row.group(4))
            lbh = float(fl_row.group(5))

            todays_runners[current_runner]["Formline_Winners"] += wins
            if fin_pos in (2, 3):
                todays_runners[current_runner]["Formline_Placers"] += 1
            todays_runners[current_runner]["Margins"].append(0.0 if lbh <= 0 else lbh)

    return pd.DataFrame(list(todays_runners.values()))


def score_runners(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df

    df["Avg_LBH"] = df["Margins"].apply(
        lambda m: round(sum(m) / len(m), 2) if m else 3.0
    )

    df["Score"] = (
        10.0
        - (df["Avg_LBH"] * 1.4)
        + (df["Formline_Winners"] * 2.5)
        + (df["Formline_Placers"] * 1.1)
    ).round(2)

    return df.sort_values(by="Score", ascending=False)


# --- Mobile UI ---
st.markdown(
    "**Ready v6:** Paste today's **Racecard** first, then paste the"
    " **Formlines** below it."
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
    height=200,
    placeholder="1. Paste Racecard\n2. Paste Formlines underneath...",
)

if analyze_clicked:
    if pasted_data.strip():
        parsed_df = parse_formgrids_v6(pasted_data)
        if parsed_df.empty:
            st.warning(
                "No numbered racecard runners detected. Make sure you paste"
                " the Racecard first!"
            )
        else:
            scored_df = score_runners(parsed_df)
            st.subheader("🏆 Today's Ranked Runners")
            st.dataframe(
                scored_df[[
                    "No",
                    "Horse",
                    "Score",
                    "Avg_LBH",
                    "Formline_Winners",
                    "Formline_Placers",
                ]],
                use_container_width=True,
                hide_index=True,
            )
    else:
        st.error("Paste your copied Formgrids text first.")

