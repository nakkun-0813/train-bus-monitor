import json
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
import requests
from bs4 import BeautifulSoup
from datetime import datetime, timezone, timedelta
import jpholiday

app = FastAPI()
JST = timezone(timedelta(hours=+9), 'JST')

# ==========================================
# 0. パス解決 & 設定読み込み
# ==========================================
BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
TEMPLATES_DIR = BASE_DIR / "templates"
TIMETABLE_PATH = BASE_DIR / "timetable.json"

STATIC_DIR.mkdir(parents=True, exist_ok=True)
TEMPLATES_DIR.mkdir(parents=True, exist_ok=True)

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

# 時刻表JSONの読み込み
with open(TIMETABLE_PATH, "r", encoding="utf-8") as f:
    TIMETABLE = json.load(f)

# デフォルトの移動時間（徒歩分数）
WALK_TIME_STATION = 15  # 池田駅まで徒歩15分
WALK_TIME_BUS = 5       # バス停（五月山公園・大広寺）まで徒歩5分


# ==========================================
# 1. バックエンド処理
# ==========================================
def get_logical_date():
    now = datetime.now(JST)
    if now.hour < 4:
        return now - timedelta(days=1)
    return now


def is_weekend_or_holiday(dt):
    if dt.weekday() >= 5:
        return True
    if jpholiday.is_holiday(dt.date()):
        return True
    return False


def get_today_timetable(timetable_dict):
    logical_date = get_logical_date()
    if is_weekend_or_holiday(logical_date):
        return timetable_dict["weekend"]
    return timetable_dict["weekday"]


def get_next_two_departures(timetable_list, default_dest, default_kind, offset_minutes=0):
    now = datetime.now(JST)
    target_minutes = now.hour * 60 + now.minute + offset_minutes

    if now.hour < 4:
        target_minutes += 24 * 60

    total_count = len(timetable_list)
    future_times = []

    for idx, t_data in enumerate(timetable_list):
        parts = t_data.split(":")
        h_str = parts[0]
        m_str = parts[1]

        dest = parts[2] if len(parts) >= 3 and parts[2] != "" else default_dest
        kind = parts[3] if len(parts) >= 4 and parts[3] != "" else default_kind

        h, m = int(h_str), int(m_str)
        t_minutes = h * 60 + m

        if h < 4:
            t_minutes += 24 * 60

        if t_minutes > target_minutes:
            is_last = (idx == total_count - 1)
            future_times.append({
                "time": f"{h_str}:{m_str}",
                "dest": dest,
                "type": kind,
                "is_last": is_last,
                "is_closed": False
            })

    return future_times[:2]


def get_railway_status():
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
        "Accept-Language": "ja,en-US;q=0.7,en;q=0.3"
    }

    # 1. プライマリ：Yahoo!路線情報（近畿エリア一覧から宝塚線を抽出）
    try:
        url_yahoo_area = "https://transit.yahoo.co.jp/diainfo/area/6"
        res = requests.get(url_yahoo_area, headers=headers, timeout=5)
        if res.status_code == 200:
            soup = BeautifulSoup(res.text, "html.parser")
            trouble_table = soup.find("div", class_="elmTblData")
            if trouble_table:
                for row in trouble_table.find_all("tr"):
                    row_text = row.get_text()
                    if "宝塚線" in row_text or "宝塚本線" in row_text:
                        cols = row.find_all("td")
                        if len(cols) >= 2:
                            status_kind = cols[0].get_text(strip=True)
                            detail = cols[1].get_text(strip=True)
                            return f"【阪急宝塚線】{status_kind}：{detail}"
    except Exception as e:
        print(f"[Yahooエリア取得エラー]: {e}")

    # 2. セカンダリ：Yahoo!宝塚線 単独ページ
    try:
        url_yahoo_line = "https://transit.yahoo.co.jp/diainfo/284/0"
        res_line = requests.get(url_yahoo_line, headers=headers, timeout=5)
        if res_line.status_code == 200:
            soup_line = BeautifulSoup(res_line.text, "html.parser")
            box = soup_line.find("div", id="mdServiceStatus")
            if box:
                dt = box.find("dt")
                dd = box.find("dd")
                title = dt.get_text(strip=True) if dt else ""
                detail = dd.get_text(strip=True) if dd else ""
                if title and "平常" not in title:
                    return f"【阪急宝塚線】{title}：{detail}" if detail else f"【阪急宝塚線】{title}"
    except Exception as e:
        print(f"[Yahoo単独エラー]: {e}")

    # 3. バックアップ：阪急公式運行情報
    try:
        url_hankyu = "https://www.hankyu.co.jp/railinfo/index.html"
        res_h = requests.get(url_hankyu, headers=headers, timeout=5)
        if res_h.status_code == 200:
            soup_h = BeautifulSoup(res_h.text, "html.parser")
            body_text = soup_h.get_text()
            if "宝塚線" in body_text and any(w in body_text for w in ["遅れ", "見合わせ", "運休", "事故", "運転見合わせ"]):
                for tag in soup_h.find_all(["div", "p", "li"]):
                    txt = tag.get_text(strip=True)
                    if "宝塚線" in txt and ("遅れ" in txt or "見合わせ" in txt or "事故" in txt):
                        return f"【公式情報】{txt}"
    except Exception as e:
        print(f"[阪急公式エラー]: {e}")

    return "平常運転"


# ==========================================
# 2. エンドポイント定義
# ==========================================
@app.get("/api/transit")
def read_transit_info(walk_station: int = WALK_TIME_STATION, walk_bus: int = WALK_TIME_BUS):
    logical_date = get_logical_date()
    is_weekend = is_weekend_or_holiday(logical_date)

    walk_station = max(0, min(30, walk_station))
    walk_bus = max(0, min(15, walk_bus))

    return {
        "umeda": get_next_two_departures(get_today_timetable(TIMETABLE["umeda"]), "大阪梅田", "普通", walk_station),
        "takarazuka": get_next_two_departures(get_today_timetable(TIMETABLE["takarazuka"]), "宝塚", "普通", walk_station),
        "bus_ikeda": get_next_two_departures(get_today_timetable(TIMETABLE["bus_ikeda"]), "阪急池田駅", "路線", walk_bus),
        "bus_ishibashi": get_next_two_departures(get_today_timetable(TIMETABLE["bus_ishibashi"]), "阪急石橋北口", "路線", walk_bus),
        "is_weekend": is_weekend,
        "status_info": get_railway_status(),
        "updated_at": datetime.now(JST).strftime('%H:%M:%S')
    }


@app.api_route("/", methods=["GET", "HEAD"])
async def read_root(request: Request):
    index_file = TEMPLATES_DIR / "index.html"
    if index_file.exists():
        return templates.TemplateResponse(request=request, name="index.html")

    return HTMLResponse(
        "<h1>運行情報モニタ</h1><p>templates/index.html が見つかりません。</p>",
        status_code=200
    )