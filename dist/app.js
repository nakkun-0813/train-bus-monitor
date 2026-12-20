const IKEDA_COLUMN_CONFIG = {
  umeda: { colId: 'col-umeda', category: 'train', defaultDest: '大阪梅田', defaultType: '普通' },
  takarazuka: { colId: 'col-takarazuka', category: 'train', defaultDest: '宝塚', defaultType: '普通' },
  bus_ikeda: { colId: 'col-bus-ikeda', category: 'bus', defaultDest: '阪急池田駅', defaultType: '路線' },
  bus_ishibashi: { colId: 'col-bus-ishibashi', category: 'bus', defaultDest: '阪急石橋北口', defaultType: '路線' }
};

const UMEDA_COLUMN_CONFIG = {
  umeda_all: { colId: 'col-umeda-all', category: 'train', filter: 'all' },
  umeda_express: { colId: 'col-umeda-express', category: 'train', filter: 'express' },
  umeda_local: { colId: 'col-umeda-local', category: 'train', filter: 'local' }
};

const EXCLUDED_UMEDA_DESTS = new Set(["豊中"]);

const BASE_DESTINATIONS = {
  train: [
    "大阪梅田", "宝塚", "豊中", "池田", "石橋阪大前",
    "雲雀丘花屋敷", "川西能勢口", "日生中央", "箕面", "牧落",
    "桜井", "蛍池", "清荒神", "売布神社", "中山観音", "山本",
    "回送", "貸切", "臨時"
  ],
  bus: [
    "阪急池田駅", "阪急石橋北口", "ダイハツ本社前", "大阪国際空港", "井口堂",
    "文化会館前", "呉羽の里", "下渋谷", "回送", "貸切", "臨時"
  ]
};

const BASE_TYPES = {
  train: ["普通", "準急", "急行", "通勤急行", "通勤特急", "特急", "直通特急", "回送"],
  bus: ["路線", "深夜", "臨時", "回送"]
};

const flapCandidates = {
  train: { destinations: [], types: [] },
  bus: { destinations: [], types: [] }
};

const FLAP_INTERVAL_MS = 80;
const FLAP_DURATION_MS = 2800;
const DEST_START_OFFSET_MS = 600;
const ROW2_BASE_DELAY_MS = 3200;

let timetableData = null;
let umedaTimetableData = null;
let busReturnTimetableData = null;
let holidaysMap = {};

const savedStation = localStorage.getItem('walk_station');
const savedBus = localStorage.getItem('walk_bus');
const savedUmeda = localStorage.getItem('walk_umeda');
const savedBusReturn = localStorage.getItem('offset_bus_ikeda_return');
let currentWalkStation = savedStation !== null ? parseInt(savedStation, 10) : 15;
let currentWalkBus = savedBus !== null ? parseInt(savedBus, 10) : 5;
let currentWalkUmeda = savedUmeda !== null ? parseInt(savedUmeda, 10) : 10;
let currentBusReturnOffset = savedBusReturn !== null ? parseInt(savedBusReturn, 10) : 30;

let currentView = 'ikeda';

const isColumnBuilt = {
  umeda: false, takarazuka: false, bus_ikeda: false, bus_ishibashi: false,
  umeda_all: false, umeda_express: false, umeda_local: false, bus_ikeda_return: false
};
const prevRowData = {
  umeda: [null, null], takarazuka: [null, null],
  bus_ikeda: [null, null], bus_ishibashi: [null, null],
  umeda_all: [null, null], umeda_express: [null, null], umeda_local: [null, null],
  bus_ikeda_return: [null, null]
};

function getTypeClass(type) {
  if (!type) return "type-local";
  if (type === "深夜") return "type-midnight";
  if (type.includes("急行")) return "type-express";
  if (type.includes("準急")) return "type-semi";
  if (type.includes("通勤特急")) return "type-commuter";
  if (type.includes("特急") || type.includes("直通特急")) return "type-ltd";
  if (type === "路線") return "type-route";
  if (type === "終了") return "type-closed";
  return "type-local";
}

function mergeEntriesIntoSets(list, destSet, typeSet) {
  (list || []).forEach(entry => {
    const parts = entry.split(":");
    if (parts.length >= 3 && parts[2] !== "") destSet.add(parts[2]);
    if (parts.length >= 4 && parts[3] !== "") typeSet.add(parts[3]);
  });
}

