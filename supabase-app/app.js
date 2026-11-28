import { createClient } from 'https://cdn.jsdelivr.net/npm/@supabase/supabase-js@2/+esm';
import { SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY } from './config.js';

const db = createClient(SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY);
const root = document.getElementById('app');
let authUser = null;
let profile = null;
let view = 'worker';
let notice = '';
let noticeKind = '';
let mapPoints = [];
let renderToken = 0;

const esc = (value = '') => String(value).replace(/[&<>"']/g, ch => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
}[ch]));
const pad = value => String(value).padStart(2, '0');
const stamp = date => `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`;
const dayToday = () => stamp(new Date()).slice(0, 10);
const monthStart = () => `${dayToday().slice(0, 7)}-01`;
const money = value => Number(value || 0).toFixed(2);
const q = selector => root.querySelector(selector);
const isAdmin = () => profile?.role === 'admin';

function setNotice(text, kind = '') {
  notice = text;
  noticeKind = kind;
  render();
}

function noticeHtml() {
  if (!notice) return '';
  return `<div class="msg ${esc(noticeKind)}">${esc(notice)}</div>`;
}

async function loadProfile() {
  const { data, error } = await db.from('mim_profiles').select('*').eq('id', authUser.id).maybeSingle();
  if (error) {
    notice = error.message;
    noticeKind = 'err';
    profile = null;
    return;
  }
  profile = data;
  if (profile?.theme) document.documentElement.dataset.theme = profile.theme;
}

async function boot() {
  const { data } = await db.auth.getSession();
  authUser = data.session?.user ?? null;
  if (authUser) await loadProfile();
  db.auth.onAuthStateChange(async (_event, session) => {
    authUser = session?.user ?? null;
    if (authUser) await loadProfile();
    else profile = null;
    render();
  });
  render();
}

async function register() {
  const email = q('#email').value.trim().toLowerCase();
  const password = q('#password').value;
  const { data, error } = await db.auth.signUp({ email, password });
  if (error) return setNotice(error.message, 'err');
  if (!data.session) return setNotice('Sahkan email anda dulu, then log masuk.', 'ok');
  authUser = data.session.user;
  const username = email.split('@')[0].replace(/[^a-z0-9._-]/g, '').slice(0, 60);
  const result = await db.rpc('mim_bootstrap_admin', { p_username: username });
  if (result.error) return setNotice(result.error.message, 'err');
  await loadProfile();
  setNotice('Admin pertama berjaya dicipta.', 'ok');
}

async function signIn() {
  const email = q('#email').value.trim();
  const password = q('#password').value;
  const { data, error } = await db.auth.signInWithPassword({ email, password });
  if (error) return setNotice(error.message, 'err');
  authUser = data.user;
  const { data: existing } = await db.from('mim_profiles').select('id').eq('id', authUser.id).maybeSingle();
  if (!existing) {
    const username = email.split('@')[0].replace(/[^a-z0-9._-]/g, '').slice(0, 60);
    await db.rpc('mim_bootstrap_admin', { p_username: username });
  }
  await loadProfile();
  notice = '';
  render();
}

async function signOut() {
  await db.auth.signOut();
  profile = null;
  view = 'worker';
  render();
}

async function toggleTheme() {
  const next = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
  const result = await db.rpc('mim_set_prefs', { p_lang: profile?.lang || 'ms', p_theme: next });
  if (result.error) return setNotice(result.error.message, 'err');
  document.documentElement.dataset.theme = next;
  if (profile) profile.theme = next;
  render();
}

function renderLogin() {
  root.innerHTML = `<div class="wrap"><div class="card login">
    <h1>MIM ATTENDENCE</h1>
    <p class="muted">Log masuk dengan akaun Supabase Auth.</p>
    ${noticeHtml()}
    <label>Email</label><input id="email" type="email" autocomplete="username">
    <label>Password</label><input id="password" type="password" autocomplete="current-password">
    <div class="row" style="margin-top:14px">
      <button class="primary" id="signin">Log masuk</button>
      <button id="register">Daftar admin pertama</button>
    </div>
  </div></div>`;
  q('#signin').onclick = signIn;
  q('#register').onclick = register;
}

