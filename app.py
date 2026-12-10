
# -*- coding: utf-8 -*-
"""
Gold & Crypto AI Trade Analyzer - Locked Settings Version
- เมนูซ้ายทุกตัว ล็อคค่าล่าสุดเสมอ
- บันทึก 2 ชั้น: 1) URL (query params) = ล็อคถาวรแม้ Reboot บน Streamlit Cloud
                   2) settings.json = สำรองตอนรัน Local
- เปิดแอพใหม่จากลิงก์เดิม / Bookmark จะได้ค่าล่าสุดทันที
"""
import streamlit as st
import yfinance as yf
import pandas as pd
import numpy as np
import json, os
from datetime import datetime
import plotly.graph_objects as go

st.set_page_config(page_title="Gold & Crypto AI Trade Analyzer", layout="wide", initial_sidebar_state="expanded")
# --- เรียลไทม์: รีเฟรชหน้าเองทุก 30 วินาที (ใกล้เรียลไทม์ที่สุดโดยไม่ต้องกด) ---
st.markdown('<meta http-equiv="refresh" content="30">', unsafe_allow_html=True)

SETTINGS_FILE = "settings.json"

DEFAULTS = {
    "asset_type": "Gold (ทอง)",
    "ticker_gold": "GC=F",
    "selected_coin": "BTC-USD",
    "custom_coins": "BTC-USD,ETH-USD,SOL-USD,BNB-USD,XRP-USD,DOGE-USD",
    "timeframe": "15m",
    "period": "5d",
    "capital": 100000.0,
    "tp_mult": 2.40,
    "sl_mult": 1.20,
    "chart_type": "Candlestick",
    "show_sr": True,
    "show_ema": True,
    "show_thb": True,
    "show_arr": True,
    "alert_on": True,
    "arr_price": 58072.35,
    "use_manual_plan": False,  # ล็อคเป็น AI Auto - ไม่ต้องตั้งราคาเอง
    "manual_entry": 0.0,
    "manual_tp": 0.0,
    "manual_sl": 0.0,
    "sr_lookback": 100,
    "gold_qty": 1.0,
    "crypto_qty": 1.0,
    "target_profit": 1000.0,
    "use_realtime": True,
    "alert_profit": True,
    "show_table": True,
}

# ---------- LOAD / SAVE ----------
def load_file_settings():
    try:
        if os.path.exists(SETTINGS_FILE):
            with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
                d = json.load(f)
                return {k: d.get(k, DEFAULTS[k]) for k in DEFAULTS}
    except Exception:
        pass
    return dict(DEFAULTS)

def parse_bool(v):
    if isinstance(v, bool):
        return v
    return str(v).lower() in ("1","true","yes","on")

def load_merged_settings():
    merged = load_file_settings()
    # Query params มี priority สูงสุด เพราะรอด Reboot บน Cloud
    try:
        qp = dict(st.query_params)
        for k in DEFAULTS:
            if k in qp and qp[k] not in ("", None):
                raw = qp[k]
                # st.query_params คืนค่าเป็น str
                if isinstance(raw, list):
                    raw = raw[0] if raw else ""
                if k in ("capital","tp_mult","sl_mult","arr_price","manual_entry","manual_tp","manual_sl"):
                    try:
                        merged[k] = float(raw)
                    except:
                        pass
                elif k in ("sr_lookback",):
                    try:
                        merged[k] = int(float(raw))
                    except:
                        pass
                elif k in ("show_sr","show_ema","show_thb","show_arr","alert_on","use_manual_plan","show_table"):
                    merged[k] = parse_bool(raw)
                else:
                    merged[k] = str(raw)
    except Exception:
        pass
    return merged

def save_all():
    """เรียกทุกครั้งที่เมนูซ้ายเปลี่ยน -> บันทึกทั้งไฟล์ + URL"""
    try:
        data = {}
        for k in DEFAULTS:
            if k in st.session_state:
                v = st.session_state[k]
                # แปลง numpy type ให้ json ได้
                if isinstance(v, (np.integer,)):
                    v = int(v)
                elif isinstance(v, (np.floating,)):
                    v = float(v)
                data[k] = v
            else:
                data[k] = DEFAULTS[k]
        # 1) เขียนไฟล์ (ใช้ตอน Local)
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        # 2) เขียนลง URL (ใช้ตอน Cloud - รอด Reboot)
        qp = {}
        for k, v in data.items():
            if isinstance(v, bool):
                qp[k] = "true" if v else "false"
            else:
                qp[k] = str(v)
        # อัพเดทแบบไม่ชนกัน
        st.query_params.update(qp)
    except Exception as e:
        # ห้ามพังแอพเพราะเซฟไม่ได้
        pass

