"""Calorie Tracker for Pakistani meals.

Built with Streamlit (UI) + Groq free model (meal ideas).
Data is saved in a small JSON file per user in the data/ folder.
"""
import json
import os
import re
import uuid
from datetime import date, datetime, timedelta, timezone

import pandas as pd
import streamlit as st
from groq import Groq

st.set_page_config(page_title="Calorie Tracker", page_icon="🥗", layout="centered")

# ---------------------------------------------------------------- settings
GROQ_MODEL = "llama-3.1-8b-instant"  # free Groq model; see console.groq.com/docs/models
DATA_DIR = "data"
MEALS = ["Breakfast", "Lunch", "Dinner", "Snacks"]
MIN_KCAL = {"Male": 1500, "Female": 1200}  # never suggest below this
ACTIVITY = {
    "Sedentary (desk job, little exercise)": 1.2,
    "Lightly active (exercise 1-3 days/week)": 1.375,
    "Moderately active (exercise 3-5 days/week)": 1.55,
    "Very active (hard exercise 6-7 days/week)": 1.725,
}
GOALS = {
    "Maintain weight": 0,
    "Gradual loss (about 0.5 kg/week)": -500,
    "Gradual gain (about 0.25 kg/week)": 300,
}

# name, portion, grams, kcal, protein g, carbs g, fat g  (all per ONE portion)
# Values are typical averages; real dishes vary with recipe and oil used.
FOOD_LIST = [
    # Breads
    ("Roti (plain, medium)", "1 roti", 40, 110, 3.5, 22, 1.0),
    ("Roti with ghee", "1 roti", 45, 150, 3.5, 22, 5.5),
    ("Paratha (plain)", "1 paratha", 80, 260, 5, 34, 11),
    ("Aloo paratha", "1 paratha", 120, 300, 6, 42, 12),
    ("Naan", "1 piece", 90, 260, 8, 45, 5),
    ("Puri", "1 puri", 35, 120, 2, 14, 6),
    ("Bread slice (white)", "1 slice", 30, 80, 2.5, 15, 1),
    # Rice dishes
    ("Chawal (plain boiled rice)", "1 cup cooked", 160, 205, 4.3, 44.5, 0.4),
    ("Chicken biryani", "1 plate", 300, 500, 22, 60, 18),
    ("Chicken pulao", "1 plate", 250, 400, 16, 52, 14),
    ("Vegetable pulao", "1 plate", 250, 350, 7, 55, 11),
    ("Khichdi", "1 bowl", 250, 300, 10, 48, 7),
    # Daal and beans
    ("Daal chana", "1 bowl (katori)", 150, 200, 10, 25, 7),
    ("Daal masoor", "1 bowl (katori)", 150, 160, 9, 20, 5),
    ("Daal mash", "1 bowl (katori)", 150, 190, 10, 22, 7),
    ("Daal moong", "1 bowl (katori)", 150, 150, 9, 19, 4),
    ("Chana masala (chole)", "1 bowl (katori)", 150, 230, 10, 28, 9),
    ("Rajma (red beans)", "1 bowl (katori)", 150, 200, 10, 27, 6),
    # Curries and vegetables
    ("Chicken salan", "1 bowl (2 pieces)", 200, 300, 24, 6, 20),
    ("Chicken karahi", "1 serving", 200, 320, 26, 6, 22),
    ("Beef salan", "1 bowl", 200, 380, 25, 6, 28),
    ("Aloo gosht", "1 bowl", 220, 340, 18, 15, 22),
    ("Bhindi (okra) sabzi", "1 bowl (katori)", 150, 130, 3, 10, 9),
    ("Aloo sabzi", "1 bowl (katori)", 150, 170, 3, 22, 8),
    ("Saag", "1 bowl (katori)", 150, 200, 6, 10, 15),
    ("Mixed vegetable curry", "1 bowl (katori)", 150, 140, 3, 14, 8),
    ("Nihari", "1 bowl", 250, 450, 28, 8, 34),
    ("Haleem", "1 bowl", 250, 330, 20, 30, 14),
    # Eggs and kababs
    ("Omelette (2 eggs)", "1 omelette", 120, 220, 13, 2, 17),
    ("Fried egg", "1 egg", 46, 90, 6, 0.5, 7),
    ("Boiled egg", "1 egg", 50, 75, 6.5, 0.5, 5),
    ("Seekh kabab", "1 piece", 60, 130, 10, 2, 9),
    ("Shami kabab", "1 piece", 50, 110, 7, 6, 6),
    ("Chicken tikka", "1 serving (2 pieces)", 150, 240, 30, 3, 12),
    # Dairy and drinks
    ("Dahi (yogurt)", "1 bowl", 150, 95, 5, 7, 5),
    ("Raita", "1 small bowl", 100, 60, 3, 5, 3),
    ("Lassi (sweet)", "1 glass", 250, 190, 6, 28, 6),
    ("Lassi (salty)", "1 glass", 250, 115, 6, 9, 6),
    ("Doodh (whole milk)", "1 glass", 250, 160, 8, 12, 9),
    ("Chai (milk tea, 1 tsp sugar)", "1 cup", 150, 70, 2, 9, 3),
    ("Chai (milk tea, no sugar)", "1 cup", 150, 40, 2, 3, 2.5),
    ("Rooh Afza sharbat", "1 glass", 250, 130, 0, 32, 0),
    ("Sugar", "1 teaspoon", 4, 16, 0, 4, 0),
    # Snacks and fruit
    ("Samosa (aloo)", "1 piece", 80, 250, 4, 26, 15),
    ("Pakora (mixed)", "4 pieces", 80, 230, 5, 20, 14),
    ("Chana chaat", "1 plate", 150, 210, 9, 30, 6),
    ("Tea biscuits", "2 biscuits", 20, 90, 1.5, 14, 3.5),
    ("Banana", "1 medium", 118, 105, 1.3, 27, 0.4),
    ("Apple", "1 medium", 180, 95, 0.5, 25, 0.3),
    ("Mango", "1 medium", 200, 130, 1, 33, 0.5),
    ("Dates (khajoor)", "3 dates", 24, 70, 0.6, 18, 0.1),
    ("Almonds (badaam)", "10 almonds", 12, 70, 2.5, 2.6, 6),
    # Sweets
    ("Suji halwa", "1 small bowl", 100, 300, 3, 40, 14),
    ("Kheer", "1 bowl", 150, 230, 6, 35, 7),
    ("Gulab jamun", "1 piece", 40, 150, 2, 22, 6),
]
BUILTIN_FOODS = {
    n: {"portion": p, "grams": g, "kcal": k, "protein": pr, "carbs": c, "fat": f}
    for n, p, g, k, pr, c, f in FOOD_LIST
}

