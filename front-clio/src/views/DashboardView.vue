<script setup>
import { onMounted, onUnmounted } from 'vue'

/* ─── GEO DATA ─────────────────────────────────── */
const CCAA_COORDS = {
  'ANDALUCÍA':                  [37.5, -4.5],
  'ARAGÓN':                     [41.5, -0.9],
  'CANARIAS':                   [28.1,-15.4],
  'CANTABRIA':                  [43.2, -4.0],
  'CASTILLA Y LEÓN':            [41.7, -4.7],
  'CASTILLA-LA MANCHA':         [39.5, -3.0],
  'CATALUÑA':                   [41.8,  1.8],
  'COMUNIDAD DE MADRID':        [40.4, -3.7],
  'COMUNIDAD FORAL DE NAVARRA': [42.7, -1.6],
  'COMUNIDAD VALENCIANA':       [39.5, -0.6],
  'EXTREMADURA':                [39.1, -6.2],
  'GALICIA':                    [42.7, -8.0],
  'ISLAS BALEARES':             [39.5,  3.0],
  'LA RIOJA':                   [42.3, -2.5],
  'PAÍS VASCO':                 [43.0, -2.5],
  'PRINCIPADO DE ASTURIAS':     [43.3, -6.0],
  'REGIÓN DE MURCIA':           [38.0, -1.5],
}

const COUNTRY_COORDS = {
  'spain':[40.4,-3.7],'france':[46.5,2.0],'germany':[51.2,10.4],
  'italy':[42.8,12.8],'netherlands':[52.1,5.3],'belgium':[50.5,4.5],
  'portugal':[39.4,-8.2],'sweden':[62.0,15.0],'norway':[64.0,10.0],
  'denmark':[56.0,10.0],'finland':[64.0,26.0],'poland':[52.0,20.0],
  'czech republic':[49.8,15.5],'czechia':[49.8,15.5],'austria':[47.5,14.5],
  'switzerland':[47.0,8.2],'greece':[39.0,22.0],'romania':[45.9,24.9],
  'hungary':[47.2,19.4],'slovakia':[48.7,19.7],'bulgaria':[42.7,25.5],
  'croatia':[45.1,15.2],'estonia':[58.6,25.0],'latvia':[56.9,24.6],
  'lithuania':[55.9,23.9],'luxembourg':[49.8,6.1],'ireland':[53.4,-8.2],
  'slovenia':[46.2,14.9],'united kingdom':[54.0,-2.0],'uk':[54.0,-2.0],
  'cyprus':[35.2,33.4],'malta':[35.9,14.5],'ukraine':[49.0,32.0],
  'turkey':[39.0,35.0],'serbia':[44.0,21.0],'albania':[41.0,20.1],
  'north macedonia':[41.6,21.7],'moldova':[47.4,28.4],'iceland':[65.0,-18.0],
  'israel':[31.5,35.0],'morocco':[32.0,-5.5],'georgia':[42.3,43.4],
}

const SECTOR_NORM = {
  'salud':'Salud / Health','health':'Salud / Health',
  'movilidad sostenible':'Movilidad / Mobility','mobility':'Movilidad / Mobility',
  'agroalimentario':'Agroalimentario','agriculture / agrifood':'Agroalimentario',
  'agriculture':'Agroalimentario','agrifood':'Agroalimentario',
  'agroalimentario | agriculture / agrifood':'Agroalimentario',
  'industria':'Industria / Manufacturing','manufacturing / industry 4.0':'Industria / Manufacturing',
  'turismo':'Turismo / Tourism','tourism':'Turismo / Tourism',
  'smart cities':'Smart Cities',
  'energy':'Energía / Energy','energía':'Energía / Energy',
  'logistics':'Logística / Logistics',
  'green deal / circular economy':'Green Deal',
  'other':'Otros','otros':'Otros',
  'tic':'TIC / Digital','fintech':'Finanzas / Fintech','finance':'Finanzas / Fintech',
  'space':'Espacio / Space','espacio':'Espacio / Space',
}

const STAGE_COLORS = { Operational:'#059669', Implementation:'#2563eb', Preparatory:'#7c3aed', Exploratory:'#d97706' }
const PALETTE = ['#0d9488','#059669','#2563eb','#7c3aed','#d97706','#dc2626','#0ea5e9','#f97316','#84cc16','#ec4899']
const CHART_BASE = {
  responsive: true, maintainAspectRatio: false,
  plugins: { legend: { labels: { color:'#64748b', font:{ size:11, family:'Inter' }, boxWidth:12, padding:10 } } }
}

