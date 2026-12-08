"""
Personal Finance Advisor - Streamlit App
Run locally:  streamlit run app.py
"""

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

# ----------------------------------------------------------------------------
# Page config
# ----------------------------------------------------------------------------
st.set_page_config(
    page_title="Personal Finance Advisor",
    page_icon="💰",
    layout="wide",
)

# ----------------------------------------------------------------------------
# Helper functions
# ----------------------------------------------------------------------------


def money(x: float, symbol: str) -> str:
    """Format a number as currency with thousands separators."""
    return f"{symbol}{x:,.0f}"


def future_value(pv: float, pmt: float, annual_rate: float, years: int) -> float:
    """Future value with monthly compounding and monthly contributions."""
    r = annual_rate / 12
    n = years * 12
    if r == 0:
        return pv + pmt * n
    return pv * (1 + r) ** n + pmt * (((1 + r) ** n - 1) / r)


def growth_series(pv: float, pmt: float, annual_rate: float, years: int) -> pd.DataFrame:
    """Year-by-year balance vs. total amount invested."""
    rows = []
    for y in range(years + 1):
        rows.append(
            {
                "Year": y,
                "Invested": pv + pmt * 12 * y,
                "Value": future_value(pv, pmt, annual_rate, y),
            }
        )
    return pd.DataFrame(rows)


def health_score(income, expenses, savings, debt_emi, emergency_fund):
    """Return (score 0-100, breakdown dict)."""
    if income <= 0:
        return 0, {}

    savings_rate = savings / income
    expense_ratio = expenses / income
    dti = debt_emi / income
    ef_months = emergency_fund / expenses if expenses > 0 else 0

    # Each component scored 0-25
    s_savings = min(savings_rate / 0.20, 1) * 25          # target 20%+
    s_expense = max(min((0.80 - expense_ratio) / 0.30, 1), 0) * 25  # <=50% great, >=80% poor
    s_debt = max(min((0.40 - dti) / 0.40, 1), 0) * 25     # 0% great, 40%+ poor
    s_ef = min(ef_months / 6, 1) * 25                     # target 6 months

    breakdown = {
        "Savings rate": (s_savings, f"{savings_rate:.0%} of income (target 20%+)"),
        "Spending level": (s_expense, f"{expense_ratio:.0%} of income (target < 70%)"),
        "Debt burden": (s_debt, f"{dti:.0%} of income goes to EMIs (target < 20%)"),
        "Emergency fund": (s_ef, f"{ef_months:.1f} months covered (target 6)"),
    }
    return round(sum(v[0] for v in breakdown.values())), breakdown


def simulate_payoff(debts: pd.DataFrame, extra: float, strategy: str):
    """Simulate debt payoff. Returns (months, total_interest, history_df, finished)."""
    d = debts.dropna().copy()
    d = d[d["Balance"] > 0]
    if d.empty:
        return 0, 0.0, pd.DataFrame({"Month": [0], "Total balance": [0]}), True

    balances = d["Balance"].astype(float).tolist()
    rates = (d["Interest rate (%)"].astype(float) / 100 / 12).tolist()
    mins = d["Min payment"].astype(float).tolist()
    n = len(balances)

    if strategy == "Avalanche (highest interest first)":
        order = sorted(range(n), key=lambda i: -rates[i])
    else:  # Snowball
        order = sorted(range(n), key=lambda i: balances[i])

    total_budget = sum(mins) + extra
    total_interest = 0.0
    history = [{"Month": 0, "Total balance": sum(balances)}]
    month = 0

    while sum(balances) > 0.01 and month < 600:
        month += 1
        # accrue interest
        for i in range(n):
            interest = balances[i] * rates[i]
            balances[i] += interest
            total_interest += interest
        budget = total_budget
        # minimum payments first
        for i in range(n):
            pay = min(mins[i], balances[i])
            balances[i] -= pay
            budget -= pay
        # extra money to priority debt
        for i in order:
            if budget <= 0:
                break
            pay = min(budget, balances[i])
            balances[i] -= pay
            budget -= pay
        history.append({"Month": month, "Total balance": sum(balances)})

    finished = sum(balances) <= 0.01
    return month, total_interest, pd.DataFrame(history), finished