function renderNoProfile() {
  root.innerHTML = `<div class="wrap"><div class="card">
    <h1>MIM ATTENDENCE</h1>
    ${noticeHtml()}
    <p>Akaun <b>${esc(authUser.email)}</b> belum ada profil MIM.</p>
    <p class="muted">Minta admin tambah akaun ini, atau log keluar dan guna “Daftar admin pertama” jika belum ada admin.</p>
    <button id="logout">Log keluar</button>
  </div></div>`;
  q('#logout').onclick = signOut;
}

function tabs() {
  const items = [
    ['worker', 'Worker'],
    ['attendance', 'Kehadiran'],
    ['payroll', 'Gaji'],
    ['profile', 'Profil']
  ];
  if (isAdmin()) items.push(['people', 'Pekerja'], ['map', 'Peta'], ['timeline', 'Timeline'], ['admin', 'Admin']);
  return items.map(([key, label]) =>
    `<button data-view="${key}" class="${view === key ? 'active' : ''}">${label}</button>`
  ).join('');
}

function render() {
  const token = ++renderToken;
  if (!authUser) return renderLogin();
  if (!profile) return renderNoProfile();
  root.innerHTML = `<div class="wrap">
    <div class="card" style="display:flex;justify-content:space-between;align-items:center;gap:12px">
      <div><h1>MIM ATTENDENCE</h1><div class="muted">${esc(authUser.email)} · ${esc(profile.role)}</div></div>
      <div class="row" style="flex:0 0 auto">
        <button id="theme">${document.documentElement.dataset.theme === 'dark' ? 'Cerah' : 'Gelap'}</button>
        <button id="logout">Log keluar</button>
      </div>
    </div>
    <nav>${tabs()}</nav>
    ${noticeHtml()}
    <div id="panel"></div>
  </div>`;
  q('#logout').onclick = signOut;
  q('#theme').onclick = toggleTheme;
  root.querySelectorAll('[data-view]').forEach(button => {
    button.onclick = () => { view = button.dataset.view; notice = ''; render(); };
  });
  renderPanel(token);
}

async function renderPanel(token = renderToken) {
  if (!q('#panel')) return;
  let html = '';
  try {
    if (view === 'worker') html = await workerHtml();
    else if (view === 'attendance') html = await attendanceHtml();
    else if (view === 'payroll') html = await payrollHtml();
    else if (view === 'profile') html = await profileHtml();
    else if (view === 'people' && isAdmin()) html = await peopleHtml();
    else if (view === 'map' && isAdmin()) html = await mapHtml();
    else if (view === 'timeline' && isAdmin()) html = await timelineHtml();
    else if (view === 'admin' && isAdmin()) html = await adminHtml();
  } catch (error) {
    html = `<div class="card"><div class="msg err">${esc(error?.message || String(error))}</div></div>`;
  }
  if (token !== renderToken || !q('#panel')) return;
  q('#panel').innerHTML = html;
  wirePanel();
}

async function workerHtml() {
  const pid = profile.person_id;
  const { data: consent } = await db.from('mim_consent').select('consent_gps').eq('person_id', pid ?? -1).maybeSingle();
  const { data: row } = pid
    ? await db.from('mim_attendance').select('*').eq('person_id', pid).eq('day', dayToday()).maybeSingle()
    : { data: null };
  const { data: pay } = await db.rpc('mim_payroll', { p_from: monthStart(), p_to: dayToday(), p_person_id: pid ?? null });
  const current = pay?.[0];
  return `<div class="card">
    <h2>Clock hari ini · ${dayToday()}</h2>
    ${pid ? '' : '<div class="msg err">Akaun ini belum linked dengan pekerja.</div>'}
    <div class="row">
      <button class="primary" id="clockin" ${row?.check_in ? 'disabled' : ''}>Check-in</button>
      <button id="clockout" ${!row?.check_in || row?.check_out ? 'disabled' : ''}>Check-out</button>
      <label style="flex:0 0 auto"><input id="consent" type="checkbox" ${consent?.consent_gps ? 'checked' : ''} style="width:auto"> GPS consent</label>
      <button id="ping">Ping lokasi</button>
    </div>
    <p class="muted">${row?.check_in ? `Check-in: ${esc(row.check_in)}` : 'Belum check-in'} · ${row?.check_out ? `Check-out: ${esc(row.check_out)}` : 'Belum check-out'}</p>
    ${row?.note ? `<p class="muted">Nota: ${esc(row.note)}</p>` : ''}
  </div>
  <div class="card"><h2>Gaji bulan ini</h2>
    ${current ? `<p>Gross: <b>${money(current.gross_pay)} ${esc(current.currency)}</b> · Net: <b>${money(current.gross_pay)}</b></p>
    ${current.admin_review_required ? `<div class="msg err">${esc(current.admin_review_required)}</div>` : ''}` : '<p class="muted">Tiada data gaji.</p>'}
  </div>`;
}