# ------------------------------------------------------------------ style
st.markdown(
    """
<style>
/* Large, easy-to-tap buttons that look fine in light and dark mode */
.stButton > button, .stDownloadButton > button, .stFormSubmitButton > button {
    width: 100%; min-height: 3rem; font-size: 1.05rem; font-weight: 600;
    border-radius: 12px;
}
[data-testid^="stBaseButton-primary"], button[kind^="primary"] {
    background-color: #2E9E6B !important; border-color: #2E9E6B !important;
    color: #ffffff !important;
}
[data-testid^="stBaseButton-primary"]:hover, button[kind^="primary"]:hover {
    background-color: #25825A !important; border-color: #25825A !important;
}
[data-testid="stMetricValue"] { font-size: 2rem; }
button[data-baseweb="tab"] { font-size: 1.05rem; }
</style>
""",
    unsafe_allow_html=True,
)


# --------------------------------------------------------- saving / loading
def today() -> date:
    """Today's date in Pakistan time (UTC+5), because servers use UTC."""
    return datetime.now(timezone(timedelta(hours=5))).date()


def user_file(name: str) -> str:
    safe = re.sub(r"[^a-z0-9_-]", "", name.strip().lower()) or "guest"
    return os.path.join(DATA_DIR, safe + ".json")


def load_data(name: str) -> dict:
    try:
        with open(user_file(name), encoding="utf-8") as f:
            data = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        data = {}
    for key in ("profile", "custom_foods", "log"):
        data.setdefault(key, {})
    return data