/* ─── STATE (module-level, not reactive) ─────────── */
let allRows = [], filteredRows = []
let mapInstance, clusterGroup
let sortCol = null, sortDir = 1
let statusOriginChart, sectorChart, sourceChart, countriesChart

/* ─── UTILS ─────────────────────────────────────── */
function esc(str) {
  if (!str) return ''
  return str.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;')
}

function normSector(s) {
  if (!s) return 'Sin sector'
  return SECTOR_NORM[s.trim().toLowerCase()] || s.trim()
}

function getCoords(row) {
  if (row.ccaa && row.ccaa.trim()) {
    const key = row.ccaa.trim().toUpperCase()
    if (CCAA_COORDS[key]) return { coords: CCAA_COORDS[key], type: 'ccaa' }
  }
  if (row.countries && row.countries.trim()) {
    const list = row.countries.split(/[;,]/).map(c => c.trim().toLowerCase())
    for (const c of list) if (COUNTRY_COORDS[c]) return { coords: COUNTRY_COORDS[c], type: 'country' }
  }
  return null
}

function stageClass(s) {
  if (!s) return 'tag-def'
  switch(s.toLowerCase()) {
    case 'operational':    return 'tag-op'
    case 'implementation': return 'tag-impl'
    case 'preparatory':    return 'tag-prep'
    case 'exploratory':    return 'tag-expl'
    default:               return 'tag-def'
  }
}

function statusClass(s) {
  if (!s) return 'tag-def'
  const k = s.toLowerCase().replace(/\s/g,'')
  if (k === 'operativo')      return 'tag-s-op'
  if (k === 'endesarrollo')   return 'tag-s-dev'
  if (k === 'proxoperativo')  return 'tag-s-prx'
  return 'tag-def'
}

/* ─── KPIs ──────────────────────────────────────── */
function updateKPIs(rows) {
  const data = rows || allRows
  document.getElementById('kpi-total').textContent       = data.length
  document.getElementById('kpi-spain').textContent       = data.filter(r => r.ccaa && r.ccaa.trim()).length
  document.getElementById('kpi-europe').textContent      = data.filter(r => !r.ccaa && r.countries).length
  const ops = data.filter(r =>
    (r.status && r.status.toLowerCase() === 'operativo') ||
    (r.development_stage && r.development_stage.toLowerCase() === 'operational')
  ).length
  document.getElementById('kpi-operational').textContent = ops
  document.getElementById('count-showing').textContent   = data.length
  document.getElementById('count-total').textContent     = allRows.length
}

/* ─── FILTERS POPULATE ──────────────────────────── */
function populateFilters() {
  const sectors = new Set()
  allRows.forEach(r => {
    if (r.sector) r.sector.split(';').forEach(s => sectors.add(normSector(s.trim())))
  })
  const sEl = document.getElementById('f-sector')
  ;[...sectors].sort().forEach(s => {
    const o = document.createElement('option'); o.value = s; o.textContent = s; sEl.appendChild(o)
  })

  const stages = new Set(allRows.map(r => r.development_stage).filter(Boolean))
  const stEl = document.getElementById('f-stage')
  ;[...stages].sort().forEach(s => {
    const o = document.createElement('option'); o.value = s; o.textContent = s; stEl.appendChild(o)
  })

  const statuses = new Set(allRows.map(r => r.status).filter(Boolean))
  const stEl2 = document.getElementById('f-status')
  ;[...statuses].sort().forEach(s => {
    const o = document.createElement('option'); o.value = s; o.textContent = s; stEl2.appendChild(o)
  })

  document.getElementById('f-search').addEventListener('input', applyFilters)
}

/* ─── MAP ───────────────────────────────────────── */
function initMap() {
  const L = window.L
  mapInstance = L.map('ds-map').setView([46.0, 8.0], 4)

  L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    maxZoom: 19
  }).addTo(mapInstance)

  clusterGroup = L.markerClusterGroup({
    maxClusterRadius: 45,
    spiderfyOnMaxZoom: true,
    showCoverageOnHover: false,
  })

  mapInstance.addLayer(clusterGroup)
  renderMapMarkers(filteredRows)
}