async function attendanceHtml() {
  const day = q('#day')?.value || dayToday();
  const { data: people } = await db.from('mim_people').select('id,name,role').order('name');
  const { data: rows } = await db.from('mim_attendance').select('*').eq('day', day);
  const byPerson = new Map((rows || []).map(row => [row.person_id, row]));
  return `<div class="card"><h2>Kehadiran</h2>
    <div class="row"><label>Tarikh<input id="day" type="date" value="${esc(day)}"></label></div>
    <table><thead><tr><th>Nama</th><th>Role</th><th>Check-in</th><th>Check-out</th><th>Nota</th>${isAdmin() ? '<th>Tindakan</th>' : ''}</tr></thead><tbody>
    ${(people || []).map(person => {
      const row = byPerson.get(person.id) || {};
      return `<tr><td>${esc(person.name)}</td><td>${esc(person.role)}</td><td>${esc(row.check_in || '-')}</td><td>${esc(row.check_out || '-')}</td><td>${esc(row.note || '')}</td>${isAdmin() ? `<td><button data-clock="in" data-id="${person.id}">IN</button> <button data-clock="out" data-id="${person.id}">OUT</button></td>` : ''}</tr>`;
    }).join('')}
    </tbody></table>
  </div>`;
}

async function payrollHtml() {
  const from = q('#from')?.value || monthStart();
  const to = q('#to')?.value || dayToday();
  const { data, error } = await db.rpc('mim_payroll', { p_from: from, p_to: to });
  if (error) return `<div class="card"><div class="msg err">${esc(error.message)}</div></div>`;
  return `<div class="card"><h2>Gaji</h2>
    <div class="row"><label>Dari<input id="from" type="date" value="${esc(from)}"></label><label>Hingga<input id="to" type="date" value="${esc(to)}"></label></div>
    <table><thead><tr><th>Nama</th><th>Hari</th><th>Jam</th><th>Base</th><th>OT</th><th>Gross</th><th>Semakan</th></tr></thead><tbody>
    ${(data || []).map(row => `<tr><td>${esc(row.name)}</td><td>${money(row.days_present)}</td><td>${money(row.worked_hours)}</td><td>${money(row.base_pay)}</td><td>${money(row.ot_pay)}</td><td><b>${money(row.gross_pay)}</b></td><td>${esc(row.admin_review_required || '-')}</td></tr>`).join('')}
    </tbody></table>
  </div>`;
}

async function profileHtml() {
  const pid = profile.person_id;
  if (!pid) return '<div class="card"><p class="muted">Tiada profil pekerja.</p></div>';
  const { data: person } = await db.from('mim_people').select('*').eq('id', pid).maybeSingle();
  if (!person) return '<div class="card"><p class="muted">Tiada profil pekerja.</p></div>';
  let photo = '';
  if (person.photo_file) {
    const url = db.storage.from('mim-photos').createSignedUrl(person.photo_file, 3600);
    const signed = await url;
    if (signed.data?.signedUrl) photo = `<img class="photo" src="${esc(signed.data.signedUrl)}" alt="photo">`;
  }
  const days = person.certificate_expires_at
    ? Math.ceil((new Date(person.certificate_expires_at) - new Date()) / 86400000)
    : null;
  return `<div class="card"><h2>${esc(person.full_name || person.name)}</h2>
    <div class="row" style="align-items:center">
      ${photo}
      <div><div class="muted">IC</div><div>${esc(person.ic_no || '-')}</div>
      <div class="muted">Telefon</div><div>${esc(person.phone_no || '-')}</div>
      <div class="muted">Emel</div><div>${esc(person.email || '-')}</div></div>
      <div><div class="muted">Bank</div><div>${esc(person.bank_name || '-')} ${esc(person.bank_account || '-')}</div>
      <div class="muted">Sijil</div><div>${esc(person.certificate_name || '-')}</div>
      <div class="muted">Luput</div><div>${esc(person.certificate_expires_at || '-')} ${days === null ? '' : `<span class="badge ${days < 0 ? 'bad' : 'warn'}">${days} hari</span>`}</div></div>
    </div>
  </div>`;
}

