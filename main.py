from fastapi import FastAPI
from fastapi.responses import HTMLResponse
import requests
from bs4 import BeautifulSoup
from datetime import datetime, timezone, timedelta
import jpholiday  # 日本の祝日判定モジュール

app = FastAPI()
JST = timezone(timedelta(hours=+9), 'JST')

# ==========================================
# 1. 時刻表データ（データベース）
# ==========================================
def generate_dummy_timetable(start_hour, end_hour, interval):
    """テスト用のダミー時刻表"""
    times = []
    for h in range(start_hour, end_hour):
        for m in range(0, 60, interval):
            times.append(f"{h:02d}:{m:02d}")
    return times

# 平日(weekday)と土休日(weekend)を分けて定義
TIMETABLE = {
    "umeda": {
        "weekday": generate_dummy_timetable(5, 25, 10), # 平日は10分間隔
        "weekend": generate_dummy_timetable(5, 24, 15)  # 土休日は15分間隔
    },
    "takarazuka": {
        "weekday": generate_dummy_timetable(5, 25, 10),
        "weekend": generate_dummy_timetable(5, 24, 15)
    },
    "bus_ikeda": {
        "weekday": generate_dummy_timetable(6, 23, 20),
        "weekend": generate_dummy_timetable(6, 23, 30)
    },
    "bus_ishibashi": {
        "weekday": generate_dummy_timetable(6, 23, 30),
        "weekend": generate_dummy_timetable(6, 23, 40)
    }
}

# ==========================================
# 2. フロントエンド（HTML/CSS/JS）
# ==========================================
HTML_CONTENT = """
<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="UTF-8">
<title>運行情報モニタ</title>
<style>
  body { background-color: #050505; color: #ffffff; font-family: 'Meiryo', sans-serif; margin: 0; padding: 10px; overflow: hidden; display: flex; flex-direction: column; height: 95vh;}
  .board { display: flex; gap: 10px; flex: 1; margin-bottom: 10px; }
  .column { flex: 1; border: 2px solid #333; display: flex; flex-direction: column; }
  .header { padding: 10px; font-size: 1.1rem; font-weight: bold; color: #000; }
  .umeda { background-color: #cce0ff; }
  .takarazuka { background-color: #ffd9b3; }
  .bus { background-color: #ccffcc; }
  .direction { text-align: center; font-size: 1.5rem; padding: 15px 0; border-bottom: 2px solid #555; }
  .row { padding: 15px; border-bottom: 1px solid #333; flex: 1; display: flex; flex-direction: column; justify-content: center; }
  .order { font-size: 1.1rem; color: #aaa; margin-bottom: 5px; }
  .train-info { display: flex; align-items: center; justify-content: space-between; }
  .time { font-size: 3rem; font-weight: bold; font-family: monospace; letter-spacing: -2px; }
  .type { padding: 5px 10px; font-size: 1.3rem; font-weight: bold; border: 2px solid #fff; border-radius: 4px; }
  .local { background-color: #000; color: #fff; }
  .destination { font-size: 2.2rem; font-weight: bold; text-align: right; width: 100%; margin-top: 10px; }
  .ended { text-align:center; padding-top: 20px; font-size: 1.6rem; font-weight:bold; color:#ff9999; line-height: 1.5; }
  
  .ticker-wrap { width: 100%; background-color: #222; border: 2px solid #444; height: 50px; display: flex; align-items: center; overflow: hidden; position: relative; }
  .ticker-title { background-color: #ff3333; color: white; padding: 0 15px; height: 100%; display: flex; align-items: center; font-weight: bold; font-size: 1.2rem; z-index: 10; position: absolute; left: 0; }
  .ticker-title.normal { background-color: #333; color: #aaa; }
  .ticker-move { display: inline-block; white-space: nowrap; padding-left: 100%; animation: ticker 20s linear infinite; font-size: 1.3rem; font-weight: bold; color: #ffcc00; }
  .ticker-move.normal { animation: none; padding-left: 150px; color: #aaa; font-weight: normal; }
  @keyframes ticker { 0% { transform: translate3d(0, 0, 0); } 100% { transform: translate3d(-100%, 0, 0); } }
  
  #status { position: absolute; bottom: -20px; right: 15px; color: #555; font-size: 0.8rem; }
  
  /* 今日のダイヤ種別を表示するバッジ */
  #dia-type { position: absolute; top: 10px; right: 15px; background-color: #555; padding: 3px 10px; border-radius: 12px; font-size: 0.9rem; font-weight: bold; }
</style>
</head>
<body>

<div id="dia-type">--ダイヤ</div>

<div class="board">
  <div class="column" id="col-umeda">
    <div class="header umeda">宝塚本線 Takarazuka Line</div>
    <div class="direction">大阪梅田方面<br><span style="font-size:1rem;">for Osaka-umeda</span></div>
  </div>
  <div class="column" id="col-takarazuka">
    <div class="header takarazuka">宝塚本線 Takarazuka Line</div>
    <div class="direction">宝塚方面<br><span style="font-size:1rem;">for Takarazuka</span></div>
  </div>
  <div class="column" id="col-bus-ikeda">
    <div class="header bus">阪急バス Hankyu Bus</div>
    <div class="direction">池田駅 方面<br><span style="font-size:1rem;">for Ikeda Sta.</span></div>
  </div>
  <div class="column" id="col-bus-ishibashi">
    <div class="header bus">阪急バス Hankyu Bus</div>
    <div class="direction">石橋・大阪空港 方面<br><span style="font-size:1rem;">for Ishibashi / Airport</span></div>
  </div>
</div>

<div class="ticker-wrap" id="ticker-wrap">
  <div class="ticker-title normal" id="ticker-title">運行情報</div>
  <div class="ticker-move normal" id="ticker-text">平常運転</div>
</div>
<div id="status">更新待機中...</div>

<script>
async function fetchTransitData() {
    try {
        const response = await fetch('/api/transit');
        const data = await response.json();
        
        document.getElementById('dia-type').innerText = data.is_weekend ? "土休日ダイヤ" : "平日ダイヤ";
        document.getElementById('dia-type').style.backgroundColor = data.is_weekend ? "#d9534f" : "#5bc0de";

        const renderRows = (colId, dataArray, destStr) => {
            const column = document.getElementById(colId);
            const existingRows = column.querySelectorAll('.row');
            existingRows.forEach(r => r.remove());

            if (!dataArray || dataArray.length === 0) {
                const endDiv = document.createElement('div');
                endDiv.className = 'row';
                endDiv.innerHTML = '<div class="ended">本日の運行は<br>終了しました</div>';
                column.appendChild(endDiv);
                return;
            }

            dataArray.forEach((timeStr, index) => {
                const orderText = index === 0 ? "先発 1st" : "次発 2nd";
                const row = document.createElement('div');
                row.className = 'row';
                row.innerHTML = `
                    <div class="order">${orderText}</div>
                    <div class="train-info">
                        <div class="time">${timeStr}</div>
                        <div class="type local">路 線</div>
                    </div>
                    <div class="destination">${destStr}</div>
                `;
                column.appendChild(row);
            });
        };

        renderRows('col-umeda', data.umeda, '大阪梅田');
        renderRows('col-takarazuka', data.takarazuka, '宝塚');
        renderRows('col-bus-ikeda', data.bus_ikeda, '池田駅');
        renderRows('col-bus-ishibashi', data.bus_ishibashi, '石橋・空港');
        
        const tickerTitle = document.getElementById('ticker-title');
        const tickerText = document.getElementById('ticker-text');
        if (data.status_info !== "平常運転") {
            tickerTitle.className = "ticker-title";
            tickerText.className = "ticker-move";
            tickerText.innerText = data.status_info;
        } else {
            tickerTitle.className = "ticker-title normal";
            tickerText.className = "ticker-move normal";
            tickerText.innerText = "現在、遅延等の情報はありません。";
        }
        
        document.getElementById('status').innerText = `最終更新: ${data.updated_at}`;
    } catch (error) {
        console.error(error);
    }
}

fetchTransitData();
setInterval(fetchTransitData, 10000);
</script>
</body>
</html>
"""