function renderMapMarkers(rows) {
  const L = window.L
  clusterGroup.clearLayers()
  const jitter = () => (Math.random() - 0.5) * 0.4

  rows.forEach(row => {
    const loc = getCoords(row)
    if (!loc) return

    const [lat, lng] = loc.coords

    const marker = L.circleMarker([lat + jitter(), lng + jitter()], {
      radius: 7,
      fillColor: '#0d9488',
      color: '#0f766e',
      weight: 1.5,
      fillOpacity: 0.85,
    })

    const sector1  = row.sector   ? row.sector.split(';')[0].trim() : ''
    const location = row.ccaa     || row.countries || ''
    const stage    = row.development_stage || row.status || ''

    marker.bindPopup(`
      <div style="font-family:'Inter',sans-serif; min-width:200px; max-width:260px;">
        <div class="popup-name">${esc(row.name)}</div>
        ${sector1   ? `<div class="popup-row"><span>🏭</span><span>${esc(sector1)}</span></div>` : ''}
        ${location  ? `<div class="popup-row"><span>📍</span><span>${esc(location)}</span></div>` : ''}
        ${stage     ? `<div class="popup-row"><span>⚡</span><span>${esc(stage)}</span></div>` : ''}
        ${row.promoter ? `<div class="popup-row"><span>🏛️</span><span style="font-size:0.74rem">${esc(row.promoter)}</span></div>` : ''}
        ${row.website  ? `<a class="popup-link" href="${row.website}" target="_blank" rel="noopener">Visit website →</a>` : ''}
      </div>
    `, { maxWidth: 280 })

    clusterGroup.addLayer(marker)
  })
}

/* ─── TABLE ─────────────────────────────────────── */
function renderTable(rows) {
  const data = rows || filteredRows
  const tbody = document.getElementById('table-body')

  if (!data.length) {
    tbody.innerHTML = `<tr><td colspan="8" class="no-rows">No results found for the applied filters.</td></tr>`
    return
  }

  tbody.innerHTML = data.map(r => {
    const sector1  = r.sector ? r.sector.split(';')[0].trim() : '—'
    const location = r.ccaa   || r.countries || '—'
    return `<tr>
      <td class="name-col" style="max-width:180px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">
        ${r.website ? `<a href="${r.website}" target="_blank" rel="noopener" title="${esc(r.name)}">${esc(r.name)}</a>` : esc(r.name)}
      </td>
      <td><span style="font-size:0.75rem;color:var(--ds-slate-600)" title="${esc(r.sector||'')}">${esc(sector1)}</span></td>
      <td>${r.development_stage ? `<span class="tag ${stageClass(r.development_stage)}">${r.development_stage}</span>` : '—'}</td>
      <td>${r.status ? `<span class="tag ${statusClass(r.status)}">${r.status}</span>` : '—'}</td>
      <td><span class="loc-cell" title="${esc(location)}">${esc(location)}</span></td>
      <td style="font-size:0.73rem;color:var(--ds-text-muted);white-space:nowrap">${esc(r.geographical_focus||'—')}</td>
      <td style="font-size:0.73rem;color:var(--ds-text-muted);max-width:160px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis" title="${esc(r.promoter||'')}">${esc(r.promoter||'—')}</td>
      <td>${r.website ? `<a href="${r.website}" target="_blank" rel="noopener" style="color:var(--ds-teal);font-size:0.8rem">↗</a>` : '—'}</td>
    </tr>`
  }).join('')
}

