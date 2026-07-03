/* Plane Comms Tracker — frontend.
   Map + live aircraft (internet ADS-B) on the left, aircraft table + HackRF
   airband comms control on the right. All endpoints are same-origin. */

let map, CFG;
let CENTER = [39.4175, -77.3744];
const markers = {};        // hex -> L.marker
let selectedHex = null;
let inFlight = false;

// ---------- helpers ----------
const $ = (id) => document.getElementById(id);

// ADS-B callsign/registration/type are broadcast by the aircraft and fully
// attacker-controllable, so escape every dynamic string before it touches innerHTML.
function esc(s){
  return String(s).replace(/[&<>"']/g, c =>
    ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}

function altColor(a){
  if(a === 'ground' || a == null) return '#888';
  a = +a;
  if(a < 5000)  return '#e74c3c';
  if(a < 18000) return '#e67e22';
  if(a < 30000) return '#f1c40f';
  return '#2ecc71';
}
function altText(a){ return (a === 'ground') ? 'GND' : (a == null ? '?' : (+a).toLocaleString() + ' ft'); }

function distNm(ll){
  const R = 3440.065; // nm
  const [la1, lo1] = CENTER.map(d => d * Math.PI/180);
  const la2 = ll[0]*Math.PI/180, lo2 = ll[1]*Math.PI/180;
  const dla = la2-la1, dlo = lo2-lo1;
  const h = Math.sin(dla/2)**2 + Math.cos(la1)*Math.cos(la2)*Math.sin(dlo/2)**2;
  return Math.round(2*R*Math.asin(Math.sqrt(h)));
}

function planeIcon(track, alt){
  return L.divIcon({
    className:'', iconSize:[28,28],
    html:`<div class="plane" style="transform:rotate(${track||0}deg)">
      <svg viewBox="0 0 24 24" width="28" height="28">
        <path fill="${altColor(alt)}" stroke="#0b0e12" stroke-width="0.8"
          d="M12 2l1.6 6.2L22 12.4v1.7l-8.4-2.1-0.6 5.6 2.4 1.8v1.3L12 21l-3.8 0.9v-1.3l2.4-1.8-0.6-5.6L2 14.1v-1.7l8.4-4.2z"/>
      </svg></div>`
  });
}

// ---------- map ----------
function initMap(){
  CENTER = [CFG.center.lat, CFG.center.lon];
  map = L.map('map', { zoomControl:true, preferCanvas:true }).setView(CENTER, CFG.zoom);
  L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
    maxZoom:18, attribution:'© OpenStreetMap'
  }).addTo(map);
  // airport reference markers
  (CFG.airports || []).forEach(a => {
    L.circleMarker([a.lat, a.lon], { radius:4, color:'#fff', weight:1,
      fillColor:'#4aa3ff', fillOpacity:1 })
      .addTo(map).bindTooltip(`${a.icao} ${a.name}`, {className:'airport-ref'});
  });
}

// ---------- aircraft feed ----------
async function refresh(){
  if(inFlight || document.hidden) return;
  inFlight = true;
  try{
    const r = await fetch('/api/aircraft');
    const j = await r.json();
    const list = j.ac || [];
    const seen = new Set();
    const rows = [];

    for(const ac of list){
      if(ac.lat == null || ac.lon == null) continue;
      const hex = ac.hex; seen.add(hex);
      const ll = [ac.lat, ac.lon];
      const cs = esc((ac.flight || hex).trim());
      const alt = (ac.alt_baro === undefined ? null : ac.alt_baro);

      let m = markers[hex];
      if(!m){
        m = L.marker(ll, { icon:planeIcon(ac.track, alt) }).addTo(map);
        m.on('click', () => selectRow(hex, true));
        markers[hex] = m;
      } else {
        m.setLatLng(ll);
        m.setIcon(planeIcon(ac.track, alt));
      }
      m.bindPopup(
        `<b>${cs}</b><br>Alt ${altText(alt)}<br>Spd ${ac.gs ?? '?'} kt`+
        `<br>Hdg ${ac.track ?? '?'}°` + (ac.squawk ? `<br>Sqk ${esc(ac.squawk)}` : '')+
        (ac.r ? `<br>${esc(ac.r)}${ac.t ? ' · '+esc(ac.t) : ''}` : '')
      );
      rows.push({ hex, cs, alt, gs:ac.gs, track:ac.track, dist:distNm(ll) });
    }

    // remove stale
    for(const hex of Object.keys(markers)){
      if(!seen.has(hex)){ map.removeLayer(markers[hex]); delete markers[hex]; }
    }

    renderTable(rows.sort((a,b) => a.dist - b.dist));
    setStatus(list.length, j);
  } catch(e){
    setConn('err');
  } finally {
    inFlight = false;
  }
}

function renderTable(rows){
  const body = $('ac-body');
  body.innerHTML = rows.map(r => `
    <tr data-hex="${r.hex}" class="${r.hex===selectedHex?'selected':''}">
      <td><span class="alt-dot" style="background:${altColor(r.alt)}"></span>${r.cs}</td>
      <td>${altText(r.alt)}</td>
      <td>${r.gs!=null?Math.round(r.gs):'—'}</td>
      <td>${r.track!=null?Math.round(r.track)+'°':'—'}</td>
      <td>${r.dist} nm</td>
    </tr>`).join('');
  body.querySelectorAll('tr').forEach(tr =>
    tr.addEventListener('click', () => selectRow(tr.dataset.hex, false)));
}

