# -*- coding: utf-8 -*-
"""Gold & Crypto AI Trade Analyzer - Aurora + Stock Realtime + AI Auto"""
import streamlit as st
import yfinance as yf
import pandas as pd
import numpy as np
import json, os, re, urllib.request
from datetime import datetime
import plotly.graph_objects as go

st.set_page_config(page_title="Gold & Crypto AI Trade Analyzer", layout="wide", initial_sidebar_state="expanded")
st.markdown('<meta http-equiv="refresh" content="30">', unsafe_allow_html=True)
SETTINGS_FILE = "settings.json"
DEFAULTS = {
    "asset_type": "Gold (ทอง)",
    "ticker_gold": "GC=F",
    "selected_coin": "BTC-USD",
    "custom_coins": "BTC-USD,ETH-USD,SOL-USD,BNB-USD,XRP-USD,DOGE-USD",
    "timeframe": "15m", "period": "5d",
    "capital": 100000.0, "tp_mult": 2.40, "sl_mult": 1.20,
    "chart_type": "Candlestick",
    "show_sr": True, "show_ema": True, "show_thb": True, "show_arr": True,
    "alert_on": True, "arr_price": 0.0,
    "use_manual_plan": False, "manual_entry": 0.0, "manual_tp": 0.0, "manual_sl": 0.0,
    "sr_lookback": 100, "show_table": True,
    "gold_qty": 1.0, "crypto_qty": 1.0, "target_profit": 1000.0,
    "use_realtime": True, "alert_profit": True,
}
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
    if isinstance(v, bool): return v
    return str(v).lower() in ("1","true","yes","on")
def load_merged():
    merged = load_file_settings()
    try:
        qp = dict(st.query_params)
        for k in DEFAULTS:
            if k in qp and qp[k] not in ("", None):
                raw = qp[k]
                if isinstance(raw, list): raw = raw[0] if raw else ""
                if k in ("capital","tp_mult","sl_mult","arr_price","manual_entry","manual_tp","manual_sl","gold_qty","crypto_qty","target_profit"):
                    try: merged[k]=float(raw)
                    except: pass
                elif k=="sr_lookback":
                    try: merged[k]=int(float(raw))
                    except: pass
                elif k in ("show_sr","show_ema","show_thb","show_arr","alert_on","use_manual_plan","show_table","use_realtime","alert_profit"):
                    merged[k]=parse_bool(raw)
                else: merged[k]=str(raw)
    except Exception: pass
    return merged
def save_all():
    try:
        data={}
        for k in DEFAULTS:
            v=st.session_state.get(k, DEFAULTS[k])
            if isinstance(v, (np.integer,)): v=int(v)
            elif isinstance(v, (np.floating,)): v=float(v)
            data[k]=v
        with open(SETTINGS_FILE,"w",encoding="utf-8") as f: json.dump(data,f,ensure_ascii=False,indent=2)
        qp={}
        for k,v in data.items():
            qp[k]="true" if isinstance(v,bool) and v else "false" if isinstance(v,bool) else str(v)
        st.query_params.update(qp)
    except Exception: pass
if "_settings_loaded" not in st.session_state:
    m=load_merged()
    for k,v in m.items(): st.session_state[k]=v
    st.session_state["_settings_loaded"]=True
    # ล็อค AI Auto เสมอ
    st.session_state["use_manual_plan"]=False
def get_coin_list():
    raw=st.session_state.get("custom_coins", DEFAULTS["custom_coins"])
    lst=raw if isinstance(raw,list) else [x.strip().upper() for x in str(raw).split(",") if x.strip()]
    seen=[]
    for x in lst:
        if x and x not in seen: seen.append(x)
    return seen if seen else ["BTC-USD"]
def calc_sr(df, lookback=100):
    try:
        recent=df.tail(lookback)
        support=float(recent["Low"].nsmallest(5).mean())
        resistance=float(recent["High"].nlargest(5).mean())
        last=float(df["Close"].iloc[-1])
        if support>last: support=float(recent["Low"].min())
        if resistance<last: resistance=float(recent["High"].max())
        return support,resistance
    except Exception:
        last=float(df["Close"].iloc[-1]) if len(df) else 0
        return last*0.99,last*1.01
