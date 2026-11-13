const flapDestinations = [
  "大阪梅田", "宝塚", "豊中", "池田", "石橋阪大前", 
  "雲雀丘花屋敷", "川西能勢口", "日生中央", "箕面", "牧落", 
  "桜井", "蛍池", "清荒神", "売布神社", "中山観音", "山本", 
  "回送", "貸切", "臨時", "営業終了",
  "ダイハツ本社前", "大阪国際空港", "井口堂", "阪急池田駅", "阪急石橋北口"
];

const flapTypes = [
  { text: "普通", cls: "type-local" }, { text: "準急", cls: "type-semi" },
  { text: "急行", cls: "type-express" }, { text: "通勤急行", cls: "type-express" },
  { text: "通勤特急", cls: "type-commuter" }, { text: "特急", cls: "type-ltd" },
  { text: "直通特急", cls: "type-ltd" }, { text: "路線", cls: "type-route" },
  { text: "回送", cls: "type-local" }, { text: "終了", cls: "type-closed" }
];

// 保存された徒歩時間を取得（未設定時は電車15分、バス5分。0分も正しく扱う）
const savedStation = localStorage.getItem('walk_station');
const savedBus = localStorage.getItem('walk_bus');
let currentWalkStation = savedStation !== null ? parseInt(savedStation, 10) : 15;
let currentWalkBus = savedBus !== null ? parseInt(savedBus, 10) : 5;

function initWalkSelectors() {
  // 電車用セレクトボックス（0〜30分）
  document.querySelectorAll('.station-walk').forEach(select => {
    for (let i = 0; i <= 30; i++) {
      const opt = document.createElement('option');
      opt.value = i;
      opt.textContent = i;
      if (i === currentWalkStation) opt.selected = true;
      select.appendChild(opt);
    }
    select.addEventListener('change', (e) => {
      currentWalkStation = parseInt(e.target.value, 10);
      localStorage.setItem('walk_station', currentWalkStation);
      document.querySelectorAll('.station-walk').forEach(s => s.value = currentWalkStation);
      fetchTransitData();
    });
  });

  // バス用セレクトボックス（0〜15分）
  document.querySelectorAll('.bus-walk').forEach(select => {
    for (let i = 0; i <= 15; i++) {
      const opt = document.createElement('option');
      opt.value = i;
      opt.textContent = i;
      if (i === currentWalkBus) opt.selected = true;
      select.appendChild(opt);
    }
    select.addEventListener('change', (e) => {
      currentWalkBus = parseInt(e.target.value, 10);
      localStorage.setItem('walk_bus', currentWalkBus);
      document.querySelectorAll('.bus-walk').forEach(s => s.value = currentWalkBus);
      fetchTransitData();
    });
  });
}

function triggerFlap(element, mode, finalData, delayMs) {
  setTimeout(() => {
    let count = 0;
    const interval = 80; 
    const duration = 2800;
    const maxCount = Math.floor(duration / interval);
    
    let currentIndex = Math.floor(Math.random() * 20); 
    element.classList.add('flapping-anim');
    
    const timer = setInterval(() => {
      count++;
      if (count >= maxCount) {
        clearInterval(timer);
        element.classList.remove('flapping-anim');
        element.classList.add('flap-finish');
        
        if (mode === 'digit') {
          element.innerHTML = `<div class="flap-content">${finalData}</div>`;
        } else if (mode === 'type') {
          element.innerHTML = `<div class="flap-content type-text ${finalData.cls}">${finalData.text}</div>`;
        } else if (mode === 'dest') {
          const extraCls = finalData === "営業終了" ? "ended-text" : "";
          element.innerHTML = `<div class="flap-content destination ${extraCls}">${finalData}</div>`;
        }
        setTimeout(() => element.classList.remove('flap-finish'), 300);
      } else {
        if (mode === 'digit') {
          element.innerHTML = `<div class="flap-content">${Math.floor(Math.random() * 10)}</div>`;
        } else if (mode === 'type') {
          currentIndex = (currentIndex + 1) % flapTypes.length;
          const d = flapTypes[currentIndex];
          element.innerHTML = `<div class="flap-content type-text ${d.cls}">${d.text}</div>`;
        } else if (mode === 'dest') {
          currentIndex = (currentIndex + 1) % flapDestinations.length;
          const d = flapDestinations[currentIndex];
          element.innerHTML = `<div class="flap-content destination">${d}</div>`;
        }
      }
    }, interval);
  }, delayMs);
}

const isColumnBuilt = { umeda: false, takarazuka: false, bus_ikeda: false, bus_ishibashi: false };
const prevRowData = {
  umeda: [null, null],
  takarazuka: [null, null],
  bus_ikeda: [null, null],
  bus_ishibashi: [null, null]
};

