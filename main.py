import json
import os
from datetime import datetime, timezone, timedelta
import requests
import yfinance as yf

TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"]
MY_CHAT_ID = os.environ["MY_CHAT_ID"]
STATE_FILE = "bot_state.json"

# 1. 국내 감시 종목 (현재가 10만 원 이상 자동 제외)
WATCHLIST = {
    "317120": "라닉스",
    "131760": "파인텍",
    "065350": "신성델타테크",
    "053300": "한국정보인증",
    "047310": "파워로직스",
    "032820": "우리기술",
    "090710": "휴림로봇",
    "348340": "뉴로메카",
    "115500": "케이씨에스",
    "042510": "라온시큐어",
    "271160": "하나에어로다이내믹스",
    "498150": "엠비디",
    "0175C0": "유캐스트",
    "042660": "한화오션",
    "010140": "삼성중공업",
    "034020": "두산에너빌리티",
    "011200": "HMM",
    "028670": "팬오션",
    "035720": "카카오",
    "095500": "두산퓨얼셀",
    "022100": "포스코DX",
    "005290": "동진쎄미켐",
    "067310": "하나마이크론",
    "030520": "한글과컴퓨터",
    "316140": "우리금융지주",
    "139130": "iM금융지주",
    "068760": "셀트리온제약",
    "028300": "HLB",
    "008730": "율촌화학",
    "080220": "제주반도체",
    "394280": "오픈엣지테크놀로지",
    "399720": "가온칩스",
    "445090": "에이직랜드",
    "036930": "주성엔지니어링",
    "056080": "유진로봇",
    "117730": "티로보틱스",
    "058610": "에스피지",
    "396270": "넥스트칩",
    "177350": "베셀",
    "033100": "제룡전기",
    "451760": "컨텍",
    "099320": "쎄트렉아이",
    "298380": "에이비엘바이오",
    "121600": "나노신소재",
}

# 2. 해외(미국) 고변동성 감시 종목
US_WATCHLIST = {
    "WFF": "WF 홀딩",
    "POAS": "파오스 테크놀로지 홀딩스",
    "LFGY": "LFGY (YieldMax Crypto)",
    "TWG": "탑 웰스 그룹 홀딩",
    "RGTC": "코기 리게티 컴퓨팅",
    "EVRL": "에벌리 글로벌 홀딩스",
    "POLA": "폴라 파워",
    "EHGO": "이샬고",
    "FGL": "파운더 그룹",
    "JAGX": "재규어 헬스",
    "SPWR": "선파워",
    "GSIW": "가든 스테이지",
    "SOUN": "사운드하운드 AI",
    "BBAI": "빅베어 AI",
    "RGTI": "리게티 컴퓨팅",
    "QUBT": "퀀텀 컴퓨팅",
    "LUNR": "인튜이티브 머신스",
    "RKLB": "로켓랩",
    "PLUG": "플러그 파워",
    "LCID": "루시드 그룹",
    "PLTR": "팔란티어 테크놀로지스",
    "AI": "C3.ai",
    "TEM": "템퍼스 AI",
    "PATH": "유아이패스",
    "UPST": "업스타트 홀딩스",
    "IONQ": "아이온큐",
    "QBTS": "디웨이브 퀀텀",
    "ASTS": "AST 스페이스모바일",
    "SPCE": "버진 갤럭틱",
    "JOBY": "조비 에비에이션",
    "SMR": "뉴스케일 파워",
    "OKLO": "오클로",
    "MARA": "마라 홀딩스",
    "RIOT": "라이엇 플랫폼스",
    "CLSK": "클린스파크",
}

LEADING_MACRO_CODES = {
    "317120", "131760", "065350", "053300", "047310",
    "042660", "010140", "034020", "032820", "067310", "348340", "090710",
    "080220", "394280", "399720", "445090", "036930", "056080", "117730",
    "058610", "033100", "451760", "099320", "298380",
}
IPO_CODES = {"271160", "498150", "0175C0"}

# 넓힌 신호 범위 설정
MAX_STOCK_PRICE = 100000
MAX_BUY_KRW = 150000
MIN_DAY_RATE = 0.0           # 당일 보합·상승 전환 이상
JUMP_PCT = 0.65              # 직전 체크 대비 +0.65% 이상 돌파
OVERHEAT_PCT = 6.0           # 급등 과열 상한 상향
MIN_LEGEND_SCORE = 2         # 5대 투자왕 점수 2점 이상
MAX_RSI = 74.0               # RSI 상한 완화

TAKE_PROFIT_PCT = 3.0
STOP_LOSS_PCT = -1.5
IPO_STOP_LOSS_PCT = -1.2

KST = timezone(timedelta(hours=9))


def now_kst():
    return datetime.now(KST)


def send_telegram(text):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    try:
        requests.post(
            url,
            data={"chat_id": MY_CHAT_ID, "text": text},
            timeout=10,
        )
    except Exception as e:
        print("텔레그램 전송 실패:", e)


def load_state():
    default_state = {
        "price_history": {},
        "active_positions": {},
        "daily_tech_cache": {},
        "last_cache_date": "",
    }
    if not os.path.exists(STATE_FILE):
        return default_state
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        for k, v in default_state.items():
            data.setdefault(k, v)
        return data
    except Exception:
        return default_state


