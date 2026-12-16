"""Listed Company Analytics: enter a symbol, get 5 years of data and charts."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import yfinance as yf

st.set_page_config(page_title="Company Analytics", page_icon="📊", layout="wide")
st.title("📊 Listed Company Analytics")
st.caption("Enter an NSE/BSE symbol and get 5 years of price and financial charts automatically.")

# ---------- Sidebar ----------
with st.sidebar:
    symbol = st.text_input("Company symbol", "RELIANCE").strip().upper()
    exchange = st.radio("Exchange", ["NSE", "BSE"], horizontal=True)
    st.caption("Examples: TCS, INFY, HDFCBANK, ITC")

ticker = symbol if "." in symbol else symbol + (".NS" if exchange == "NSE" else ".BO")


# ---------- Data layer ----------
@st.cache_data(ttl=3600, show_spinner=False)
def load(tkr: str) -> dict:
    t = yf.Ticker(tkr)
    try:
        info = t.info
    except Exception:
        info = {}
    return {
        "prices": t.history(period="5y"),
        "info": info,
        "income": t.financials,
        "balance": t.balance_sheet,
        "cash": t.cashflow,
    }


# FIX 2 & 3: Cache the CSV conversion and add mime type
@st.cache_data
def convert_for_download(df: pd.DataFrame) -> bytes:
    return df.to_csv().encode("utf-8")


def row(df: pd.DataFrame, names: list[str]):
    """Return a yearly series (in Rs crore) for the first matching row name."""
    if df is None or df.empty:
        return None
    for n in names:
        if n in df.index:
            s = df.loc[n].dropna().sort_index()
            s.index = pd.to_datetime(s.index).year
            return s / 1e7  # rupees -> crore
    return None


def bar_chart(title, series_dict, ylabel="Rs crore"):
    fig = go.Figure()
    for name, s in series_dict.items():
        if s is not None:
            fig.add_bar(x=s.index.astype(str), y=s.values, name=name)
    fig.update_layout(title=title, barmode="group", yaxis_title=ylabel,
                      legend=dict(orientation="h", y=-0.2))
    return fig


def line_chart(title, series_dict, ylabel="%"):
    fig = go.Figure()
    for name, s in series_dict.items():
        if s is not None:
            fig.add_scatter(x=s.index.astype(str), y=s.values, name=name, mode="lines+markers")
    fig.update_layout(title=title, yaxis_title=ylabel, legend=dict(orientation="h", y=-0.2))
    return fig


# ---------- Load ----------
with st.spinner(f"Fetching data for {ticker}..."):
    data = load(ticker)

prices = data["prices"]
if prices.empty:
    st.error(f"No data found for '{ticker}'. Check the symbol or try the other exchange.")
    st.stop()

info = data["info"]
st.header(info.get("longName", ticker))
st.caption(f"{info.get('sector', '')} | {info.get('industry', '')}")

# ---------- Key metrics ----------
close = prices["Close"]
cagr = ((close.iloc[-1] / close.iloc[0]) ** (365 / (close.index[-1] - close.index[0]).days) - 1) * 100
c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Last price (Rs)", f"{close.iloc[-1]:,.2f}")
c2.metric("5Y price CAGR", f"{cagr:.1f}%")
mcap = info.get("marketCap")
c3.metric("Market cap (Rs cr)", f"{mcap / 1e7:,.0f}" if mcap else "N/A")
pe = info.get("trailingPE")
c4.metric("P/E", f"{pe:.1f}" if pe else "N/A")
c5.metric("52W range", f"{close.tail(252).min():,.0f} - {close.tail(252).max():,.0f}")

tab_price, tab_pl, tab_bs, tab_cf, tab_raw = st.tabs(
    ["Price", "Profit & Loss", "Balance Sheet", "Cash Flow", "Raw data"]
)

# ---------- Price tab ----------
with tab_price:
    fig = go.Figure()
    fig.add_scatter(x=close.index, y=close, name="Close")
    fig.add_scatter(x=close.index, y=close.rolling(50).mean(), name="50-day avg", line=dict(dash="dot"))
    fig.add_scatter(x=close.index, y=close.rolling(200).mean(), name="200-day avg", line=dict(dash="dot"))
    fig.update_layout(title="5-year price with moving averages", yaxis_title="Rs")
    # FIX 1: use width="stretch" instead of deprecated use_container_width=True
    st.plotly_chart(fig, width="stretch")

    col_a, col_b = st.columns(2)
    with col_a:
        yearly = close.resample("YE").last().pct_change().dropna() * 100
        fig = go.Figure(go.Bar(x=yearly.index.year.astype(str), y=yearly.values))
        fig.update_layout(title="Calendar-year returns (%)")
        st.plotly_chart(fig, width="stretch")
    with col_b:
        dd = (close / close.cummax() - 1) * 100
        fig = go.Figure(go.Scatter(x=dd.index, y=dd, fill="tozeroy"))
        fig.update_layout(title="Drawdown from peak (%)")
        st.plotly_chart(fig, width="stretch")

    fig = go.Figure(go.Bar(x=prices.index, y=prices["Volume"]))
    fig.update_layout(title="Daily volume")
    st.plotly_chart(fig, width="stretch")

# ---------- P&L tab ----------
inc = data["income"]
revenue = row(inc, ["Total Revenue", "Operating Revenue"])
net_income = row(inc, ["Net Income", "Net Income Common Stockholders"])
op_income = row(inc, ["Operating Income", "EBIT"])

with tab_pl:
    st.plotly_chart(bar_chart("Revenue vs Net profit", {"Revenue": revenue, "Net profit": net_income}),
                    width="stretch")
    margins = {}
    if revenue is not None and net_income is not None:
        margins["Net margin %"] = (net_income / revenue * 100).dropna()
    if revenue is not None and op_income is not None:
        margins["Operating margin %"] = (op_income / revenue * 100).dropna()
    if margins:
        st.plotly_chart(line_chart("Profit margins", margins), width="stretch")
    if revenue is not None and len(revenue) > 1:
        growth = (revenue.pct_change().dropna() * 100)
        st.plotly_chart(bar_chart("Revenue growth (YoY %)", {"Growth": growth}, "%"),
                        width="stretch")

# ---------- Balance sheet tab ----------
bs = data["balance"]
debt = row(bs, ["Total Debt"])
equity = row(bs, ["Stockholders Equity", "Common Stock Equity"])
assets = row(bs, ["Total Assets"])
cur_assets = row(bs, ["Current Assets", "Total Current Assets"])
cur_liab = row(bs, ["Current Liabilities", "Total Current Liabilities"])

with tab_bs:
    st.plotly_chart(bar_chart("Debt vs Equity", {"Total debt": debt, "Equity": equity}),
                    width="stretch")
    ratios = {}
    if debt is not None and equity is not None:
        ratios["Debt / Equity (x)"] = (debt / equity).dropna()
    if cur_assets is not None and cur_liab is not None:
        ratios["Current ratio (x)"] = (cur_assets / cur_liab).dropna()
    if ratios:
        st.plotly_chart(line_chart("Leverage & liquidity", ratios, "times"), width="stretch")
    if net_income is not None and equity is not None:
        roe = (net_income / equity * 100).dropna()
        st.plotly_chart(line_chart("Return on equity", {"ROE %": roe}), width="stretch")

# ---------- Cash flow tab ----------
cf = data["cash"]
cfo = row(cf, ["Operating Cash Flow", "Cash Flow From Continuing Operating Activities"])
capex = row(cf, ["Capital Expenditure"])
fcf = row(cf, ["Free Cash Flow"])

with tab_cf:
    st.plotly_chart(bar_chart("Net profit vs Operating cash flow",
                              {"Net profit": net_income, "Operating cash flow": cfo}),
                    width="stretch")
    st.plotly_chart(bar_chart("Operating cash flow, capex and free cash flow",
                              {"Operating CF": cfo, "Capex": capex, "Free cash flow": fcf}),
                    width="stretch")
    st.caption("If profit keeps rising while operating cash flow falls, that is worth investigating.")

# ---------- Raw data ----------
# FIX 4: Guard against empty DataFrames before calling st.dataframe
with tab_raw:
    st.subheader("Income statement")
    if inc is not None and not inc.empty:
        st.dataframe(inc)
    else:
        st.info("No income statement data available.")

    st.subheader("Balance sheet")
    if bs is not None and not bs.empty:
        st.dataframe(bs)
    else:
        st.info("No balance sheet data available.")

    st.subheader("Cash flow")
    if cf is not None and not cf.empty:
        st.dataframe(cf)
    else:
        st.info("No cash flow data available.")

    # FIX 2 & 3: Use cached conversion function and explicit mime type
    st.download_button(
        "Download price history (CSV)",
        data=convert_for_download(prices),
        file_name=f"{ticker}_prices.csv",
        mime="text/csv",
    )

st.divider()
st.caption("Data via Yahoo Finance (yfinance). For learning purposes only, not investment advice.")