/* ─── DASHBOARD CHARTS ──────────────────────────── */
function renderDashCharts(rows) {
  const data = rows || filteredRows

  // --- Top 10 Sectors (horizontal bar) ---
  const secCount = {}
  data.forEach(r => { if (r.sector) r.sector.split(';').forEach(s => { const n = normSector(s.trim()); secCount[n]=(secCount[n]||0)+1 }) })
  const top10  = Object.entries(secCount).sort((a,b)=>b[1]-a[1]).slice(0,10)
  const secCtx = document.getElementById('sector-chart').getContext('2d')
  if (sectorChart) sectorChart.destroy()
  sectorChart = new window.Chart(secCtx, {
    type: 'bar',
    data: { labels: top10.map(e=>e[0]), datasets:[{ data: top10.map(e=>e[1]), backgroundColor:'#0d9488', borderRadius:4 }] },
    options: { ...CHART_BASE, indexAxis:'y',
      plugins:{ legend:{display:false} },
      scales:{ x:{ticks:{color:'#94a3b8'}, grid:{color:'#f1f5f9'}}, y:{ticks:{color:'#64748b', font:{size:10}}, grid:{display:false}} }
    }
  })

  // --- Status by Origin (grouped bar) ---
  const statusValues = ['Operativo', 'En desarrollo', 'Prox operativo']
  const spainByStatus = { 'Operativo': 0, 'En desarrollo': 0, 'Prox operativo': 0 }
  const europeByStatus = { 'Operativo': 0, 'En desarrollo': 0, 'Prox operativo': 0 }
  data.forEach(r => {
    if (!r.status || !statusValues.includes(r.status)) return
    if (r.ccaa && r.ccaa.trim()) spainByStatus[r.status]++
    else europeByStatus[r.status]++
  })
  const statusOriginCtx = document.getElementById('status-origin-chart').getContext('2d')
  if (statusOriginChart) statusOriginChart.destroy()
  statusOriginChart = new window.Chart(statusOriginCtx, {
    type: 'bar',
    data: {
      labels: statusValues,
      datasets: [
        { label: 'Spain', data: statusValues.map(s => spainByStatus[s]), backgroundColor: '#f97316', borderRadius: 4 },
        { label: 'Rest of Europe', data: statusValues.map(s => europeByStatus[s]), backgroundColor: '#0d9488', borderRadius: 4 },
      ]
    },
    options: {
      ...CHART_BASE,
      plugins: { legend: { labels: { color:'#64748b', font:{ size:11, family:'Inter' }, boxWidth:12, padding:10 } } },
      scales: {
        x: { ticks:{ color:'#94a3b8' }, grid:{ color:'#f1f5f9' } },
        y: { ticks:{ color:'#64748b', stepSize:1 }, grid:{ color:'#f1f5f9' } }
      }
    }
  })

  // --- Data Source (doughnut) ---
  const srcMap = { Radar: 0, CRED: 0, Both: 0, Unknown: 0 }
  data.forEach(r => {
    const s = (r.source || '').trim()
    if (s === 'Radar') srcMap.Radar++
    else if (s === 'CRED') srcMap.CRED++
    else if (s === 'CRED + Radar') srcMap.Both++
    else srcMap.Unknown++
  })
  const sourceCtx = document.getElementById('source-chart').getContext('2d')
  if (sourceChart) sourceChart.destroy()
  sourceChart = new window.Chart(sourceCtx, {
    type: 'doughnut',
    data: {
      labels: ['Radar', 'CRED', 'Both', 'Unknown'],
      datasets: [{ data: [srcMap.Radar, srcMap.CRED, srcMap.Both, srcMap.Unknown],
        backgroundColor: ['#0d9488', '#2563eb', '#7c3aed', '#94a3b8'], borderWidth: 0 }]
    },
    options: { ...CHART_BASE }
  })

  // --- Top Countries (horizontal bar) ---
  const countryMap = {}
  data.forEach(r => {
    if (r.ccaa && r.ccaa.trim()) {
      countryMap['Spain'] = (countryMap['Spain'] || 0) + 1
    } else if (r.countries && r.countries.trim()) {
      r.countries.split(';').map(c => c.trim()).filter(Boolean).forEach(c => {
        countryMap[c] = (countryMap[c] || 0) + 1
      })
    }
  })
  const sortedCountries = Object.entries(countryMap).sort((a, b) => b[1] - a[1]).slice(0, 10)
  const countriesCtx = document.getElementById('countries-chart').getContext('2d')
  if (countriesChart) countriesChart.destroy()
  countriesChart = new window.Chart(countriesCtx, {
    type: 'bar',
    data: {
      labels: sortedCountries.map(e => e[0]),
      datasets: [{ data: sortedCountries.map(e => e[1]),
        backgroundColor: sortedCountries.map(e => e[0] === 'Spain' ? '#f97316' : '#0d9488'),
        borderRadius: 4 }]
    },
    options: { ...CHART_BASE, indexAxis: 'y',
      plugins: { legend: { display: false } },
      scales: {
        x: { ticks:{ color:'#94a3b8' }, grid:{ color:'#f1f5f9' } },
        y: { ticks:{ color:'#64748b', font:{ size:10 } }, grid:{ display: false } }
      }
    }
  })
}

