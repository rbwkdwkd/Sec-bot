import json
import os
import subprocess
from datetime import datetime, timezone, timedelta
import requests
import yfinance as yf

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "")
MY_CHAT_ID = os.environ.get("MY_CHAT_ID", "")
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

# 관리종목·과열 필터 및 신호 파라미터
MAX_STOCK_PRICE = 100000
MAX_BUY_KRW = 150000
MIN_DAY_RATE = 0.0           # 당일 보합·상승 전환 이상
JUMP_PCT = 0.65              # 직전 체크 대비 +0.65% 이상 돌파
OVERHEAT_PCT = 6.0           # 국내 급등 과열 상한
US_MAX_JUMP_PCT = 15.0       # 미국 당일/단기 초과열 추격 차단 상한
US_MIN_JUMP_PCT = 1.5        # 미국 5분봉 돌파 하한
MIN_LEGEND_SCORE = 2         # 5대 투자자 점수 2점 이상
MAX_RSI = 74.0               # RSI 상한
BLOCK_MANAGED_STOCKS = True  # 관리종목 진입 차단

TAKE_PROFIT_PCT = 3.0
STOP_LOSS_PCT = -1.5
IPO_STOP_LOSS_PCT = -1.2
US_TAKE_PROFIT_PCT = 5.0
US_STOP_LOSS_PCT = -2.5

KST = timezone(timedelta(hours=9))


def now_kst():
    return datetime.now(KST)


def send_telegram(text):
    if not TELEGRAM_TOKEN or not MY_CHAT_ID:
        print("[텔레그램 미설정] 출력 내용:\n", text)
        return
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
        "portfolio_context": {
            "total_principal_krw": 62770000,
            "approx_unrealized_loss_krw": 29290000,
            "top_holdings": [
                {"name": "레몬헬스케어", "code": "365660", "avg_price": 6018, "principal_krw": 20220770},
                {"name": "포스코DX", "code": "022100", "avg_price": 38443, "principal_krw": 17453122},
                {"name": "에코프로", "code": "086520", "avg_price": 168409, "principal_krw": 14819992},
                {"name": "NAVER", "code": "035420", "avg_price": 256500, "principal_krw": 6156000},
                {"name": "HPSP", "code": "403870", "avg_price": 55500, "principal_krw": 1998000},
            ],
        },
        "blocked_codes": [],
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
    """네이버 모바일 기본 시세 및 관리종목 여부 조회"""
    url = f"https://m.stock.naver.com/api/stock/{code}/basic"
    headers = {"User-Agent": "Mozilla/5.0"}
    res = requests.get(url, headers=headers, timeout=8).json()
    name = res.get("stockName", WATCHLIST.get(code, code))
    price_str = str(res.get("closePrice", "0")).replace(",", "").strip()
    rate_str = str(res.get("fluctuationsRatio", "0")).replace("%", "").strip()

    raw_blob = json.dumps(res, ensure_ascii=False)
    is_managed = bool(
        res.get("isManaged")
        or res.get("adminItemYn") in ("Y", True)
        or "관리종목" in raw_blob
    )
    return name, float(price_str), float(rate_str), is_managed