function buildFlapCandidates(ikedaData, umedaData, busReturnData) {
  ['train', 'bus'].forEach(category => {
    const destSet = new Set(BASE_DESTINATIONS[category]);
    const typeSet = new Set(BASE_TYPES[category]);

    if (ikedaData) {
      Object.entries(IKEDA_COLUMN_CONFIG).forEach(([key, cfg]) => {
        if (cfg.category !== category) return;
        destSet.add(cfg.defaultDest);
        typeSet.add(cfg.defaultType);

        const boardData = ikedaData[key];
        if (!boardData) return;
        ['weekday', 'weekend'].forEach(dia => mergeEntriesIntoSets(boardData[dia], destSet, typeSet));
      });
    }

    if (category === 'train' && umedaData) {
      ['weekday', 'weekend'].forEach(dia => mergeEntriesIntoSets(umedaData[dia], destSet, typeSet));
    }

    if (category === 'bus' && busReturnData) {
      ['weekday', 'weekend'].forEach(dia => mergeEntriesIntoSets(busReturnData[dia], destSet, typeSet));
    }

    destSet.add("営業終了");
    typeSet.add("終了");

    flapCandidates[category] = {
      destinations: Array.from(destSet),
      types: Array.from(typeSet).map(text => ({ text, cls: getTypeClass(text) }))
    };
  });
}

// ==========================================
// 1. 日時・祝日・時刻表計算ロジック
// ==========================================
function getJstNow() {
  const now = new Date();
  const utc = now.getTime() + now.getTimezoneOffset() * 60000;
  return new Date(utc + 9 * 3600000);
}

function getLogicalDate(now) {
  const d = new Date(now.getTime());
  if (d.getHours() < 4) d.setDate(d.getDate() - 1);
  return d;
}