async function peopleHtml() {
  const { data: people } = await db.from('mim_people').select('*').order('name');
  return `<div class="card"><h2>Tambah pekerja</h2>
    <form id="addperson" class="row">
      <label>Nama<input name="name" required maxlength="120"></label>
      <label>Role<input name="role" maxlength="120"></label>
      <label>Nama penuh<input name="full_name" maxlength="120"></label>
      <label>IC<input name="ic_no" maxlength="20"></label>
      <label>Telefon<input name="phone_no" maxlength="20"></label>
      <label>Emel<input name="email" maxlength="120"></label>
      <label>Bank<input name="bank_name" maxlength="120"></label>
      <label>No akaun<input name="bank_account" maxlength="120"></label>
      <label>Sijil<input name="certificate_name" maxlength="160"></label>
      <label>Tarikh luput<input name="certificate_expires_at" type="date"></label>
      <button class="primary" type="submit">Tambah</button>
    </form>
  </div>
  <div class="card"><h2>Senarai pekerja</h2>
    <table><thead><tr><th>Nama</th><th>Role</th><th>Telefon</th><th>Emel</th><th>Tindakan</th></tr></thead><tbody>
    ${(people || []).map(person => `<tr><td>${esc(person.name)}</td><td>${esc(person.role)}</td><td>${esc(person.phone_no || '-')}</td><td>${esc(person.email || '-')}</td><td><button class="danger" data-delete="${person.id}">Padam</button></td></tr>`).join('')}
    </tbody></table>
  </div>`;
}

async function adminHtml() {
  const { data: profiles } = await db.from('mim_profiles').select('username,role,person_id,created_at').order('username');
  const { data: salary } = await db.from('mim_salary').select('person_id,currency,salary_type,base_salary,ot_rate_per_hour,effective_from').order('person_id');
  const { data: ot } = await db.from('mim_ot').select('id,person_id,day,ot_hours,approved').order('day', { ascending: false }).limit(50);
  return `<div class="card"><h2>Akaun</h2>
    <form id="adduser" class="row">
      <label>Emel<input name="email" type="email" required></label>
      <label>Password<input name="password" type="password" minlength="8" required></label>
      <label>Role<select name="role"><option value="worker">worker</option><option value="admin">admin</option></select></label>
      <label>Person ID<input name="person_id" type="number" min="1"></label>
      <button class="primary" type="submit">Tambah akaun</button>
    </form>
    <table><thead><tr><th>Username</th><th>Role</th><th>Person</th><th>Dicipta</th></tr></thead><tbody>
    ${(profiles || []).map(row => `<tr><td>${esc(row.username)}</td><td>${esc(row.role)}</td><td>${esc(row.person_id || '-')}</td><td>${esc(row.created_at)}</td></tr>`).join('')}
    </tbody></table>
  </div>
  <div class="card"><h2>Salary & OT</h2>
    <form id="addsalary" class="row">
      <label>Person ID<input name="person_id" type="number" min="1" required></label>
      <label>Jenis<select name="salary_type"><option>monthly</option><option>daily</option><option>hourly</option></select></label>
      <label>Base<input name="base_salary" type="number" min="0" step="0.01" required></label>
      <label>OT rate/jam<input name="ot_rate_per_hour" type="number" min="0" step="0.01" required></label>
      <label>Berlaku<input name="effective_from" type="date" value="${dayToday()}"></label>
      <button class="primary" type="submit">Simpan gaji</button>
    </form>
    <form id="addot" class="row">
      <label>Person ID<input name="person_id" type="number" min="1" required></label>
      <label>Tarikh<input name="day" type="date" value="${dayToday()}" required></label>
      <label>OT jam<input name="ot_hours" type="number" min="0" step="0.25" required></label>
      <label style="flex:0 0 auto"><input name="approved" type="checkbox" style="width:auto"> Lulus</label>
      <button class="primary" type="submit">Simpan OT</button>
    </form>
    <p class="muted">Salary: ${(salary || []).length} rekod · OT: ${(ot || []).length} rekod terakhir</p>
    <table><thead><tr><th>Person</th><th>Tarikh</th><th>Jam OT</th><th>Status</th><th>Tindakan</th></tr></thead><tbody>
    ${(ot || []).map(row => `<tr><td>${esc(row.person_id)}</td><td>${esc(row.day)}</td><td>${money(row.ot_hours)}</td><td>${row.approved ? '<span class="badge ok">Lulus</span>' : '<span class="badge warn">Belum</span>'}</td><td><button data-ot="${row.id}" data-approved="${row.approved ? 0 : 1}">${row.approved ? 'Batal lulus' : 'Luluskan'}</button></td></tr>`).join('')}
    </tbody></table>
  </div>
  <div class="card"><h2>Auto checkout 17:30</h2>
    <button id="autocheckout" class="danger">Jalankan untuk ${dayToday()}</button>
  </div>`;
}