def save_state(state):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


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
    """미국 프리마켓(KST 18:00~23:30) + 정규장(KST 23:30~익일 06:05) 여부 확인"""
    now = now_kst()
    wd = now.weekday()
    hm = now.hour * 100 + now.minute
    # 월~금 KST 18:00 ~ 23:59 (프리마켓 + 정규장 초반)
    if wd in (0, 1, 2, 3, 4) and hm >= 1800:
        return True
    # 화~토 KST 00:00 ~ 06:05 (전일 미장 정규장 후반)
    if wd in (1, 2, 3, 4, 5) and hm <= 605:
        return True
    return False


def get_us_session_label():
    now = now_kst()
    hm = now.hour * 100 + now.minute
    return "프리마켓" if 1800 <= hm < 2330 else "정규장"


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

            hist = price_history.setdefault(code, [])
            diff_short = ((curr_p - hist[-1]) / hist[-1]) * 100.0 if hist else 0.0
            hist.append(curr_p)
            if len(hist) > 20:
                hist.pop(0)

            tech = daily_tech_cache.get(code, {"score": 2, "rsi": 50.0})
            if (
                day_rate >= MIN_DAY_RATE
                and JUMP_PCT <= diff_short < OVERHEAT_PCT
                and tech["score"] >= MIN_LEGEND_SCORE
                and tech["rsi"] < MAX_RSI
            ):
                tp_p = int(round(curr_p * (1 + TAKE_PROFIT_PCT / 100.0)))
                sl_p = int(round(curr_p * (1 + sl_pct / 100.0)))
                qty = max(1, int(MAX_BUY_KRW // curr_p))

                active_positions[code] = {
                    "name": name,
                    "entry": curr_p,
                    "sl_pct": sl_pct,
                }
                alerts.append(
                    f"🟢 지금 사세요 (단타 돌파) | {name}({code})\n"
                    f"   • 현재가: {int(curr_p):,}원 (전일비 {day_rate:+.2f}% / 직전대비 {diff_short:+.2f}%)\n"
                    f"   • 추천: 약 {qty}주({qty*int(curr_p):,}원) 진입 | 목표 익절 {tp_p:,}원 / 손절 {sl_p:,}원"
                )
        except Exception:
            continue

    if alerts:
        send_telegram(f"🇰🇷 [{now.strftime('%H:%M')}] 국내 자동 매수·매도 알림\n\n" + "\n\n".join(alerts))


def check_us_buy_sell(state):
    now = now_kst()
    session_label = get_us_session_label()
    alerts = []
    active_positions = state["active_positions"]

    for ticker, name in US_WATCHLIST.items():
        try:
            df = yf.download(
                ticker,
                period="2d",
                interval="5m",
                prepost=True,
                progress=False,
            )
            if df is None or len(df) < 3:
                continue
            close = df["Close"].squeeze().dropna()
            if len(close) < 2:
                continue
            curr_p = float(close.iloc[-1])
            prev_p = float(close.iloc[-2])
            if curr_p <= 0 or prev_p <= 0:
                continue
            diff_5m = ((curr_p - prev_p) / prev_p) * 100.0

            if ticker in active_positions:
                entry = float(active_positions[ticker]["entry"])
                pnl = ((curr_p - entry) / entry) * 100.0
                if pnl >= 5.0:
                    alerts.append(
                        f"🎯 미국주({session_label}) 지금 파세요 (익절) | {name}({ticker}) ${curr_p:,.2f} ({pnl:+.2f}%)"
                    )
                    del active_positions[ticker]
                elif pnl <= -2.5:
                    alerts.append(
                        f"🛑 미국주({session_label}) 지금 파세요 (손절) | {name}({ticker}) ${curr_p:,.2f} ({pnl:+.2f}%)"
                    )
                    del active_positions[ticker]
                continue

            if diff_5m >= 1.5:
                active_positions[ticker] = {"name": name, "entry": curr_p, "sl_pct": -2.5}
                alerts.append(
                    f"🟢 미국({session_label}) 급등주 진입 검토 | {name}({ticker}) ${curr_p:,.2f} (직전대비 {diff_5m:+.2f}%)\n"
                    f"   • 목표 익절: ${curr_p*1.05:,.2f} (+5%) / 손절: ${curr_p*0.975:,.2f} (-2.5%)"
                )
        except Exception:
            continue

    if alerts:
        send_telegram(
            f"🇺🇸 [{now.strftime('%H:%M')} · {session_label}] 미국 자동 매수·매도 알림\n\n"
            + "\n\n".join(alerts)
        )


def main():
    now = now_kst()
    state = load_state()
    today_str = now.strftime("%Y-%m-%d")

    if state.get("last_cache_date") != today_str:
        refresh_daily_filter(state)
        state["last_cache_date"] = today_str

    if is_kr_market_open():
        check_kr_buy_sell(state)
    elif is_us_market_open():
        check_us_buy_sell(state)
    else:
        print(f"[{now.strftime('%Y-%m-%d %H:%M:%S')}] 휴장 시간 - 대기")

    save_state(state)


if __name__ == "__main__":
    main()