def risk_allocation(age: int, risk: str, years_to_goal: int | None = None):
    """Simple age + risk based asset allocation (percentages)."""
    equity = 110 - age
    equity += {"Conservative": -20, "Moderate": 0, "Aggressive": 15}[risk]
    if years_to_goal is not None and years_to_goal < 3:
        equity = min(equity, 25)
    equity = max(20, min(90, equity))
    rest = 100 - equity
    debt = round(rest * 0.60)
    gold = round(rest * 0.25)
    cash = rest - debt - gold
    return {"Equity / Stocks": equity, "Debt / Bonds": debt, "Gold": gold, "Cash / Liquid": cash}


# ----------------------------------------------------------------------------
# Sidebar - user profile
# ----------------------------------------------------------------------------
st.sidebar.title("👤 Your Profile")

currency = st.sidebar.selectbox("Currency", ["₹", "$", "€", "£"], index=0)

name = st.sidebar.text_input("Name (optional)", "")
age = st.sidebar.number_input("Age", 18, 80, 28)
income = st.sidebar.number_input(f"Monthly income ({currency})", 0, 100_000_000, 60_000, step=1000)
risk = st.sidebar.select_slider(
    "Risk appetite", options=["Conservative", "Moderate", "Aggressive"], value="Moderate"
)
emergency_fund = st.sidebar.number_input(
    f"Current emergency fund ({currency})", 0, 100_000_000, 100_000, step=5000
)
debt_emi = st.sidebar.number_input(
    f"Total monthly debt EMIs ({currency})", 0, 100_000_000, 0, step=500
)

st.sidebar.markdown("---")
st.sidebar.caption(
    "⚠️ This app gives general educational guidance only. It is not licensed "
    "financial advice. Please consult a certified advisor for important decisions."
)

# ----------------------------------------------------------------------------
# Header
# ----------------------------------------------------------------------------
st.title("💰 Personal Finance Advisor")
st.write(
    f"Welcome{', ' + name if name else ''}! Plan your budget, track goals, "
    "beat your debt and grow your wealth."
)

if income <= 0:
    st.warning("Enter your monthly income in the sidebar to get started.")
    st.stop()

# ----------------------------------------------------------------------------
# Session state defaults
# ----------------------------------------------------------------------------
if "expenses_df" not in st.session_state:
    st.session_state.expenses_df = pd.DataFrame(
        {
            "Category": ["Rent / Housing", "Food & Groceries", "Transport", "Utilities & Bills",
                         "Entertainment", "Shopping", "Health", "Other"],
            "Amount": [15000, 8000, 3000, 3500, 2500, 3000, 1500, 1500],
        }
    )
if "debts_df" not in st.session_state:
    st.session_state.debts_df = pd.DataFrame(
        {
            "Debt": ["Credit card", "Personal loan"],
            "Balance": [50000.0, 150000.0],
            "Interest rate (%)": [36.0, 14.0],
            "Min payment": [2500.0, 5000.0],
        }
    )

tab_dash, tab_budget, tab_goal, tab_debt, tab_invest, tab_retire = st.tabs(
    ["📊 Dashboard", "🧾 Budget", "🎯 Goals", "💳 Debt Payoff", "📈 Investments", "🏖️ Retirement"]
)