/* ─── FILTERS ────────────────────────────────────── */
function applyFilters() {
  const search = document.getElementById('f-search').value.toLowerCase()
  const sector = document.getElementById('f-sector').value
  const stage  = document.getElementById('f-stage').value
  const status = document.getElementById('f-status').value
  const origin = document.getElementById('f-origin').value

  filteredRows = allRows.filter(r => {
    if (search && !`${r.name} ${r.sector} ${r.description} ${r.promoter}`.toLowerCase().includes(search)) return false
    if (sector) {
      const secs = r.sector ? r.sector.split(';').map(s => normSector(s.trim())) : []
      if (!secs.includes(sector)) return false
    }
    if (stage  && r.development_stage !== stage)  return false
    if (status && r.status !== status)             return false
    if (origin === 'spain'  && !(r.ccaa && r.ccaa.trim())) return false
    if (origin === 'europe' &&  (r.ccaa && r.ccaa.trim())) return false
    return true
  })

  if (sortCol) doSort(sortCol, false)
  renderMapMarkers(filteredRows)
  renderTable(filteredRows)
  renderDashCharts(filteredRows)
  updateKPIs(filteredRows)
}

function clearFilters() {
  ;['f-search','f-sector','f-stage','f-status','f-origin'].forEach(id => {
    document.getElementById(id).value = ''
  })
  sortCol = null
  document.querySelectorAll('#ds-app thead th').forEach(th => th.classList.remove('sorted-asc','sorted-desc'))
  applyFilters()
}

/* ─── SORT ───────────────────────────────────────── */
function sortTable(col) {
  if (sortCol === col) sortDir *= -1; else { sortCol = col; sortDir = 1 }
  document.querySelectorAll('#ds-app thead th').forEach(th => th.classList.remove('sorted-asc','sorted-desc'))
  const th = document.getElementById('th-' + col)
  if (th) th.classList.add(sortDir === 1 ? 'sorted-asc' : 'sorted-desc')
  doSort(col, true)
}

function doSort(col, render) {
  filteredRows.sort((a, b) => {
    const av = (a[col] || '').toLowerCase()
    const bv = (b[col] || '').toLowerCase()
    return av < bv ? -sortDir : av > bv ? sortDir : 0
  })
  if (render) renderTable(filteredRows)
}

/* ─── TABS ───────────────────────────────────────── */
function switchTab(name) {
  document.querySelectorAll('.ds-tab-btn').forEach(b => b.classList.remove('active'))
  document.getElementById('ds-tab-' + name).classList.add('active')
  ;['map','table','dashboard'].forEach(t => {
    document.getElementById('ds-' + t + '-panel').classList.remove('active')
  })
  document.getElementById('ds-' + name + '-panel').classList.add('active')
  if (name === 'map') setTimeout(() => mapInstance && mapInstance.invalidateSize(), 100)
}

/* ─── INIT ───────────────────────────────────────── */
function initDashboard() {
  populateFilters()
  updateKPIs()
  initMap()
  renderTable()
  renderDashCharts()
}

onMounted(() => {
  // Load CSV automatically from the public folder
  window.Papa.parse('/data_spaces_unified.csv', {
    download: true,
    header: true,
    skipEmptyLines: true,
    complete: results => {
      allRows = results.data.filter(r =>
        r.name && r.name.trim() &&
        r.name !== '*Choose an entry in the radar to learn more'
      )
      filteredRows = [...allRows]
      initDashboard()
    }
  })
})

onUnmounted(() => {
  // Clean up map instance when leaving the page
  if (mapInstance) {
    mapInstance.remove()
    mapInstance = null
    clusterGroup = null
  }
  if (statusOriginChart) { statusOriginChart.destroy(); statusOriginChart = null }
  if (sectorChart)       { sectorChart.destroy();       sectorChart = null }
  if (sourceChart)       { sourceChart.destroy();       sourceChart = null }
  if (countriesChart)    { countriesChart.destroy();    countriesChart = null }
  allRows = []; filteredRows = []
  sortCol = null; sortDir = 1
})
</script>

