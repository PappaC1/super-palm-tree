import re
import pandas as pd
import streamlit as st

st.set_page_config(page_title="SA Formgrids Analyzer", layout="wide")
st.title("🇿🇦 SA Formline & Lengths Behind Analyzer")


def clean_margin(margin_str: str) -> float:
    """Converts SA racing margins (e.g., '1.25', '0.05', '2.50L', 'Win') into floats."""
    margin_str = str(margin_str).strip().upper().replace("L", "")
    if margin_str in ["WIN", "1ST", "-", "0", "0.0", "0.00"]:
        return 0.0
    try:
        return round(float(margin_str), 2)
    except ValueError:
        return 5.0


def parse_formgrids_text(raw_text: str) -> pd.DataFrame:
    """Extracts Horse No, Name, Lengths Behind, Distances, and Formline winners/placers

    while ignoring Android 'Select All' browser menus and footers.
    """
    lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
    horses = {}
    current_no = None

    # Common menu/footer words to ignore from Android 'Select All'
    ignore_words = {
        "HOME",
        "LOGOUT",
        "LOGIN",
        "RACECARD",
        "RESULTS",
        "FORMGRIDS",
        "PRIVACY",
        "TERMS",
        "CONTACT",
        "MENU",
        "SEARCH",
        "NEXT RACE",
        "PREV RACE",
    }

    for line in lines:
        upper_line = line.upper()
        if any(word == upper_line for word in ignore_words):
            continue

        # Detect numbered horse header (e.g., "1. HORSE NAME" or "1 HORSE NAME")
        header_match = re.match(
            r"^(\d{1,2})[\.\)\s]+([A-Z][A-Z\s\'\-]{2,25})$", upper_line
        )
        if header_match and not re.search(r"\d{2}/\d{2}/\d{2}", line):
            h_no = int(header_match.group(1))
            h_name = header_match.group(2).strip()
            current_no = h_no
            if h_no not in horses:
                horses[h_no] = {
                    "No": h_no,
                    "Horse": h_name,
                    "Margins": [],
                    "Distances": [],
                    "Formline_Winners": 0,
                    "Formline_Placers": 0,
                    "Strong_Finish_Notes": 0,
                }
            continue

        if current_no is not None:
            # Extract past run distance (e.g., 1200m, 1600) and Lengths Behind (e.g., 1.50 or 2.25L)
            dist_match = re.search(
                r"\b(800|1000|1100|1160|1200|1400|1450|1500|1600|1700|1800|1900|2000|2200|2400|2800|3200)m?\b",
                line,
            )
            margin_match = re.search(r"\b(\d{1,2}\.\d{2})L?\b", line)

            if dist_match and margin_match:
                dist = int(dist_match.group(1))
                margin = clean_margin(margin_match.group(1))
                if len(horses[current_no]["Margins"]) < 4:
                    horses[current_no]["Distances"].append(dist)
                    horses[current_no]["Margins"].append(margin)

            # Count subsequent winners & placers in Formlines
            lower_line = line.lower()
            if re.search(r"\b(won|1st)\b", lower_line):
                horses[current_no]["Formline_Winners"] += 1
            if re.search(r"\b(2nd|3rd|placed)\b", lower_line):
                horses[current_no]["Formline_Placers"] += 1

            # Detect strong finishing comments
            if any(
                phrase in lower_line
                for phrase in [
                    "ran on",
                    "strong finish",
                    "late",
                    "flying",
                    "fastest",
                    "finishing well",
                ]
            ):
                horses[current_no]["Strong_Finish_Notes"] += 1

    return pd.DataFrame(list(horses.values()))


def score_runners(df: pd.DataFrame) -> pd.DataFrame:
    """Scores runners on Distance-Adjusted Lengths Behind + Formline Strength."""
    if df.empty:
        return df

    adj_lengths_list = []
    for _, row in df.iterrows():
        margins = row["Margins"]
        dists = row["Distances"]
        if not margins:
            adj_lengths_list.append(5.0)
            continue

        weights = [0.4, 0.3, 0.2, 0.1][: len(margins)]
        weights = [w / sum(weights) for w in weights]

        # Normalize beaten lengths per 1000m
        norm_margins = [m / (d / 1000.0) for m, d in zip(margins, dists)]
        weighted_adj_lb = sum(m * w for m, w in zip(norm_margins, weights))
        adj_lengths_list.append(round(weighted_adj_lb, 2))

    df["Adj_Lengths_Behind"] = adj_lengths_list

    df["Model_Score"] = (
        10.0
        - (df["Adj_Lengths_Behind"] * 1.4)
        + (df["Formline_Winners"] * 2.2)
        + (df["Formline_Placers"] * 0.9)
        + (df["Strong_Finish_Notes"] * 1.5)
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
        parsed_df = parse_formgrids_text(pasted_data)
        if parsed_df.empty:
            st.warning(
                "No numbered horses found. Make sure you expanded the horses on"
                " Formgrids before copying."
            )
        else:
            scored_df = score_runners(parsed_df)
            st.subheader("🏆 Top Rated Runners")
            st.dataframe(
                scored_df[[
                    "No",
                    "Horse",
                    "Adj_Lengths_Behind",
                    "Formline_Winners",
                    "Formline_Placers",
                    "Model_Score",
                ]],
                use_container_width=True,
                hide_index=True,
            )
    else:
        st.error("Paste your copied Formgrids text first.")