def is_filtered_out(code, name, day_rate, diff_short, tech, state, is_managed=False):
    """관리종목 및 단기 과열 추격 필터"""
    blocked_codes = set(state.get("blocked_codes", []))
    if BLOCK_MANAGED_STOCKS and (is_managed or code in blocked_codes or "관리" in name):
        return True, "관리종목/차단목록 제외"
    if day_rate >= OVERHEAT_PCT or diff_short >= OVERHEAT_PCT:
        return True, f"당일/단기 과열({max(day_rate, diff_short):.2f}% >= {OVERHEAT_PCT}%) 추격 차단"
    if float(tech.get("rsi", 50.0)) >= MAX_RSI:
        return True, f"RSI 과열({tech.get('rsi')} >= {MAX_RSI})"
    if int(tech.get("score", 0)) < MIN_LEGEND_SCORE:
        return True, f"5대 투자자 점수 미달({tech.get('score')} < {MIN_LEGEND_SCORE})"
    return False, "통과"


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
    if wd in (0, 1, 2, 3, 4) and hm >= 1800:
        return True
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
            _, curr_p, day_rate, is_managed = get_naver_basic(code)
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
            blocked, _ = is_filtered_out(code, name, day_rate, diff_short, tech, state, is_managed)
            if blocked:
                continue

            if day_rate >= MIN_DAY_RATE and diff_short >= JUMP_PCT:
                tp_p = int(round(curr_p * (1 + TAKE_PROFIT_PCT / 100.0)))
                sl_p = int(round(curr_p * (1 + sl_pct / 100.0)))
                qty = max(1, int(MAX_BUY_KRW // curr_p))

                active_positions[code] = {
                    "name": name,
                    "entry": curr_p,
                    "sl_pct": sl_pct,
                }
                alerts.append(
                    f"🟢 지금 사세요 (단타 돌파·필터통과) | {name}({code})\n"
                    f"   • 현재가: {int(curr_p):,}원 (전일비 {day_rate:+.2f}% / 직전대비 {diff_short:+.2f}% / 5대점수 {tech['score']}점 / RSI {tech['rsi']})\n"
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
    blocked_codes = set(state.get("blocked_codes", []))

    for ticker, name in US_WATCHLIST.items():
        if BLOCK_MANAGED_STOCKS and ticker in blocked_codes:
            continue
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
                if pnl >= US_TAKE_PROFIT_PCT:
                    alerts.append(
                        f"🎯 미국주({session_label}) 지금 파세요 (익절) | {name}({ticker}) ${curr_p:,.2f} ({pnl:+.2f}%)"
                    )
                    del active_positions[ticker]
                elif pnl <= US_STOP_LOSS_PCT:
                    alerts.append(
                        f"🛑 미국주({session_label}) 지금 파세요 (손절) | {name}({ticker}) ${curr_p:,.2f} ({pnl:+.2f}%)"
                    )
                    del active_positions[ticker]
                continue

            # 초단기 과열 추격 차단
            if US_MIN_JUMP_PCT <= diff_5m < US_MAX_JUMP_PCT:
                active_positions[ticker] = {"name": name, "entry": curr_p, "sl_pct": US_STOP_LOSS_PCT}
                alerts.append(
                    f"🟢 미국({session_label}) 급등주 진입 검토 | {name}({ticker}) ${curr_p:,.2f} (직전대비 {diff_5m:+.2f}%)\n"
                    f"   • 목표 익절: ${curr_p*(1 + US_TAKE_PROFIT_PCT/100):,.2f} (+{US_TAKE_PROFIT_PCT}%) / 손절: ${curr_p*(1 + US_STOP_LOSS_PCT/100):,.2f} ({US_STOP_LOSS_PCT}%)"
                )
        except Exception:
            continue

    if alerts:
        send_telegram(
            f"🇺🇸 [{now.strftime('%H:%M')} · {session_label}] 미국 자동 매수·매도 알림\n\n"
            + "\n\n".join(alerts)
        )


def build_aihf_summary_prompt(raw_result=""):
    return f"""방금 aihf 에서 나온 결과(아래에 붙여넣음)를 정리해줘.
내 계좌는 총 매수원금 약 6,277만 원, 평가손실 약 2,929만 원대이며 레몬헬스케어·에코프로·포스코DX·NAVER 편중도가 높고 관리종목/과열 추격은 배제하는 기준을 쓰고 있어.
- 버핏, 멍거, 린치, 그레이엄, 드러켄밀러가 각각 사자/팔자/관망 중 무엇인지 표로
- 각자 그렇게 본 근거를 한 줄씩, 숫자가 있으면 숫자 그대로
- 의견이 갈렸다면 어느 쪽 근거가 더 탄탄한지, 내가 추가로 확인해야 할 것 3가지
- 투자 조언처럼 단정하지 말고, 판단에 필요한 정보만

[결과 붙여넣기]
{raw_result}
"""


def build_morning_briefing_prompt(tickers=None):
    target_list = tickers or ["레몬헬스케어", "에코프로", "포스코DX", "NAVER", "HPSP"]
    joined = ", ".join(target_list)
    return f"""모닝 브리핑 해줘. 관심 종목: {joined}
(관리종목 및 단기 과열 급등주는 보수적으로 점검하고, 포지션 집중 리스크를 함께 감안해줘.)

종목마다 한 줄씩 표로:
- 어제 종가와 등락률
- 핵심 가격대(가까운 지지선 / 저항선)
- 어제와 비교해 달라진 점(거래량, 이동평균, RSI 중 눈에 띄는 것)
- 오늘 체크할 뉴스나 일정이 있으면 한 줄

표 아래에는
- 밤사이 미국 시장(나스닥, S&P500), 환율, 미국 10년물 금리 한 줄 요약
- 오늘 제일 주의해야 할 종목 1개와 이유
트레이딩뷰가 연결돼 있으면 각 종목 차트에 지지선·저항선을 수평선으로 그려줘.
"""


def build_research_prompt(company="○○", ticker="○○"):
    return f"""너는 내 개인 주식 리서치 팀이야. 종목 '{company}'(티커: {ticker})를 아래 순서대로 분석해줘.
모든 숫자에는 출처와 기준 날짜를 달고, 모르는 숫자는 지어내지 말고 "확인 필요"라고 써줘.

1. 한 줄 요약
- 이 회사가 무엇으로 돈을 버는지, 지금 시장이 이 회사를 어떻게 보는지 두 문장으로.

2. 재무제표
- 최근 4개 분기 매출, 영업이익, 순이익, 영업이익률 추이를 표로.
- 부채비율, 현금흐름(영업·잉여), 재고 변화 중 눈에 띄는 것만.

3. 밸류에이션
- PER, PBR, EV/EBITDA를 같은 업종 3개 회사와 비교한 표.
- 지금 가격이 싼지 비싼지, 그렇게 보는 이유와 반대 근거를 같이.

4. 뉴스·공시
- 최근 30일 뉴스와 공시 중 주가에 영향을 줄 만한 것 5개. 긍정/부정/중립으로 나눠서.

5. 거시 환경
- 금리, 환율, 업종 경기가 이 회사에 유리한지 불리한지. 근거 한 줄씩.

6. 차트·지표
- 지지선과 저항선 가격, 20일·60일 이동평균 위치, RSI, 거래량 변화.
- 추세가 상승/하락/횡보 중 무엇인지.

7. 강세론 vs 약세론
- 사야 한다는 쪽 근거 3개, 팔아야 한다는 쪽 근거 3개를 서로 반박하게 토론시켜줘.
- 토론이 끝나면 어느 쪽이 근거가 더 탄탄했는지 판정.

8. 월가 전설 관점
- 버핏(해자·현금흐름), 멍거(합리적 가격), 린치(성장), 그레이엄(안전마진), 드러켄밀러(거시 흐름) 관점에서 각각 사자/팔자/관망과 이유 한 줄.
- 5명 의견이 몇 대 몇으로 갈렸는지.

9. 리스크 점검
- 이 종목에서 손실이 날 수 있는 시나리오 3개와, 그 신호가 미리 보이면 무엇으로 알 수 있는지.
- 의견이 크게 갈리면 현금 비중을 늘리는 게 나은지 판단 근거.

10. 내가 할 일
- 내 판단 전에 직접 확인해야 할 것 3가지.
- 지금 살 거라면 / 이미 가지고 있다면 / 관심만 있다면, 각각 무엇을 지켜봐야 하는지.

마지막에 "이 분석은 참고용이며 투자 판단과 책임은 본인에게 있습니다"를 꼭 붙여줘.
"""


def check_local_tools_status():
    """로컬 환경에서 aihf, tradingagents, tradingview-mcp 연결 상태를 점검"""
    aihf_ok = subprocess.run(["which", "aihf"], capture_output=True, text=True).returncode == 0
    ta_ok = subprocess.run(["which", "tradingagents"], capture_output=True, text=True).returncode == 0
    tv_ok = False
    try:
        r = requests.get("http://127.0.0.1:9222/json/version", timeout=2)
        tv_ok = r.status_code == 200
    except Exception:
        tv_ok = False
    return {"aihf": aihf_ok, "tradingagents": ta_ok, "tradingview_9222": tv_ok}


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