def save_data() -> None:
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(user_file(st.session_state.user), "w", encoding="utf-8") as f:
        json.dump(st.session_state.data, f, indent=2)


def flash(message: str) -> None:
    """Show a small message after the page reloads."""
    st.session_state.flash = message


# ------------------------------------------------------------- calculations
def calculate_target(p: dict):
    """Return None (no profile), {"blocked": text}, or {"target": kcal, "steps": [...]}."""
    if not p:
        return None
    if p["age"] < 18:
        return {"blocked": "Calorie targets are only for adults (18+). Growing bodies have "
                           "different needs, so please talk to a registered dietitian or your doctor."}
    if p.get("pregnant_or_breastfeeding"):
        return {"blocked": "Pregnancy and breastfeeding change nutrition needs, so we don't show a "
                           "calorie target here. Please ask your doctor or a registered dietitian "
                           "for a plan made for you."}

    w, h, a, sex = p["weight"], p["height_cm"], p["age"], p["sex"]
    sex_term = 5 if sex == "Male" else -161
    bmr = round(10 * w + 6.25 * h - 5 * a + sex_term)
    factor = ACTIVITY[p["activity"]]
    maintenance = round(bmr * factor)
    change = GOALS[p["goal"]]
    raw = maintenance + change
    minimum = MIN_KCAL[sex]
    target = max(raw, minimum)

    steps = [
        f"**Step 1 - BMR** (Mifflin-St Jeor, calories your body uses at rest)  \n"
        f"BMR = (10 × {w:g} kg) + (6.25 × {h:.0f} cm) − (5 × {a}) {'+ 5' if sex == 'Male' else '− 161'}"
        f" = **{bmr:,} kcal**",
        f"**Step 2 - Activity**  \nMaintenance = BMR × {factor} = **{maintenance:,} kcal**",
        f"**Step 3 - Goal**  \n{p['goal']}: {maintenance:,} {'+' if change >= 0 else '−'} "
        f"{abs(change)} = **{raw:,} kcal**",
    ]
    if raw < minimum:
        steps.append(
            f"**Step 4 - Safety check**  \n{raw:,} kcal is below the safe minimum of {minimum:,} kcal "
            f"for adults, so your target is **{minimum:,} kcal**. If you want to lose weight with "
            f"help, a dietitian can make a safe plan for you."
        )
    else:
        steps.append(f"**Step 4 - Safety check**  \n{raw:,} kcal is above the safe minimum "
                     f"({minimum:,} kcal). ✅")
    return {"target": target, "steps": steps}


def totals(entries: list) -> dict:
    return {k: sum(e[k] * e["servings"] for e in entries) for k in ("kcal", "protein", "carbs", "fat")}


def all_foods() -> dict:
    return {**BUILTIN_FOODS, **st.session_state.data["custom_foods"]}


def index_of(options: list, value, default: int = 0) -> int:
    return options.index(value) if value in options else default


# ------------------------------------------------------------------- Groq AI
def get_api_key():
    try:
        return st.secrets["GROQ_API_KEY"]
    except Exception:
        return os.environ.get("GROQ_API_KEY")


def ask_groq(prompt: str):
    """Return (text, error). Only numbers and food names are sent, never your name."""
    key = get_api_key()
    if not key:
        return None, "The AI key is missing. Add GROQ_API_KEY in your app Secrets."
    system = (
        "You are a kind, encouraging food helper for people eating Pakistani home meals. "
        "Never shame or scold. Never give medical advice or diet-pill advice. Never suggest "
        "skipping meals or eating very little. Use simple language and household portions "
        "(roti, katori, cup). Keep the answer under 200 words."
    )
    try:
        client = Groq(api_key=key)
        reply = client.chat.completions.create(
            model=GROQ_MODEL,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            temperature=0.7,
            max_tokens=500,
        )
        return reply.choices[0].message.content, None
    except Exception as err:  # network, wrong key, rate limit...
        return None, f"AI is not available right now ({type(err).__name__}). Please try again soon."