<template>
<div id="ds-app">

  <!-- TABS -->
  <div class="ds-tabs-bar">
    <button class="ds-tab-btn active" id="ds-tab-map" @click="switchTab('map')">
      <svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="3 6 9 3 15 6 21 3 21 18 15 21 9 18 3 21"/><line x1="9" x2="9" y1="3" y2="18"/><line x1="15" x2="15" y1="6" y2="21"/></svg>
      Map
    </button>
    <button class="ds-tab-btn" id="ds-tab-table" @click="switchTab('table')">
      <svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"/><path d="M14 3h7v7"/><path d="M21 3 9 15"/></svg>
      Full Table
    </button>
    <button class="ds-tab-btn" id="ds-tab-dashboard" @click="switchTab('dashboard')">
      <svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect width="7" height="9" x="3" y="3" rx="1"/><rect width="7" height="5" x="14" y="3" rx="1"/><rect width="7" height="9" x="14" y="12" rx="1"/><rect width="7" height="5" x="3" y="16" rx="1"/></svg>
      Dashboard
    </button>
  </div>

  <!-- FILTERS -->
  <div class="ds-filters-bar">
    <span class="ds-fl">Filter:</span>
    <input class="ds-fi" id="f-search" type="text" placeholder="Search by name, sector, promoter…">
    <select class="ds-fs" id="f-sector"  @change="applyFilters()"><option value="">All sectors</option></select>
    <select class="ds-fs" id="f-stage"   @change="applyFilters()"><option value="">All stages</option></select>
    <select class="ds-fs" id="f-status"  @change="applyFilters()"><option value="">All statuses</option></select>
    <select class="ds-fs" id="f-origin"  @change="applyFilters()">
      <option value="">All origins</option>
      <option value="spain">🇪🇸 Spain (CCAA)</option>
      <option value="europe">🇪🇺 Europe</option>
    </select>
    <button class="ds-clear-btn" @click="clearFilters()">✕ Clear filters</button>
    <span class="ds-result-count">Showing <b id="count-showing">—</b> of <b id="count-total">—</b></span>
  </div>

  <!-- MAP PANEL -->
  <div id="ds-map-panel" class="ds-tab-panel active ds-map-panel">
    <div class="ds-map-kpi-row">
      <div class="ds-kpi-card"><div class="ds-kpi-val" id="kpi-total">—</div><div class="ds-kpi-lbl">Initiatives</div></div>
      <div class="ds-kpi-card"><div class="ds-kpi-val" id="kpi-spain">—</div><div class="ds-kpi-lbl">Spain</div></div>
      <div class="ds-kpi-card"><div class="ds-kpi-val" id="kpi-europe">—</div><div class="ds-kpi-lbl">Rest of Europe</div></div>
      <div class="ds-kpi-card"><div class="ds-kpi-val" id="kpi-operational">—</div><div class="ds-kpi-lbl">Operational</div></div>
    </div>
    <div id="ds-map"></div>
  </div>

  <!-- TABLE PANEL -->
  <div id="ds-table-panel" class="ds-tab-panel">
    <div class="ds-table-wrap">
      <table>
        <thead>
          <tr>
            <th @click="sortTable('name')" id="th-name">Name</th>
            <th @click="sortTable('sector')" id="th-sector">Sector</th>
            <th @click="sortTable('development_stage')" id="th-development_stage">Stage</th>
            <th @click="sortTable('status')" id="th-status">Status</th>
            <th>Location</th>
            <th @click="sortTable('geographical_focus')" id="th-geographical_focus">Scope</th>
            <th>Promoter</th>
            <th>Website</th>
          </tr>
        </thead>
        <tbody id="table-body"></tbody>
      </table>
    </div>
  </div>

  <!-- DASHBOARD PANEL -->
  <div id="ds-dashboard-panel" class="ds-tab-panel">
    <div class="ds-dash-grid">
      <div class="ds-dash-card">
        <div class="ds-dash-card-title">Top 10 Sectors</div>
        <div class="ds-dash-chart-wrap"><canvas id="sector-chart"></canvas></div>
      </div>
      <div class="ds-dash-card">
        <div class="ds-dash-card-title">Status by Origin</div>
        <div class="ds-dash-chart-wrap"><canvas id="status-origin-chart"></canvas></div>
      </div>
      <div class="ds-dash-card">
        <div class="ds-dash-card-title">Data Source</div>
        <div class="ds-dash-chart-wrap"><canvas id="source-chart"></canvas></div>
      </div>
      <div class="ds-dash-card">
        <div class="ds-dash-card-title">Top Countries</div>
        <div class="ds-dash-chart-wrap"><canvas id="countries-chart"></canvas></div>
      </div>
    </div>
  </div>

</div>
</template>

