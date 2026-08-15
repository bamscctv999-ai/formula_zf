import csv
import math
import os
import time
from datetime import datetime
import numpy as np
import requests
import yfinance as yf

# ==========================================
# KONFIGURASI BOT TELEGRAM & WATCHLIST
# ==========================================
TELEGRAM_TOKEN = "8830984374:AAEZ5eEl8_dyXI4jEcj4SgLMTjx_SUiwPww"
TELEGRAM_CHAT_ID = "1516578232"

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
CSV_FILE = "zf_core_v17_saham.csv"


def send_telegram_alert(message):
  """Mengirim notifikasi sinyal ke Telegram"""
  if not TELEGRAM_CHAT_ID.strip():
    return
  url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
  payload = {"chat_id": TELEGRAM_CHAT_ID, "text": message, "parse_mode": "HTML"}
  try:
    response = requests.post(url, data=payload, timeout=5)
    res_data = response.json()
    if not res_data.get("ok"):
      print(f"❌ Telegram Error: {res_data.get('description')}")
    else:
      print("📱 Notifikasi Telegram V17.0 Berhasil Terkirim ke HP!")
  except Exception as e:
    print(f"❌ Gagal kirim Telegram: {e}")


class ZFCoreV17Engine:

  def __init__(
      self, window_size=30, risk_reward_ratio=1.5, zf_threshold=0.70
  ):
    self.window_size = window_size
    self.risk_reward_ratio = risk_reward_ratio
    self.zf_threshold = zf_threshold
    self.price_history = {ticker: [] for ticker in WATCHLIST}
    self.high_history = {ticker: [] for ticker in WATCHLIST}
    self.low_history = {ticker: [] for ticker in WATCHLIST}

  def calculate_atr(self, ticker, period=14):
    """Menghitung Average True Range (ATR) untuk volatilitas dinamis"""
    closes = self.price_history[ticker]
    highs = self.high_history[ticker]
    lows = self.low_history[ticker]

    if len(closes) < period + 1:
      return (max(closes) - min(closes)) * 0.5 if len(closes) > 1 else 1.0

    tr_list = []
    for i in range(1, len(closes)):
      h_l = highs[i] - lows[i]
      h_pc = abs(highs[i] - closes[i - 1])
      l_pc = abs(lows[i] - closes[i - 1])
      tr_list.append(max(h_l, h_pc, l_pc))

    return float(np.mean(tr_list[-period:]))

  def process_stock(self, ticker, p_market, p_high, p_low, volume_current, vol_avg):
    hist_p = self.price_history[ticker]
    hist_h = self.high_history[ticker]
    hist_l = self.low_history[ticker]

    hist_p.append(p_market)
    hist_h.append(p_high)
    hist_l.append(p_low)

    if len(hist_p) > self.window_size:
      hist_p.pop(0)
      hist_h.pop(0)
      hist_l.pop(0)

    # 1. Exponential Pure Price (P_pure - EMA)
    weights = np.exp(np.linspace(-1.0, 0.0, len(hist_p)))
    weights /= weights.sum()
    p_pure = float(np.sum(np.array(hist_p) * weights))

    d_res_ratio = (p_market - p_pure) / p_pure
    d_res_pct = d_res_ratio * 100

    # 2. Volume Weighting
    v_abs = abs(volume_current - vol_avg)
    volume_weight = min(1.0, v_abs / max(1, vol_avg))

    # 3. ZF-Score V17 Calculation
    zf_score = volume_weight * math.tanh(abs(d_res_ratio) * 150)

    # 4. Inflection Point (Turunan Kedua)
    d2p_dt2 = 0.0
    if len(hist_p) >= 3:
      dp_dt = np.gradient(hist_p)
      d2p_dt2 = float(np.gradient(dp_dt)[-1])

    is_inflection = abs(d2p_dt2) < 0.00015
    signal = "NEUTRAL"
    tp_price, sl_price = 0.0, 0.0

    # 5. Dynamic Risk Management (ATR)
    atr = self.calculate_atr(ticker)

    if zf_score > self.zf_threshold:
      sl_dist = atr * 1.2
      tp_dist = sl_dist * self.risk_reward_ratio

      if d_res_pct < 0 and is_inflection:
        signal = "BUY"
        tp_price = p_market + tp_dist
        sl_price = p_market - sl_dist
      elif d_res_pct > 0 and is_inflection:
        signal = "SELL"
        tp_price = p_market - tp_dist
        sl_price = p_market + sl_dist

    return {
        "Ticker": ticker,
        "P_market": p_market,
        "P_pure": p_pure,
        "D_res": d_res_pct,
        "ZF_Score": zf_score,
        "ATR": atr,
        "Signal": signal,
        "TP": tp_price,
        "SL": sl_price,
    }