function locationFilters() {
  return {
    day: q('#mapday')?.value || q('#timeday')?.value || dayToday(),
    personId: q('#mapperson')?.value || q('#timeperson')?.value || ''
  };
}

function hoursBetween(start, end) {
  if (!start || !end) return 0;
  const from = new Date(start);
  const to = new Date(end);
  return to > from ? (to - from) / 3600000 : 0;
}

function suggestedOt(row, day) {
  if (!row?.check_in || !row?.check_out) return 0;
  const end = new Date(row.check_out);
  const cutoff = new Date(`${day}T17:30:00`);
  return Math.max(0, (end - cutoff) / 3600000);
}

async function mapHtml() {
  const { day, personId } = locationFilters();
  const { data: people } = await db.from('mim_people').select('id,name,role').order('name');
  const { data: retention } = await db.from('mim_retention').select('location_logs_days').maybeSingle();
  let query = db.from('mim_location_logs')
    .select('id,person_id,occurred_at,lat,lng,accuracy_m,event,note')
    .eq('day', day)
    .order('occurred_at', { ascending: false });
  let countQuery = db.from('mim_location_logs').select('id', { count: 'exact', head: true }).eq('day', day);
  if (personId) {
    query = query.eq('person_id', Number(personId));
    countQuery = countQuery.eq('person_id', Number(personId));
  }
  const { data: logs } = await query;
  const { count } = await countQuery;
  const latest = new Map();
  (logs || []).forEach(row => {
    if (!latest.has(row.person_id)) latest.set(row.person_id, row);
  });
  mapPoints = [...latest.values()].map(row => ({
    ...row,
    name: people?.find(person => person.id === row.person_id)?.name || `#${row.person_id}`
  }));
  return `<div class="card"><h2>Peta lokasi · ${esc(day)}</h2>
    <div class="msg err">Data lokasi dipadam automatik selepas ${esc(retention?.location_logs_days ?? 30)} hari (polisi; tiada padam automatik dijalankan).</div>
    <div class="row">
      <label>Tarikh<input id="mapday" type="date" value="${esc(day)}"></label>
      <label>Pekerja<select id="mapperson"><option value="">Semua</option>${(people || []).map(person => `<option value="${person.id}" ${String(person.id) === String(personId) ? 'selected' : ''}>${esc(person.name)}</option>`).join('')}</select></label>
    </div>
    <p class="muted">Titik terbaru: ${mapPoints.length} · Rekod histori: ${count ?? 0}</p>
    <div id="map"></div>
  </div>`;
}