<style>
/* ── Prefixed with ds- to avoid conflicts with the rest of the app ── */
:root {
  --ds-teal:        #0d9488;
  --ds-teal-light:  #14b8a6;
  --ds-teal-dark:   #0f766e;
  --ds-teal-bg:     #f0fdfa;
  --ds-slate-800:   #1e293b;
  --ds-slate-600:   #475569;
  --ds-slate-500:   #64748b;
  --ds-slate-400:   #94a3b8;
  --ds-slate-300:   #cbd5e1;
  --ds-slate-200:   #e2e8f0;
  --ds-slate-100:   #f1f5f9;
  --ds-slate-50:    #f8fafc;
  --ds-text:        #0f172a;
  --ds-text-muted:  #64748b;
  --ds-green:       #059669;
  --ds-red:         #dc2626;
}

#ds-app {
  font-family: 'Inter', ui-sans-serif, system-ui, sans-serif;
  font-size: 14px;
  background: var(--ds-slate-50);
  color: var(--ds-text);
}

/* ── KPI CARDS ────────────────────────────────── */
.ds-kpi-card {
  background: var(--ds-slate-50);
  border: 1px solid var(--ds-slate-200);
  border-radius: 10px; padding: 0.7rem 1.2rem;
  min-width: 110px; text-align: center;
}
.ds-kpi-val {
  font-size: 1.5rem; font-weight: 700;
  color: var(--ds-teal); line-height: 1.1;
}
.ds-kpi-lbl {
  font-size: 0.68rem; color: var(--ds-text-muted);
  text-transform: uppercase; letter-spacing: 0.06em; margin-top: 2px;
}

/* ── TABS ────────────────────────────────────── */
.ds-tabs-bar {
  background: white;
  border-bottom: 1px solid var(--ds-slate-200);
  display: flex; align-items: center;
  padding: 0 1.5rem; gap: 0.25rem;
}
.ds-tab-btn {
  display: flex; align-items: center; gap: 6px;
  padding: 0.75rem 1rem;
  border: none; background: none;
  font-family: inherit; font-size: 0.85rem; font-weight: 500;
  color: var(--ds-text-muted); cursor: pointer;
  border-bottom: 2px solid transparent; margin-bottom: -1px;
  transition: color 0.15s, border-color 0.15s; white-space: nowrap;
}
.ds-tab-btn:hover { color: var(--ds-text); }
.ds-tab-btn.active { color: var(--ds-teal); border-bottom-color: var(--ds-teal); }

/* ── FILTERS ─────────────────────────────────── */
.ds-filters-bar {
  background: var(--ds-slate-50);
  border-bottom: 1px solid var(--ds-slate-200);
  padding: 0.6rem 1.5rem;
  display: flex; align-items: center; gap: 0.5rem; flex-wrap: wrap;
}
.ds-fl { font-size: 0.7rem; text-transform: uppercase; letter-spacing: 0.08em; color: var(--ds-text-muted); white-space: nowrap; }
.ds-fi, .ds-fs {
  background: white; border: 1px solid var(--ds-slate-300); color: var(--ds-text);
  border-radius: 7px; padding: 0.35rem 0.7rem;
  font-family: inherit; font-size: 0.82rem; outline: none;
  transition: border-color 0.15s, box-shadow 0.15s;
}
.ds-fi:focus, .ds-fs:focus { border-color: var(--ds-teal); box-shadow: 0 0 0 3px rgba(13,148,136,.12); }
.ds-fi { min-width: 200px; }
.ds-fs { min-width: 145px; cursor: pointer; }
.ds-clear-btn {
  padding: 0.35rem 0.75rem; background: transparent;
  border: 1px solid var(--ds-slate-300); color: var(--ds-text-muted);
  border-radius: 7px; cursor: pointer; font-size: 0.78rem; font-family: inherit;
  transition: all 0.15s;
}
.ds-clear-btn:hover { border-color: var(--ds-red); color: var(--ds-red); }
.ds-result-count { margin-left: auto; font-size: 0.8rem; color: var(--ds-text-muted); white-space: nowrap; }
.ds-result-count b { color: var(--ds-teal); }

/* ── PANELS ──────────────────────────────────── */
.ds-tab-panel { display: none; }
.ds-tab-panel.active { display: block; }

/* MAP */
.ds-map-panel { display: none; height: calc(100vh - 220px); }
.ds-map-panel.active { display: flex !important; flex-direction: column; }
.ds-map-kpi-row {
  display: flex; gap: 0.75rem; flex-wrap: wrap;
  padding: 0.75rem 1.5rem;
  background: white; border-bottom: 1px solid var(--ds-slate-200);
  flex-shrink: 0;
}
.ds-map-kpi-row .ds-kpi-card { padding: 0.4rem 1rem; min-width: 90px; }
.ds-map-kpi-row .ds-kpi-val { font-size: 1.2rem; }
#ds-map { width: 100%; flex: 1; }

