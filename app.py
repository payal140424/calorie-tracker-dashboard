"""
Calorie Tracker & Macro Dashboard — Interactive Edition
Real image upload, custom foods, custom goals, theming, charts, CSV export.

Run with:  streamlit run app.py
"""

import streamlit as st
import pandas as pd
import altair as alt
import uuid
import random
import time
import html as html_lib
from datetime import datetime

# ------------------------------------------------------------------
# 1. DATA
# ------------------------------------------------------------------
FOOD_DB = {
    "Grilled Chicken Breast": {"cal": 165, "protein": 31.0, "carbs": 0.0, "fat": 3.6},
    "White Rice (Cooked)":    {"cal": 130, "protein": 2.7,  "carbs": 28.0, "fat": 0.3},
    "Whole Eggs":             {"cal": 155, "protein": 13.0, "carbs": 1.1,  "fat": 11.0},
    "Broccoli":                {"cal": 34,  "protein": 2.8,  "carbs": 7.0,  "fat": 0.4},
    "Avocado":                 {"cal": 160, "protein": 2.0,  "carbs": 8.5,  "fat": 15.0},
    "Rolled Oats":             {"cal": 389, "protein": 16.9, "carbs": 66.0, "fat": 6.9},
    "Salmon Fillet":           {"cal": 208, "protein": 20.0, "carbs": 0.0,  "fat": 13.0},
    "Greek Yogurt":            {"cal": 59,  "protein": 10.0, "carbs": 3.6,  "fat": 0.4},
    "Peanut Butter":           {"cal": 588, "protein": 25.0, "carbs": 20.0, "fat": 50.0},
    "Banana":                  {"cal": 89,  "protein": 1.1,  "carbs": 23.0, "fat": 0.3},
}

ZERO_NUTRIENTS = {"cal": 0, "protein": 0.0, "carbs": 0.0, "fat": 0.0}
MIN_GRAMS = 1
MAX_GRAMS = 5000

MOCK_SCAN_RESULTS = [
    {"food": "Grilled Chicken Breast", "grams": 180},
    {"food": "White Rice (Cooked)", "grams": 220},
    {"food": "Avocado", "grams": 100},
    {"food": "Salmon Fillet", "grams": 150},
    {"food": "Whole Eggs", "grams": 120},
    {"food": "Rolled Oats", "grams": 90},
    {"food": "Greek Yogurt", "grams": 170},
    {"food": "Banana", "grams": 118},
]
for _entry in MOCK_SCAN_RESULTS:
    assert _entry["food"] in FOOD_DB, f"Mock scan references unknown food: {_entry['food']}"

GOALS = {
    "Weight Loss":  {"calories": 1600, "protein": 130, "carbs": 130, "fat": 45},
    "Maintenance":  {"calories": 2100, "protein": 140, "carbs": 230, "fat": 65},
    "Muscle Gain":  {"calories": 2700, "protein": 180, "carbs": 320, "fat": 75},
}
GOAL_ORDER = ["Weight Loss", "Maintenance", "Muscle Gain", "Custom"]

FOOD_EMOJI = {
    "Grilled Chicken Breast": "🍗", "White Rice (Cooked)": "🍚", "Whole Eggs": "🥚",
    "Broccoli": "🥦", "Avocado": "🥑", "Rolled Oats": "🥣", "Salmon Fillet": "🐟",
    "Greek Yogurt": "🥛", "Peanut Butter": "🥜", "Banana": "🍌",
}
DEFAULT_CUSTOM_EMOJI = "🍽️"

MOTIVATION = [
    "Small consistent choices beat perfect occasional ones.",
    "Progress, not perfection — log it and move on.",
    "Hydration counts too. Have you had water today?",
    "Protein first, then fill the rest of the plate.",
    "One meal doesn't define the day. Keep going.",
]


# ------------------------------------------------------------------
# 2. CORE LOGIC — pure functions, independently testable
# ------------------------------------------------------------------
def get_all_foods() -> dict:
    """Merge the built-in food DB with any foods the user has added this session."""
    return {**FOOD_DB, **st.session_state.get("custom_foods", {})}