# ----------------------------------------------------------------------------
# TAB: Budget
# ----------------------------------------------------------------------------
with tab_budget:
    st.subheader("Monthly expenses")
    st.caption("Edit the table, add rows with the + icon, or delete rows.")

    edited = st.data_editor(
        st.session_state.expenses_df,
        num_rows="dynamic",
        width="stretch",
        column_config={
            "Amount": st.column_config.NumberColumn(f"Amount ({currency})", min_value=0, step=100),
        },
        key="expense_editor",
    )
    edited = edited.dropna(subset=["Category"]).fillna({"Amount": 0})
    st.session_state.expenses_df = edited

    total_expenses = float(edited["Amount"].sum())
    savings = income - total_expenses - debt_emi

    c1, c2, c3 = st.columns(3)
    c1.metric("Income", money(income, currency))
    c2.metric("Expenses + EMIs", money(total_expenses + debt_emi, currency))
    c3.metric(
        "Left to save",
        money(savings, currency),
        delta=f"{savings / income:.0%} of income",
        delta_color="normal" if savings >= 0 else "inverse",
    )

    if total_expenses > 0:
        fig = px.pie(edited, names="Category", values="Amount", hole=0.45,
                     title="Where your money goes")
        st.plotly_chart(fig, width="stretch")

    # 50/30/20 comparison
    st.subheader("50 / 30 / 20 rule check")
    needs_keywords = ["rent", "housing", "food", "grocer", "transport", "utilit", "bill",
                      "health", "insurance", "emi", "loan"]
    needs = float(
        edited[edited["Category"].str.lower().str.contains("|".join(needs_keywords), na=False)]["Amount"].sum()
    ) + debt_emi
    wants = max(total_expenses + debt_emi - needs, 0)
    save = max(savings, 0)

    rule_df = pd.DataFrame(
        {
            "Bucket": ["Needs", "Wants", "Savings"],
            "Your %": [needs / income * 100, wants / income * 100, save / income * 100],
            "Recommended %": [50, 30, 20],
        }
    )
    fig2 = go.Figure()
    fig2.add_bar(x=rule_df["Bucket"], y=rule_df["Your %"], name="You")
    fig2.add_bar(x=rule_df["Bucket"], y=rule_df["Recommended %"], name="Recommended")
    fig2.update_layout(barmode="group", yaxis_title="% of income")
    st.plotly_chart(fig2, width="stretch")

    csv = edited.to_csv(index=False).encode("utf-8")
    st.download_button("⬇️ Download expenses (CSV)", csv, "expenses.csv", "text/csv")

# Values used by dashboard (computed after the budget tab editor so they're current)
total_expenses = float(st.session_state.expenses_df["Amount"].sum())
savings = income - total_expenses - debt_emi

# ----------------------------------------------------------------------------
# TAB: Dashboard
# ----------------------------------------------------------------------------
with tab_dash:
    score, breakdown = health_score(income, total_expenses, max(savings, 0), debt_emi, emergency_fund)

    left, right = st.columns([1, 1])
    with left:
        gauge = go.Figure(
            go.Indicator(
                mode="gauge+number",
                value=score,
                title={"text": "Financial Health Score"},
                gauge={
                    "axis": {"range": [0, 100]},
                    "steps": [
                        {"range": [0, 40], "color": "#f8d7da"},
                        {"range": [40, 70], "color": "#fff3cd"},
                        {"range": [70, 100], "color": "#d4edda"},
                    ],
                    "bar": {"color": "#2c7be5"},
                },
            )
        )
        gauge.update_layout(height=320, margin=dict(t=60, b=10))
        st.plotly_chart(gauge, width="stretch")

        label = "Excellent 🎉" if score >= 70 else "Fair 🙂" if score >= 40 else "Needs attention ⚠️"
        st.markdown(f"**Overall: {label}**")

    with right:
        st.markdown("#### Score breakdown (each out of 25)")
        for k, (val, note) in breakdown.items():
            st.write(f"**{k}** — {val:.0f}/25")
            st.progress(min(val / 25, 1.0))
            st.caption(note)

    st.markdown("---")
    st.subheader("💡 Personalised advice")

    tips = []
    sr = savings / income
    ef_months = emergency_fund / total_expenses if total_expenses > 0 else 0
    dti = debt_emi / income

    if savings < 0:
        tips.append(("error", "You are spending more than you earn. Cut 'wants' categories first and review subscriptions."))
    elif sr < 0.10:
        tips.append(("warning", f"Your savings rate is {sr:.0%}. Try to automate at least 10% of income into savings on payday."))
    elif sr < 0.20:
        tips.append(("info", f"Good start - {sr:.0%} savings rate. Push towards 20% as your income grows."))
    else:
        tips.append(("success", f"Great job - you save {sr:.0%} of your income."))

    if ef_months < 3:
        target = total_expenses * 6
        tips.append(("warning", f"Emergency fund covers only {ef_months:.1f} months. Build it up to {money(target, currency)} (6 months) in a liquid account."))
    elif ef_months < 6:
        tips.append(("info", f"Emergency fund covers {ef_months:.1f} months - aim for 6."))
    else:
        tips.append(("success", "Your emergency fund is solid (6+ months)."))

    if dti > 0.40:
        tips.append(("error", "EMIs take over 40% of your income. Prioritise paying down high-interest debt - see the Debt Payoff tab."))
    elif dti > 0.20:
        tips.append(("warning", "EMIs are above 20% of income. Avoid taking new loans for now."))
    elif debt_emi > 0:
        tips.append(("success", "Your debt load is manageable."))

    tips.append(("info", "Make sure you have adequate health and term-life insurance before investing aggressively."))
    if savings > 0:
        tips.append(("info", f"With {money(savings, currency)}/month free, see the Investments tab for a suggested allocation."))

    for kind, text in tips:
        getattr(st, kind)(text)