@st.cache_data(ttl=60, show_spinner=False)
def get_aurora_price():
    try:
        url="https://www.aurora.co.th/price/gold_pricelist/ราคาทองวันนี้"
        req=urllib.request.Request(url, headers={"User-Agent":"Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=8) as r: html=r.read().decode("utf-8", errors="ignore")
        time_str=""
        mt=re.search(r"(\d{2}:\d{2})\s*น\.\s*\(ครั้งที่\s*(\d+)\)", html)
        if mt: time_str=f"{mt.group(1)} น. ครั้งที่ {mt.group(2)}"
        mb=re.search(r"รับซื้อคืน\s*([0-9,]+\.?[0-9]*)\s*บาท", html)
        ms=re.search(r"ขายออก\s*([0-9,]+\.?[0-9]*)\s*บาท", html)
        buy=float(mb.group(1).replace(",","")) if mb else None
        sell=float(ms.group(1).replace(",","")) if ms else None
        if buy and sell: return {"buy":buy,"sell":sell,"time":time_str,"ok":True}
    except Exception: pass
    return {"buy":None,"sell":None,"time":"","ok":False}
@st.cache_data(ttl=10, show_spinner=False)
def get_gold_realtime_from_stock():
    """ดึงทองเรียลไทม์จากตลาดหุ้น/ตลาดโลก: 1) GoldPrice.org XAU Spot 2) Binance PAXG 3) Yahoo GC=F จะเทียบทีหลัง"""
    results=[]
    try:
        req=urllib.request.Request("https://data-asg.goldprice.org/dbXRates/USD", headers={"User-Agent":"Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=5) as r:
            d=json.loads(r.read().decode())
            for it in d.get("items",[]):
                if it.get("curr")=="USD" and it.get("xauPrice"): results.append(("GoldPrice.org XAU Spot", float(it["xauPrice"])))
    except Exception: pass
    try:
        req=urllib.request.Request("https://api.binance.com/api/v3/ticker/price?symbol=PAXGUSDT", headers={"User-Agent":"Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=5) as r:
            d=json.loads(r.read().decode())
            if d.get("price"): results.append(("Binance PAXG", float(d["price"])))
    except Exception: pass
    return results
def get_binance_realtime(sym_usd):
    try:
        sym=sym_usd.replace("-USD","").replace("-USDT","")+"USDT"
        url=f"https://api.binance.com/api/v3/ticker/price?symbol={sym}"
        req=urllib.request.Request(url, headers={"User-Agent":"Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=5) as r: d=json.loads(r.read().decode()); return float(d["price"])
    except Exception: return None
@st.cache_data(ttl=15, show_spinner=False)
def fetch_data(ticker, timeframe, period):
    df=yf.download(ticker, interval=timeframe, period=period, progress=False, auto_adjust=False)
    if df is None or len(df)==0: return pd.DataFrame()
    if isinstance(df.columns, pd.MultiIndex): df.columns=df.columns.get_level_values(0)
    df=df.reset_index()
    tc="Datetime" if "Datetime" in df.columns else "Date" if "Date" in df.columns else df.columns[0]
    df=df.rename(columns={tc:"Time"})
    return df

# ---------- SIDEBAR ----------
with st.sidebar:
    st.markdown("### ⚙️ เมนู - ล็อคค่าล่าสุดอัตโนมัติ")
    st.caption("เปลี่ยนค่าอะไร แอพจำทันที เปิดใหม่ได้ค่าล่าสุด")
    st.selectbox("ประเภทสินทรัพย์", ["Gold (ทอง)","Crypto"], key="asset_type", on_change=save_all)
    if st.session_state["asset_type"]=="Gold (ทอง)":
        st.selectbox("Ticker ทอง (ตลาดหุ้น/ฟิวเจอร์ส)", ["GC=F","XAUUSD=X","SI=F"], key="ticker_gold", on_change=save_all)
        active_ticker=st.session_state["ticker_gold"]
        st.caption("GC=F = COMEX Gold Futures ในตลาดหุ้นสหรัฐ | XAUUSD = ทอง Spot โลก")
    else:
        coins=get_coin_list()
        cur=st.session_state.get("selected_coin","BTC-USD")
        if cur not in coins:
            coins=coins+[cur]; st.session_state["custom_coins"]=",".join(coins); save_all()
        idx=coins.index(cur) if cur in coins else 0
        st.selectbox("เลือกเหรียญ", coins, index=idx, key="selected_coin", on_change=save_all)
        active_ticker=st.session_state["selected_coin"]
        st.markdown("**➕ เพิ่มเหรียญใหม่**")
        new_coin=st.text_input("พิมพ์เช่น PEPE-USD แล้วกดเพิ่ม", key="new_coin_input")
        if st.button("เพิ่มเหรียญ", use_container_width=True):
            nc=(new_coin or "").strip().upper()
            if nc:
                if not nc.endswith("-USD"): nc=nc+"-USD"
                lst=get_coin_list()
                if nc not in lst: lst.append(nc)
                st.session_state["custom_coins"]=",".join(lst); st.session_state["selected_coin"]=nc; save_all(); st.rerun()
            else: st.warning("พิมพ์ชื่อเหรียญก่อนครับ")
    st.divider()
    st.markdown("**⏱ Timeframe**")
    st.selectbox("Timeframe", ["1m","5m","15m","30m","1h","4h","1d"], key="timeframe", on_change=save_all)
    st.selectbox("ช่วงข้อมูล (Period)", ["1d","5d","1mo","3mo","6mo","1y"], key="period", on_change=save_all)
    st.divider()
    st.markdown("**💰 เงินทุน & AI คำนวณเอง**")
    st.info("🤖 AI คำนวณ Entry / TP / SL เองจากกราฟ ไม่ต้องตั้งราคาเอง")
    st.number_input("เงินทุน (THB)", min_value=1000.0, step=1000.0, key="capital", on_change=save_all, format="%.0f")
    st.number_input("TP x ATR (สำรอง)", min_value=0.5, max_value=10.0, step=0.10, key="tp_mult", on_change=save_all)
    st.number_input("SL x ATR", min_value=0.3, max_value=5.0, step=0.10, key="sl_mult", on_change=save_all)
    st.divider()
    st.markdown("**📊 กราฟ & การแสดงผล**")
    st.selectbox("ชนิดกราฟ", ["Candlestick","Line","OHLC"], key="chart_type", on_change=save_all)
    st.checkbox("แสดง Support / Resistance", key="show_sr", on_change=save_all)
    st.checkbox("แสดง EMA 20 / 50", key="show_ema", on_change=save_all)
    st.checkbox("แสดงราคา THB", key="show_thb", on_change=save_all)
    st.checkbox("แสดงทองไทย 96.5% Aurora", key="show_arr", on_change=save_all)
    st.checkbox("แสดงตารางข้อมูล", key="show_table", on_change=save_all)
    st.number_input("S/R Lookback (แท่ง)", min_value=20, max_value=500, step=10, key="sr_lookback", on_change=save_all)
    st.divider()
    st.markdown("**🔔 แจ้งเตือน & Aurora**")
    st.checkbox("เปิดแจ้งเตือนใกล้ S/R", key="alert_on", on_change=save_all)
    st.info("💛 ราคาทองไทยอ้างอิงจาก **Aurora** อัตโนมัติ ไม่ต้องตั้งเอง")
    st.divider()
    st.markdown("**🤖 AI แจ้งเตือนกำไร 1,000+**")
    st.caption("AI หาจุดซื้อที่ Support แล้วคิดจุดขายที่กำไรถึง 1,000 ฿ ให้เลย")
    st.checkbox("ใช้ราคาเรียลไทม์ (รีเฟรชเอง 30 วิ)", key="use_realtime", on_change=save_all)
    st.checkbox("เปิดแจ้งเตือนกำไร 1,000+", key="alert_profit", on_change=save_all)
    st.number_input("จำนวนทองที่ถือ (บาททอง)", min_value=0.1, max_value=100.0, step=0.5, key="gold_qty", on_change=save_all)
    st.number_input("จำนวนเหรียญที่ถือ (Crypto)", min_value=0.001, max_value=1000.0, step=0.1, key="crypto_qty", on_change=save_all)
    st.number_input("กำไรเป้าหมาย (THB)", min_value=100.0, max_value=100000.0, step=100.0, key="target_profit", on_change=save_all)
    if st.button("🔄 รีเฟรชข้อมูล", use_container_width=True):
        st.cache_data.clear(); st.rerun()
    st.caption("💡 Bookmark ลิงก์นี้ไว้ เปิดครั้งหน้าจาก Bookmark ค่าจะล็อค 100% แม้ Reboot")

# ---------- MAIN ----------
st.title("📈 Gold & Crypto AI Trade Analyzer")
st.caption(f"จำค่าล่าสุดแล้ว | {st.session_state['asset_type']} • {active_ticker} • {st.session_state['timeframe']} • อัปเดต {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
with st.spinner("กำลังดึงข้อมูล..."):
    df=fetch_data(active_ticker, st.session_state["timeframe"], st.session_state["period"])
    try:
        thb_df=yf.download("USDTHB=X", period="1d", interval="1m", progress=False, auto_adjust=False)
        if isinstance(thb_df.columns, pd.MultiIndex): thb_df.columns=thb_df.columns.get_level_values(0)
        usdthb=float(thb_df["Close"].iloc[-1]) if len(thb_df)>0 else 34.0
    except: usdthb=34.0
aurora=get_aurora_price()
stock_gold=get_gold_realtime_from_stock()
if df.empty:
    st.error(f"ดึงข้อมูล {active_ticker} ไม่ได้ ลองกดรีเฟรช หรือเปลี่ยน Timeframe"); st.stop()
df["EMA20"]=df["Close"].ewm(span=20, adjust=False).mean()
df["EMA50"]=df["Close"].ewm(span=50, adjust=False).mean()
df["TR"]=np.maximum(df["High"]-df["Low"], np.maximum(abs(df["High"]-df["Close"].shift(1)), abs(df["Low"]-df["Close"].shift(1))))
df["ATR"]=df["TR"].rolling(14).mean()
df["RSI"]=100-(100/(1+df["Close"].diff().clip(lower=0).rolling(14).mean()/df["Close"].diff().clip(upper=0).abs().rolling(14).mean().replace(0,np.nan)))
df=df.bfill().ffill()
last_yahoo=float(df["Close"].iloc[-1])
last=last_yahoo
stock_gold_text=""
# --- ทอง: ใช้ราคาตลาดหุ้นเรียลไทม์แทน Yahoo ดีเลย์ ---
if st.session_state["asset_type"]=="Gold (ทอง)" and st.session_state.get("use_realtime") and stock_gold:
    vals=[v for _,v in stock_gold]
    last=float(sum(vals)/len(vals)) if vals else last_yahoo
    stock_gold_text=" | ".join([f"{n} {v:,.2f}" for n,v in stock_gold])
    df.loc[df.index[-1],"Close"]=last
# --- Crypto: ใช้ Binance เรียลไทม์ ---
if st.session_state["asset_type"]!="Gold (ทอง)" and st.session_state.get("use_realtime"):
    rt=get_binance_realtime(active_ticker)
    if rt is not None:
        last=float(rt); df.loc[df.index[-1],"Close"]=last
atr=float(df["ATR"].iloc[-1]) if not pd.isna(df["ATR"].iloc[-1]) else last*0.005
support,resistance=calc_sr(df, int(st.session_state["sr_lookback"]))
ema20=float(df["EMA20"].iloc[-1]); ema50=float(df["EMA50"].iloc[-1]); rsi=float(df["RSI"].iloc[-1]) if not pd.isna(df["RSI"].iloc[-1]) else 50
target_profit=float(st.session_state.get("target_profit",1000.0))
gold_qty=float(st.session_state.get("gold_qty",1.0)); crypto_qty=float(st.session_state.get("crypto_qty",1.0))
# ราคาทองไทย Aurora เป็นหลัก
gold_thai_calc=(last*usdthb/31.1035)*0.965 if st.session_state["asset_type"]=="Gold (ทอง)" else 0
gold_thai_show=float(aurora["sell"]) if aurora.get("ok") and aurora.get("sell") else gold_thai_calc
price_thb=last*usdthb
# --- AI Auto Entry/TP/SL ---
if st.session_state["asset_type"]=="Gold (ทอง)":
    profit_usd=(target_profit/max(gold_qty,0.1))/(usdthb/31.1035*0.965)
else:
    profit_usd=(target_profit/max(crypto_qty,0.001)/max(usdthb,1))
if last>ema20 and last>ema50 and rsi<70:
    direction="BUY"; entry=float(support) if abs(last-support)<atr*1.5 else float(last); tp=entry+profit_usd; sl=entry-atr*float(st.session_state["sl_mult"])
elif last<ema20 and last<ema50 and rsi>30:
    direction="SELL"; entry=float(resistance) if abs(last-resistance)<atr*1.5 else float(last); tp=entry-profit_usd; sl=entry+atr*float(st.session_state["sl_mult"])
else:
    direction="WAIT - รอราคาลงมา Support"; entry=float(support); tp=entry+profit_usd; sl=entry-atr*float(st.session_state["sl_mult"])
rr=abs(tp-entry)/abs(entry-sl) if entry!=sl else 0
# AI กำไร 1000+ (ตรงกับ Entry/TP หลัก)
if st.session_state["asset_type"]=="Gold (ทอง)":
    support_thai=(support*usdthb/31.1035)*0.965; resistance_thai=(resistance*usdthb/31.1035)*0.965
    current_thai=gold_thai_show; ai_buy_thai=support_thai; ai_sell_thai=ai_buy_thai+(target_profit/max(gold_qty,0.1))
    profit_now_thai=(current_thai-ai_buy_thai)*gold_qty; ai_buy_usd=support; ai_sell_usd=support+profit_usd
else:
    ai_buy_usd=support; ai_sell_usd=support+profit_usd; ai_buy_thai=ai_buy_usd*usdthb; ai_sell_thai=ai_sell_usd*usdthb
    current_thai=last*usdthb; profit_now_thai=(last-ai_buy_usd)*usdthb*crypto_qty; support_thai=support*usdthb; resistance_thai=resistance*usdthb
is_profit_hit=profit_now_thai>=target_profit
is_near_buy=abs(last-ai_buy_usd)/max(atr,0.0001)<0.8

col_left,col_right=st.columns([1,2.2])
with col_left:
    st.markdown("### 🤖 AI แผนเทรด (คำนวณเอง)")
    color="#16a34a" if "BUY" in direction else "#dc2626" if "SELL" in direction else "#eab308"
    st.markdown(f"<div style='background:{color};color:white;padding:12px;border-radius:10px;text-align:center;font-size:22px;font-weight:700'>{direction}</div>", unsafe_allow_html=True)
    st.metric("Entry (AI)", f"{entry:,.2f}")
    st.metric("TP - ขายกำไร 1,000+", f"{tp:,.2f}")
    st.metric("SL", f"{sl:,.2f}")
    st.metric("R:R", f"1 : {rr:.2f}")
    st.metric("ATR", f"{atr:,.2f}"); st.metric("RSI", f"{rsi:.1f}")
    st.metric("Support", f"{support:,.2f}"); st.metric("Resistance", f"{resistance:,.2f}")
    st.markdown("---"); st.markdown("### 🎯 AI จุดกำไร 1,000+")
    if st.session_state.get("alert_profit"):
        if st.session_state["asset_type"]=="Gold (ทอง)":
            st.metric("AI จุดซื้อ (ทองไทย/บาท)", f"{ai_buy_thai:,.2f} ฿")
            st.metric("AI จุดขาย กำไร 1,000+", f"{ai_sell_thai:,.2f} ฿")
            st.metric("กำไรตอนนี้ (ถ้าซื้อที่ Support)", f"{profit_now_thai:,.0f} ฿")
        else:
            st.metric("AI จุดซื้อ", f"{ai_buy_usd:,.2f} USD"); st.metric("AI จุดขาย กำไร 1,000+", f"{ai_sell_usd:,.2f} USD"); st.metric("กำไรตอนนี้", f"{profit_now_thai:,.0f} ฿")
        if is_profit_hit:
            st.success(f"🎉 ถึงจุดขายแล้ว! กำไร {profit_now_thai:,.0f} ฿ เกิน {target_profit:,.0f} ฿ แล้ว ขายได้เลย!"); st.balloons()
        elif is_near_buy: st.info(f"📍 ราคาใกล้จุดซื้อ AI แล้ว ({last:,.2f}) รอซื้อที่ {ai_buy_usd:,.2f} แล้วขายที่ {ai_sell_usd:,.2f} = กำไร {target_profit:,.0f} ฿")
        else: st.caption(f"รอราคาลงมาที่จุดซื้อ {ai_buy_usd:,.2f} แล้วขายที่ {ai_sell_usd:,.2f} จะได้กำไร {target_profit:,.0f} ฿")
    st.markdown(f"**ทุน:** {float(st.session_state['capital']):,.0f} THB")
    if st.session_state["alert_on"]:
        if abs(last-support)/atr<0.5: st.warning("⚠️ ราคาใกล้ Support แล้ว!")
        if abs(resistance-last)/atr<0.5: st.warning("⚠️ ราคาใกล้ Resistance แล้ว!")
with col_right:
    st.markdown(f"### กราฟ {active_ticker} • {st.session_state['timeframe']} • {len(df)} แท่ง")
    c1,c2,c3=st.columns(3)
    c1.metric(f"{active_ticker} (USD) - ตลาดหุ้นเรียลไทม์", f"{last:,.2f}")
    if st.session_state["show_thb"]: c2.metric("ราคา THB", f"{price_thb:,.2f} ฿")
    if st.session_state["show_arr"] and st.session_state["asset_type"]=="Gold (ทอง)":
        c3.metric("ทองไทย 96.5% Aurora ขายออก", f"{gold_thai_show:,.2f} ฿")
        if aurora.get("ok"): st.caption(f"💛 Aurora ล่าสุด {aurora.get('time','')} | รับซื้อ {aurora['buy']:,.0f} ฿ | ขาย {aurora['sell']:,.0f} ฿ | ที่มา aurora.co.th ตามสมาคมค้าทองคำ | USDTHB={usdthb:.2f}")
        else: st.caption(f"USDTHB={usdthb:.2f} | คำนวณจาก GC=F = {gold_thai_calc:,.2f} ฿ (ดึง Aurora ไม่ได้ชั่วคราว)")
    if stock_gold_text and st.session_state["asset_type"]=="Gold (ทอง)":
        st.caption(f"⚡ ทองโลกเรียลไทม์จากตลาดหุ้น: {stock_gold_text} | Yahoo GC=F ดีเลย์: {last_yahoo:,.2f}")
    fig=go.Figure()
    ct=st.session_state["chart_type"]
    if ct=="Candlestick": fig.add_trace(go.Candlestick(x=df["Time"], open=df["Open"], high=df["High"], low=df["Low"], close=df["Close"], name="Price"))
    elif ct=="Line": fig.add_trace(go.Scatter(x=df["Time"], y=df["Close"], mode="lines", name="Close"))
    else: fig.add_trace(go.Ohlc(x=df["Time"], open=df["Open"], high=df["High"], low=df["Low"], close=df["Close"], name="OHLC"))
    if st.session_state["show_ema"]:
        fig.add_trace(go.Scatter(x=df["Time"], y=df["EMA20"], mode="lines", name="EMA20", line=dict(width=1)))
        fig.add_trace(go.Scatter(x=df["Time"], y=df["EMA50"], mode="lines", name="EMA50", line=dict(width=1)))
    if st.session_state["show_sr"]:
        fig.add_hline(y=support, line_dash="dash", line_color="green", annotation_text=f"Support {support:,.2f}")
        fig.add_hline(y=resistance, line_dash="dash", line_color="red", annotation_text=f"Resistance {resistance:,.2f}")
        fig.add_hline(y=entry, line_color="blue", annotation_text=f"Entry {entry:,.2f}")
        fig.add_hline(y=tp, line_color="green", annotation_text=f"TP {tp:,.2f}")
        fig.add_hline(y=sl, line_color="red", annotation_text=f"SL {sl:,.2f}")
        if st.session_state.get("alert_profit"):
            fig.add_hline(y=ai_buy_usd, line_dash="dot", line_color="blue", annotation_text=f"AI ซื้อ {ai_buy_usd:,.2f}")
            fig.add_hline(y=ai_sell_usd, line_dash="dot", line_color="purple", annotation_text=f"AI ขาย +{target_profit:,.0f}฿ {ai_sell_usd:,.2f}")
    fig.update_layout(height=520, xaxis_rangeslider_visible=True, margin=dict(l=10,r=10,t=10,b=10), dragmode="zoom")
    st.plotly_chart(fig, use_container_width=True)
    if st.session_state["show_table"]:
        st.markdown("#### ตารางข้อมูล (ล่าสุด 1000 แถว)")
        show=df.tail(1000).copy()
        cols=[c for c in ["Time","Open","High","Low","Close","EMA20","EMA50","ATR","RSI"] if c in show.columns]
        st.dataframe(show[cols].sort_values("Time", ascending=False), use_container_width=True, height=320)
st.caption("⚡ เรียลไทม์: ทองโลกดึงจากตลาดหุ้น GoldPrice.org XAU Spot + Binance PAXG + GC=F COMEX Futures รีเฟรชเองทุก 30 วิ | ทองไทยอ้างอิง Aurora ตามสมาคมค้าทองคำ | Crypto ดึงสดจาก Binance | AI คำนวณ Entry/TP/SL เอง ไม่ต้องตั้งราคาเอง")
