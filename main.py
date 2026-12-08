def get_naver_basic(code):
    url = f"https://m.stock.naver.com/api/stock/{code}/basic"
    headers = {"User-Agent": "Mozilla/5.0"}
    res = requests.get(url, headers=headers, timeout=8).json()
    name = res.get("stockName", WATCHLIST.get(code, code))
    price_str = str(res.get("closePrice", "0")).replace(",", "").strip()
    rate_str = str(res.get("fluctuationsRatio", "0")).replace("%", "").strip()
    return name, float(price_str), float(rate_str)


def refresh_daily_filter(state):
    new_cache = {}
    for code in WATCHLIST:
        for suffix in (".KS", ".KQ"):
            try:
                df = yf.download(f"{code}{suffix}", period="3mo", interval="1d", progress=False)
                if df is not None and len(df) >= 20:
                    close = df["Close"].squeeze().dropna()
                    vol = df["Volume"].squeeze().dropna()
                    c_last = float(close.iloc[-1])
                    ma20 = float(close.rolling(20).mean().iloc[-1])
                    ma60 = float(close.rolling(60).mean().iloc[-1]) if len(close) >= 60 else ma20
                    disp20 = (c_last / ma20) * 100.0 if ma20 > 0 else 100.0

                    delta = close.diff()
                    gain = delta.clip(lower=0).rolling(14).mean()
                    loss = (-delta.clip(upper=0)).rolling(14).mean()
                    rs = gain / loss.replace(0, 1e-9)
                    rsi = float((100 - (100 / (1 + rs))).iloc[-1])
                    v_ratio = (float(vol.iloc[-1]) / max(float(vol.iloc[-2]), 1.0)) * 100.0

                    score = 0
                    if c_last >= ma60 and ma20 >= ma60:
                        score += 1
                    if 96.0 <= disp20 <= 114.0:
                        score += 1
                    if v_ratio >= 115.0:
                        score += 1
                    if 35.0 <= rsi <= 72.0:
                        score += 1
                    if code in LEADING_MACRO_CODES and c_last >= ma20:
                        score += 1

                    new_cache[code] = {"score": score, "rsi": round(rsi, 1)}
                    break
            except Exception:
                continue
    state["daily_tech_cache"] = new_cache


def is_kr_market_open():
    now = now_kst()
    if now.weekday() >= 5:
        return False
    hm = now.hour * 100 + now.minute
    return 900 <= hm <= 1535


def is_us_market_open():
    now = now_kst()
    wd = now.weekday()
    hm = now.hour * 100 + now.minute
    if wd in (0, 1, 2, 3, 4) and hm >= 2330:
        return True
    if wd in (1, 2, 3, 4, 5) and hm <= 600:
        return True
    return False


def check_kr_buy_sell(state):
    now = now_kst()
    alerts = []
    price_history = state["price_history"]
    active_positions = state["active_positions"]
    daily_tech_cache = state["daily_tech_cache"]

    for code, name in WATCHLIST.items():
        try:
            _, curr_p, day_rate = get_naver_basic(code)
            if curr_p <= 0 or curr_p >= MAX_STOCK_PRICE:
                continue

            sl_pct = IPO_STOP_LOSS_PCT if code in IPO_CODES else STOP_LOSS_PCT

            if code in active_positions:
                pos = active_positions[code]
                entry = float(pos["entry"])
                pnl = ((curr_p - entry) / entry) * 100.0
                if pnl >= TAKE_PROFIT_PCT:
                    alerts.append(
                        f"🎯 지금 파세요 (익절) | {name}({code})\n"
                        f"   • 현재가: {int(curr_p):,}원 (진입가 {int(entry):,}원 대비 {pnl:+.2f}% 수익!)"
                    )
                    del active_positions[code]
                elif pnl <= float(pos["sl_pct"]):
                    alerts.append(
                        f"🛑 지금 파세요 (손절) | {name}({code})\n"
                        f"   • 현재가: {int(curr_p):,}원 (진입가 {int(entry):,}원 대비 {pnl:+.2f}% 손절선 이탈)"
                    )
                    del active_positions[code]
                continue