function selectRow(hex, fromMarker){
  selectedHex = hex;
  document.querySelectorAll('#ac-body tr').forEach(tr =>
    tr.classList.toggle('selected', tr.dataset.hex === hex));
  const m = markers[hex];
  if(m){
    if(!fromMarker){ map.panTo(m.getLatLng()); }
    m.openPopup();
    const tr = document.querySelector(`#ac-body tr[data-hex="${hex}"]`);
    if(tr) tr.scrollIntoView({block:'nearest'});
  }
}

function setStatus(count, j){
  $('ac-count').textContent = count;
  $('ac-source').textContent = j.source || '—';
  const t = j.now ? new Date(j.now*1000) : new Date();
  $('ac-updated').textContent = t.toLocaleTimeString();
  setConn(j.stale ? 'stale' : 'ok');
}
function setConn(state){
  const d = $('conn-dot');
  d.className = 'dot' + (state==='ok'?' ok':state==='stale'?' stale':' err');
}

// ---------- comms (LiveATC online audio) ----------
// LiveATC feeds are named receiver bundles, not per-MHz channels. Clicking a
// feed points the <audio> element at the same-origin proxy /api/comms/stream/<mount>.
let activeMount = null;     // mount currently playing (for chip highlight)
let activeLabel = '';       // its label (for status/error messages)
const audio = () => $('atc-audio');

function buildPresets(){
  const wrap = $('presets');
  wrap.innerHTML = (CFG.feeds || []).map(g => `
    <div class="preset-group">
      <div class="grp-name">${esc(g.airport)}</div>
      <div class="chips">
        ${g.feeds.map(f => `
          <button class="chip" data-mount="${esc(f.mount)}" data-label="${esc(f.label)}">
            <i class="feed-dot"></i><span>${esc(f.label)}</span>
          </button>`).join('')}
      </div>
    </div>`).join('');
  wrap.querySelectorAll('.chip').forEach(b =>
    b.addEventListener('click', () => listen(b.dataset.mount, b.dataset.label)));
}

function listen(mount, label){
  const a = audio();
  activeMount = mount;
  activeLabel = label;
  // cache-bust so re-clicking a feed forces a fresh connection
  a.src = `/api/comms/stream/${encodeURIComponent(mount)}?t=${Date.now()}`;
  a.volume = (+$('vol').value) / 100;
  setCommsError(null);
  a.play().catch(err => {
    // NotAllowedError = browser autoplay policy (needs a user gesture); the click
    // itself is a gesture, so this is rare. Anything else here is a load failure
    // (offline feed → our 503), which the 'error' event also reports.
    if(err && err.name === 'NotAllowedError')
      setCommsError('Click the feed again to allow audio.');
  });
  setNowPlaying(label, 'loading');
}

function stopComms(){
  const a = audio();
  a.pause();
  a.removeAttribute('src');
  a.load();
  activeMount = null;
  setNowPlaying(null);
}

function setVolume(){
  audio().volume = (+$('vol').value) / 100;
  $('vol-val').textContent = $('vol').value;
}

function setCommsError(msg){
  const err = $('comms-error');
  if(msg){ err.hidden = false; err.textContent = msg; }
  else { err.hidden = true; }
}

function setNowPlaying(label, state){
  const np = $('now-playing');
  const foot = $('comms-foot');
  if(label){
    np.className = 'now live';
    np.textContent = (state === 'loading' ? '… ' : '▶ ') + label;
    foot.textContent = 'ATC: ' + label + ' · LiveATC.net';
  } else {
    np.className = 'now idle';
    np.textContent = 'Idle';
    foot.textContent = 'ATC: idle · LiveATC.net';
  }
  // highlight active feed chip
  document.querySelectorAll('.chip').forEach(c =>
    c.classList.toggle('active', activeMount != null && c.dataset.mount === activeMount));
}

async function pollFeedStatus(){
  try{
    const j = await (await fetch('/api/comms/status')).json();
    const st = j.status || {};
    document.querySelectorAll('.chip').forEach(c => {
      const up = st[c.dataset.mount];
      c.classList.toggle('feed-up', up === true);
      c.classList.toggle('feed-down', up === false);
      c.title = up === false ? 'feeder offline right now' : (up === true ? 'live' : '');
    });
  }catch(e){}
}

function wireAudio(){
  const a = audio();
  a.addEventListener('playing', () => {
    const lbl = document.querySelector('.chip.active span');
    setNowPlaying(lbl ? lbl.textContent : 'live', 'playing');
  });
  a.addEventListener('error', () => {
    if(!activeMount) return;
    const lbl = activeLabel;
    activeMount = null;
    setCommsError(`“${lbl}” is offline right now — LiveATC feeders go up/down by time of day. Try another feed (KDCA Reagan feeds are usually up).`);
    setNowPlaying(null);
  });
}

// ---------- wire up ----------
function debounce(fn, ms){ let t; return (...a)=>{ clearTimeout(t); t=setTimeout(()=>fn(...a),ms); }; }

async function boot(){
  CFG = await (await fetch('/api/config')).json();
  $('region').textContent = (CFG.airports && CFG.airports[0]) ? CFG.airports[0].name : '';
  initMap();
  buildPresets();
  wireAudio();

  $('btn-stop').addEventListener('click', stopComms);
  $('vol').addEventListener('input', setVolume);

  document.addEventListener('visibilitychange', () => { if(!document.hidden) refresh(); });

  refresh(); setInterval(refresh, 5000);
  pollFeedStatus(); setInterval(pollFeedStatus, 45000);
}

boot();
