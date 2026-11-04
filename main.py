from fastapi import FastAPI
from fastapi.responses import HTMLResponse
import requests
from bs4 import BeautifulSoup
import urllib.parse
from datetime import datetime

app = FastAPI()

# --- HTMLコードをPythonの文字列として定義 ---
HTML_CONTENT = """
<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="UTF-8">
<title>運行情報モニタ</title>
<style>
  body { background-color: #050505; color: #ffffff; font-family: 'Meiryo', sans-serif; margin: 0; padding: 10px; overflow: hidden; }
  .board { display: flex; gap: 15px; height: 95vh; }
  .column { flex: 1; border: 2px solid #333; display: flex; flex-direction: column; }
  
  .header { padding: 10px; font-size: 1.2rem; font-weight: bold; color: #000; }
  .umeda { background-color: #cce0ff; }
  .takarazuka { background-color: #ffd9b3; }
  .bus { background-color: #ccffcc; }
  
  .direction { text-align: center; font-size: 1.8rem; padding: 15px 0; border-bottom: 2px solid #555; }
  .row { padding: 15px; border-bottom: 1px solid #333; flex: 1; }
  .order { font-size: 1.2rem; color: #aaa; margin-bottom: 5px; }
  
  .train-info { display: flex; align-items: center; justify-content: space-between; }
  .time { font-size: 3.5rem; font-weight: bold; font-family: monospace; letter-spacing: -2px; }
  
  .type { padding: 5px 15px; font-size: 1.5rem; font-weight: bold; border: 2px solid #fff; border-radius: 4px; }
  .local { background-color: #000; color: #fff; }
  
  .destination { font-size: 2.5rem; font-weight: bold; text-align: right; width: 100%; margin-top: 10px; }
  
  #status { position: absolute; bottom: 5px; right: 15px; color: #555; font-size: 0.9rem; }
</style>
</head>
<body>

<div class="board">
  <div class="column">
    <div class="header umeda">宝塚本線 Takarazuka Line</div>
    <div class="direction">大阪梅田方面<br><span style="font-size:1rem;">for Osaka-umeda</span></div>
    <div class="row">
      <div class="order">先発 1st</div>
      <div class="train-info"><div class="time">--:--</div><div class="type local">普 通</div></div>
      <div class="destination">大阪梅田</div>
    </div>
    <div class="row">
      <div class="order">次発 2nd</div>
      <div class="train-info"><div class="time">--:--</div><div class="type local">普 通</div></div>
      <div class="destination">大阪梅田</div>
    </div>
  </div>

  <div class="column">
    <div class="header takarazuka">宝塚本線 Takarazuka Line</div>
    <div class="direction">宝塚方面<br><span style="font-size:1rem;">for Takarazuka</span></div>
    <div class="row">
      <div class="order">先発 1st</div>
      <div class="train-info"><div class="time">--:--</div><div class="type local">普 通</div></div>
      <div class="destination">宝塚</div>
    </div>
    <div class="row">
      <div class="order">次発 2nd</div>
      <div class="train-info"><div class="time">--:--</div><div class="type local">普 通</div></div>
      <div class="destination">宝塚</div>
    </div>
  </div>

  <div class="column">
    <div class="header bus">阪急バス Hankyu Bus</div>
    <div class="direction">五月山公園・大広寺<br><span style="font-size:1rem;">from Satsukiyama-koen/Daikoji</span></div>
    <div class="row">
      <div class="order">先発 1st</div>
      <div class="train-info"><div class="time" style="font-size:2.5rem;">取得中</div><div class="type local">路 線</div></div>
      <div class="destination">--</div>
    </div>
    <div class="row">
      <div class="order">次発 2nd</div>
      <div class="train-info"><div class="time" style="font-size:2.5rem;">取得中</div><div class="type local">路 線</div></div>
      <div class="destination">--</div>
    </div>
  </div>
</div>

<div id="status">更新待機中...</div>

<script>
async function fetchTransitData() {
    try {
        const response = await fetch('/api/transit');
        const data = await response.json();
        
        const updateRows = (selector, dataArray, isBus = false) => {
            const rows = document.querySelectorAll(selector);
            dataArray.forEach((info, index) => {
                if (rows[index]) {
                    if (isBus) {
                        rows[index].querySelector('.time').innerText = info.time;
                        rows[index].querySelector('.destination').innerText = info.destination;
                    } else {
                        rows[index].querySelector('.time').innerText = info.split('発')[0].trim();
                    }
                }
            });
        };

        updateRows('.column:nth-child(1) .row', data.umeda);
        updateRows('.column:nth-child(2) .row', data.takarazuka);
        updateRows('.column:nth-child(3) .row', data.bus, true);
        
        document.getElementById('status').innerText = `最終更新: ${data.updated_at}`;
    } catch (error) {
        document.getElementById('status').innerText = 'データ取得エラー';
        console.error("データの取得に失敗しました", error);
    }
}

fetchTransitData();
setInterval(fetchTransitData, 60000);
</script>
</body>
</html>
"""

def get_train_times(from_station, to_station):
    """Yahoo!乗換案内から直近の出発時刻を取得"""
    base_url = "https://transit.yahoo.co.jp/search/result"
    params = {
        "from": from_station,
        "to": to_station,
        "type": 1,
        "ticket": "ic",
        "al": 1, "shin": 1, "ex": 1, "hb": 1, "lb": 1, "sr": 1
    }
    url = f"{base_url}?{urllib.parse.urlencode(params)}"
    headers = {"User-Agent": "Mozilla/5.0"}
    
    try:
        response = requests.get(url, headers=headers, timeout=10)
        soup = BeautifulSoup(response.text, "html.parser")
        results = []
        for route in soup.find_all("div", class_="routeSummary", limit=2):
            time_elem = route.find("div", class_="routeSummary__time")
            if time_elem:
                results.append(" ".join(time_elem.text.split()))
        return results
    except Exception as e:
        print(f"Train fetch error: {e}")
        return []

def get_bus_approach_info(target_url):
    """阪急バスのWebサイトから接近状況を取得"""
    if not target_url or target_url == "ここに接近情報のURLを入力してください":
        return []
        
    headers = {"User-Agent": "Mozilla/5.0"}
    try:
        response = requests.get(target_url, headers=headers, timeout=10)
        soup = BeautifulSoup(response.content, "html.parser")
        bus_info_list = []
        
        for row in soup.find_all("tr"):
            cols = row.find_all("td")
            if len(cols) >= 2:
                dest = cols[0].get_text(strip=True)
                time_text = cols[1].get_text(strip=True)
                
                if "行" in dest or "分" in time_text or "通過" in time_text:
                    bus_info_list.append({
                        "destination": dest,
                        "time": time_text
                    })
        return bus_info_list[:2]
    except Exception as e:
        print(f"Bus fetch error: {e}")
        return []

@app.get("/api/transit")
def read_transit_info():
    """フロントエンド用のJSONデータを生成して配信"""
    # ユーザー設定: 五月山公園・大広寺の接近情報ページURLを設定してください
    bus_target_url = "ここに接近情報のURLを入力してください" 
    
    return {
        "umeda": get_train_times("池田(大阪府)", "大阪梅田(阪急線)"),
        "takarazuka": get_train_times("池田(大阪府)", "宝塚"),
        "bus": get_bus_approach_info(bus_target_url),
        "updated_at": datetime.now().strftime('%H:%M:%S')
    }

@app.get("/")
def read_root():
    """ルートアクセス時にHTMLを変数から直接返す"""
    return HTMLResponse(content=HTML_CONTENT)