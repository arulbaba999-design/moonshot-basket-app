import streamlit as st
import pandas as pd
import requests
from datetime import date
from pathlib import Path

st.set_page_config(page_title="Live 6-Coin Basket Tracker", layout="wide")

DATA_PATH = Path("basket_transactions.csv")

# -----------------------------
# YOUR 6-COIN BASKET (EDIT LATER IF NEEDED)
# CoinGecko IDs are used for live prices
# -----------------------------
DEFAULT_COINS = [
    {"name": "Celestia", "symbol": "TIA", "cg_id": "celestia"},
    {"name": "EigenLayer", "symbol": "EIGEN", "cg_id": "eigenlayer"},
    {"name": "Artificial Superintelligence Alliance", "symbol": "FET", "cg_id": "fetch-ai"},
    {"name": "Ondo", "symbol": "ONDO", "cg_id": "ondo-finance"},
    {"name": "Akash", "symbol": "AKT", "cg_id": "akash-network"},
    {"name": "Immutable", "symbol": "IMX", "cg_id": "immutable-x"},
]

# -----------------------------
# Helper functions
# -----------------------------
def load_transactions():
    if DATA_PATH.exists():
        return pd.read_csv(DATA_PATH, parse_dates=["tx_date"])
    return pd.DataFrame(columns=[
        "tx_date","cg_id","symbol","name",
        "sgd_in","price_sgd","buy_fee_pct","net_sgd","units"
    ])

def save_transactions(df):
    df.to_csv(DATA_PATH, index=False)

@st.cache_data(ttl=60)
def fetch_prices_sgd(cg_ids):
    url = "https://api.coingecko.com/api/v3/simple/price"
    params = {"ids": ",".join(cg_ids), "vs_currencies": "sgd"}
    r = requests.get(url, params=params, timeout=20)
    r.raise_for_status()
    data = r.json()
    prices = {}
    for cid in cg_ids:
        if cid in data and "sgd" in data[cid]:
            prices[cid] = float(data[cid]["sgd"])
    return prices

def portfolio_summary(tx, prices_now):
    if tx.empty:
        return pd.DataFrame(columns=[
            "symbol","name","units","net_invested_sgd",
            "avg_cost_sgd","price_now_sgd",
            "value_now_sgd","pnl_sgd","pnl_pct"
        ])
    g = tx.groupby(["symbol","name","cg_id"], as_index=False).agg(
        units=("units","sum"),
        net_invested_sgd=("net_sgd","sum")
    )
    g["avg_cost_sgd"] = g["net_invested_sgd"] / g["units"]
    g["price_now_sgd"] = g["cg_id"].map(prices_now)
    g["value_now_sgd"] = g["units"] * g["price_now_sgd"]
    g["pnl_sgd"] = g["value_now_sgd"] - g["net_invested_sgd"]
    g["pnl_pct"] = (g["pnl_sgd"] / g["net_invested_sgd"]) * 100
    return g

def projections(total_net, sell_fee_pct):
    scenarios = {
        "Bear (many fail)": 2,
        "Base (1 big winner)": 20,
        "Bull (strong cycle)": 80,
        "Moonshot (all 6 hit 100x)": 100
    }
    rows = []
    for name, mult in scenarios.items():
        gross = total_net * mult
        net_after_sell = gross * (1 - sell_fee_pct/100)
        rows.append({
            "Scenario": name,
            "Multiple": mult,
            "Value_after_sell_fees_SGD": net_after_sell
        })
    return pd.DataFrame(rows)

# -----------------------------
# APP UI
# -----------------------------
st.title("📈 Live 6-Coin Basket Tracker")

tx = load_transactions()

with st.sidebar:
    st.header("Monthly Inputs")
    monthly_sgd = st.number_input("Monthly investment (SGD)", value=150.0, step=10.0)
    buy_fee_pct = st.number_input("Buy fee / spread (%)", value=1.0, step=0.1)
    sell_fee_pct = st.number_input("Sell fee / spread (%)", value=1.0, step=0.1)

    st.divider()
    st.header("Basket (Equal Split)")
    coins_df = st.data_editor(
        pd.DataFrame(DEFAULT_COINS),
        use_container_width=True,
        num_rows="fixed"
    )

coins_df = coins_df.dropna()
if len(coins_df) != 6:
    st.error("Basket must contain exactly 6 coins.")
    st.stop()

cg_ids = coins_df["cg_id"].tolist()

prices_now = {}
try:
    prices_now = fetch_prices_sgd(cg_ids)
except Exception as e:
    st.warning(f"Price fetch failed: {e}")

# ---- Live prices
st.subheader("🔄 Live Prices (SGD)")
price_table = coins_df.copy()
price_table["price_sgd"] = price_table["cg_id"].map(prices_now)
st.dataframe(price_table[["symbol","name","price_sgd"]], use_container_width=True)

# ---- Add monthly investment
st.subheader("➕ Add Monthly Investment")
tx_date = st.date_input("Investment date", value=date.today())
if st.button("Add Monthly Investment", type="primary"):
    per_coin = monthly_sgd / 6
    rows = []
    for _, r in coins_df.iterrows():
        px = prices_now.get(r["cg_id"])
        if px:
            net = per_coin * (1 - buy_fee_pct/100)
            units = net / px
            rows.append({
                "tx_date": tx_date,
                "cg_id": r["cg_id"],
                "symbol": r["symbol"],
                "name": r["name"],
                "sgd_in": per_coin,
                "price_sgd": px,
                "buy_fee_pct": buy_fee_pct,
                "net_sgd": net,
                "units": units
            })
    if rows:
        tx = pd.concat([tx, pd.DataFrame(rows)], ignore_index=True)
        save_transactions(tx)
        st.success("Monthly investment added successfully!")

# ---- Portfolio summary
st.subheader("📊 Portfolio Summary (Live)")
summary = portfolio_summary(tx, prices_now)
if summary.empty:
    st.info("No investments yet.")
else:
    total_net = summary["net_invested_sgd"].sum()
    total_value = summary["value_now_sgd"].sum()
    pnl = total_value - total_net

    c1, c2, c3 = st.columns(3)
    c1.metric("Net Invested (SGD)", f"{total_net:,.2f}")
    c2.metric("Current Value (SGD)", f"{total_value:,.2f}")
    c3.metric("P/L (SGD)", f"{pnl:,.2f}")

    st.dataframe(summary, use_container_width=True)

# ---- Projections
st.subheader("🧮 5-Year Scenario Projections")
proj = projections(total_net, sell_fee_pct) if not summary.empty else pd.DataFrame()
st.dataframe(proj, use_container_width=True)