def get_stock_data(ticker):
  """Mengambil data real-time & fallback saat bursa libur"""
  try:
    stock = yf.Ticker(ticker)
    df = stock.history(period="1d", interval="1m")

    # Fallback saat pasar tutup / weekend
    if df.empty:
      df = stock.history(period="5d", interval="1d")

    if not df.empty:
      latest_price = float(df["Close"].iloc[-1])
      latest_high = float(df["High"].iloc[-1])
      latest_low = float(df["Low"].iloc[-1])
      latest_vol = float(df["Volume"].iloc[-1])
      avg_vol = float(df["Volume"].mean())
      return latest_price, latest_high, latest_low, latest_vol, avg_vol
  except Exception:
    pass
  return None, None, None, None, None


# Inisialisasi CSV Log
if not os.path.isfile(CSV_FILE):
  with open(CSV_FILE, mode="w", newline="", encoding="utf-8") as f:
    writer = csv.writer(f)
    writer.writerow([
        "Timestamp",
        "Ticker",
        "P_market",
        "P_pure",
        "ZF_Score",
        "ATR",
        "Signal",
        "TP_Price",
        "SL_Price",
    ])

engine = ZFCoreV17Engine(
    window_size=30, risk_reward_ratio=1.5, zf_threshold=0.70
)

if __name__ == "__main__":
  print("==================================================")
  print("   ZF-CORE V17.0 PRO - ADVANCED STOCK ENGINE      ")
  print("==================================================")
  print(f"📋 Watchlist ({len(WATCHLIST)} Saham): {', '.join(WATCHLIST)}")
  print("⚡ Adaptif Volatilitas (ATR) & Exponential Pure Price (EMA)")
  print(f"📂 Log File: {os.path.abspath(CSV_FILE)}\n")

  # Pesan Start Up
  send_telegram_alert(
      "🚀 <b>ZF-Core V17.0 Pro Active!</b>\n"
      f"Fitur: Dynamic ATR Stop Loss & EMA Smoothing\n"
      f"Watchlist: {', '.join(WATCHLIST)}"
  )

  last_signals = {ticker: "NEUTRAL" for ticker in WATCHLIST}

  while True:
    now = datetime.now()
    print(
        f"\n--- Scanning Market Tick [{now.strftime('%Y-%m-%d %H:%M:%S')}] ---"
    )

    for ticker in WATCHLIST:
      p_market, p_high, p_low, vol_curr, vol_avg = get_stock_data(ticker)

      if p_market is not None:
        metrics = engine.process_stock(
            ticker, p_market, p_high, p_low, vol_curr, vol_avg
        )

        if metrics:
          print(
              f"[{ticker:7s}] Harga: Rp{metrics['P_market']:,.0f} | "
              f"ZF-Score: {metrics['ZF_Score']:.4f} | ATR: {metrics['ATR']:.2f} | Signal: {metrics['Signal']}"
          )

          # Simpan Log CSV saat sinyal aktif
          if metrics["Signal"] in ["BUY", "SELL"]:
            with open(CSV_FILE, mode="a", newline="", encoding="utf-8") as f:
              writer = csv.writer(f)
              writer.writerow([
                  now.strftime("%Y-%m-%d %H:%M:%S"),
                  ticker,
                  metrics["P_market"],
                  metrics["P_pure"],
                  metrics["ZF_Score"],
                  metrics["ATR"],
                  metrics["Signal"],
                  metrics["TP"],
                  metrics["SL"],
              ])

          # Kirim Telegram Alert saat ada sinyal baru
          if (
              metrics["Signal"] in ["BUY", "SELL"]
              and last_signals[ticker] != metrics["Signal"]
          ):
            msg = (
                f"🚨 <b>SINYAL ZF-CORE V17 PRO: {metrics['Signal']} {ticker}</b> 🚨\n\n"
                f"💵 <b>Harga Masuk:</b> Rp {metrics['P_market']:,.0f}\n"
                f"🎯 <b>Target TP:</b> Rp {metrics['TP']:,.0f}\n"
                f"🛡️ <b>Stop Loss (SL - ATR):</b> Rp {metrics['SL']:,.0f}\n"
                f"📊 <b>ZF-Score:</b> {metrics['ZF_Score']:.4f}\n"
                f"📈 <b>ATR Volatilitas:</b> {metrics['ATR']:.2f}\n\n"
                f"<i>Responsif terhadap volatilitas real-time bursa!</i>"
            )
            send_telegram_alert(msg)
            last_signals[ticker] = metrics["Signal"]
          elif metrics["Signal"] == "NEUTRAL":
            last_signals[ticker] = "NEUTRAL"

    time.sleep(15)