def scale_nutrients(food_name: str, grams: float, food_db: dict = None) -> dict:
    db = food_db if food_db is not None else FOOD_DB
    base = db.get(food_name)
    if base is None:
        return dict(ZERO_NUTRIENTS)
    try:
        grams = float(grams)
    except (TypeError, ValueError):
        return dict(ZERO_NUTRIENTS)
    if grams != grams:
        return dict(ZERO_NUTRIENTS)
    if grams <= 0:
        return dict(ZERO_NUTRIENTS)
    grams = min(grams, MAX_GRAMS)
    factor = grams / 100.0
    return {
        "cal": round(base["cal"] * factor),
        "protein": round(base["protein"] * factor, 1),
        "carbs": round(base["carbs"] * factor, 1),
        "fat": round(base["fat"] * factor, 1),
    }


def validate_grams_input(raw_value) -> tuple:
    if raw_value is None:
        return False, "Enter a portion weight in grams.", 0.0
    try:
        grams = float(raw_value)
    except (TypeError, ValueError):
        return False, "Grams must be a number.", 0.0
    if grams != grams:
        return False, "Grams must be a valid number.", 0.0
    if grams < MIN_GRAMS:
        return False, f"Portion must be at least {MIN_GRAMS}g.", 0.0
    if grams > MAX_GRAMS:
        return False, f"Portion can't exceed {MAX_GRAMS}g.", float(MAX_GRAMS)
    return True, "", grams


def validate_custom_food(name: str, cal, protein, carbs, fat, existing: dict) -> tuple:
    clean_name = (name or "").strip()
    if not clean_name:
        return False, "Give your food a name."
    if clean_name in existing:
        return False, "A food with that name already exists."
    for label, val in [("Calories", cal), ("Protein", protein), ("Carbs", carbs), ("Fat", fat)]:
        if val is None or val < 0:
            return False, f"{label} must be a non-negative number."
    return True, ""


def make_meal_entry(food_name: str, grams: float, food_db: dict = None) -> dict:
    nutrients = scale_nutrients(food_name, grams, food_db)
    return {
        "id": str(uuid.uuid4()),
        "name": food_name,
        "grams": grams,
        "time": datetime.now().strftime("%I:%M %p"),
        **nutrients,
    }


def compute_totals(meals: list) -> dict:
    totals = dict(ZERO_NUTRIENTS)
    for m in meals:
        totals["cal"] += m["cal"]
        totals["protein"] += m["protein"]
        totals["carbs"] += m["carbs"]
        totals["fat"] += m["fat"]
    return totals


def get_random_scan_result() -> dict:
    return dict(random.choice(MOCK_SCAN_RESULTS))


def get_goal_targets(goal_name: str) -> dict:
    if goal_name == "Custom":
        return st.session_state.get("custom_goal_targets", GOALS["Maintenance"])
    return GOALS.get(goal_name, GOALS["Maintenance"])


def compute_budget_pct(current_cal: float, target_cal: float) -> float:
    if not target_cal or target_cal <= 0:
        return 0.0
    pct = (current_cal / target_cal) * 100
    return max(0.0, min(pct, 100.0))


def is_budget_exceeded(current_cal: float, target_cal: float) -> bool:
    if not target_cal or target_cal <= 0:
        return False
    return current_cal > target_cal


def compute_macro_pct(current: float, target: float) -> float:
    if not target or target <= 0:
        return 0.0
    pct = (current / target) * 100
    return max(0.0, min(pct, 100.0))


def should_trigger_exceeded_modal(totals_before: dict, totals_after: dict, target_cal: float) -> bool:
    was_exceeded = is_budget_exceeded(totals_before["cal"], target_cal)
    now_exceeded = is_budget_exceeded(totals_after["cal"], target_cal)
    return (not was_exceeded) and now_exceeded


def get_budget_bar_state(exceeded: bool) -> dict:
    if exceeded:
        return {"css_class": "bar-fill exceeded", "color": "#DC3B32", "glow": "rgba(220,59,50,0.45)"}
    return {"css_class": "bar-fill safe", "color": "#1F6FB2", "glow": "rgba(31,111,178,0.35)"}