async function timelineHtml() {
  const { day, personId } = locationFilters();
  const { data: people } = await db.from('mim_people').select('id,name,role').order('name');
  let attendanceQuery = db.from('mim_attendance').select('*').eq('day', day);
  let locationQuery = db.from('mim_location_logs').select('*').eq('day', day).order('occurred_at', { ascending: false });
  if (personId) {
    attendanceQuery = attendanceQuery.eq('person_id', Number(personId));
    locationQuery = locationQuery.eq('person_id', Number(personId));
  }
  const { data: attendance } = await attendanceQuery;
  const { data: logs } = await locationQuery;
  const lastLocation = new Map();
  (logs || []).forEach(row => {
    if (!lastLocation.has(row.person_id)) lastLocation.set(row.person_id, row);
  });
  const shown = (people || []).filter(person => !personId || String(person.id) === String(personId));
  return `<div class="card"><h2>Timeline kerja · ${esc(day)}</h2>
    <div class="msg warn">Masa standard 08:30–17:30. OT selepas 17:30 adalah cadangan; admin yang luluskan.</div>
    <div class="row">
      <label>Tarikh<input id="timeday" type="date" value="${esc(day)}"></label>
      <label>Pekerja<select id="timeperson"><option value="">Semua</option>${shown.map(person => `<option value="${person.id}" ${String(person.id) === String(personId) ? 'selected' : ''}>${esc(person.name)}</option>`).join('')}</select></label>
    </div>
    <table><thead><tr><th>Nama</th><th>Check-in</th><th>Check-out</th><th>Jam</th><th>Cadangan OT</th><th>Lokasi terakhir</th><th>Masa</th><th>Event</th></tr></thead><tbody>
    ${shown.map(person => {
      const row = (attendance || []).find(item => item.person_id === person.id) || {};
      const last = lastLocation.get(person.id) || {};
      return `<tr><td>${esc(person.name)}<br><span class="muted">${esc(person.role)}</span></td><td>${esc(row.check_in || '-')}</td><td>${esc(row.check_out || '-')}</td><td>${money(hoursBetween(row.check_in, row.check_out))}</td><td>${money(suggestedOt(row, day))}</td><td>${last.lat != null ? `${Number(last.lat).toFixed(5)}, ${Number(last.lng).toFixed(5)} (±${money(last.accuracy_m)}m)` : '-'}</td><td>${esc(last.occurred_at || '-')}</td><td>${esc(last.event || '-')}</td></tr>`;
    }).join('')}
    </tbody></table>
  </div>`;
}

function initMap() {
  if (!window.L || !document.getElementById('map')) return;
  const map = L.map('map').setView([3.139, 101.6869], 11);
  L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
    maxZoom: 19,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
  }).addTo(map);
  const group = L.featureGroup().addTo(map);
  mapPoints.forEach(point => {
    const popup = `<b>${esc(point.name)}</b><br>${esc(point.occurred_at)}<br>${esc(point.event)}<br>${Number(point.lat).toFixed(5)}, ${Number(point.lng).toFixed(5)} (±${money(point.accuracy_m)}m)${point.note ? `<br>${esc(point.note)}` : ''}`;
    L.marker([point.lat, point.lng]).bindPopup(popup).addTo(group);
  });
  if (mapPoints.length) map.fitBounds(group.getBounds(), { padding: [30, 30] });
}

async function maybeLocation(personId, event) {
  const { data: consent } = await db.from('mim_consent').select('consent_gps').eq('person_id', personId).maybeSingle();
  if (!consent?.consent_gps || !navigator.geolocation) return;
  navigator.geolocation.getCurrentPosition(async position => {
    await db.from('mim_location_logs').insert({
      person_id: personId,
      lat: position.coords.latitude,
      lng: position.coords.longitude,
      accuracy_m: position.coords.accuracy,
      source: 'browser_gps',
      event
    });
  }, () => {}, { enableHighAccuracy: true, timeout: 10000 });
}

async function clock(kind, personId = profile.person_id) {
  if (!personId) return setNotice('Akaun belum linked dengan pekerja.', 'err');
  const day = dayToday();
  const field = kind === 'in' ? 'check_in' : 'check_out';
  const { data: row } = await db.from('mim_attendance').select('*').eq('person_id', personId).eq('day', day).maybeSingle();
  if (row?.[field]) return setNotice(kind === 'in' ? 'Sudah check-in hari ini.' : 'Sudah check-out hari ini.', 'err');
  const now = stamp(new Date());
  const result = row
    ? await db.from('mim_attendance').update({ [field]: now }).eq('id', row.id)
    : await db.from('mim_attendance').insert({ person_id: personId, day, [field]: now });
  if (result.error) return setNotice(result.error.message, 'err');
  await maybeLocation(personId, kind === 'in' ? 'clock_in' : 'clock_out');
  setNotice(kind === 'in' ? 'Check-in disimpan.' : 'Check-out disimpan.', 'ok');
}

