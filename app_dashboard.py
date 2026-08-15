import math
import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import requests
import streamlit as st
import yfinance as yf

# ==========================================
# KONFIGURASI HALAMAN STREAMLIT
# ==========================================
st.set_page_config(
    page_title="ZF-Core Engine Dashboard",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.title("📈 ZF-Core Engine V17.0 - Quantitative Web Dashboard")
st.markdown(
    "**Sistem Pemantauan Pergerakan Harga, Deviasi P_pure, dan Sinyal Presisi"
    " Real-Time**"
)

# ==========================================
# SIDEBAR / PANEL KONTROL
# ==========================================
st.sidebar.header("⚙️ Pengaturan Engine")

WATCHLIST = [
    "BBCA.JK",
    "BBRI.JK",
    "TLKM.JK",
    "ASII.JK",
    "GOTO.JK",
    "UNVR.JK",
    "ADRO.JK",
    "BMRI.JK",
]
selected_ticker = st.sidebar.selectbox("Pilih Saham / Ticker:", WATCHLIST)

timeframe_option = st.sidebar.selectbox(
    "Timeframe Candle:", ["1m", "5m", "15m", "1d"], index=1
)
period_option = st.sidebar.selectbox(
    "Periode Histori Data:", ["1d", "5d", "1mo"], index=1
)

st.sidebar.markdown("---")
st.sidebar.subheader("🎛️ Parameter Algoritma")
window_size = st.sidebar.slider(
    "Window Size (EMA)", min_value=10, max_value=60, value=30
)
zf_threshold = st.sidebar.slider(
    "ZF-Score Threshold", min_value=0.50, max_value=0.95, value=0.70, step=0.05
)
rrr = st.sidebar.slider(
    "Risk Reward Ratio (RRR)", min_value=1.0, max_value=3.0, value=1.5, step=0.1
)

st.sidebar.markdown("---")
TELEGRAM_TOKEN = "8830984374:AAEZ5eEl8_dyXI4jEcj4SgLMTjx_SUiwPww"
TELEGRAM_CHAT_ID = "1516578232"


def send_telegram_alert(message):
  """Mengirim notifikasi ke Telegram dari Dashboard"""
  url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
  payload = {"chat_id": TELEGRAM_CHAT_ID, "text": message, "parse_mode": "HTML"}
  try:
    requests.post(url, data=payload, timeout=5)
  except Exception as e:
    st.sidebar.error(f"Gagal kirim Telegram: {e}")


# ==========================================
# KALKULASI ALGORITMA ZF-CORE
# ==========================================
@st.cache_data(ttl=15)
def load_and_process_data(ticker, period, interval, window, threshold, ratio):
  stock = yf.Ticker(ticker)
  df = stock.history(period=period, interval=interval)

  if df.empty:
    # Fallback saat weekend / bursa tutup
    df = stock.history(period="5d", interval="1d")

  if df.empty:
    return None

  df["P_market"] = df["Close"]

  # 1. Calculation P_pure (EMA Smoothing)
  df["P_pure"] = df["Close"].ewm(span=window, adjust=False).mean()

  # 2. Residu Deviasi
  df["D_res_pct"] = ((df["P_market"] - df["P_pure"]) / df["P_pure"]) * 100

  # 3. Volume Weight & ZF-Score Calculation
  vol_avg = df["Volume"].rolling(window=window).mean()
  v_abs = (df["Volume"] - vol_avg).abs()
  vol_weight = (v_abs / vol_avg.clip(lower=1)).clip(upper=1.0)

  df["ZF_Score"] = vol_weight * np.tanh(df["D_res_pct"].abs() * 1.5)

  # 4. Inflection & Dynamic ATR
  high_low = df["High"] - df["Low"]
  high_cp = (df["High"] - df["Close"].shift(1)).abs()
  low_cp = (df["Low"] - df["Close"].shift(1)).abs()
  tr = np.maximum(high_low, np.maximum(high_cp, low_cp))
  df["ATR"] = tr.rolling(14).mean().fillna(tr)

  # 5. Sinyal Generation
  df["Signal"] = "NEUTRAL"
  df["TP"] = 0.0
  df["SL"] = 0.0

  for i in range(len(df)):
    score = df["ZF_Score"].iloc[i]
    d_res = df["D_res_pct"].iloc[i]
    p_m = df["P_market"].iloc[i]
    atr = df["ATR"].iloc[i]

    if score > threshold:
      sl_dist = atr * 1.2
      tp_dist = sl_dist * ratio

      if d_res < 0:
        df.iloc[i, df.columns.get_loc("Signal")] = "BUY"
        df.iloc[i, df.columns.get_loc("TP")] = p_m + tp_dist
        df.iloc[i, df.columns.get_loc("SL")] = p_m - sl_dist
      elif d_res > 0:
        df.iloc[i, df.columns.get_loc("Signal")] = "SELL"
        df.iloc[i, df.columns.get_loc("TP")] = p_m - tp_dist
        df.iloc[i, df.columns.get_loc("SL")] = p_m + sl_dist

  return df


df = load_and_process_data(
    selected_ticker,
    period_option,
    timeframe_option,
    window_size,
    zf_threshold,
    rrr,
)

if df is not None and not df.empty:
  latest = df.iloc[-1]

  # ==========================================
  # METRIK RINGKASAN ATAS
  # ==========================================
  col1, col2, col3, col4, col5 = st.columns(5)
  col1.metric("Harga Terkini", f"Rp {latest['P_market']:,.0f}")
  col2.metric("P_pure (Harga Murni)", f"Rp {latest['P_pure']:,.0f}")
  col3.metric("Deviasi (D_res)", f"{latest['D_res_pct']:.2f}%")
  col4.metric("ZF-Score", f"{latest['ZF_Score']:.4f}")

  signal_color = "gray"
  if latest["Signal"] == "BUY":
    signal_color = "green"
  elif latest["Signal"] == "SELL":
    signal_color = "red"

  col5.markdown(
      f"**Status Sinyal:**  \n:<span"
      f" style='color:{signal_color};font-size:20px;font-weight:bold;'>{latest['Signal']}</span>",
      unsafe_allow_html=True,
  )

  st.markdown("---")

  # ==========================================
  # GRAFIK INTERAKTIF (PLOTLY)
  # ==========================================
  fig = make_subplots(
      rows=2,
      cols=1,
      shared_xaxes=True,
      vertical_spacing=0.08,
      row_heights=[0.7, 0.3],
      subplot_titles=(
          f"Pergerakan Harga & P_pure ({selected_ticker})",
          "Indikator Kekuatan Sinyal (ZF-Score)",
      ),
  )

  # Chart Main: Candlestick + P_pure
  fig.add_trace(
      go.Candlestick(
          x=df.index,
          open=df["Open"],
          high=df["High"],
          low=df["Low"],
          close=df["Close"],
          name="Harga Pasar",
      ),
      row=1,
      col=1,
  )

  fig.add_trace(
      go.Scatter(
          x=df.index,
          y=df["P_pure"],
          line=dict(color="orange", width=2),
          name="P_pure (Pure Price)",
      ),
      row=1,
      col=1,
  )

  # Plot Marker Sinyal BUY / SELL
  buy_signals = df[df["Signal"] == "BUY"]
  sell_signals = df[df["Signal"] == "SELL"]

  if not buy_signals.empty:
    fig.add_trace(
        go.Scatter(
            x=buy_signals.index,
            y=buy_signals["P_market"],
            mode="markers",
            marker=dict(symbol="triangle-up", size=12, color="green"),
            name="Sinyal BUY",
        ),
        row=1,
        col=1,
    )

  if not sell_signals.empty:
    fig.add_trace(
        go.Scatter(
            x=sell_signals.index,
            y=sell_signals["P_market"],
            mode="markers",
            marker=dict(symbol="triangle-down", size=12, color="red"),
            name="Sinyal SELL",
        ),
        row=1,
        col=1,
    )

  # Chart Sub: ZF-Score Threshold
  fig.add_trace(
      go.Scatter(
          x=df.index,
          y=df["ZF_Score"],
          line=dict(color="cyan", width=1.5),
          name="ZF-Score",
      ),
      row=2,
      col=1,
  )

  fig.add_hline(
      y=zf_threshold,
      line_dash="dash",
      line_color="red",
      annotation_text="Threshold Trigger",
      row=2,
      col=1,
  )

  fig.update_layout(
      height=650, template="plotly_dark", xaxis_rangeslider_visible=False
  )
  st.plotly_chart(fig, use_container_width=True)

  # ==========================================
  # TABEL LOG SINYAL & TOMBOL TELEGRAM
  # ==========================================
  st.subheader("📋 Log Sinyal Terbaru")

  active_signals_df = df[df["Signal"].isin(["BUY", "SELL"])][
      ["P_market", "P_pure", "D_res_pct", "ZF_Score", "Signal", "TP", "SL"]
  ].tail(10)

  if not active_signals_df.empty:
    st.dataframe(active_signals_df.style.highlight_max(axis=0), use_container_width=True)
  else:
    st.info("Belum ada sinyal BUY / SELL yang terdeteksi pada parameter saat ini.")

  st.sidebar.markdown("---")
  if st.sidebar.button("🚀 Kirim Tes Alert ke Telegram"):
    msg = (
        f"📱 <b>TEST ALERT VIA WEB DASHBOARD</b>\n\n"
        f"<b>Ticker:</b> {selected_ticker}\n"
        f"<b>Harga Terkini:</b> Rp {latest['P_market']:,.0f}\n"
        f"<b>ZF-Score:</b> {latest['ZF_Score']:.4f}\n"
        f"<b>Status:</b> Engine Aktif & Normal"
    )
    send_telegram_alert(msg)
    st.sidebar.success("Pesan tes berhasil dikirim!")

else:
  st.error("Gagal mengambil data dari pasar. Pastikan koneksi internet aktif.")