def escape_for_html(text: str) -> str:
    return html_lib.escape(str(text))


# ------------------------------------------------------------------
# 3. STREAMLIT STATE
# ------------------------------------------------------------------
def init_state():
    defaults = {
        "meals": [],
        "goal": "Maintenance",
        "show_exceeded_modal": False,
        "custom_foods": {},
        "custom_goal_targets": dict(GOALS["Maintenance"]),
        "theme": "light",
        "water_glasses": 0,
        "scan_message": None,
        "daily_tip": random.choice(MOTIVATION),
    }
    for key, val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = val


# ------------------------------------------------------------------
# 4. GLOBAL STYLE — theme-aware, drives every animation in the app
# ------------------------------------------------------------------
def inject_custom_css():
    dark = st.session_state.theme == "dark"

    bg = "#14181C" if dark else "#FAF8F4"
    card_bg = "#1E242B" if dark else "#FFFFFF"
    text_color = "#EDEAE2" if dark else "#2B2B2B"
    subtext = "#9AA3AC" if dark else "#8A8378"
    track_bg = "#2A313A" if dark else "#EDEAE2"
    border_color = "rgba(255,255,255,0.08)" if dark else "rgba(0,0,0,0.06)"

    st.markdown(
        f"""
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Poppins:wght@600;700&family=Inter:wght@400;500;600&display=swap');

        html, body, [class*="css"] {{ font-family: 'Inter', sans-serif; }}
        h1, h2, h3 {{ font-family: 'Poppins', sans-serif; }}

        .stApp {{ background: {bg}; color: {text_color}; }}
        p, span, label, div {{ color: inherit; }}

        /* ---------- animated gradient hero header ---------- */
        .hero-banner {{
            background: linear-gradient(120deg, #1F6FB2, #2E7D5B, #1F6FB2);
            background-size: 200% 200%;
            animation: gradientShift 8s ease infinite;
            border-radius: 18px;
            padding: 24px 28px;
            margin-bottom: 22px;
            color: white !important;
            box-shadow: 0 8px 24px rgba(31,111,178,0.25);
        }}
        .hero-banner * {{ color: white !important; }}
        @keyframes gradientShift {{
            0% {{ background-position: 0% 50%; }}
            50% {{ background-position: 100% 50%; }}
            100% {{ background-position: 0% 50%; }}
        }}
        .hero-banner h1 {{ margin: 0; font-size: 1.7rem; }}
        .hero-banner p {{ margin: 6px 0 0 0; opacity: 0.92; font-size: 0.88rem; }}
        .hero-tip {{
            display:inline-block; margin-top:10px; font-size:0.78rem;
            background: rgba(255,255,255,0.16); padding: 4px 10px; border-radius: 999px;
        }}

        /* ---------- progress bars ---------- */
        .bar-track {{
            background: {track_bg};
            border-radius: 999px;
            height: 26px;
            width: 100%;
            overflow: hidden;
            position: relative;
        }}
        .bar-fill {{
            height: 100%;
            border-radius: 999px;
            position: relative;
            overflow: hidden;
            transition: width 0.7s cubic-bezier(0.34, 1.56, 0.64, 1), background 0.4s ease;
        }}
        .bar-fill.safe {{ background: linear-gradient(90deg, #4C9A6E, #1F6FB2); }}
        .bar-fill.exceeded {{
            background: linear-gradient(90deg, #B3261E, #DC3B32);
            animation: shake 0.5s ease;
        }}
        .bar-fill::after {{
            content: "";
            position: absolute; top: 0; left: 0; right: 0; bottom: 0;
            background: linear-gradient(90deg, transparent, rgba(255,255,255,0.35), transparent);
            animation: shimmer 2.2s infinite;
        }}
        @keyframes shimmer {{
            0% {{ transform: translateX(-100%); }}
            100% {{ transform: translateX(100%); }}
        }}
        @keyframes shake {{
            0%, 100% {{ transform: translateX(0); }}
            20% {{ transform: translateX(-4px); }}
            40% {{ transform: translateX(4px); }}
            60% {{ transform: translateX(-3px); }}
            80% {{ transform: translateX(3px); }}
        }}
        .macro-track {{ background: {track_bg}; border-radius: 999px; height: 12px; width: 100%; overflow: hidden; }}
        .macro-fill {{ height: 100%; border-radius: 999px; transition: width 0.7s cubic-bezier(0.34,1.56,0.64,1); }}

        /* ---------- meal cards ---------- */
        .meal-card {{
            animation: fadeInUp 0.5s ease both;
            display: flex; align-items: center; gap: 12px;
        }}
        .meal-emoji {{ font-size: 1.7rem; }}
        .meal-name {{ font-weight: 600; font-size: 0.95rem; }}
        .meal-meta {{ font-size: 0.78rem; color: {subtext}; }}
        .meal-time {{ font-size: 0.72rem; color: {subtext}; }}
        @keyframes fadeInUp {{
            from {{ opacity: 0; transform: translateY(10px); }}
            to {{ opacity: 1; transform: translateY(0); }}
        }}

        /* ---------- water tracker ---------- */
        .water-row {{ font-size: 1.4rem; letter-spacing: 4px; }}

        /* bordered containers get a hover lift */
        div[data-testid="stVerticalBlockBorderWrapper"] {{
            transition: transform 0.2s ease, box-shadow 0.2s ease;
            border-radius: 14px !important;
            border-color: {border_color} !important;
        }}
        div[data-testid="stVerticalBlockBorderWrapper"]:hover {{
            transform: translateY(-2px);
            box-shadow: 0 6px 18px rgba(0,0,0,0.12);
        }}

        /* ---------- buttons ---------- */
        div[data-testid="stButton"] button, div[data-testid="stFormSubmitButton"] button {{
            transition: transform 0.15s ease, box-shadow 0.15s ease;
            border-radius: 10px !important;
        }}
        div[data-testid="stButton"] button:hover, div[data-testid="stFormSubmitButton"] button:hover {{
            transform: translateY(-2px) scale(1.01);
            box-shadow: 0 6px 14px rgba(0,0,0,0.12);
        }}
        div[data-testid="stButton"] button:active, div[data-testid="stFormSubmitButton"] button:active {{
            transform: translateY(0) scale(0.98);
        }}

        /* ---------- fitness goal pills ---------- */
        div[data-testid="stRadio"] label {{ transition: transform 0.15s ease; }}
        div[data-testid="stRadio"] label:hover {{ transform: translateY(-1px); }}

        /* ---------- alerts ---------- */
        div[data-testid="stAlert"] {{
            animation: fadeInUp 0.4s ease both;
            border-radius: 12px !important;
        }}

        /* ---------- number/select inputs ---------- */
        div[data-testid="stNumberInput"] input, div[data-testid="stSelectbox"] div[data-baseweb="select"] {{
            transition: box-shadow 0.2s ease;
            border-radius: 10px !important;
        }}
        div[data-testid="stNumberInput"] input:focus {{
            box-shadow: 0 0 0 3px rgba(31,111,178,0.25);
        }}

        /* ---------- uploader ---------- */
        div[data-testid="stFileUploaderDropzone"] {{
            border-radius: 14px !important;
        }}

        section[data-testid="stSidebar"] {{ background: {card_bg}; }}
        </style>
        """,
        unsafe_allow_html=True,
    )


