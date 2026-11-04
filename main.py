from fastapi import FastAPI
from fastapi.responses import HTMLResponse
import requests
from bs4 import BeautifulSoup
import urllib.parse
from datetime import datetime

app = FastAPI()

# --- HTMLコード（4列化 ＆ 運行終了対応） ---
HTML_CONTENT = """
<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="UTF-8">
<title>運行情報モニタ</title>
<style>
  body { background-color: #050505; color: #ffffff; font-family: 'Meiryo', sans-serif; margin: 0; padding: 10px; overflow: hidden; }
  /* 4列になるためgapを少し狭めました */
  .board { display: flex; gap: 10px; height: 95vh; }
  .column { flex: 1; border: 2px solid #333; display: flex; flex-direction: column; }
  
  .header { padding: 10px; font-size: 1.1rem; font-weight: bold; color: #000; }
  .umeda { background-color: #cce0ff; }
  .takarazuka { background-color: #ffd9b3; }
  .bus { background-color: #ccffcc; }
  
  .direction { text-align: center; font-size: 1.5rem; padding: 15px 0; border-bottom: 2px solid #555; }
  .row { padding: 15px; border-bottom: 1px solid #333; flex: 1; display: flex; flex-direction: column; justify-content: center; }
  .order { font-size: 1.1rem; color: #aaa; margin-bottom: 5px; }
  
  .train-info { display: flex; align-items: center; justify-content: space-between; }
  /* 4列で文字がはみ出さないようサイズを微調整 */
  .time { font-size: 3rem; font-weight: bold; font-family: monospace; letter-spacing: -2px; }
  
  .type { padding: 5px 10px; font-size: 1.3rem; font-weight: bold; border: 2px solid #fff; border-radius: 4px; }
  .local { background-color: #000; color: #fff; }
  
  .destination { font-size: 2.2rem; font-weight: bold; text-align: right; width: 100%; margin-top: 10px; }
  
  #status { position: absolute; bottom: 5px; right: 15px; color: #555; font-size: 0.9rem; }
  .ended { text-align:center; padding-top: 20px; font-size: 1.6rem; font-weight:bold; color:#ff9999; line-height: 1.5; }
</style>
</head>
<body>

<div class="board">
  <!-- 1列目: 梅田方面 -->
  <div class="column" id="col-umeda">
    <div class="header umeda">宝塚本線 Takarazuka Line</div>
    <div class="direction">大阪梅田方面<br><span style="font-size:1rem;">for Osaka-umeda</span></div>
  </div>

  <!-- 2列目: 宝塚方面 -->
  <div class="column" id="col-takarazuka">
    <div class="header takarazuka">宝塚本線 Takarazuka Line</div>
    <div class="direction">宝塚方面<br><span style="font-size:1rem;">for Takarazuka</span></div>
  </div>

  <!-- 3列目: バス (池田駅) -->
  <div class="column" id="col-bus-ikeda">
    <div class="header bus">阪急バス Hankyu Bus</div>
    <div class="direction">池田駅 方面<br><span style="font-size:1rem;">for Ikeda Sta.</span></div>
  </div>

  <!-- 4列目: バス (石橋阪大前・空港) -->
  <div class="column" id="col-bus-ishibashi">
    <div class="header bus">阪急バス Hankyu Bus</div>
    <div class="direction">石橋・大阪空港 方面<br><span style="font-size:1rem;">for Ishibashi / Airport</span></div>
  </div>
</div>

<div id="status">更新待機中...</div>

<script>
async function fetchTransitData() {
    try {
        const response = await fetch('/api/transit');
        const data = await response.json();
        
        // 列ごとにデータを動的生成する関数
        const renderRows = (colId, dataArray, isBus, destStr) => {
            const column = document.getElementById(colId);
            
            // 既存の.row要素をいったん全て削除
            const existingRows = column.querySelectorAll('.row');
            existingRows.forEach(r => r.remove());

            // 取得データが空の場合（終電・終バス後）
            if (!dataArray || dataArray.length === 0) {
                const endDiv = document.createElement('div');
                endDiv.className = 'row';
                endDiv.innerHTML = '<div class="ended">本日の運行は<br>終了しました</div>';
                column.appendChild(endDiv);
                return;
            }

            // データがある場合は行を作成
            dataArray.forEach((info, index) => {
                if (index >= 2) return; // 最大2件まで表示
                const orderText = index === 0 ? "先発 1st" : "次発 2nd";
                const row = document.createElement('div');
                row.className = 'row';
                
                if (isBus) {
                    row.innerHTML = `
                        <div class="order">${orderText}</div>
                        <div class="train-info">
                            <div class="time" style="font-size:2rem;">${info.time}</div>
                            <div class="type local">路 線</div>
                        </div>
                        <div class="destination">${info.destination}</div>
                    `;
                } else {
                    const timeOnly = info.split('発')[0].trim();
                    row.innerHTML = `
                        <div class="order">${orderText}</div>
                        <div class="train-info">
                            <div class="time">${timeOnly}</div>
                            <div class="type local">普 通</div>
                        </div>
                        <div class="destination">${destStr}</div>
                    `;
                }
                column.appendChild(row);
            });
        };

        // 各列の描画処理を実行
        renderRows('col-umeda', data.umeda, false, '大阪梅田');
        renderRows('col-takarazuka', data.takarazuka, false, '宝塚');
        renderRows('col-bus-ikeda', data.bus_ikeda, true, '');
        renderRows('col-bus-ishibashi', data.bus_ishibashi, true, '');
        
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

def filter_ended_trains(results):
    """取得した電車の時間が現在時刻から2時間以上先の場合、終電終了と判定する"""
    if not results:
        return []
    
    first_time_str = results[0].split("発")[0].strip()
    try:
        now = datetime.now()
        h, m = map(int, first_time_str.split(":"))
        
        now_minutes = now.hour * 60 + now.minute
        dep_minutes = h * 60 + m
        
        # 翌日の朝の時刻を拾った場合の補正（現在20時以降で、取得結果が午前中の場合）
        if now_minutes >= 20 * 60 and dep_minutes < 10 * 60:
            dep_minutes += 24 * 60
            
        diff = dep_minutes - now_minutes
        
        # 次の電車まで120分（2時間）以上空いていれば、終電終了とみなして空リストを返す
        if diff >= 120:
            return []
    except Exception:
        pass
    
    return results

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
        
        return filter_ended_trains(results)
    except Exception:
        return []

def get_bus_approach_info(target_url):
    """阪急バスのWebサイトから接近状況を取得"""
    if not target_url or target_url == "URLをここに入力":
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
    except Exception:
        return []

@app.get("/api/transit")
def read_transit_info():
    """フロントエンド用のJSONデータを生成して配信"""
    
    # ユーザー設定: 阪急バスの接近情報ページURLを2つそれぞれ設定してください
    bus_ikeda_url = "URLをここに入力" 
    bus_ishibashi_url = "URLをここに入力"
    
    return {
        "umeda": get_train_times("池田(大阪府)", "大阪梅田(阪急線)"),
        "takarazuka": get_train_times("池田(大阪府)", "宝塚"),
        "bus_ikeda": get_bus_approach_info(bus_ikeda_url),
        "bus_ishibashi": get_bus_approach_info(bus_ishibashi_url),
        "updated_at": datetime.now().strftime('%H:%M:%S')
    }

@app.get("/")
def read_root():
    return HTMLResponse(content=HTML_CONTENT)