/* TABLE */
#ds-table-panel.active { display: block; }
.ds-table-wrap { overflow-x: auto; max-height: calc(100vh - 200px); overflow-y: auto; }
table { width: 100%; border-collapse: collapse; font-size: 0.82rem; }
thead th {
  background: var(--ds-slate-50); color: var(--ds-text-muted);
  font-size: 0.65rem; font-weight: 600; text-transform: uppercase; letter-spacing: 0.08em;
  padding: 0.65rem 0.9rem; text-align: left; border-bottom: 1px solid var(--ds-slate-200);
  position: sticky; top: 0; z-index: 10; white-space: nowrap;
  cursor: pointer; user-select: none; transition: color 0.15s;
}
thead th:hover { color: var(--ds-teal); }
thead th.sorted-asc::after  { content: ' ↑'; color: var(--ds-teal); }
thead th.sorted-desc::after { content: ' ↓'; color: var(--ds-teal); }
tbody tr { border-bottom: 1px solid var(--ds-slate-100); transition: background 0.1s; }
tbody tr:hover { background: var(--ds-teal-bg); }
tbody td { padding: 0.6rem 0.9rem; vertical-align: middle; }
td.name-col { font-weight: 600; color: var(--ds-text); }
td.name-col a { color: var(--ds-teal); text-decoration: none; }
td.name-col a:hover { text-decoration: underline; }
.loc-cell { font-size: 0.75rem; color: var(--ds-text-muted); max-width: 160px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; display: block; }
.no-rows { text-align: center; padding: 3rem; color: var(--ds-text-muted); }

/* Tags */
.tag { display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 0.68rem; font-weight: 500; white-space: nowrap; }
.tag-op   { background: #d1fae5; color: #065f46; }
.tag-impl { background: #dbeafe; color: #1e40af; }
.tag-prep { background: #ede9fe; color: #5b21b6; }
.tag-expl { background: #fef3c7; color: #92400e; }
.tag-def  { background: var(--ds-slate-100); color: var(--ds-text-muted); }
.tag-s-op  { background: #d1fae5; color: #065f46; }
.tag-s-dev { background: #dbeafe; color: #1e40af; }
.tag-s-prx { background: #fef3c7; color: #92400e; }

/* DASHBOARD */
#ds-dashboard-panel.active {
  display: block !important;
  padding: 1.5rem;
  max-width: 1280px; margin: 0 auto;
}
.ds-dash-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
  gap: 1rem;
}
.ds-dash-card { background: white; border: 1px solid var(--ds-slate-200); border-radius: 12px; padding: 1.2rem; }
.ds-dash-card-title { font-size: 0.7rem; font-weight: 700; text-transform: uppercase; letter-spacing: 0.09em; color: var(--ds-text-muted); margin-bottom: 1rem; }
.ds-dash-chart-wrap { position: relative; height: 210px; }

/* LEAFLET POPUP */
.leaflet-popup-content-wrapper {
  border-radius: 10px !important;
  box-shadow: 0 8px 24px rgba(0,0,0,.12) !important;
  border: 1px solid var(--ds-slate-200) !important;
}
.popup-name { font-size: 0.9rem; font-weight: 700; color: var(--ds-text); margin-bottom: 6px; line-height: 1.3; }
.popup-row { display: flex; gap: 6px; align-items: flex-start; font-size: 0.78rem; color: var(--ds-text-muted); margin-bottom: 4px; }
.popup-link { display: inline-block; margin-top: 8px; font-size: 0.78rem; font-weight: 500; color: var(--ds-teal); text-decoration: none; }
.popup-link:hover { text-decoration: underline; }

/* CLUSTERS */
.marker-cluster-small, .marker-cluster-medium, .marker-cluster-large { background-color: rgba(13,148,136,.2) !important; }
.marker-cluster-small div, .marker-cluster-medium div, .marker-cluster-large div {
  background-color: rgba(13,148,136,.7) !important; color: #fff !important;
  font-weight: 700 !important; font-family: 'Inter', sans-serif !important;
}

/* SCROLLBAR */
#ds-app ::-webkit-scrollbar { width: 5px; height: 5px; }
#ds-app ::-webkit-scrollbar-track { background: var(--ds-slate-100); }
#ds-app ::-webkit-scrollbar-thumb { background: var(--ds-slate-300); border-radius: 3px; }
</style>