# โหลดครั้งแรก แล้วใส่เข้า session_state ก่อนสร้าง widget ใดๆ
if "_settings_loaded" not in st.session_state:
    merged = load_merged_settings()
    for k, v in merged.items():
        st.session_state[k] = v
    st.session_state["_settings_loaded"] = True
    # ถ้าเปิดมาครั้งแรกแล้ว URL ว่าง ให้ใส่ค่าเดิมลง URL ทันที จะได้ล็อคตั้งแต่แรก
    try:
        if len(dict(st.query_params)) == 0:
            save_all()
    except:
        pass

# ---------- HELPERS ----------
def get_coin_list():
    raw = st.session_state.get("custom_coins", DEFAULTS["custom_coins"])
    if isinstance(raw, list):
        lst = raw
    else:
        lst = [x.strip().upper() for x in str(raw).split(",") if x.strip()]
    # กันซ้ำ กันว่าง
    seen = []
    for x in lst:
        if x and x not in seen:
            seen.append(x)
    return seen if seen else ["BTC-USD"]

def calc_sr(df, lookback=100):
    try:
        recent = df.tail(lookback)
        # หาจุดสูงสุด/ต่ำสุดแบบง่าย: ใช้ quantile + pivot
        highs = recent["High"]
        lows = recent["Low"]
        # Support = โซนที่ราคาลงไปชนแล้วเด้ง, Resistance = ชนแล้วลง
        # ใช้วิธี: เอาราคาต่ำสุด 5 อันดับ + สูงสุด 5 อันดับ มาจับกลุ่ม
        support = float(lows.nsmallest(5).mean())
        resistance = float(highs.nlargest(5).mean())
        # ปรับให้ support < ราคาปัจจุบัน < resistance ถ้าเพี้ยน
        last = float(df["Close"].iloc[-1])
        if support > last:
            support = float(lows.min())
        if resistance < last:
            resistance = float(highs.max())
        return support, resistance
    except Exception:
        last = float(df["Close"].iloc[-1]) if len(df) else 0
        return last*0.99, last*1.01

import urllib.request