# ------------------------------------------------------------------
# 5. UI
# ------------------------------------------------------------------
def render_hero():
    tip = st.session_state.daily_tip
    st.markdown(
        f"""
        <div class="hero-banner">
            <h1>🔥 Calorie Tracker & Macro Dashboard</h1>
            <p>Upload a meal photo, log foods, and track your macros in real time.</p>
            <div class="hero-tip">💡 {escape_for_html(tip)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_sidebar():
    with st.sidebar:
        st.markdown("### ⚙️ Settings")

        theme_label = "🌙 Switch to Dark" if st.session_state.theme == "light" else "☀️ Switch to Light"
        if st.button(theme_label, use_container_width=True):
            st.session_state.theme = "dark" if st.session_state.theme == "light" else "light"
            st.rerun()

        st.divider()
        st.markdown("### 🎯 Fitness Goal")
        selected = st.radio(
            "Choose your goal",
            options=GOAL_ORDER,
            index=GOAL_ORDER.index(st.session_state.goal),
            label_visibility="collapsed",
            key="goal_radio",
        )
        st.session_state.goal = selected

        if selected == "Custom":
            with st.form("custom_goal_form"):
                st.caption("Set your own daily targets")
                c_cal = st.number_input("Calories (kcal)", min_value=500, max_value=6000,
                                         value=int(st.session_state.custom_goal_targets["calories"]), step=50)
                c_protein = st.number_input("Protein (g)", min_value=0, max_value=500,
                                             value=int(st.session_state.custom_goal_targets["protein"]), step=5)
                c_carbs = st.number_input("Carbs (g)", min_value=0, max_value=800,
                                           value=int(st.session_state.custom_goal_targets["carbs"]), step=5)
                c_fat = st.number_input("Fat (g)", min_value=0, max_value=300,
                                         value=int(st.session_state.custom_goal_targets["fat"]), step=5)
                if st.form_submit_button("💾 Save Targets", use_container_width=True):
                    st.session_state.custom_goal_targets = {
                        "calories": c_cal, "protein": c_protein, "carbs": c_carbs, "fat": c_fat
                    }
                    st.success("Custom targets saved.")

        st.divider()
        st.markdown("### 💧 Water Intake")
        glasses = st.session_state.water_glasses
        target_glasses = 8
        filled = min(glasses, target_glasses)
        st.markdown(
            f'<div class="water-row">{"💧" * filled}{"⬜" * max(0, target_glasses - filled)}</div>',
            unsafe_allow_html=True,
        )
        wc1, wc2, wc3 = st.columns(3)
        with wc1:
            if st.button("➕", key="water_add", use_container_width=True):
                st.session_state.water_glasses = min(glasses + 1, 20)
                st.rerun()
        with wc2:
            if st.button("➖", key="water_sub", use_container_width=True):
                st.session_state.water_glasses = max(glasses - 1, 0)
                st.rerun()
        with wc3:
            st.caption(f"{glasses}/{target_glasses} glasses")

        st.divider()
        st.markdown("### 🧪 Add a Custom Food")
        with st.form("custom_food_form", clear_on_submit=True):
            cf_name = st.text_input("Food name")
            cf1, cf2 = st.columns(2)
            with cf1:
                cf_cal = st.number_input("Calories / 100g", min_value=0.0, step=1.0)
                cf_carbs = st.number_input("Carbs (g) / 100g", min_value=0.0, step=0.5)
            with cf2:
                cf_protein = st.number_input("Protein (g) / 100g", min_value=0.0, step=0.5)
                cf_fat = st.number_input("Fat (g) / 100g", min_value=0.0, step=0.5)
            if st.form_submit_button("➕ Add Food to My List", use_container_width=True):
                is_valid, err = validate_custom_food(cf_name, cf_cal, cf_protein, cf_carbs, cf_fat, get_all_foods())
                if not is_valid:
                    st.error(err)
                else:
                    st.session_state.custom_foods[cf_name.strip()] = {
                        "cal": cf_cal, "protein": cf_protein, "carbs": cf_carbs, "fat": cf_fat
                    }
                    st.success(f"Added '{cf_name.strip()}' to your food list.")

        if st.session_state.custom_foods:
            st.caption(f"You've added {len(st.session_state.custom_foods)} custom food(s).")

        st.divider()
        st.markdown("### 📤 Data")
        if st.session_state.meals:
            df = pd.DataFrame(st.session_state.meals)[["time", "name", "grams", "cal", "protein", "carbs", "fat"]]
            csv = df.to_csv(index=False).encode("utf-8")
            st.download_button("⬇️ Export Log as CSV", data=csv, file_name="calorie_log.csv",
                                mime="text/csv", use_container_width=True)
        else:
            st.caption("Log a meal to enable export.")

        if st.button("🔄 Reset Today", use_container_width=True):
            st.session_state.meals = []
            st.session_state.water_glasses = 0
            st.session_state.show_exceeded_modal = False
            st.rerun()


def _trigger_scan(image_bytes_key):
    result = get_random_scan_result()
    st.session_state["log_food_name"] = result["food"]
    st.session_state["log_grams"] = result["grams"]
    st.session_state["scan_message"] = f"AI detected **{result['food']}** (~{result['grams']}g). Review below and add to log."


def render_scan_panel():
    st.subheader("📷 Scan a Meal Photo")
    uploaded_file = st.file_uploader(
        "Upload a photo of your food",
        type=["png", "jpg", "jpeg", "webp"],
        help="The AI scan below simulates food recognition on your uploaded photo.",
    )

    if uploaded_file is not None:
        img_col, btn_col = st.columns([2, 1])
        with img_col:
            st.image(uploaded_file, caption="Your upload", use_container_width=True)
        with btn_col:
            st.write("")
            st.write("")
            analyze = st.button("🔍 Analyze with AI", use_container_width=True)
            if analyze:
                with st.spinner("Analyzing image..."):
                    time.sleep(1.1)
                _trigger_scan(uploaded_file.name)
                st.rerun()

    if st.session_state.get("scan_message"):
        st.info(st.session_state["scan_message"])


def render_logging_panel():
    st.subheader("🍽️ Log Food")
    all_foods = get_all_foods()

    with st.form("log_food_form", clear_on_submit=False):
        col1, col2 = st.columns([2, 1])
        with col1:
            food_name = st.selectbox(
                "Food",
                options=list(all_foods.keys()),
                index=None,
                placeholder="Select a food item (built-in or custom)",
                key="log_food_name",
            )
        with col2:
            grams_raw = st.number_input(
                "Portion (grams)",
                min_value=0,
                max_value=MAX_GRAMS,
                step=10,
                key="log_grams",
            )

        submitted = st.form_submit_button("➕ Add to Log", use_container_width=True)

        if submitted:
            if not food_name:
                st.error("Please select a food item.")
                return

            is_valid, err, clean_grams = validate_grams_input(grams_raw)
            if not is_valid:
                st.error(err)
                return

            target = get_goal_targets(st.session_state.goal)
            totals_before = compute_totals(st.session_state.meals)

            entry = make_meal_entry(food_name, clean_grams, all_foods)
            st.session_state.meals.append(entry)

            totals_after = compute_totals(st.session_state.meals)
            if should_trigger_exceeded_modal(totals_before, totals_after, target["calories"]):
                st.session_state.show_exceeded_modal = True

            st.success(f"Added {food_name} ({clean_grams:g}g) — {entry['cal']} kcal")
            st.session_state["log_food_name"] = None
            st.session_state["log_grams"] = 0
            st.session_state["scan_message"] = None


def render_budget_bar(totals: dict, target: dict):
    st.subheader("📊 Daily Calorie Budget")
    current = totals["cal"]
    target_cal = target["calories"]
    pct = compute_budget_pct(current, target_cal)
    exceeded = is_budget_exceeded(current, target_cal)
    state = get_budget_bar_state(exceeded)
    remaining = target_cal - current

    st.markdown(
        f"""
        <div class="bar-track">
            <div class="{state['css_class']}" style="width:{pct}%;"></div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if exceeded:
        st.markdown(f"**{round(current)} / {target_cal} kcal** — :red[⚠️ {abs(round(remaining))} kcal over budget]")
    else:
        st.markdown(f"**{round(current)} / {target_cal} kcal** — :green[{round(remaining)} kcal remaining]")


def render_macro_meters(totals: dict, target: dict):
    st.subheader("🧬 Macronutrient Breakdown")
    macros = [
        ("Protein", totals["protein"], target["protein"], "#B2551F"),
        ("Carbs", totals["carbs"], target["carbs"], "#1F6FB2"),
        ("Fats", totals["fat"], target["fat"], "#8B5CF6"),
    ]
    cols = st.columns(3)
    for col, (name, current, target_val, color) in zip(cols, macros):
        pct = compute_macro_pct(current, target_val)
        with col:
            st.caption(f"{name}: {round(current, 1)}g / {target_val}g")
            st.markdown(
                f"""
                <div class="macro-track">
                    <div class="macro-fill" style="width:{pct}%; background:{color};"></div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    # Donut chart of macro grams (only if something has been logged)
    total_macro_g = totals["protein"] + totals["carbs"] + totals["fat"]
    if total_macro_g > 0:
        chart_df = pd.DataFrame({
            "Macro": ["Protein", "Carbs", "Fat"],
            "Grams": [totals["protein"], totals["carbs"], totals["fat"]],
        })
        donut = (
            alt.Chart(chart_df)
            .mark_arc(innerRadius=55, outerRadius=95)
            .encode(
                theta=alt.Theta("Grams:Q"),
                color=alt.Color(
                    "Macro:N",
                    scale=alt.Scale(domain=["Protein", "Carbs", "Fat"],
                                     range=["#B2551F", "#1F6FB2", "#8B5CF6"]),
                    legend=alt.Legend(orient="bottom", title=None),
                ),
                tooltip=["Macro:N", "Grams:Q"],
            )
            .properties(height=240)
        )
        st.altair_chart(donut, use_container_width=True)


@st.dialog("Daily Budget Exceeded!")
def exceeded_modal(over_by: int, goal_label: str, target_cal: int):
    st.markdown("### ⚠️ Daily Budget Exceeded!")
    st.write(f"You've gone **{over_by} kcal** over your **{goal_label}** target of **{target_cal} kcal**.")
    if st.button("Got it", use_container_width=True):
        st.session_state.show_exceeded_modal = False
        st.rerun()


def render_history():
    st.subheader(f"📜 Today's Log ({len(st.session_state.meals)} items)")
    if not st.session_state.meals:
        st.info("No meals logged yet. Upload a photo or add an item above.")
        return

    for idx, meal in enumerate(st.session_state.meals):
        with st.container(border=True):
            c1, c2, c3 = st.columns([5, 1, 1])
            with c1:
                safe_name = escape_for_html(meal["name"])
                emoji = FOOD_EMOJI.get(meal["name"], DEFAULT_CUSTOM_EMOJI)
                delay = min(idx * 0.06, 0.6)
                st.markdown(
                    f"""
                    <div class="meal-card" style="animation-delay:{delay}s;">
                        <span class="meal-emoji">{emoji}</span>
                        <div>
                            <div class="meal-name">{safe_name} — {meal['grams']:g}g</div>
                            <div class="meal-meta">{meal['cal']} kcal · P{meal['protein']}g · C{meal['carbs']}g · F{meal['fat']}g</div>
                            <div class="meal-time">🕐 {meal.get('time', '')}</div>
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            with c2:
                with st.popover("✏️", use_container_width=True):
                    new_grams = st.number_input(
                        "New portion (g)", min_value=1, max_value=MAX_GRAMS,
                        value=int(meal["grams"]), step=10, key=f"edit_grams_{meal['id']}"
                    )
                    if st.button("Update", key=f"update_{meal['id']}", use_container_width=True):
                        all_foods = get_all_foods()
                        nutrients = scale_nutrients(meal["name"], new_grams, all_foods)
                        for m in st.session_state.meals:
                            if m["id"] == meal["id"]:
                                m["grams"] = new_grams
                                m.update(nutrients)
                        st.rerun()
            with c3:
                if st.button("🗑️", key=f"del_{meal['id']}", help="Delete this item", use_container_width=True):
                    st.session_state.meals = [m for m in st.session_state.meals if m["id"] != meal["id"]]
                    st.rerun()


def main():
    st.set_page_config(page_title="Calorie Tracker & Macro Dashboard", layout="centered", page_icon="🔥")
    init_state()
    inject_custom_css()
    render_sidebar()
    render_hero()

    target = get_goal_targets(st.session_state.goal)
    totals = compute_totals(st.session_state.meals)

    render_budget_bar(totals, target)
    render_macro_meters(totals, target)
    st.divider()

    render_scan_panel()
    st.divider()
    render_logging_panel()
    st.divider()

    render_history()

    if st.session_state.show_exceeded_modal:
        exceeded_modal(
            over_by=abs(round(totals["cal"] - target["calories"])),
            goal_label=st.session_state.goal,
            target_cal=target["calories"],
        )


if __name__ == "__main__":
    main()