# ----------------------------------------------------------------------------
# TAB: Goals
# ----------------------------------------------------------------------------
with tab_goal:
    st.subheader("Savings goal planner")
    g1, g2 = st.columns(2)
    goal_name = g1.text_input("Goal name", "Buy a car")
    target_amt = g1.number_input(f"Target amount ({currency})", 1000, 1_000_000_000, 800_000, step=10_000)
    current_amt = g1.number_input(f"Already saved ({currency})", 0, 1_000_000_000, 50_000, step=5_000)
    years = g2.slider("Years to reach goal", 1, 30, 3)
    goal_return = g2.slider("Expected annual return (%)", 0.0, 15.0, 7.0, 0.5)
    goal_infl = g2.slider("Inflation on goal cost (%)", 0.0, 10.0, 5.0, 0.5)

    inflated_target = target_amt * (1 + goal_infl / 100) ** years
    r = goal_return / 100 / 12
    n = years * 12
    fv_current = current_amt * (1 + r) ** n
    gap = max(inflated_target - fv_current, 0)
    if gap == 0:
        monthly_needed = 0
    elif r == 0:
        monthly_needed = gap / n
    else:
        monthly_needed = gap * r / ((1 + r) ** n - 1)

    m1, m2, m3 = st.columns(3)
    m1.metric("Target (inflation-adjusted)", money(inflated_target, currency))
    m2.metric("Monthly saving needed", money(monthly_needed, currency))
    m3.metric("As % of your income", f"{monthly_needed / income:.0%}")

    if monthly_needed > max(savings, 0) and monthly_needed > 0:
        st.warning(
            f"'{goal_name}' needs more than you currently save each month "
            f"({money(max(savings, 0), currency)}). Consider extending the timeline or reducing the target."
        )
    elif monthly_needed > 0:
        st.success(f"You can afford '{goal_name}' with your current savings capacity.")
    else:
        st.success("You've already got enough to reach this goal.")

    gs = growth_series(current_amt, monthly_needed, goal_return / 100, years)
    fig = px.area(gs, x="Year", y=["Invested", "Value"], title=f"Path to '{goal_name}'")
    fig.update_layout(yaxis_title=currency)
    st.plotly_chart(fig, width="stretch")