def get_binance_realtime(symbol_usd):
    """ดึงราคาเรียลไทม์จาก Binance (เร็วสุดสำหรับ Crypto) - ไม่ต้องใช้ key"""
    try:
        # BTC-USD -> BTCUSDT
        sym = symbol_usd.replace("-USD","").replace("-USDT","") + "USDT"
        url = f"https://api.binance.com/api/v3/ticker/price?symbol={sym}"
        req = urllib.request.Request(url, headers={"User-Agent":"Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=5) as r:
            import json as _js
            d = _js.loads(r.read().decode())
            return float(d["price"])
    except Exception:
        return None

@st.cache_data(ttl=60, show_spinner=False)
def get_aurora_price():
    """ดึงราคาทองจริงจาก Aurora - https://www.aurora.co.th/price/gold_pricelist/ราคาทองวันนี้
    ไม่ต้องตั้งเอง ราคาเดียวกับสมาคมค้าทองคำ อัพเดตทุกครั้งที่สมาคมประกาศ"""
    try:
        import urllib.request, re
        url = "https://www.aurora.co.th/price/gold_pricelist/ราคาทองวันนี้"
        req = urllib.request.Request(url, headers={"User-Agent":"Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=8) as r:
            html = r.read().decode("utf-8", errors="ignore")
        # หาราคาล่าสุด: รับซื้อคืน XX,XXX บาท / ขายออก XX,XXX บาท + เวลา ครั้งที่
        # ตัวอย่าง: 01:10 น. (ครั้งที่ 2) ทองคำแท่ง รับซื้อคืน 59,900 บาท ขายออก 60,100 บาท
        buy = sell = None
        time_str = ""
        m_time = re.search(r"(\d{2}:\d{2})\s*น\.\s*\(ครั้งที่\s*(\d+)\)", html)
        if m_time:
            time_str = f"{m_time.group(1)} น. ครั้งที่ {m_time.group(2)}"
        # หาคู่แรก
        m_buy = re.search(r"รับซื้อคืน\s*([0-9,]+\.?[0-9]*)\s*บาท", html)
        m_sell = re.search(r"ขายออก\s*([0-9,]+\.?[0-9]*)\s*บาท", html)
        if m_buy:
            buy = float(m_buy.group(1).replace(",",""))
        if m_sell:
            sell = float(m_sell.group(1).replace(",",""))
        if buy and sell:
            return {"buy": buy, "sell": sell, "time": time_str, "ok": True}
    except Exception as e:
        pass
    return {"buy": None, "sell": None, "time": "", "ok": False}

@st.cache_data(ttl=15, show_spinner=False)
def fetch_data(ticker, timeframe, period):
    df = yf.download(ticker, interval=timeframe, period=period, progress=False, auto_adjust=False)
    if df is None or len(df)==0:
        return pd.DataFrame()
    # yfinance บางเวอร์ชันคืน MultiIndex columns
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df = df.reset_index()
    # หาชื่อคอลัมน์เวลา
    time_col = "Datetime" if "Datetime" in df.columns else "Date" if "Date" in df.columns else df.columns[0]
    df = df.rename(columns={time_col: "Time"})
    return df

# ---------- SIDEBAR - เมนูซ้าย (ทุกตัวมี key + on_change=save_all) ----------
with st.sidebar:
    st.markdown("### ⚙️ เมนู - ล็อคค่าล่าสุดอัตโนมัติ")
    st.caption("เปลี่ยนค่าอะไร แอพจะจำทันที เปิดใหม่จะกลับมาเป็นค่าล่าสุด ไม่ต้องตั้งใหม่")

    st.selectbox("ประเภทสินทรัพย์", ["Gold (ทอง)", "Crypto"], key="asset_type", on_change=save_all)

    if st.session_state["asset_type"] == "Gold (ทอง)":
        st.selectbox("Ticker ทอง", ["GC=F", "SI=F", "XAUUSD=X"], key="ticker_gold", on_change=save_all)
        active_ticker = st.session_state["ticker_gold"]
    else:
        coins = get_coin_list()
        # ถ้าค่าที่จำไว้ไม่อยู่ในลิสต์ ให้เพิ่มเข้าไป จะได้ไม่เด้งกลับไป BTC
        cur = st.session_state.get("selected_coin", "BTC-USD")
        if cur not in coins:
            coins = coins + [cur]
            st.session_state["custom_coins"] = ",".join(coins)
            save_all()
        # ใช้ index จากค่าที่จำไว้
        try:
            idx = coins.index(cur)
        except:
            idx = 0
        st.selectbox("เลือกเหรียญ", coins, index=idx, key="selected_coin", on_change=save_all)
        active_ticker = st.session_state["selected_coin"]

        # เพิ่มเหรียญใหม่ -> เพิ่มแล้วเลือกเหรียญนั้นทันที ไม่เด้งกลับ
        st.markdown("**➕ เพิ่มเหรียญใหม่**")
        new_coin = st.text_input("พิมพ์เช่น PEPE-USD แล้วกดเพิ่ม", key="new_coin_input")
        if st.button("เพิ่มเหรียญ", use_container_width=True):
            nc = (new_coin or "").strip().upper()
            if nc:
                if not nc.endswith("-USD"):
                    nc = nc + "-USD"
                lst = get_coin_list()
                if nc not in lst:
                    lst.append(nc)
                st.session_state["custom_coins"] = ",".join(lst)
                st.session_state["selected_coin"] = nc  # ล็อคเหรียญใหม่ทันที
                save_all()
                st.rerun()
            else:
                st.warning("พิมพ์ชื่อเหรียญก่อนครับ")

    st.divider()
    st.markdown("**⏱ Timeframe**")
    st.selectbox("Timeframe", ["1m","5m","15m","30m","1h","4h","1d"], key="timeframe", on_change=save_all)
    st.selectbox("ช่วงข้อมูล (Period)", ["1d","5d","1mo","3mo","6mo","1y"], key="period", on_change=save_all)

    st.divider()
    st.markdown("**💰 เงินทุน & แผนเทรด**")
    st.number_input("เงินทุน (THB)", min_value=1000.0, step=1000.0, key="capital", on_change=save_all, format="%.0f")
    st.number_input("TP x ATR", min_value=0.5, max_value=10.0, step=0.10, key="tp_mult", on_change=save_all)
    st.number_input("SL x ATR", min_value=0.3, max_value=5.0, step=0.10, key="sl_mult", on_change=save_all)
    st.info("🤖 AI คำนวณเองอัตโนมัติจากกราฟ ไม่ต้องตั้งราคาเอง")
    # ล็อคให้เป็น AI Auto เสมอ ไม่ว่าจะเคยติ๊ก manual ไว้
    st.session_state["use_manual_plan"] = False
    st.session_state["manual_entry"] = 0.0
    st.session_state["manual_tp"] = 0.0
    st.session_state["manual_sl"] = 0.0

    st.divider()
    st.markdown("**📊 กราฟ & การแสดงผล**")
    st.selectbox("ชนิดกราฟ", ["Candlestick","Line","OHLC"], key="chart_type", on_change=save_all)
    st.checkbox("แสดง Support / Resistance", key="show_sr", on_change=save_all)
    st.checkbox("แสดง EMA 20 / 50", key="show_ema", on_change=save_all)
    st.checkbox("แสดงราคา THB", key="show_thb", on_change=save_all)
    st.checkbox("แสดงทองไทย 96.5%", key="show_arr", on_change=save_all)
    st.checkbox("แสดงตารางข้อมูล", key="show_table", on_change=save_all)
    st.number_input("S/R Lookback (แท่ง)", min_value=20, max_value=500, step=10, key="sr_lookback", on_change=save_all)

    st.divider()
    st.markdown("**🔔 แจ้งเตือน & ราคา ARR**")
    st.checkbox("เปิดแจ้งเตือนใกล้ S/R", key="alert_on", on_change=save_all)
    st.info("💛 ราคาทองอ้างอิงจาก **Aurora** อัตโนมัติ ไม่ต้องตั้งเอง")
    # arr_price เก็บไว้เป็นค่ากันพัง แต่ไม่ใช้แล้ว ใช้ Aurora แทน

    st.divider()
    st.markdown("**🤖 AI แจ้งเตือนกำไร 1,000+**")
    st.caption("AI จะหาจุดซื้อที่ Support แล้วคิดจุดขายที่กำไรถึง 1,000 ฿ ให้เลย")
    st.checkbox("ใช้ราคาเรียลไทม์ (รีเฟรชเอง 30 วิ)", key="use_realtime", on_change=save_all)
    st.checkbox("เปิดแจ้งเตือนกำไร 1,000+", key="alert_profit", on_change=save_all)
    st.number_input("จำนวนทองที่ถือ (บาททอง)", min_value=0.1, max_value=100.0, step=0.5, key="gold_qty", on_change=save_all)
    st.number_input("จำนวนเหรียญที่ถือ (Crypto)", min_value=0.001, max_value=1000.0, step=0.1, key="crypto_qty", on_change=save_all)
    st.number_input("กำไรเป้าหมาย (THB)", min_value=100.0, max_value=100000.0, step=100.0, key="target_profit", on_change=save_all)

    if st.button("🔄 รีเฟรชข้อมูล", use_container_width=True):
        st.cache_data.clear()
        st.rerun()
    st.caption("💡 เคล็ดลับ: หลังจากเลือกค่าที่ชอบแล้ว ให้กด Bookmark / คัดลอกลิงก์หน้านี้เก็บไว้ เปิดครั้งหน้าจากลิงก์นั้น ค่าจะล็อค 100% แม้กด Reboot บน Cloud")

# ---------- MAIN ----------
st.title("📈 Gold & Crypto AI Trade Analyzer")
st.caption(f"เปิดครั้งนี้จำค่าล่าสุดจากครั้งก่อนแล้ว | {st.session_state['asset_type']} • {active_ticker} • {st.session_state['timeframe']} • อัปเดต {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

# ดึงข้อมูล
with st.spinner("กำลังดึงข้อมูล..."):
    df = fetch_data(active_ticker, st.session_state["timeframe"], st.session_state["period"])
    # ดึง USDTHB
    try:
        thb_df = yf.download("USDTHB=X", period="1d", interval="1m", progress=False, auto_adjust=False)
        if isinstance(thb_df.columns, pd.MultiIndex):
            thb_df.columns = thb_df.columns.get_level_values(0)
        usdthb = float(thb_df["Close"].iloc[-1]) if len(thb_df)>0 else 34.0
    except:
        usdthb = 34.0

# ดึงราคา Aurora ทุกครั้งที่โหลด (cache 60 วิ)
aurora = get_aurora_price()
if df.empty:
    st.error(f"ดึงข้อมูล {active_ticker} ไม่ได้ ลองกดรีเฟรช หรือเปลี่ยน Timeframe")
    st.stop()

# คำนวณ Indicator
df["EMA20"] = df["Close"].ewm(span=20, adjust=False).mean()
df["EMA50"] = df["Close"].ewm(span=50, adjust=False).mean()
# ATR 14
df["TR"] = np.maximum(df["High"]-df["Low"], np.maximum(abs(df["High"]-df["Close"].shift(1)), abs(df["Low"]-df["Close"].shift(1))))
df["ATR"] = df["TR"].rolling(14).mean()
df["RSI"] = 100 - (100/(1 + df["Close"].diff().clip(lower=0).rolling(14).mean() / df["Close"].diff().clip(upper=0).abs().rolling(14).mean().replace(0, np.nan)))
df = df.bfill().ffill()  # แก้ pandas ใหม่: ห้ามใช้ fillna(method=...)

last = float(df["Close"].iloc[-1])
atr = float(df["ATR"].iloc[-1]) if not pd.isna(df["ATR"].iloc[-1]) else last*0.005
support, resistance = calc_sr(df, int(st.session_state["sr_lookback"]))
ema20 = float(df["EMA20"].iloc[-1])
ema50 = float(df["EMA50"].iloc[-1])
rsi = float(df["RSI"].iloc[-1]) if not pd.isna(df["RSI"].iloc[-1]) else 50

# AI Plan - คำนวณเอง 100% จากกราฟ ไม่ต้องตั้งราคาเอง
# กติกา AI: Entry = Support ที่กราฟชนแล้วเด้ง (จุดซื้อถูกสุด) / ถ้าราคาอยู่เหนือ EMA ให้ Entry = ราคาปัจจุบันที่ใกล้ Support ที่สุด
# TP = Entry + กำไรเป้าหมาย / จำนวนที่ถือ (เช่น ถือ 1 บาท อยากได้ 1000 = TP ต้อง +1000)
# SL = Entry - ATR x SL_mult
target_profit_auto = float(st.session_state.get("target_profit", 1000.0))
gold_qty_auto = float(st.session_state.get("gold_qty", 1.0))
crypto_qty_auto = float(st.session_state.get("crypto_qty", 1.0))
# คำนวณ TP ตามกำไร 1000+ ก่อน เพื่อให้ Entry/TP ในกล่องซ้ายตรงกับกล่อง AI กำไร
if st.session_state["asset_type"] == "Gold (ทอง)":
    # ทอง: TP ใน USD = Entry + (1000 / จำนวนบาท) แปลงกลับเป็น USD
    profit_per_baht_usd = (target_profit_auto / max(gold_qty_auto, 0.1)) / (usdthb/31.1035*0.965)
else:
    profit_per_baht_usd = (target_profit_auto / max(crypto_qty_auto, 0.001) / max(usdthb,1))

if last > ema20 and last > ema50 and rsi < 70:
    direction = "BUY"
    # Entry = Support ถ้าราคาอยู่ไม่ไกล Support เกิน 1.5 ATR ไม่งั้น Entry = ราคาปัจจุบัน (ไม่ให้ไล่ราคา)
    entry = float(support) if abs(last - support) < atr*1.5 else float(last)
    tp = entry + profit_per_baht_usd
    sl = entry - atr*float(st.session_state["sl_mult"])
elif last < ema20 and last < ema50 and rsi > 30:
    direction = "SELL"
    entry = float(resistance) if abs(last - resistance) < atr*1.5 else float(last)
    tp = entry - profit_per_baht_usd
    sl = entry + atr*float(st.session_state["sl_mult"])
else:
    direction = "WAIT - รอราคาลงมา Support"
    entry = float(support)  # บอกเลยว่าให้เข้าที่ Support เท่าไหร่
    tp = entry + profit_per_baht_usd
    sl = entry - atr*float(st.session_state["sl_mult"])

rr = abs(tp-entry)/abs(entry-sl) if entry!=sl else 0
# ราคา THB / ทองไทย
price_thb = last * usdthb if st.session_state["asset_type"]=="Gold (ทอง)" else last*usdthb
# ทองไทย 96.5%: ถ้าใส่ ARR เอง ใช้ค่านั้นเป็นตัวโชว์หลัก ถ้าไม่ใส่ คำนวณจาก GC=F
# สูตรประมาณ: (GC USD/oz * USDTHB / 31.1035) * 0.965 + ค่ากำเหน็จประมาณ
gold_thai_calc = (last * usdthb / 31.1035) * 0.965 if st.session_state["asset_type"]=="Gold (ทอง)" else 0
gold_thai_show = float(aurora["sell"]) if aurora.get("ok") and aurora.get("sell") else gold_thai_calc  # ใช้ Aurora ขายออกเป็นหลัก ไม่ต้องตั้งเอง

# --- AI คิดจุดซื้อ-ขาย กำไร 1000+ ---
# ใช้ราคาเรียลไทม์ Binance สำหรับ Crypto ถ้าเปิดไว้
realtime_price = None
if st.session_state.get("use_realtime") and st.session_state["asset_type"] != "Gold (ทอง)":
    realtime_price = get_binance_realtime(active_ticker)
    if realtime_price is not None:
        last = float(realtime_price)
        # อัพเดตราคา THB ตามราคาสด
        price_thb = last * usdthb
        gold_thai_calc = (last * usdthb / 31.1035) * 0.965 if st.session_state["asset_type"]=="Gold (ทอง)" else 0

target_profit = float(st.session_state.get("target_profit", 1000.0))
gold_qty = float(st.session_state.get("gold_qty", 1.0))
crypto_qty = float(st.session_state.get("crypto_qty", 1.0))

# แปลง Support/Resistance เป็นราคาทองไทยต่อบาท (สำหรับทอง)
if st.session_state["asset_type"] == "Gold (ทอง)":
    support_thai = (support * usdthb / 31.1035) * 0.965
    resistance_thai = (resistance * usdthb / 31.1035) * 0.965
    current_thai = gold_thai_show  # Aurora ขายออกจริง ไม่ต้องตั้งเอง
    # AI Buy = ใกล้ Support ที่สุด, AI Sell = Buy + กำไรเป้าหมาย / จำนวนบาท
    ai_buy_thai = support_thai
    ai_sell_thai = ai_buy_thai + (target_profit / max(gold_qty, 0.1))
    profit_now_thai = (current_thai - ai_buy_thai) * gold_qty
    profit_now_usd = (last - support) * (usdthb/31.1035*0.965) * gold_qty
    # จุดขายในหน่วย USD สำหรับวาดบนกราฟ
    ai_buy_usd = support
    ai_sell_usd = support + (target_profit / max(gold_qty,0.1)) / (usdthb/31.1035*0.965)
else:
    # Crypto: กำไร THB = (ราคาปัจจุบัน - Entry) * USDTHB * จำนวนเหรียญ
    ai_buy_usd = support
    ai_sell_usd = support + (target_profit / max(crypto_qty,0.001) / max(usdthb,1))
    ai_buy_thai = ai_buy_usd * usdthb
    ai_sell_thai = ai_sell_usd * usdthb
    current_thai = last * usdthb
    profit_now_thai = (last - ai_buy_usd) * usdthb * crypto_qty
    profit_now_usd = (last - ai_buy_usd) * crypto_qty
    support_thai = support * usdthb
    resistance_thai = resistance * usdthb

is_profit_hit = profit_now_thai >= target_profit
is_near_buy = abs(last - ai_buy_usd) / max(atr, 0.0001) < 0.8


# ---------- LAYOUT ----------
col_left, col_right = st.columns([1, 2.2])

with col_left:
    st.markdown("### 🤖 AI แผนเทรด (ซ้าย)")
    color = "#16a34a" if "BUY" in direction else "#dc2626" if "SELL" in direction else "#eab308"
    st.markdown(f"<div style='background:{color};color:white;padding:12px;border-radius:10px;text-align:center;font-size:22px;font-weight:700'>{direction}</div>", unsafe_allow_html=True)
    st.metric("Entry", f"{entry:,.2f}")
    st.metric("TP", f"{tp:,.2f}")
    st.metric("SL", f"{sl:,.2f}")
    st.metric("R:R", f"1 : {rr:.2f}")
    st.metric("ATR", f"{atr:,.2f}")
    st.metric("RSI", f"{rsi:.1f}")
    st.metric("Support", f"{support:,.2f}")
    st.metric("Resistance", f"{resistance:,.2f}")
    st.markdown("---")
    st.markdown("### 🎯 AI จุดกำไร 1,000+")
    if st.session_state.get("alert_profit"):
        if st.session_state["asset_type"] == "Gold (ทอง)":
            st.metric("AI จุดซื้อ (ทองไทย/บาท)", f"{ai_buy_thai:,.2f} ฿")
            st.metric("AI จุดขาย กำไร 1,000+", f"{ai_sell_thai:,.2f} ฿")
            st.metric("กำไรตอนนี้ (ถ้าซื้อที่ Support)", f"{profit_now_thai:,.0f} ฿")
        else:
            st.metric("AI จุดซื้อ", f"{ai_buy_usd:,.2f} USD")
            st.metric("AI จุดขาย กำไร 1,000+", f"{ai_sell_usd:,.2f} USD")
            st.metric("กำไรตอนนี้", f"{profit_now_thai:,.0f} ฿")
        if is_profit_hit:
            st.success(f"🎉 ถึงจุดขายแล้ว! กำไร {profit_now_thai:,.0f} ฿ เกิน {target_profit:,.0f} ฿ แล้ว ขายได้เลย!")
            st.balloons()
        elif is_near_buy:
            st.info(f"📍 ราคาใกล้จุดซื้อ AI แล้ว ({last:,.2f}) รอซื้อที่ {ai_buy_usd:,.2f} แล้วขายที่ {ai_sell_usd:,.2f} = กำไร {target_profit:,.0f} ฿")
        else:
            st.caption(f"รอราคาลงมาที่จุดซื้อ {ai_buy_usd:,.2f} แล้วขายที่ {ai_sell_usd:,.2f} จะได้กำไร {target_profit:,.0f} ฿")
    st.markdown(f"**ทุน:** {float(st.session_state['capital']):,.0f} THB")
    st.markdown(f"**TP x ATR:** {st.session_state['tp_mult']} | **SL x ATR:** {st.session_state['sl_mult']}")
    if st.session_state["alert_on"]:
        dist_s = abs(last-support)/atr
        dist_r = abs(resistance-last)/atr
        if dist_s < 0.5:
            st.warning("⚠️ ราคาใกล้ Support แล้ว!")
        if dist_r < 0.5:
            st.warning("⚠️ ราคาใกล้ Resistance แล้ว!")

with col_right:
    st.markdown(f"### กราฟ {active_ticker} • {st.session_state['timeframe']} • {len(df)} แท่ง")
    # แถบบน
    c1,c2,c3 = st.columns(3)
    c1.metric(f"{active_ticker} (USD)", f"{last:,.2f}")
    if st.session_state["show_thb"]:
        c2.metric("ราคา THB", f"{price_thb:,.2f} ฿")
    if st.session_state["show_arr"] and st.session_state["asset_type"]=="Gold (ทอง)":
        c3.metric("ทองไทย 96.5% Aurora ขายออก", f"{gold_thai_show:,.2f} ฿")
        if aurora.get("ok"):
            st.caption(f"💛 Aurora ล่าสุด {aurora.get('time','')} | รับซื้อคืน {aurora['buy']:,.0f} ฿ | ขายออก {aurora['sell']:,.0f} ฿ | ที่มา aurora.co.th - ตามประกาศสมาคมค้าทองคำ | USDTHB = {usdthb:.2f}")
        else:
            st.caption(f"USDTHB = {usdthb:.2f} | ทองคำนวณจาก GC=F = {gold_thai_calc:,.2f} ฿ | (ดึง Aurora ไม่ได้ชั่วคราว ใช้ราคาคำนวณแทน)")
    elif st.session_state["asset_type"]!="Gold (ทอง)":
        c3.metric("USDTHB", f"{usdthb:.2f}")

    # กราฟ
    fig = go.Figure()
    ct = st.session_state["chart_type"]
    if ct == "Candlestick":
        fig.add_trace(go.Candlestick(x=df["Time"], open=df["Open"], high=df["High"], low=df["Low"], close=df["Close"], name="Price"))
    elif ct == "Line":
        fig.add_trace(go.Scatter(x=df["Time"], y=df["Close"], mode="lines", name="Close"))
    else:
        fig.add_trace(go.Ohlc(x=df["Time"], open=df["Open"], high=df["High"], low=df["Low"], close=df["Close"], name="OHLC"))
    if st.session_state["show_ema"]:
        fig.add_trace(go.Scatter(x=df["Time"], y=df["EMA20"], mode="lines", name="EMA20", line=dict(width=1)))
        fig.add_trace(go.Scatter(x=df["Time"], y=df["EMA50"], mode="lines", name="EMA50", line=dict(width=1)))
    if st.session_state["show_sr"]:
        fig.add_hline(y=support, line_dash="dash", line_color="green", annotation_text=f"Support {support:,.2f}")
        fig.add_hline(y=resistance, line_dash="dash", line_color="red", annotation_text=f"Resistance {resistance:,.2f}")
        fig.add_hline(y=entry, line_color="blue", annotation_text=f"Entry {entry:,.2f}")
        fig.add_hline(y=tp, line_color="green", annotation_text=f"TP {tp:,.2f}")
        fig.add_hline(y=sl, line_color="red", annotation_text=f"SL {sl:,.2f}")
        # เส้น AI กำไร 1000+
        if st.session_state.get("alert_profit"):
            fig.add_hline(y=ai_buy_usd, line_dash="dot", line_color="blue", annotation_text=f"AI ซื้อ {ai_buy_usd:,.2f}")
            fig.add_hline(y=ai_sell_usd, line_dash="dot", line_color="purple", annotation_text=f"AI ขาย +{target_profit:,.0f}฿ {ai_sell_usd:,.2f}")
    fig.update_layout(height=520, xaxis_rangeslider_visible=True, margin=dict(l=10,r=10,t=10,b=10), dragmode="zoom")
    st.plotly_chart(fig, use_container_width=True)

    if st.session_state["show_table"]:
        st.markdown("#### ตารางข้อมูล (ล่าสุด 1000 แถว)")
        show = df.tail(1000).copy()
        # จัดให้อ่านง่าย: เวลา + OHLC + EMA + RSI
        cols = [c for c in ["Time","Open","High","Low","Close","EMA20","EMA50","ATR","RSI"] if c in show.columns]
        st.dataframe(show[cols].sort_values("Time", ascending=False), use_container_width=True, height=320)

st.caption("⚡ เรียลไทม์: Crypto ดึงสดจาก Binance ทุก 15 วิ + หน้ารีเฟรชเองทุก 30 วิ | ทอง GC=F ดึงจาก Yahoo ดีเลย์ 1-2 นาที | AI จะแจ้งเตือนเมื่อกำไรถึงเป้า 1,000 ฿+ ⚠️ ข้อมูลจาก Yahoo Finance ดีเลย์ ไม่ใช่ tick-by-tick แบบโบรกเกอร์ ใช้ดูเทรนด์/แผนเทรด เช็คราคาสดในแอปเทรดก่อนกดซื้อขายจริง | ค่าเมนูซ้ายล็อคอัตโนมัติใน URL + settings.json เปิดใหม่ได้ค่าล่าสุดเสมอ")