function wirePanel() {
  if (view === 'worker') {
    q('#clockin')?.addEventListener('click', () => clock('in'));
    q('#clockout')?.addEventListener('click', () => clock('out'));
    q('#ping')?.addEventListener('click', () => maybeLocation(profile.person_id, 'worker_ping'));
    q('#consent')?.addEventListener('change', async event => {
      if (!profile.person_id) return setNotice('Akaun belum linked.', 'err');
      const result = await db.from('mim_consent').upsert({
        person_id: profile.person_id,
        consent_gps: event.target.checked,
        consent_at: new Date().toISOString(),
        notice_version: 'mim-attendence-gps-v1'
      }, { onConflict: 'person_id' });
      setNotice(result.error ? result.error.message : 'Consent GPS dikemaskini.', result.error ? 'err' : 'ok');
    });
  }
  if (view === 'attendance') {
    q('#day')?.addEventListener('change', renderPanel);
    root.querySelectorAll('[data-clock]').forEach(button => {
      button.onclick = () => clock(button.dataset.clock, Number(button.dataset.id));
    });
  }
  if (view === 'payroll') {
    q('#from')?.addEventListener('change', renderPanel);
    q('#to')?.addEventListener('change', renderPanel);
  }
  if (view === 'people') {
    q('#addperson')?.addEventListener('submit', async event => {
      event.preventDefault();
      const form = new FormData(event.target);
      const row = Object.fromEntries(form.entries());
      const { error } = await db.from('mim_people').insert({
        name: row.name,
        role: row.role,
        full_name: row.full_name,
        ic_no: row.ic_no,
        phone_no: row.phone_no,
        email: row.email,
        bank_name: row.bank_name,
        bank_account: row.bank_account,
        certificate_name: row.certificate_name,
        certificate_expires_at: row.certificate_expires_at || null
      });
      setNotice(error ? error.message : 'Pekerja ditambah.', error ? 'err' : 'ok');
    });
    root.querySelectorAll('[data-delete]').forEach(button => {
      button.onclick = async () => {
        const { error } = await db.from('mim_people').delete().eq('id', Number(button.dataset.delete));
        setNotice(error ? error.message : 'Pekerja dipadam.', error ? 'err' : 'ok');
      };
    });
  }
  if (view === 'admin') {
    q('#adduser')?.addEventListener('submit', async event => {
      event.preventDefault();
      const form = new FormData(event.target);
      const payload = {
        email: form.get('email'),
        password: form.get('password'),
        role: form.get('role'),
        personId: form.get('person_id') ? Number(form.get('person_id')) : null
      };
      const { data, error } = await db.functions.invoke('mim-create-user', { body: payload });
      setNotice(error ? error.message : (data?.message || 'Akaun dicipta.'), error ? 'err' : 'ok');
    });
    q('#addsalary')?.addEventListener('submit', async event => {
      event.preventDefault();
      const form = new FormData(event.target);
      const { error } = await db.from('mim_salary').upsert({
        person_id: Number(form.get('person_id')),
        salary_type: form.get('salary_type'),
        base_salary: Number(form.get('base_salary')),
        ot_rate_per_hour: Number(form.get('ot_rate_per_hour')),
        effective_from: form.get('effective_from') || '1900-01-01'
      }, { onConflict: 'person_id,effective_from' });
      setNotice(error ? error.message : 'Gaji disimpan.', error ? 'err' : 'ok');
    });
    q('#addot')?.addEventListener('submit', async event => {
      event.preventDefault();
      const form = new FormData(event.target);
      const { error } = await db.from('mim_ot').upsert({
        person_id: Number(form.get('person_id')),
        day: form.get('day'),
        ot_hours: Number(form.get('ot_hours')),
        approved: form.has('approved')
      }, { onConflict: 'person_id,day' });
      setNotice(error ? error.message : 'OT disimpan.', error ? 'err' : 'ok');
    });
    root.querySelectorAll('[data-ot]').forEach(button => {
      button.onclick = async () => {
        const approved = button.dataset.approved === '1';
        const { error } = await db.from('mim_ot').update({
          approved,
          approved_by: approved ? (profile.username || '') : ''
        }).eq('id', Number(button.dataset.ot));
        setNotice(error ? error.message : (approved ? 'OT diluluskan.' : 'Kelulusan OT dibatalkan.'), error ? 'err' : 'ok');
      };
    });
    q('#autocheckout')?.addEventListener('click', async () => {
      const { data, error } = await db.rpc('mim_auto_checkout', { p_day: dayToday() });
      setNotice(error ? error.message : `${data} rekod auto check-out.`, error ? 'err' : 'ok');
    });
  }
  if (view === 'map') {
    q('#mapday')?.addEventListener('change', renderPanel);
    q('#mapperson')?.addEventListener('change', renderPanel);
    initMap();
  }
  if (view === 'timeline') {
    q('#timeday')?.addEventListener('change', renderPanel);
    q('#timeperson')?.addEventListener('change', renderPanel);
  }
}

boot();
