import os
import json
import time
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
import requests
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

# ODPT APIキー（環境変数から取得）
ODPT_API_KEY = os.getenv("ODPT_API_KEY", "")

# 運行情報キャッシュ設定（60秒間保持）
_status_cache = {
    "text": "平常運転",
    "timestamp": 0.0
}
CACHE_TTL_SECONDS = 60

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
    """
    公共交通オープンデータセンター（ODPT）APIから阪急宝塚線の運行情報を取得する（60秒キャッシュ付き）
    """
    if not ODPT_API_KEY:
        print("[ODPT警告] 環境変数 ODPT_API_KEY が設定されていません。")
        return "平常運転"

    now_ts = time.time()
    # キャッシュ有効期限内ならAPIを叩かず即座に返す
    if now_ts - _status_cache["timestamp"] < CACHE_TTL_SECONDS:
        return _status_cache["text"]

    url = "https://api.odpt.org/api/v4/odpt:TrainInformation"
    params = {
        "odpt:operator": "odpt.Operator:Hankyu",
        "acl:consumerKey": ODPT_API_KEY
    }

    try:
        res = requests.get(url, params=params, timeout=5)
        if res.status_code != 200:
            print(f"[ODPT APIエラー] ステータスコード: {res.status_code}")
            return _status_cache["text"]

        data_list = res.json()
        result_text = "平常運転"

        for item in data_list:
            # 宝塚線のレコードを抽出
            if item.get("odpt:railway") == "odpt.Railway:Hankyu.Takarazuka":
                status_obj = item.get("odpt:trainInformationStatus", {})
                text_obj = item.get("odpt:trainInformationText", {})

                status_ja = status_obj.get("ja", "") if isinstance(status_obj, dict) else str(status_obj)
                text_ja = text_obj.get("ja", "") if isinstance(text_obj, dict) else str(text_obj)

                # ステータスが存在し「平常」が含まれない場合
                if status_ja and "平常" not in status_ja:
                    result_text = f"【阪急宝塚線】{status_ja}：{text_ja}" if text_ja else f"【阪急宝塚線】{status_ja}"
                    break

                # 本文に異常系の文言がある場合
                if text_ja and "平常" not in text_ja:
                    result_text = f"【阪急宝塚線】{text_ja}"
                    break

        # キャッシュを更新
        _status_cache["text"] = result_text
        _status_cache["timestamp"] = now_ts
        return result_text

    except Exception as e:
        print(f"[ODPT通信例外]: {e}")
        return _status_cache["text"]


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