function formatDateKey(d) {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${y}-${m}-${day}`;
}

function isWeekendOrHoliday(logicalDate) {
  const dow = logicalDate.getDay();
  if (dow === 0 || dow === 6) return true;
  return Boolean(holidaysMap[formatDateKey(logicalDate)]);
}

function getNextTwoDepartures(timetableList, defaultDest, defaultKind, offsetMinutes, now) {
  let targetMinutes = now.getHours() * 60 + now.getMinutes() + offsetMinutes;
  if (now.getHours() < 4) targetMinutes += 24 * 60;

  const totalCount = timetableList.length;
  const futureTimes = [];

  for (let idx = 0; idx < totalCount; idx++) {
    const parts = timetableList[idx].split(":");
    const hStr = parts[0];
    const mStr = parts[1];
    const dest = (parts.length >= 3 && parts[2] !== "") ? parts[2] : defaultDest;
    const kind = (parts.length >= 4 && parts[3] !== "") ? parts[3] : defaultKind;

    const h = parseInt(hStr, 10);
    const m = parseInt(mStr, 10);
    let tMinutes = h * 60 + m;
    if (h < 4) tMinutes += 24 * 60;

    if (tMinutes > targetMinutes) {
      futureTimes.push({
        time: `${hStr}:${mStr}`,
        dest: dest,
        type: kind,
        is_last: idx === totalCount - 1,
        is_closed: false
      });
      if (futureTimes.length >= 2) break;
    }
  }
  return futureTimes;
}

function filterUmedaList(list, filterMode) {
  return list.filter(entry => {
    const parts = entry.split(":");
    const dest = parts[2] || "宝塚";
    const kind = parts[3] || "普通";
    if (EXCLUDED_UMEDA_DESTS.has(dest)) return false;
    if (filterMode === 'express') return kind !== "普通";
    if (filterMode === 'local') return kind === "普通";
    return true;
  });
}

// ==========================================
// 2. モード切替・UI初期化・パタパタ描画
// ==========================================
function setActiveView(view, updateUrl = true) {
  currentView = (view === 'umeda') ? 'umeda' : 'ikeda';
  document.getElementById('board-ikeda').classList.toggle('hidden', currentView !== 'ikeda');
  document.getElementById('board-umeda').classList.toggle('hidden', currentView !== 'umeda');

  document.querySelectorAll('.mode-btn').forEach(btn => {
    btn.classList.toggle('active', btn.dataset.view === currentView);
  });

  if (updateUrl) {
    const url = new URL(window.location.href);
    url.searchParams.set('view', currentView);
    window.history.replaceState({}, '', url);
  }
  renderBoard();
}

function initModeSwitcher() {
  const params = new URLSearchParams(window.location.search);
  const urlView = params.get('view');
  if (urlView === 'umeda' || urlView === 'ikeda') {
    currentView = urlView;
  } else {
    const h = getJstNow().getHours();
    currentView = (h >= 16 || h < 4) ? 'umeda' : 'ikeda';
  }

  document.querySelectorAll('.mode-btn').forEach(btn => {
    btn.addEventListener('click', () => setActiveView(btn.dataset.view, true));
  });
  setActiveView(currentView, false);
}

function initWalkSelectors() {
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
      renderBoard();
    });
  });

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
      renderBoard();
    });
  });

  document.querySelectorAll('.umeda-walk').forEach(select => {
    for (let i = 0; i <= 30; i++) {
      const opt = document.createElement('option');
      opt.value = i;
      opt.textContent = i;
      if (i === currentWalkUmeda) opt.selected = true;
      select.appendChild(opt);
    }
    select.addEventListener('change', (e) => {
      currentWalkUmeda = parseInt(e.target.value, 10);
      localStorage.setItem('walk_umeda', currentWalkUmeda);
      document.querySelectorAll('.umeda-walk').forEach(s => s.value = currentWalkUmeda);
      renderBoard();
    });
  });

  document.querySelectorAll('.bus-return-offset').forEach(select => {
    for (let i = 0; i <= 60; i++) {
      const opt = document.createElement('option');
      opt.value = i;
      opt.textContent = i;
      if (i === currentBusReturnOffset) opt.selected = true;
      select.appendChild(opt);
    }
    select.addEventListener('change', (e) => {
      currentBusReturnOffset = parseInt(e.target.value, 10);
      localStorage.setItem('offset_bus_ikeda_return', currentBusReturnOffset);
      document.querySelectorAll('.bus-return-offset').forEach(s => s.value = currentBusReturnOffset);
      renderBoard();
    });
  });
}

function clearFlapTimers(element) {
  if (element._flapTimeout) { clearTimeout(element._flapTimeout); element._flapTimeout = null; }
  if (element._flapInterval) { clearInterval(element._flapInterval); element._flapInterval = null; }
  if (element._finishTimeout) { clearTimeout(element._finishTimeout); element._finishTimeout = null; }
  element.classList.remove('flapping-anim', 'flap-finish');
}

function triggerFlap(element, mode, finalData, delayMs, category = 'train') {
  clearFlapTimers(element);

  const candidates = flapCandidates[category] || flapCandidates.train;
  const destList = candidates.destinations.length > 0 ? candidates.destinations : ["営業終了"];
  const typeList = candidates.types.length > 0 ? candidates.types : [{ text: "終了", cls: "type-closed" }];

  element._flapTimeout = setTimeout(() => {
    element._flapTimeout = null;
    let count = 0;
    const maxCount = Math.floor(FLAP_DURATION_MS / FLAP_INTERVAL_MS);
    let currentIndex = Math.floor(Math.random() * 20);
    element.classList.add('flapping-anim');

    element._flapInterval = setInterval(() => {
      count++;
      if (count >= maxCount) {
        clearInterval(element._flapInterval);
        element._flapInterval = null;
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
        element._finishTimeout = setTimeout(() => {
          element._finishTimeout = null;
          element.classList.remove('flap-finish');
        }, 300);
      } else {
        if (mode === 'digit') {
          element.innerHTML = `<div class="flap-content">${Math.floor(Math.random() * 10)}</div>`;
        } else if (mode === 'type') {
          currentIndex = (currentIndex + 1) % typeList.length;
          const d = typeList[currentIndex];
          element.innerHTML = `<div class="flap-content type-text ${d.cls}">${d.text}</div>`;
        } else if (mode === 'dest') {
          currentIndex = (currentIndex + 1) % destList.length;
          const d = destList[currentIndex];
          element.innerHTML = `<div class="flap-content destination">${d}</div>`;
        }
      }
    }, FLAP_INTERVAL_MS);
  }, delayMs);
}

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

function updateColumn(colId, dataArray, key, category = 'train') {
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

      const rowBaseDelay = (index === 1 && firstChanged) ? ROW2_BASE_DELAY_MS : 0;

      if (rowElem._badgeTimeout) { clearTimeout(rowElem._badgeTimeout); rowElem._badgeTimeout = null; }
      badgeSlot.innerHTML = "";

      if (info.is_closed) {
        triggerFlap(slotH1, 'digit', '-', rowBaseDelay, category);
        triggerFlap(slotH2, 'digit', '-', rowBaseDelay + 100, category);
        triggerFlap(slotM1, 'digit', '-', rowBaseDelay + 200, category);
        triggerFlap(slotM2, 'digit', '-', rowBaseDelay + 300, category);
        triggerFlap(slotType, 'type', { text: "終了", cls: "type-closed" }, rowBaseDelay + 450, category);
        triggerFlap(slotDest, 'dest', "営業終了", rowBaseDelay + DEST_START_OFFSET_MS, category);
      } else {
        if (info.is_last) {
          const badgeText = category === 'bus' ? "終バス" : "終電";
          const badgeDelay = rowBaseDelay + DEST_START_OFFSET_MS + FLAP_DURATION_MS;
          rowElem._badgeTimeout = setTimeout(() => {
            rowElem._badgeTimeout = null;
            badgeSlot.innerHTML = `<span class="last-badge">${badgeText}</span>`;
          }, badgeDelay);
        }

        const [hh, mm] = info.time.split(":");
        const typeClass = getTypeClass(info.type);

        triggerFlap(slotH1, 'digit', hh[0], rowBaseDelay, category);
        triggerFlap(slotH2, 'digit', hh[1], rowBaseDelay + 100, category);
        triggerFlap(slotM1, 'digit', mm[0], rowBaseDelay + 200, category);
        triggerFlap(slotM2, 'digit', mm[1], rowBaseDelay + 300, category);
        triggerFlap(slotType, 'type', { text: info.type, cls: typeClass }, rowBaseDelay + 450, category);
        triggerFlap(slotDest, 'dest', info.dest, rowBaseDelay + DEST_START_OFFSET_MS, category);
      }

      prevRowData[key][index] = info;
    }
  });
}

function renderBoard() {
  const now = getJstNow();
  const logicalDate = getLogicalDate(now);
  const isWeekend = isWeekendOrHoliday(logicalDate);
  const diaKey = isWeekend ? "weekend" : "weekday";

  document.getElementById('dia-type').innerText = isWeekend ? "土休日ダイヤ" : "平日ダイヤ";
  document.getElementById('dia-type').style.backgroundColor = isWeekend ? "#d9534f" : "#5bc0de";

  if (currentView === 'ikeda') {
    if (timetableData) {
      Object.entries(IKEDA_COLUMN_CONFIG).forEach(([key, cfg]) => {
        const walkMin = cfg.category === 'bus' ? currentWalkBus : currentWalkStation;
        const list = (timetableData[key] && Array.isArray(timetableData[key][diaKey])) ? timetableData[key][diaKey] : [];
        const departures = getNextTwoDepartures(list, cfg.defaultDest, cfg.defaultType, walkMin, now);
        updateColumn(cfg.colId, departures, key, cfg.category);
      });
    }
  } else if (currentView === 'umeda') {
    const baseList = (umedaTimetableData && Array.isArray(umedaTimetableData[diaKey])) ? umedaTimetableData[diaKey] : [];
    Object.entries(UMEDA_COLUMN_CONFIG).forEach(([key, cfg]) => {
      const filtered = filterUmedaList(baseList, cfg.filter);
      const departures = getNextTwoDepartures(filtered, "宝塚", "普通", currentWalkUmeda, now);
      updateColumn(cfg.colId, departures, key, cfg.category);
    });

    const busList = (busReturnTimetableData && Array.isArray(busReturnTimetableData[diaKey])) ? busReturnTimetableData[diaKey] : [];
    const busDepartures = getNextTwoDepartures(busList, "井口堂", "路線", currentBusReturnOffset, now);
    updateColumn('col-bus-ikeda-return', busDepartures, 'bus_ikeda_return', 'bus');
  }

  const hh = String(now.getHours()).padStart(2, '0');
  const mm = String(now.getMinutes()).padStart(2, '0');
  const ss = String(now.getSeconds()).padStart(2, '0');
  document.getElementById('status').innerText = `最終更新: ${hh}:${mm}:${ss}`;
}

// ==========================================
// 3. 遅延情報取得（阪急電車・阪急バス統合、120秒おき）
// ==========================================
function setTickerState(state, message, customTitle = '') {
  const tickerTitle = document.getElementById('ticker-title');
  const tickerText = document.getElementById('ticker-text');

  if (state === 'suspended') {
    tickerTitle.className = "ticker-title";
    tickerTitle.innerText = customTitle || "運転見合わせ";
    tickerText.className = "ticker-move";
  } else if (state === 'delay' || state === 'unknown') {
    tickerTitle.className = "ticker-title delay";
    tickerTitle.innerText = customTitle || (state === 'delay' ? "遅延情報" : "運行情報");
    tickerText.className = "ticker-move";
  } else if (state === 'restored') {
    tickerTitle.className = "ticker-title restored";
    tickerTitle.innerText = customTitle || "復旧情報";
    tickerText.className = "ticker-move restored";
  } else if (state === 'error') {
    tickerTitle.className = "ticker-title error";
    tickerTitle.innerText = customTitle || "取得エラー";
    tickerText.className = "ticker-move normal error";
  } else {
    tickerTitle.className = "ticker-title normal";
    tickerTitle.innerText = customTitle || "運行情報";
    tickerText.className = "ticker-move normal";
  }

  tickerText.innerText = message;
  tickerText.title = message;
}

async function fetchDelayStatus() {
  try {
    const params = new URLSearchParams(window.location.search);
    const mock = params.get('mock');
    const url = mock ? `./delay.php?mock=${encodeURIComponent(mock)}` : './delay.php';

    const res = await fetch(url, { cache: 'no-store' });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();

    if (!data || !data.ok) {
      setTickerState(
        'error',
        (data && data.message) || '運行情報を取得できませんでした。各公式ページをご確認ください。',
        (data && data.title) || '取得エラー'
      );
      return;
    }

    const fullText = `${data.message} ${data.time_note || ''}`.trim();
    setTickerState(data.state, fullText, data.title || '');
  } catch (e) {
    console.warn("遅延情報の取得に失敗しました:", e);
    setTickerState('error', '運行情報を取得できませんでした。各公式ページをご確認ください。', '取得エラー');
  }
}

// ==========================================
// 4. 起動処理
// ==========================================
async function init() {
  initWalkSelectors();
  initModeSwitcher();

  const fetchJson = async (path) => {
    const res = await fetch(path, { cache: 'no-store' });
    if (!res.ok) throw new Error(`${path}: HTTP ${res.status}`);
    return res.json();
  };

  const [ttRes, umedaRes, busReturnRes, holRes] = await Promise.allSettled([
    fetchJson('./timetable.json'),
    fetchJson('./timetable_umeda.json'),
    fetchJson('./timetable_bus_ikeda_return.json'),
    fetchJson('https://holidays-jp.github.io/api/v1/date.json')
  ]);

  const missing = [];
  if (ttRes.status === 'fulfilled') timetableData = ttRes.value;
  else missing.push('timetable.json');

  if (umedaRes.status === 'fulfilled') umedaTimetableData = umedaRes.value;
  else missing.push('timetable_umeda.json');

  if (busReturnRes.status === 'fulfilled') busReturnTimetableData = busReturnRes.value;
  else missing.push('timetable_bus_ikeda_return.json');

  if (holRes.status === 'fulfilled') holidaysMap = holRes.value;

  if (missing.length > 0) {
    console.warn('時刻表の読み込みに失敗:', missing.join(', '));
  }

  buildFlapCandidates(timetableData, umedaTimetableData, busReturnTimetableData);
  renderBoard();
  fetchDelayStatus();

  setInterval(renderBoard, 10000);
  setInterval(fetchDelayStatus, 120000);
}

init();