# ==========================================
# 3. バックエンド処理
# ==========================================
def get_logical_date():
    """現在の時刻から「運行ダイヤ上の日付」を返す（午前0時〜3時は前日扱い）"""
    now = datetime.now(JST)
    if now.hour < 4:
        return now - timedelta(days=1)
    return now

def is_weekend_or_holiday(dt):
    """指定した日付が土日または日本の祝日かどうかを判定"""
    if dt.weekday() >= 5: # 5:土曜, 6:日曜
        return True
    if jpholiday.is_holiday(dt.date()):
        return True
    return False

def get_today_timetable(timetable_dict):
    """今日のダイヤ種別に応じた時刻表リストを取得"""
    logical_date = get_logical_date()
    if is_weekend_or_holiday(logical_date):
        return timetable_dict["weekend"]
    else:
        return timetable_dict["weekday"]

def get_next_two_departures(timetable_list):
    """現在時刻と比較して、直近の2本の出発時刻を取得する"""
    now = datetime.now(JST)
    now_minutes = now.hour * 60 + now.minute
    
    if now.hour < 4:
        now_minutes += 24 * 60

    future_times = []
    for t in timetable_list:
        h_str, m_str = t.split(":")
        h, m = int(h_str), int(m_str)
        t_minutes = h * 60 + m
        
        if h < 4:
            t_minutes += 24 * 60
            
        if t_minutes > now_minutes:
            future_times.append(t)
            
    return future_times[:2]

def get_railway_status():
    url = "https://transit.yahoo.co.jp/diainfo/284/0"
    headers = {"User-Agent": "Mozilla/5.0"}
    try:
        res = requests.get(url, headers=headers, timeout=5)
        soup = BeautifulSoup(res.text, "html.parser")
        trouble_dd = soup.find("dd", class_="trouble")
        if trouble_dd:
            return f"【阪急宝塚線】{trouble_dd.get_text(strip=True)}"
        return "平常運転"
    except Exception:
        return "平常運転"

@app.get("/api/transit")
def read_transit_info():
    logical_date = get_logical_date()
    is_weekend = is_weekend_or_holiday(logical_date)
    
    return {
        "umeda": get_next_two_departures(get_today_timetable(TIMETABLE["umeda"])),
        "takarazuka": get_next_two_departures(get_today_timetable(TIMETABLE["takarazuka"])),
        "bus_ikeda": get_next_two_departures(get_today_timetable(TIMETABLE["bus_ikeda"])),
        "bus_ishibashi": get_next_two_departures(get_today_timetable(TIMETABLE["bus_ishibashi"])),
        "is_weekend": is_weekend,
        "status_info": get_railway_status(),
        "updated_at": datetime.now(JST).strftime('%H:%M:%S')
    }

@app.get("/")
def read_root():
    return HTMLResponse(content=HTML_CONTENT)