function buildColumnSkeleton(colId) {
  const column = document.getElementById(colId);
  column.querySelectorAll('.row').forEach(r => r.remove());
  
  for (let i = 0; i < 2; i++) {
    const orderText = i === 0 ? "先発 1st" : "次発 2nd";
    const row = document.createElement('div');
    row.className = 'row';
    row.id = `${colId}-row-${i}`;
    row.innerHTML = `
      <div class="order-wrap">
        <div class="order">${orderText}</div>
        <div class="badge-slot"></div>
      </div>
      <div class="train-info">
        <div class="time-group">
          <div class="flap-panel digit-panel" data-slot="h1"><div class="flap-content">-</div></div>
          <div class="flap-panel digit-panel" data-slot="h2"><div class="flap-content">-</div></div>
          <div class="colon">:</div>
          <div class="flap-panel digit-panel" data-slot="m1"><div class="flap-content">-</div></div>
          <div class="flap-panel digit-panel" data-slot="m2"><div class="flap-content">-</div></div>
        </div>
        <div class="flap-panel type-panel" data-slot="type"><div class="flap-content type-text type-local">-</div></div>
      </div>
      <div class="flap-panel dest-panel" data-slot="dest"><div class="flap-content destination">-</div></div>
    `;
    column.appendChild(row);
  }
}

async function fetchTransitData() {
  try {
    const response = await fetch(`/api/transit?walk_station=${currentWalkStation}&walk_bus=${currentWalkBus}`);
    const data = await response.json();
    
    document.getElementById('dia-type').innerText = data.is_weekend ? "土休日ダイヤ" : "平日ダイヤ";
    document.getElementById('dia-type').style.backgroundColor = data.is_weekend ? "#d9534f" : "#5bc0de";

    const updateColumn = (colId, dataArray, key) => {
      const column = document.getElementById(colId);

      if (!isColumnBuilt[key]) {
        buildColumnSkeleton(colId);
        isColumnBuilt[key] = true;
      }

      const displayRows = [
        dataArray[0] || { time: "--:--", dest: "営業終了", type: "--", is_closed: true, is_last: false },
        dataArray[1] || { time: "--:--", dest: "営業終了", type: "--", is_closed: true, is_last: false }
      ];

      const firstChanged = JSON.stringify(displayRows[0]) !== JSON.stringify(prevRowData[key][0]);

      displayRows.forEach((info, index) => {
        const curStr = JSON.stringify(info);
        const prevStr = JSON.stringify(prevRowData[key][index]);

        if (curStr !== prevStr) {
          const rowElem = document.getElementById(`${colId}-row-${index}`);
          if (!rowElem) return;

          const badgeSlot = rowElem.querySelector('.badge-slot');
          const slotH1 = rowElem.querySelector('[data-slot="h1"]');
          const slotH2 = rowElem.querySelector('[data-slot="h2"]');
          const slotM1 = rowElem.querySelector('[data-slot="m1"]');
          const slotM2 = rowElem.querySelector('[data-slot="m2"]');
          const slotType = rowElem.querySelector('[data-slot="type"]');
          const slotDest = rowElem.querySelector('[data-slot="dest"]');

          const rowBaseDelay = (index === 1 && firstChanged) ? 3200 : 0;

          if (info.is_closed) {
            badgeSlot.innerHTML = "";
            triggerFlap(slotH1, 'digit', '-', rowBaseDelay);
            triggerFlap(slotH2, 'digit', '-', rowBaseDelay + 100);
            triggerFlap(slotM1, 'digit', '-', rowBaseDelay + 200);
            triggerFlap(slotM2, 'digit', '-', rowBaseDelay + 300);
            triggerFlap(slotType, 'type', { text: "終了", cls: "type-closed" }, rowBaseDelay + 450);
            triggerFlap(slotDest, 'dest', "営業終了", rowBaseDelay + 600);
          } else {
            if (info.is_last) {
              const badgeText = key.startsWith('bus') ? "終バス" : "終電";
              badgeSlot.innerHTML = `<span class="last-badge">${badgeText}</span>`;
            } else {
              badgeSlot.innerHTML = "";
            }

            const [hh, mm] = info.time.split(":");
            const h1 = hh[0], h2 = hh[1];
            const m1 = mm[0], m2 = mm[1];
            
            let typeClass = "type-local";
            if (info.type.includes("急行")) typeClass = "type-express";
            else if (info.type.includes("準急")) typeClass = "type-semi";
            else if (info.type.includes("通勤特急")) typeClass = "type-commuter";
            else if (info.type.includes("特急") || info.type.includes("直通特急")) typeClass = "type-ltd";
            else if (info.type === "路線") typeClass = "type-route";

            triggerFlap(slotH1, 'digit', h1, rowBaseDelay);
            triggerFlap(slotH2, 'digit', h2, rowBaseDelay + 100);
            triggerFlap(slotM1, 'digit', m1, rowBaseDelay + 200);
            triggerFlap(slotM2, 'digit', m2, rowBaseDelay + 300);
            triggerFlap(slotType, 'type', { text: info.type, cls: typeClass }, rowBaseDelay + 450);
            triggerFlap(slotDest, 'dest', info.dest, rowBaseDelay + 600);
          }

          prevRowData[key][index] = info;
        }
      });
    };

    updateColumn('col-umeda', data.umeda, 'umeda');
    updateColumn('col-takarazuka', data.takarazuka, 'takarazuka');
    updateColumn('col-bus-ikeda', data.bus_ikeda, 'bus_ikeda');
    updateColumn('col-bus-ishibashi', data.bus_ishibashi, 'bus_ishibashi');
    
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

initWalkSelectors();
fetchTransitData();
setInterval(fetchTransitData, 10000);