# ----------------------------------------------------------------------------
# TAB: Debt payoff
# ----------------------------------------------------------------------------
with tab_debt:
    st.subheader("Debt payoff planner")
    st.caption("Compare the Avalanche (saves most interest) and Snowball (smallest balance first) methods.")

    debts = st.data_editor(
        st.session_state.debts_df,
        num_rows="dynamic",
        width="stretch",
        key="debt_editor",
        column_config={
            "Balance": st.column_config.NumberColumn(f"Balance ({currency})", min_value=0),
            "Interest rate (%)": st.column_config.NumberColumn(min_value=0, max_value=100),
            "Min payment": st.column_config.NumberColumn(f"Min payment ({currency})", min_value=0),
        },
    )
    st.session_state.debts_df = debts
    extra = st.number_input(f"Extra monthly payment ({currency})", 0, 100_000_000, 5000, step=500)

    clean = debts.dropna()
    if clean.empty or clean["Balance"].sum() == 0:
        st.info("Add at least one debt to see the plan.")
    else:
        results = {}
        for strat in ["Avalanche (highest interest first)", "Snowball (smallest balance first)"]:
            results[strat] = simulate_payoff(debts, extra, strat)

        cols = st.columns(2)
        fig = go.Figure()
        for col, (strat, (months, interest, hist, finished)) in zip(cols, results.items()):
            with col:
                st.markdown(f"**{strat.split(' (')[0]}**")
                if finished:
                    st.metric("Debt-free in", f"{months // 12}y {months % 12}m")
                    st.metric("Total interest paid", money(interest, currency))
                else:
                    st.error("Not paid off within 50 years - increase your payments.")
            fig.add_scatter(x=hist["Month"], y=hist["Total balance"], name=strat.split(" (")[0])
        fig.update_layout(title="Total debt balance over time", xaxis_title="Month",
                          yaxis_title=f"Balance ({currency})")
        st.plotly_chart(fig, width="stretch")

        a, s = results["Avalanche (highest interest first)"], results["Snowball (smallest balance first)"]
        if a[3] and s[3] and s[1] > a[1]:
            st.success(f"Avalanche saves you about {money(s[1] - a[1], currency)} in interest vs. Snowball.")

