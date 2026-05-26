// 臺北市學校載具三源稽核 — 主程式
'use strict';

const CATS = ['iPad', 'Android', 'Chromebook', 'Windows', 'Mac'];
const LIGHT_LABELS = { G: '🟢 良好', Y: '🟡 注意', R: '🔴 待核', U: '⚫ 未填' };

const state = {
  schools: [],
  overview: null,
  drill: null,
  filtered: [],
  filters: { category: '', level: '', consistency_light: '', jingjin: false },
  q: '',
  sort: { key: 'worst_err', dir: 'desc' },
  expandedId: null,
};

// Escape any string before placing into innerHTML.
function esc(v) {
  if (v == null) return '';
  return String(v)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

// ---------- bootstrap ----------

async function init() {
  const tbody = document.getElementById('schools-body');
  tbody.textContent = '';
  const loadingRow = document.createElement('tr');
  loadingRow.innerHTML = '<td colspan="11" class="loading">載入中…</td>';
  tbody.appendChild(loadingRow);
  try {
    const [schools, overview, drill] = await Promise.all([
      fetch('data/schools.json').then(r => r.json()),
      fetch('data/overview.json').then(r => r.json()),
      fetch('data/device_models.json').then(r => r.json()),
    ]);
    state.schools = schools;
    state.overview = overview;
    state.drill = drill;
    renderKPI();
    renderDeviceBar();
    renderMeta();
    renderAbout();
    bindEvents();
    applyFiltersAndRender();
  } catch (e) {
    tbody.innerHTML = `<tr><td colspan="11" class="loading">❌ 資料載入失敗：${esc(e.message)}</td></tr>`;
  }
}

// ---------- KPI ----------

function renderKPI() {
  const t = state.overview.totals;
  const bar = document.getElementById('kpi-bar');
  const cards = [
    { cls: 'accent', label: '總校數', val: t.school_count, sub: `公立 ${t.school_count - t.private_count}　私立 ${t.private_count}` },
    { cls: 'accent', label: '已填報', val: t.reported, sub: `${(t.reported / t.school_count * 100).toFixed(0)}%　${t.unreported} 校未填` },
    { cls: 'green', label: '🟢 良好', val: t.green, sub: '差距 ≤ 5%', filter: { key: 'consistency_light', value: 'G' } },
    { cls: 'yellow', label: '🟡 注意', val: t.yellow, sub: '差距 5～20%', filter: { key: 'consistency_light', value: 'Y' } },
    { cls: 'red', label: '🔴 待核', val: t.red, sub: '差距 > 20%', filter: { key: 'consistency_light', value: 'R' } },
    { cls: 'grey', label: '⚫ 未填', val: t.unreported, sub: '未填教育局調查表', filter: { key: 'consistency_light', value: 'U' } },
  ];
  bar.innerHTML = cards.map(c => `
    <div class="kpi ${c.cls}" ${c.filter ? `data-filter-key="${esc(c.filter.key)}" data-filter-value="${esc(c.filter.value)}"` : ''}>
      <div class="kpi-label">${esc(c.label)}</div>
      <div class="kpi-value">${c.val}</div>
      <div class="kpi-sub">${esc(c.sub)}</div>
    </div>
  `).join('');
  bar.querySelectorAll('.kpi[data-filter-key]').forEach(el => {
    el.addEventListener('click', () => {
      const k = el.dataset.filterKey, v = el.dataset.filterValue;
      state.filters[k] = state.filters[k] === v ? '' : v;
      syncFilterChips();
      applyFiltersAndRender();
    });
  });
}

function renderDeviceBar() {
  const bar = document.getElementById('device-bar');
  const max = Math.max(...CATS.map(c => Math.max(state.overview.by_device[c].self, state.overview.by_device[c].online)));
  bar.innerHTML = CATS.map(c => {
    const d = state.overview.by_device[c];
    const wSelf = max ? (d.self / max * 100) : 0;
    const wOnline = max ? (d.online / max * 100) : 0;
    const diffCls = d.diff > 0 ? 'positive' : (d.diff < 0 ? 'negative' : '');
    const diffSign = d.diff > 0 ? '+' : '';
    return `
      <div class="device-card">
        <div class="name">${esc(c)}</div>
        <div class="nums">自填 <strong>${d.self.toLocaleString()}</strong>　上線 <strong>${d.online.toLocaleString()}</strong>　精進 ${d.jingjin.toLocaleString()}　<span class="diff ${diffCls}">${diffSign}${d.diff.toLocaleString()}</span></div>
        <div class="bar-row" title="自填總量">
          <div class="bar self" style="width: ${wSelf}%"></div>
        </div>
        <div class="bar-row" title="上線總量" style="margin-top: 2px">
          <div class="bar online" style="width: ${wOnline}%"></div>
        </div>
      </div>
    `;
  }).join('');
}

function renderMeta() {
  const dates = state.overview.source_dates;
  document.getElementById('meta-dates').textContent =
    `📅 計畫 ${dates['計畫載具清單']}・調查表 ${dates['教育局調查表']}・精進 ${dates['精進方案私校清冊']}`;
}

function renderAbout() {
  const ul = document.getElementById('about-sources');
  const d = state.overview.source_dates;
  ul.innerHTML = `
    <li><strong>計畫載具清單</strong>（${esc(d['計畫載具清單'])}）— MDM 同步、實際上線設備</li>
    <li><strong>教育局調查表</strong>（${esc(d['教育局調查表'])}）— 各校自填數量（非精進方案）</li>
    <li><strong>精進方案私校清冊</strong>（${esc(d['精進方案私校清冊'])}）— 14 私立國中小配發紀錄</li>
  `;
}

// ---------- filters & sort ----------

function bindEvents() {
  document.querySelectorAll('.chip[data-filter]').forEach(btn => {
    btn.addEventListener('click', () => {
      const k = btn.dataset.filter, v = btn.dataset.value;
      state.filters[k] = v;
      syncFilterChips();
      applyFiltersAndRender();
    });
  });

  document.getElementById('filter-jingjin').addEventListener('click', (e) => {
    state.filters.jingjin = !state.filters.jingjin;
    e.target.classList.toggle('active', state.filters.jingjin);
    applyFiltersAndRender();
  });

  const q = document.getElementById('q');
  q.addEventListener('input', () => {
    state.q = q.value.trim().toLowerCase();
    applyFiltersAndRender();
  });

  document.querySelectorAll('th[data-sort]').forEach(th => {
    th.addEventListener('click', () => {
      const k = th.dataset.sort;
      if (state.sort.key === k) {
        state.sort.dir = state.sort.dir === 'asc' ? 'desc' : 'asc';
      } else {
        state.sort.key = k;
        state.sort.dir = ['iPad', 'Android', 'Chromebook', 'Windows', 'Mac', 'worst_err'].includes(k) ? 'desc' : 'asc';
      }
      applyFiltersAndRender();
    });
  });

  document.getElementById('btn-export').addEventListener('click', exportCSV);
  document.getElementById('btn-theme').addEventListener('click', toggleTheme);
  document.getElementById('btn-about').addEventListener('click', () => document.getElementById('about-dialog').showModal());

  if (localStorage.getItem('theme') === 'dark') {
    document.documentElement.dataset.theme = 'dark';
  }
}

function syncFilterChips() {
  document.querySelectorAll('.chip[data-filter]').forEach(btn => {
    const k = btn.dataset.filter, v = btn.dataset.value;
    btn.classList.toggle('active', state.filters[k] === v);
  });
}

function applyFiltersAndRender() {
  let list = state.schools.slice();
  const f = state.filters;
  if (f.category) list = list.filter(s => s.category === f.category);
  if (f.level) list = list.filter(s => s.level === f.level);
  if (f.consistency_light) list = list.filter(s => s.consistency_light === f.consistency_light);
  if (f.jingjin) list = list.filter(s => s.has_jingjin);
  if (state.q) {
    const q = state.q;
    list = list.filter(s => s.sch_name.toLowerCase().includes(q) || s.sch_id.includes(q));
  }

  const { key, dir } = state.sort;
  const sign = dir === 'asc' ? 1 : -1;
  list.sort((a, b) => {
    let va, vb;
    if (CATS.includes(key)) {
      va = a.devices[key].online + a.devices[key].self;
      vb = b.devices[key].online + b.devices[key].self;
    } else {
      va = a[key]; vb = b[key];
    }
    if (va == null) va = '';
    if (vb == null) vb = '';
    if (typeof va === 'string') return va.localeCompare(vb, 'zh-Hant') * sign;
    return (va - vb) * sign;
  });

  state.filtered = list;
  document.getElementById('filter-count').textContent = `共 ${list.length} 校 / ${state.schools.length}`;
  document.querySelectorAll('th[data-sort]').forEach(th => {
    th.querySelector('.arrow').textContent = (th.dataset.sort === key) ? (dir === 'asc' ? '▲' : '▼') : '';
  });
  renderTable();
}

// ---------- table render ----------

function renderTable() {
  const tbody = document.getElementById('schools-body');
  if (!state.filtered.length) {
    tbody.innerHTML = '<tr><td colspan="11" class="loading">沒有符合的學校</td></tr>';
    return;
  }
  tbody.innerHTML = state.filtered.map(s => renderRow(s)).join('');
  tbody.querySelectorAll('tr.school-row').forEach(tr => {
    tr.addEventListener('click', () => toggleExpand(tr.dataset.id));
  });
}

function renderRow(s) {
  const cells = CATS.map(c => {
    const d = s.devices[c];
    const diffCls = d.diff > 0 ? 'positive' : (d.diff < 0 ? 'negative' : 'zero');
    const diffSign = d.diff > 0 ? '+' : '';
    const jjBadge = d.jingjin > 0 ? `<span class="jingjin">＋${d.jingjin}精</span>` : '';
    return `
      <td class="device-cell">
        <div class="triple">
          <span class="self">${d.self}</span>
          <span>/</span>
          <span class="online">${d.online}</span>
          ${jjBadge}
        </div>
        <div class="diff ${diffCls}">${d.diff !== 0 ? diffSign + d.diff : '─'}</div>
      </td>
    `;
  }).join('');

  const expanded = state.expandedId === s.sch_id;
  const lightLabel = LIGHT_LABELS[s.consistency_light] || s.consistency_light;
  let rows = `
    <tr class="school-row${expanded ? ' expanded' : ''}" data-id="${esc(s.sch_id)}">
      <td>${esc(s.sch_id)}</td>
      <td><strong>${esc(s.sch_name)}</strong></td>
      <td>${esc(s.category)}</td>
      <td>${esc(s.level)}</td>
      ${cells}
      <td style="font-size: 11px; color: var(--c-text-dim)">${esc(s.fill_date || '─')}</td>
      <td><span class="light ${esc(s.consistency_light)}">${esc(lightLabel)}</span></td>
    </tr>
  `;
  if (expanded) {
    rows += `<tr class="drill-row"><td colspan="11">${renderDrill(s)}</td></tr>`;
  }
  return rows;
}

function renderDrill(s) {
  const drill = state.drill[s.sch_id] || {};
  const brands = drill.by_brand || {};
  const models = drill.top_models || [];
  const sync = drill.last_sync_summary || { within_7d: 0, within_30d: 0, older: 0, unknown: 0 };
  const totalBrand = Object.values(brands).reduce((a, b) => a + b, 0);

  const brandBars = Object.entries(brands).slice(0, 6).map(([n, c]) => {
    const pct = totalBrand ? (c / totalBrand * 100) : 0;
    return `
      <div class="brand-bar">
        <span class="brand-name">${esc(n)}</span>
        <div class="brand-fill"><div class="brand-fill-inner" style="width: ${pct}%"></div></div>
        <span class="brand-count">${c}</span>
      </div>
    `;
  }).join('');

  const modelRows = models.slice(0, 6).map(m => `
    <div class="row"><span class="name" title="${esc(m.name)}">${esc(m.name)}</span><span class="count">${m.count}</span></div>
  `).join('') || '<div class="row"><span class="name">（無資料）</span></div>';

  let jingjinBlock = '';
  if (drill.jingjin_breakdown && drill.jingjin_breakdown.length) {
    const rows = drill.jingjin_breakdown.slice(0, 6).map(j => `
      <div class="row"><span class="name">${esc(j.category)}・${esc(j['廠牌'] || '?')} ${esc(j['型式'] || '')}</span><span class="count">${j.count}</span></div>
    `).join('');
    jingjinBlock = `
      <div class="drill-block">
        <h5>★ 精進方案配發</h5>
        <div class="model-list">${rows}</div>
      </div>
    `;
  }

  return `
    <div class="drill">
      <h4>${esc(s.sch_name)}　設備細節（已去識別化）</h4>
      <div class="drill-grid">
        <div class="drill-block">
          <h5>廠牌占比（上線設備）</h5>
          ${brandBars || '<em>（MDM 上無資料）</em>'}
        </div>
        <div class="drill-block">
          <h5>Top 型號</h5>
          <div class="model-list">${modelRows}</div>
        </div>
        <div class="drill-block">
          <h5>最後同步時間分布</h5>
          <div class="sync-summary">
            <div class="stat" style="color: var(--c-green)"><div class="val">${sync.within_7d}</div><div class="lbl">7 日內</div></div>
            <div class="stat" style="color: var(--c-yellow)"><div class="val">${sync.within_30d}</div><div class="lbl">8-30 日</div></div>
            <div class="stat" style="color: var(--c-red)"><div class="val">${sync.older}</div><div class="lbl">超過 30 日</div></div>
          </div>
        </div>
        ${jingjinBlock}
      </div>
    </div>
  `;
}

function toggleExpand(id) {
  state.expandedId = state.expandedId === id ? null : id;
  renderTable();
}

// ---------- export ----------

function exportCSV() {
  const rows = state.filtered;
  const head = ['代碼', '學校名稱', '類別', '學別', '行政區', '填報', '填報日',
    'iPad自填', 'iPad上線', 'iPad精進', 'iPad差',
    'Android自填', 'Android上線', 'Android精進', 'Android差',
    'Chromebook自填', 'Chromebook上線', 'Chromebook精進', 'Chromebook差',
    'Windows自填', 'Windows上線', 'Windows精進', 'Windows差',
    'Mac自填', 'Mac上線', 'Mac精進', 'Mac差',
    '充電車自填', '充電車精進', '一致性燈號', '最大誤差'];
  const lines = [head.join(',')];
  rows.forEach(s => {
    const r = [
      s.sch_id, csvq(s.sch_name), s.category, s.level, s.district,
      s.reported ? '是' : '否', s.fill_date || '',
    ];
    CATS.forEach(c => {
      const d = s.devices[c];
      r.push(d.self, d.online, d.jingjin, d.diff);
    });
    r.push(s.charger.self, s.charger.jingjin, LIGHT_LABELS[s.consistency_light] || '', s.worst_err);
    lines.push(r.join(','));
  });
  const blob = new Blob(['﻿' + lines.join('\n')], { type: 'text/csv;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  const today = new Date().toISOString().slice(0, 10);
  a.download = `學校載具稽核_${today}.csv`;
  a.click();
  URL.revokeObjectURL(url);
}

function csvq(s) {
  if (s == null) return '';
  s = String(s);
  return /[,"\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

function toggleTheme() {
  const cur = document.documentElement.dataset.theme;
  const next = cur === 'dark' ? '' : 'dark';
  document.documentElement.dataset.theme = next;
  localStorage.setItem('theme', next);
}

init();
