
import re
import pandas as pd
import streamlit as st

st.set_page_config(page_title="SA Formgrids Analyzer", layout="wide")
st.title("🇿🇦 SA Formline & Lengths Behind Analyzer")


def parse_formgrids_mobile(raw_text: str) -> pd.DataFrame:
    """Parses exact Formgrids mobile copy-paste format:

    - Bullet headers: '· HORSE NAME'
    - Formline tables: 'Coming out to win/2nd  Wins  2nd's  Form source'
    - Past runs: '2026-10-14 Durbanville  1000  1 (11) 9.1%' + Horse Name
    """
    lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
    horses = {}
    current_horse = None
    in_formline_section = False

    # Ignore column headers and UI noise
    ignore_exact = {
        "COMING OUT TO WIN/2ND",
        "WINS",
        "2ND'S",
        "FORM SOURCE",
        "FIN LBH",
        "DR WGHT",
        "FIN LBH DR WGHT",
    }

    for i, line in enumerate(lines):
        upper_line = line.upper()

        if "COMING OUT TO WIN/2ND" in upper_line:
            in_formline_section = True
            continue

        if upper_line in ignore_exact:
            continue

        # 1. Detect bulleted horse entry: "· IMPOSE" or "• BURSTURBUBBLE"
        bullet_match = re.match(r"^[·•\-\*]\s*([A-Z][A-Z\s\'\-]{2,25})$", upper_line)
        if bullet_match:
            h_name = bullet_match.group(1).strip()

            # Check if the next lines contain Formline stats (Wins, Form Source, 2nd's, LBH)
            # Example from screenshot: "1   RUMBO RUSSI   4   2.60   2   54.5*2.5"
            next_block = " ".join(lines[i + 1 : i + 3])
            fl_match = re.search(
                r"\b(\d+)\s+[A-Z\s\'\-]+\s+(\d+)\s+(\d+\.\d{2})\b",
                next_block.upper(),
            )

            if fl_match and in_formline_section and current_horse:
                # This bullet is a Formline horse under the main runner!
                wins = int(fl_match.group(1))
                seconds = int(fl_match.group(2))
                lbh = float(fl_match.group(3))

                horses[current_horse]["Formline_Winners"] += wins
                horses[current_horse]["Formline_Placers"] += seconds
                horses[current_horse]["Formline_LBHs"].append(lbh)
            else:
                # This bullet is a main runner being analyzed
                in_formline_section = False
                current_horse = h_name
                if current_horse not in horses:
                    horses[current_horse] = {
                        "Horse": current_horse,
                        "Distances": [],
                        "Margins": [],
                        "Formline_Winners": 0,
                        "Formline_Placers": 0,
                        "Formline_LBHs": [],
                    }
            continue

        # 2. Detect Past Run line: "2026-10-14 Durbanville   1000   1 (11) 9.1%"
        run_match = re.match(
            r"^\d{4}-\d{2}-\d{2}\s+[A-Za-z\s]+\s+(\d{3,4})\s+(\d+)\s*\(\d+\)",
            line,
        )
        if run_match:
            dist = int(run_match.group(1))
            fin_pos = int(run_match.group(2))

            # Check if the horse's name appears right below this run line
            if i + 1 < len(lines):
                possible_name = lines[i + 1].upper().strip()
                if re.match(r"^[A-Z][A-Z\s\'\-]{2,25}$", possible_name) and possible_name not in ignore_exact:
                    current_horse = possible_name
                    in_formline_section = False
                    if current_horse not in horses:
                        horses[current_horse] = {
                            "Horse": current_horse,
                            "Distances": [],
                            "Margins": [],
                            "Formline_Winners": 0,
                            "Formline_Placers": 0,
                            "Formline_LBHs": [],
                        }

            # Look for beaten length (e.g., 2.60 or 0.00 if 1st) on the line
            lb_match = re.search(r"\b(\d{1,2}\.\d{2})\b", line)
            margin = 0.0 if fin_pos == 1 else (float(lb_match.group(1)) if lb_match else 2.5)

            if current_horse:
                horses[current_horse]["Distances"].append(dist)
                horses[current_horse]["Margins"].append(margin)

    return pd.DataFrame(list(horses.values()))


def score_runners(df: pd.DataFrame) -> pd.DataFrame:
    """Scores runners using Distance-Adjusted Lengths Behind + Formline Wins/2nds."""
    if df.empty:
        return df

    adj_lb_list = []
    for _, row in df.iterrows():
        # Combine direct race margins and Formline LBH values
        all_margins = row["Margins"] + row["Formline_LBHs"]
        dists = row["Distances"] if row["Distances"] else [1200] * len(all_margins)

        if not all_margins:
            adj_lb_list.append(2.50)
            continue

        # Pad distances if Formline LBHs outnumber direct runs
        while len(dists) < len(all_margins):
            dists.append(dists[-1])

        norm_margins = [m / (d / 1000.0) for m, d in zip(all_margins, dists)]
        adj_lb_list.append(round(sum(norm_margins) / len(norm_margins), 2))

    df["Adj_LBH"] = adj_lb_list

    # Scoring Formula: Rewards Formline Wins & 2nds, penalizes wide Lengths Behind
    df["Model_Score"] = (
        10.0
        - (df["Adj_LBH"] * 1.35)
        + (df["Formline_Winners"] * 2.5)
        + (df["Formline_Placers"] * 1.1)
    ).round(2)

    return df.sort_values(by="Model_Score", ascending=False)


# --- Mobile UI ---
st.markdown(
    "**Android Steps:** Open Formgrids -> Expand horses -> **Select All &"
    " Copy** -> Paste below."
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
    placeholder="Paste copied Formgrids text here...",
)

if analyze_clicked:
    if pasted_data.strip():
        parsed_df = parse_formgrids_mobile(pasted_data)
        if parsed_df.empty:
            st.warning(
                "Could not detect Formgrids runner blocks. Make sure you copied"
                " the horse name and Formline table."
            )
        else:
            scored_df = score_runners(parsed_df)
            st.subheader("🏆 Top Rated Runners")
            st.dataframe(
                scored_df[[
                    "Horse",
                    "Adj_LBH",
                    "Formline_Winners",
                    "Formline_Placers",
                    "Model_Score",
                ]],
                use_container_width=True,
                hide_index=True,
            )
    else:
        st.error("Paste your copied Formgrids text first.")
