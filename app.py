import re
import pandas as pd
import streamlit as st

st.set_page_config(page_title="SA Formgrids Pro Analyzer (v16)", layout="wide")
st.title("🇿🇦 SA Formline & Strong Finish Pro (v16)")

def clean_horse_name(raw_name: str) -> str:
    name = re.sub(r"\([A-Z]{2,4}\)", "", raw_name).replace("*", "")
    return re.sub(r"\s+", " ", name).strip().upper()

def parse_formgrids_v16(raw_text: str) -> pd.DataFrame:
    lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
    races = {}
    current_race = 1
    current_key = None
    active_dist = 1200

    blocked_terms = {
        "COMING OUT TO WIN", "COMING OUT TO WIN/2ND", "WINS", "2ND'S",
        "FORM SOURCE", "FIN LBH", "DR WGHT", "MONTHS", "DAYS", "WEEKS",
        "GOING BACK", "RACECARD", "FORMLINES", "RESULTS", "ENTRIES",
        "BET NOTE", "JOCKEY", "TRAINER", "EQUIP", "FIRST TIMER",
        "PREVIOUS RACES", "HORSE", "AGE", "SEX", "SCRATCHED"
    }

    def is_valid_name(name: str) -> bool:
        name = clean_horse_name(name)
        if len(name) < 3 or name in blocked_terms:
            return False
        if any(t in name for t in ["COMING OUT", "MONTHS", "FORMGRIDS", "COPYRIGHT", "WATCHLIST", "HOLLYWOODBETS", "MAIDEN", "HANDICAP", "PLATE", "STAKES", "TURF CLUB", "PRIZE", "WORK RIDERS"]):
            return False
        return bool(re.search(r"[A-Z]{2,}", name))

    def detect_race_header(line: str):
        upper = line.upper().strip()
        m = re.match(r"^(?:RACE|R)\s*:?\s*(\d{1,2})\b", upper)
        if m and len(line) < 65 and 1 <= int(m.group(1)) <= 12:
            return int(m.group(1))
        m_mid = re.search(r"\bRACE\s+(\d{1,2})\b", upper)
        if m_mid and len(line) < 65 and 1 <= int(m_mid.group(1)) <= 12:
            return int(m_mid.group(1))
        return None

    # PASS 1: Detect Races & Runners
    for i, line in enumerate(lines):
        r_found = detect_race_header(line)
        if r_found is not None:
            current_race = r_found
            continue

        m1 = re.search(r"(?:form\d+\.\d+\s+|^\s*)(\d{1,2})\s+([A-Z][A-Z\s\'\-\*\(\)]{2,30}?)(?:\s+\d{1,3}\s+Bet note|\s+First timer|\s+\(\d+\)|\s+\d{2}(?:\.\d)?\s*\(\d+\)|\s+[2-9]\s+[fcgmr]\b|\s+[A-Z][a-z]+|\s*$)", line)
        if m1:
            h_no = int(m1.group(1))
            h_name = clean_horse_name(m1.group(2))
            if 1 <= h_no <= 24 and is_valid_name(h_name):
                key = (current_race, h_no)
                if key not in races:
                    races[key] = {"Race": current_race, "No": h_no, "Horse": h_name, "Margins": [], "Distances": [], "Formline_Winners": 0, "Formline_Placers": 0, "Close_Finishes": 0}
                continue

        if re.match(r"^(\d{1,2})$", line) and i + 1 < len(lines):
            h_no = int(line)
            next_line = clean_horse_name(lines[i + 1])
            if 1 <= h_no <= 24 and lines[i + 1].strip().isupper() and is_valid_name(next_line):
                key = (current_race, h_no)
                if key not in races:
                    races[key] = {"Race": current_race, "No": h_no, "Horse": next_line, "Margins": [], "Distances": [], "Formline_Winners": 0, "Formline_Placers": 0, "Close_Finishes": 0}

    # PASS 2: Extract Distance-Adjusted Margins, Formlines & Closing Momentum
    current_race = 1
    for i, line in enumerate(lines):
        r_found = detect_race_header(line)
        if r_found is not None:
            current_race = r_found
            continue

        # Track race distance when mentioned (e.g., 1000m, 1450m, 2000m)
        dist_m = re.search(r"\b(800|1000|1100|1160|1200|1400|1450|1500|1600|1700|1800|1900|2000|2200|2400|2800|3200)m?\b", line)
        if dist_m:
            active_dist = int(dist_m.group(1))

        upper_line = clean_horse_name(line)

        for (r_no, h_no), data in races.items():
            if r_no == current_race and re.search(rf"(?:^|[·•\-\*]|\b{h_no})\s*{re.escape(data['Horse'])}\b", upper_line):
                current_key = (r_no, h_no)
                break

        if re.match(r"^\d{4}-\d{2}-\d{2}\s+[A-Za-z\s]+\s+\d{3,4}", line) and i + 1 < len(lines):
            next_upper = clean_horse_name(lines[i + 1])
            for (r_no, h_no), data in races.items():
                if r_no == current_race and data["Horse"] == next_upper:
                    current_key = (r_no, h_no)
                    break

        race_lbh = re.search(r"\b(\d{1,2})\s+([A-Z][A-Z\s\'\-\*\(\)]{2,30}?)\s+(?:[A-Z][a-z]+.*?\s+)?(-?\d{1,2}\.\d{2})\s+\d{2,3}\.\d{2}", line)
        if race_lbh:
            h_no = int(race_lbh.group(1))
            h_name = clean_horse_name(race_lbh.group(2))
            lbh = float(race_lbh.group(3))
            key = (current_race, h_no)
            if key in races and races[key]["Horse"] == h_name:
                clean_m = 0.0 if lbh <= 0 else lbh
                races[key]["Margins"].append(clean_m)
                races[key]["Distances"].append(active_dist)
                if clean_m <= 1.50:
                    races[key]["Close_Finishes"] += 1
                current_key = key
            continue

        fl_row = re.match(r"^[·•\-\*]\s*([A-Z][A-Z\s\'\-\*\(\)]{2,30}?)\s+(\d+)\s+([A-Z][A-Z\s\'\-\*\(\)]{2,30}?)\s+(\d+)\s+(-?\d{1,2}\.\d{2})\b", upper_line)
        if fl_row and current_key in races:
            wins = int(fl_row.group(2))
            fin_pos = int(fl_row.group(4))
            lbh = float(fl_row.group(5))
            clean_m = 0.0 if lbh <= 0 else lbh

            races[current_key]["Formline_Winners"] += wins
            if fin_pos in (2, 3):
                races[current_key]["Formline_Placers"] += 1
            if clean_m <= 1.50:
                races[current_key]["Close_Finishes"] += 1
            races[current_key]["Margins"].append(clean_m)
            races[current_key]["Distances"].append(active_dist)

    return pd.DataFrame(list(races.values()))