# ----------------------------------------------------------------------------
# TAB: Investments
# ----------------------------------------------------------------------------
with tab_invest:
    st.subheader("Suggested asset allocation")
    horizon = st.slider("Investment horizon (years)", 1, 40, 10)
    alloc = risk_allocation(age, risk, horizon)

    c1, c2 = st.columns([1, 1])
    with c1:
        fig = px.pie(names=list(alloc.keys()), values=list(alloc.values()), hole=0.45,
                     title=f"{risk} profile, age {age}")
        st.plotly_chart(fig, width="stretch")
    with c2:
        st.markdown("#### Expected return assumptions (editable)")
        er_eq = st.number_input("Equity (% p.a.)", 0.0, 30.0, 12.0, 0.5)
        er_debt = st.number_input("Debt / Bonds (% p.a.)", 0.0, 20.0, 7.0, 0.5)
        er_gold = st.number_input("Gold (% p.a.)", 0.0, 20.0, 8.0, 0.5)
        er_cash = st.number_input("Cash (% p.a.)", 0.0, 10.0, 4.0, 0.5)

    blended = (
        alloc["Equity / Stocks"] * er_eq + alloc["Debt / Bonds"] * er_debt
        + alloc["Gold"] * er_gold + alloc["Cash / Liquid"] * er_cash
    ) / 100
    st.info(f"Blended expected return: **{blended:.1f}% per year** (assumption, not a guarantee).")

    st.subheader("SIP / investment projection")
    p1, p2, p3 = st.columns(3)
    sip = p1.number_input(f"Monthly investment ({currency})", 0, 100_000_000, int(max(savings, 0) * 0.5) // 500 * 500, step=500)
    lump = p2.number_input(f"Lump sum today ({currency})", 0, 1_000_000_000, 0, step=10_000)
    infl = p3.slider("Inflation (%)", 0.0, 10.0, 5.0, 0.5)

    proj = growth_series(lump, sip, blended / 100, horizon)
    proj["Real value (today's money)"] = proj["Value"] / (1 + infl / 100) ** proj["Year"]

    final = proj.iloc[-1]
    k1, k2, k3 = st.columns(3)
    k1.metric("Total invested", money(final["Invested"], currency))
    k2.metric("Projected value", money(final["Value"], currency))
    k3.metric("In today's money", money(final["Real value (today's money)"], currency))

    fig = px.line(proj, x="Year", y=["Invested", "Value", "Real value (today's money)"],
                  title="Projected growth")
    fig.update_layout(yaxis_title=currency)
    st.plotly_chart(fig, width="stretch")

# ----------------------------------------------------------------------------
# TAB: Retirement
# ----------------------------------------------------------------------------
with tab_retire:
    st.subheader("Retirement planner")
    r1, r2 = st.columns(2)
    retire_age = r1.number_input("Retirement age", age + 1, 80, max(60, age + 1))
    life_exp = r1.number_input("Plan until age", retire_age + 1, 110, max(85, retire_age + 1))
    monthly_need = r1.number_input(
        f"Monthly expenses needed today ({currency})", 0, 100_000_000,
        int(max(total_expenses + debt_emi, 10_000)), step=1000,
    )
    corpus_now = r2.number_input(f"Current retirement savings ({currency})", 0, 1_000_000_000, 200_000, step=10_000)
    monthly_contrib = r2.number_input(
        f"Monthly contribution ({currency})", 0, 100_000_000, int(max(savings, 0) * 0.3) // 500 * 500, step=500
    )
    pre_ret = r2.slider("Return before retirement (%)", 0.0, 15.0, 10.0, 0.5)
    post_ret = r2.slider("Return after retirement (%)", 0.0, 12.0, 6.0, 0.5)
    r_infl = r2.slider("Inflation (%)", 0.0, 10.0, 5.0, 0.5, key="ret_infl")

    yrs_to_ret = int(retire_age - age)
    ret_years = int(life_exp - retire_age)

    expense_at_ret = monthly_need * (1 + r_infl / 100) ** yrs_to_ret

    # Corpus needed: present value of inflating withdrawals during retirement,
    # using the real (inflation-adjusted) post-retirement return.
    real_r = ((1 + post_ret / 100) / (1 + r_infl / 100) - 1) / 12
    months = ret_years * 12
    if real_r == 0:
        corpus_needed = expense_at_ret * months
    else:
        corpus_needed = expense_at_ret * (1 - (1 + real_r) ** -months) / real_r

    projected = future_value(corpus_now, monthly_contrib, pre_ret / 100, yrs_to_ret)
    shortfall = max(corpus_needed - projected, 0)

    rr = pre_ret / 100 / 12
    nn = yrs_to_ret * 12
    fv_now = corpus_now * (1 + rr) ** nn
    extra_needed = 0.0
    if corpus_needed > fv_now:
        gap = corpus_needed - fv_now
        extra_needed = gap / nn if rr == 0 else gap * rr / ((1 + rr) ** nn - 1)

    q1, q2, q3 = st.columns(3)
    q1.metric("Monthly expense at retirement", money(expense_at_ret, currency))
    q2.metric("Corpus needed", money(corpus_needed, currency))
    q3.metric("Projected corpus", money(projected, currency))

    if shortfall > 0:
        st.error(
            f"Projected shortfall: {money(shortfall, currency)}. "
            f"You would need to invest about {money(extra_needed, currency)} per month in total."
        )
    else:
        st.success("You're on track for the retirement lifestyle you described. 🎉")

    rs = growth_series(corpus_now, monthly_contrib, pre_ret / 100, yrs_to_ret)
    fig = px.line(rs, x=rs["Year"] + age, y=["Invested", "Value"], title="Retirement corpus growth")
    fig.add_hline(y=corpus_needed, line_dash="dash", annotation_text="Corpus needed")
    fig.update_layout(xaxis_title="Age", yaxis_title=currency)
    st.plotly_chart(fig, width="stretch")

st.markdown("---")
st.caption("Built with Streamlit · Educational use only · Projections are estimates, not guarantees.")