# ---------------------------------------------------------------------- tabs
def require_target(result) -> bool:
    """Show a friendly message and return False if there is no safe target yet."""
    if result is None:
        st.info("👤 Please fill in and save your **Profile** first.")
        return False
    if "blocked" in result:
        st.warning(result["blocked"])
        return False
    return True


def profile_tab(result):
    p = st.session_state.data["profile"]
    st.subheader("Your profile")

    age = st.number_input("Age (years)", 5, 100, int(p.get("age", 25)))
    sex = st.radio("Sex (used in the formula)", ["Male", "Female"],
                   index=index_of(["Male", "Female"], p.get("sex")), horizontal=True)

    unit = st.radio("Height unit", ["cm", "ft / in"], horizontal=True)
    saved_cm = float(p.get("height_cm", 165.0))
    if unit == "cm":
        height_cm = st.number_input("Height (cm)", 120.0, 220.0, min(max(saved_cm, 120.0), 220.0), step=1.0)
    else:
        total_in = saved_cm / 2.54
        c1, c2 = st.columns(2)
        feet = c1.number_input("Feet", 3, 7, min(max(int(total_in // 12), 3), 7))
        inches = c2.number_input("Inches", 0.0, 11.5, min(round(total_in % 12, 1), 11.5), step=0.5)
        height_cm = (feet * 12 + inches) * 2.54

    weight = st.number_input("Weight (kg)", 30.0, 250.0, min(max(float(p.get("weight", 65.0)), 30.0), 250.0), step=0.5)
    activity = st.selectbox("Activity level", list(ACTIVITY), index=index_of(list(ACTIVITY), p.get("activity")))
    goal = st.selectbox("Goal", list(GOALS), index=index_of(list(GOALS), p.get("goal")))

    pregnant = False
    if sex == "Female":
        pregnant = st.checkbox("I am pregnant or breastfeeding", value=bool(p.get("pregnant_or_breastfeeding")))

    if st.button("Save profile", type="primary"):
        st.session_state.data["profile"] = {
            "age": int(age), "sex": sex, "height_cm": round(height_cm, 1), "weight": weight,
            "activity": activity, "goal": goal, "pregnant_or_breastfeeding": pregnant,
        }
        save_data()
        flash("Profile saved ✅")
        st.rerun()

    if result and "target" in result:
        st.divider()
        st.subheader("How your daily target is calculated")
        for step in result["steps"]:
            st.markdown(step)
        st.success(f"Your daily target: **{result['target']:,} kcal**")
        st.caption("This is a general estimate, not medical advice.")
    elif result:
        st.warning(result["blocked"])


def dashboard_tab(day: date, result):
    if not require_target(result):
        return
    data = st.session_state.data
    entries = data["log"].get(str(day), [])
    t = totals(entries)
    target = result["target"]
    remaining = target - t["kcal"]

    c1, c2, c3 = st.columns(3)
    c1.metric("Target", f"{target:,}")
    c2.metric("Eaten", f"{t['kcal']:,.0f}")
    c3.metric("Remaining", f"{max(remaining, 0):,.0f}")
    st.progress(min(t["kcal"] / target, 1.0))

    if not entries:
        st.info("Nothing logged for this day yet. Add your first meal in the **Log Food** tab.")
    elif remaining >= 0:
        st.success(f"You have {remaining:,.0f} kcal left for today. Nice work logging your food! 🌱")
    else:
        st.info(f"You are {-remaining:,.0f} kcal above today's target. That's okay, one day does "
                f"not decide your progress. Tomorrow is a fresh start. 💚")

    st.subheader("Macros")
    kcal_total = max(t["kcal"], 1)
    m1, m2, m3 = st.columns(3)
    for col, name, key, per_g in ((m1, "Protein", "protein", 4), (m2, "Carbs", "carbs", 4), (m3, "Fat", "fat", 9)):
        col.metric(name, f"{t[key]:.0f} g")
        col.caption(f"{t[key] * per_g / kcal_total * 100:.0f}% of calories")

    st.subheader("Last 7 days")
    days = [day - timedelta(days=i) for i in range(6, -1, -1)]
    daily = [totals(data["log"].get(str(d), []))["kcal"] for d in days]
    st.bar_chart(pd.DataFrame({"Calories": daily}, index=pd.to_datetime(days)))
    logged = [k for k in daily if k > 0]
    if logged:
        st.caption(f"Average on days you logged food: {sum(logged) / len(logged):,.0f} kcal "
                   f"(daily target {target:,} kcal)")


def log_tab(day: date, result):
    if not require_target(result):
        return
    data = st.session_state.data
    foods = all_foods()

    with st.container(border=True):
        st.markdown("#### ➕ Add food")
        meal = st.selectbox("Meal", MEALS)
        name = st.selectbox("Food (type to search)", list(foods),
                            format_func=lambda n: f"{n} - {foods[n]['portion']}")
        servings = st.number_input("How many portions?", 0.25, 20.0, 1.0, step=0.25)
        f = foods[name]
        st.caption(f"{servings:g} × {f['portion']} ({f['grams'] * servings:.0f} g) = "
                   f"{f['kcal'] * servings:.0f} kcal · P {f['protein'] * servings:.1f} g · "
                   f"C {f['carbs'] * servings:.1f} g · F {f['fat'] * servings:.1f} g")
        if st.button("Add to my day", type="primary"):
            data["log"].setdefault(str(day), []).append({
                "id": uuid.uuid4().hex[:8], "meal": meal, "food": name, "portion": f["portion"],
                "servings": float(servings), "kcal": f["kcal"], "protein": f["protein"],
                "carbs": f["carbs"], "fat": f["fat"],
            })
            save_data()
            flash(f"Added {name} ✅")
            st.rerun()

    st.markdown(f"### Food log for {day.strftime('%d %b %Y')}")
    entries = data["log"].get(str(day), [])
    for m in MEALS:
        items = [e for e in entries if e["meal"] == m]
        st.markdown(f"**{m}** · {totals(items)['kcal']:.0f} kcal")
        if not items:
            st.caption("Nothing here yet.")
        for e in items:
            with st.container(border=True):
                st.markdown(f"**{e['food']}** · {e['servings']:g} × {e['portion']} · "
                            f"{e['kcal'] * e['servings']:.0f} kcal")
                a, b, c, d = st.columns([2, 2, 1.3, 1.3])
                new_meal = a.selectbox("Meal", MEALS, index=MEALS.index(e["meal"]),
                                       key=f"meal_{e['id']}", label_visibility="collapsed")
                new_srv = b.number_input("Portions", 0.25, 20.0, float(e["servings"]), step=0.25,
                                         key=f"srv_{e['id']}", label_visibility="collapsed")
                if c.button("Save", key=f"save_{e['id']}"):
                    e["meal"], e["servings"] = new_meal, float(new_srv)
                    save_data()
                    flash("Updated ✅")
                    st.rerun()
                if d.button("Delete", key=f"del_{e['id']}"):
                    data["log"][str(day)] = [x for x in entries if x["id"] != e["id"]]
                    save_data()
                    flash("Removed")
                    st.rerun()


def my_foods_tab(result):
    if not require_target(result):
        return
    custom = st.session_state.data["custom_foods"]
    st.subheader("Add your own food")
    st.caption("Enter the numbers for ONE portion (check the food packet or your recipe).")

    with st.form("custom_food", clear_on_submit=True):
        name = st.text_input("Food name")
        portion = st.text_input("Portion (for example: 1 bowl, 1 piece)")
        grams = st.number_input("Grams per portion", 1.0, 2000.0, 100.0)
        kcal = st.number_input("Calories per portion", 0.0, 3000.0, 100.0)
        c1, c2, c3 = st.columns(3)
        protein = c1.number_input("Protein (g)", 0.0, 300.0, 0.0)
        carbs = c2.number_input("Carbs (g)", 0.0, 500.0, 0.0)
        fat = c3.number_input("Fat (g)", 0.0, 300.0, 0.0)
        submitted = st.form_submit_button("Save food", type="primary")

    if submitted:
        name = name.strip()
        if not name or not portion.strip():
            st.error("Please enter a food name and a portion.")
        elif name in all_foods():
            st.error("A food with this name already exists. Please use a different name.")
        else:
            custom[name] = {"portion": portion.strip(), "grams": grams, "kcal": kcal,
                            "protein": protein, "carbs": carbs, "fat": fat}
            save_data()
            expected = 4 * protein + 4 * carbs + 9 * fat
            if kcal > 0 and abs(expected - kcal) > 0.25 * kcal:
                flash(f"Saved {name}. Tip: the macros add up to about {expected:.0f} kcal, "
                      f"please double-check your numbers.")
            else:
                flash(f"Saved {name} ✅")
            st.rerun()

    st.subheader("Your foods")
    if not custom:
        st.caption("You have not added any foods yet.")
    for n, f in list(custom.items()):
        with st.container(border=True):
            st.markdown(f"**{n}** · {f['portion']} · {f['kcal']:.0f} kcal · "
                        f"P {f['protein']:.0f} g · C {f['carbs']:.0f} g · F {f['fat']:.0f} g")
            if st.button("Delete", key=f"delfood_{n}"):
                del custom[n]
                save_data()
                flash("Food removed (your past logs stay unchanged)")
                st.rerun()


def ideas_tab(day: date, result):
    if not require_target(result):
        return
    entries = st.session_state.data["log"].get(str(day), [])
    t = totals(entries)
    remaining = result["target"] - t["kcal"]

    st.subheader("✨ Meal ideas")
    st.caption("Ideas written by a free AI model (Groq). The calories in your tracker always come "
               "from the food list, never from the AI.")
    meal = st.selectbox("Ideas for", MEALS, key="ideas_meal")
    note = st.text_input("Any preference? (optional, e.g. vegetarian, no dairy)")

    if st.button("Get ideas", type="primary"):
        eaten = ", ".join(f"{e['food']} x{e['servings']:g}" for e in entries) or "nothing yet"
        prompt = (
            f"Give me 3 simple {meal.lower()} ideas.\n"
            f"Calories left today: {remaining:.0f} kcal (a negative number means I already reached "
            f"my target, so suggest something very light or just a warm drink, gently).\n"
            f"Eaten so far: {t['kcal']:.0f} kcal, protein {t['protein']:.0f} g, carbs {t['carbs']:.0f} g, "
            f"fat {t['fat']:.0f} g.\nFoods eaten today: {eaten}.\n"
            f"Preferences: {note.strip() or 'none'}.\n"
            f"Prefer foods from this list: {', '.join(all_foods())}.\n"
            f"For each idea give the portion and approximate calories."
        )
        with st.spinner("Thinking..."):
            text, error = ask_groq(prompt)
        if error:
            st.warning(error)
        else:
            st.markdown(text)


# ---------------------------------------------------------------------- main
st.title("🥗 Calorie Tracker")

user = st.sidebar.text_input("Your name (keeps your data separate)", value="guest")
if st.session_state.get("user") != user:
    st.session_state.user = user
    st.session_state.data = load_data(user)
day = st.sidebar.date_input("Date", today(), max_value=today())

with st.sidebar.expander("💾 Backup"):
    st.download_button("Download my data", json.dumps(st.session_state.data, indent=2),
                       file_name=f"calorie-data-{user}.json", mime="application/json")
    upload = st.file_uploader("Restore from a backup file", type="json")
    if upload and st.button("Restore now"):
        try:
            restored = json.load(upload)
            assert isinstance(restored, dict)
            for key in ("profile", "custom_foods", "log"):
                restored.setdefault(key, {})
            st.session_state.data = restored
            save_data()
            flash("Backup restored ✅")
            st.rerun()
        except Exception:
            st.error("This file is not a valid backup.")

if "flash" in st.session_state:
    st.toast(st.session_state.pop("flash"))

result = calculate_target(st.session_state.data["profile"])
tab_dash, tab_log, tab_ideas, tab_foods, tab_profile = st.tabs(
    ["📊 Dashboard", "🍽️ Log Food", "✨ Ideas", "➕ My Foods", "👤 Profile"]
)
with tab_dash:
    dashboard_tab(day, result)
with tab_log:
    log_tab(day, result)
with tab_ideas:
    ideas_tab(day, result)
with tab_foods:
    my_foods_tab(result)
with tab_profile:
    profile_tab(result)