def score_runners_v16(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df

    # 1. Distance-Adjusted Lengths Behind (normalized per 1000m)
    def calc_adj_lbh(row):
        margins = row["Margins"]
        dists = row["Distances"]
        if not margins:
            return 3.80
        norm = [m / (d / 1000.0) for m, d in zip(margins, dists)]
        return round(sum(norm) / len(norm), 2)

    df["Adj_LBH"] = df.apply(calc_adj_lbh, axis=1)

    # 2. Strong Finish Momentum Index
    def calc_strong_finish(row):
        margins = row["Margins"]
        improvement = max(0.0, (sum(margins[1:]) / len(margins[1:])) - margins[0]) if len(margins) >= 2 else 0.0
        return round((row["Close_Finishes"] * 1.8) + (improvement * 1.5), 2)

    df["SF_Pts"] = df.apply(calc_strong_finish, axis=1)

    # 3. Calibrated v16 Winning Weights
    df["Score"] = (
        10.0
        - (df["Adj_LBH"] * 0.95)
        + (df["Formline_Winners"] * 2.8)
        + (df["Formline_Placers"] * 1.2)
        + df["SF_Pts"]
    ).round(2)

    # 4. Automatic Value & Roughie Alert Badges
    def assign_tag(row):
        tags = []
        if row["Formline_Winners"] >= 4:
            tags.append("🔥 TOP FORM")
        if row["SF_Pts"] >= 2.5:
            tags.append("⚡ STRONG FINISH")
        if row["Formline_Winners"] >= 3 and row["Adj_LBH"] > 2.5:
            tags.append("💎 VALUE/ROUGHIE")
        return " | ".join(tags) if tags else "-"

    df["Alert"] = df.apply(assign_tag, axis=1)
    return df.sort_values(by=["Race", "Score"], ascending=[True, False])

# --- Mobile UI ---
st.markdown("**Ready v16:** Paste Formgrids `Racecard` + `Formlines` (`% desc`, `3m`, `Imm+Sub`, `Wins & 2nds`).")
if "paste_box_v16" not in st.session_state:
    st.session_state["paste_box_v16"] = ""

col1, col2 = st.columns([1, 1])
with col1:
    analyze_clicked = st.button("🚀 Analyze Runners", type="primary", use_container_width=True)
with col2:
    if st.button("🗑️ Clear Box", use_container_width=True):
        st.session_state["paste_box_v16"] = ""
        st.rerun()

pasted_data = st.text_area("Tap & hold inside box -> Paste:", key="paste_box_v16", height=200)

if analyze_clicked:
    if not pasted_data.strip():
        st.error("Paste your copied Formgrids text first.")
    else:
        parsed_df = parse_formgrids_v16(pasted_data)
        if parsed_df.empty:
            st.warning("No runners detected. Make sure you copied the Racecard horse list.")
        else:
            scored_df = score_runners_v16(parsed_df)
            st.subheader("🎯 Top Selection Per Race")
            top_picks = scored_df.groupby("Race", as_index=False).first()
            st.dataframe(top_picks[["Race", "No", "Horse", "Score", "Alert", "Adj_LBH", "Formline_Winners"]], use_container_width=True, hide_index=True)

            found_races = set(scored_df["Race"].unique())
            missing = [r for r in range(1, max(found_races) + 1) if r not in found_races]
            if missing:
                st.info(f"Note: Races {missing} were not found in the pasted text.")

            st.subheader("📋 Full Field Rankings")
            for race_num, group in scored_df.groupby("Race"):
                with st.expander(f"Race {race_num} ({len(group)} runners)", expanded=True):
                    st.dataframe(group[["No", "Horse", "Score", "Alert", "Adj_LBH", "SF_Pts", "Formline_Winners", "Formline_Placers"]], use_container_width=True, hide_index=True)
