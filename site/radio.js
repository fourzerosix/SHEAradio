/* SHEAradio for the web: a dotted globe, live stations from Radio Browser, and a little static in between. */
(() => {
  const $ = id => document.getElementById(id), cv = $('globe'), g = cv.getContext('2d'), RAD = Math.PI / 180;
  const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const unit = (la, lo) => [Math.cos(la * RAD) * Math.sin(lo * RAD), Math.sin(la * RAD), Math.cos(la * RAD) * Math.cos(lo * RAD)];
  const bits = Uint8Array.from(atob(LAND), c => c.charCodeAt(0)), land = [];
  for (let y = 4; y < 172; y += 2) {
    const la = 89.5 - y, step = Math.max(1, Math.round(2 / Math.max(Math.cos(la * RAD), .12)));
    for (let x = 0; x < 360; x += step) { const i = y * 360 + x; if (bits[i >> 3] >> (7 - i % 8) & 1) land.push(unit(la, x - 179.5)); }
  }
  let stations = [], lat = 46, lon = -100, vla = 0, vlo = 0, fly = null, cur = null, near = [], ni = 0, on = false, spun = false, rest = 0, tries = 0;
  const load = rows => { stations = rows.map(r => ({ name: r[0], url: r[1], la: r[2], lo: r[3], place: r[4], tags: r[5], id: r[6], v: unit(r[2], r[3]) })); };
  load(STARTER);
  $('count').textContent = `${stations.length} stations here to begin with. The terminal version has tens of thousands.`;
  fetch('https://de1.api.radio-browser.info/json/stations/search?has_geo_info=true&is_https=true&hidebroken=true&codec=MP3&order=clickcount&reverse=true&limit=4000')
    .then(r => r.json()).then(d => {
      const rows = d.filter(s => s.geo_lat && /^https:/.test(s.url_resolved) && !s.hls)
        .map(s => [String(s.name).trim().slice(0, 80), s.url_resolved, +s.geo_lat, +s.geo_long, [s.state, s.country].filter(Boolean).join(', '), s.tags, s.stationuuid]);
      if (rows.length > 200) { load(rows); $('count').textContent = `${rows.length.toLocaleString()} live stations on this globe. The terminal version has tens of thousands.`; }
    }).catch(() => {});

  /* sound: an ordinary audio element for stations, a noise generator for the space between them */
  const au = new Audio(); let ac, hiss;
  const vol = () => $('vol').value / 100;
  function noise(level) {
    if (!ac) return;
    hiss.gain.cancelScheduledValues(ac.currentTime); hiss.gain.setTargetAtTime(level * vol() * .16, ac.currentTime, level ? .05 : .5);
  }
  function power() {
    on = !on; $('power').textContent = on ? 'Switch off' : 'Switch on';
    if (!on) { au.pause(); au.removeAttribute('src'); noise(0); say('Switched off'); return; }
    if (!ac) {
      ac = new (window.AudioContext || window.webkitAudioContext)();
      const b = ac.createBuffer(1, ac.sampleRate * 3, ac.sampleRate), d = b.getChannelData(0); let l = 0;
      for (let i = 0; i < d.length; i++) { l += (Math.random() * 2 - 1 - l) * .28; d[i] = l * (.7 + .3 * Math.sin(i / 2100)) + (Math.random() < .0004 ? Math.random() - .5 : 0); }
      const s = ac.createBufferSource(); s.buffer = b; s.loop = true; hiss = ac.createGain(); hiss.gain.value = 0; s.connect(hiss).connect(ac.destination); s.start();
    }
    ac.resume(); tune();
  }
  const say = t => { $('state').textContent = t; };
  const rank = () => {
    const c = unit(lat, lon);
    near = stations.map(s => [s.v[0] * c[0] + s.v[1] * c[1] + s.v[2] * c[2], s]).sort((a, b) => b[0] - a[0]).slice(0, 40).map(x => x[1]); ni = 0;
  };
  function play(s) {
    cur = s; $('name').textContent = s.name; $('place').textContent = [s.place, s.tags && s.tags.split(',').slice(0, 3).join(', ')].filter(Boolean).join('. ');
    if (!on) { say('Press Switch on to hear it'); return; }
    say('Tuning'); noise(1); au.src = s.url; au.volume = vol();
    au.play().catch(() => {});
    clearTimeout(play.t); play.t = setTimeout(() => { if (on && au.readyState < 3) skip(); }, 9000);
  }
  function skip() { if (tries++ < 6 && near.length) { ni = (ni + 1) % near.length; play(near[ni]); } else { say('Nothing but static here. Spin again.'); tries = 0; } }
  au.addEventListener('playing', () => {
    tries = 0; say('On the air'); noise(0);
    if (cur && cur.id) fetch('https://de1.api.radio-browser.info/json/url/' + cur.id).catch(() => {});
  });
  au.addEventListener('error', () => { if (on && au.getAttribute('src')) skip(); });
  const tune = () => { rank(); tries = 0; if (near.length) play(near[0]); };
  $('power').onclick = power;
  $('next').onclick = () => { if (!near.length) rank(); ni = (ni + 1) % near.length; tries = 0; play(near[ni]); goto(near[ni]); };
  $('dice').onclick = () => { const s = stations[Math.random() * stations.length | 0]; goto(s, () => { rank(); near = [s, ...near.filter(q => q !== s)]; tries = 0; play(s); }); if (on) noise(1); };
  $('vol').oninput = () => { au.volume = vol(); };

  /* motion */
  function goto(s, then) { vla = vlo = 0; spun = false; fly = { a: lat, b: lon, c: s.la, d: lon + ((s.lo - lon + 540) % 360 - 180), t: performance.now(), then, n: still ? 1 : 1400 }; }
  let drag = null;
  const K = () => 57.3 / (cv.width * .46) * (cv.width / cv.clientWidth);
  cv.onpointerdown = e => { cv.setPointerCapture(e.pointerId); drag = [e.clientX, e.clientY, performance.now()]; vla = vlo = 0; fly = null; };
  cv.onpointermove = e => {
    if (!drag) return;
    const n = performance.now(), dt = Math.max(n - drag[2], 8) / 1000, dx = (e.clientX - drag[0]) * K(), dy = (e.clientY - drag[1]) * K();
    lat = Math.max(-85, Math.min(85, lat + dy)); lon -= dx / Math.max(Math.cos(lat * RAD), .3);
    vla = vla * .6 + dy / dt * .4; vlo = vlo * .6 - dx / dt * .4; drag = [e.clientX, e.clientY, n]; if (Math.abs(dx) + Math.abs(dy) > .05) { spun = true; if (on) noise(.8); }
  };
  cv.onpointerup = cv.onpointercancel = () => { drag = null; rest = performance.now(); };
  cv.onkeydown = e => { const k = { ArrowLeft: [0, -60], ArrowRight: [0, 60], ArrowUp: [45, 0], ArrowDown: [-45, 0] }[e.key]; if (k) { e.preventDefault(); fly = null; vla += k[0]; vlo += k[1]; spun = true; rest = performance.now(); if (on) noise(.8); } };

  function sun() {
    const d = Date.now() / 864e5 + 2440587.5 - 2451545, m = (357.529 + .98560028 * d) * RAD, q = 280.459 + .98564736 * d, l = (q + 1.915 * Math.sin(m)) * RAD, e = 23.44 * RAD;
    const ra = Math.atan2(Math.cos(e) * Math.sin(l), Math.cos(l)) / RAD, st = (18.697374558 + 24.06570982441908 * d) % 24 * 15;
    return unit(Math.asin(Math.sin(e) * Math.sin(l)) / RAD, ra - st);
  }
  let last = performance.now();
  function frame(now) {
    const dt = Math.min((now - last) / 1000, .1); last = now;
    if (fly) {
      const p = Math.min((now - fly.t) / fly.n, 1), s = p * p * (3 - 2 * p); lat = fly.a + (fly.c - fly.a) * s; lon = fly.b + (fly.d - fly.b) * s;
      if (p >= 1) { const f = fly.then; fly = null; if (f) f(); }
    } else if (!drag) {
      lat = Math.max(-85, Math.min(85, lat + vla * dt)); lon += vlo * dt; const f = Math.exp(-dt * 3); vla *= f; vlo *= f;
      if (!on && !spun && !cur && !still) lon += dt * 4;
      if (spun && Math.abs(vla) + Math.abs(vlo) < 1.5 && now - rest > 350) { spun = false; tune(); }
    }
    const px = Math.min(devicePixelRatio || 1, 2), W = Math.round(cv.clientWidth * px); if (cv.width !== W) { cv.width = cv.height = W; }
    const R = W * .46, c = W / 2, la = lat * RAD, lo = lon * RAD, cl = Math.cos(la), sl = Math.sin(la), co = Math.cos(lo), so = Math.sin(lo), S = sun();
    const pr = v => [c + (v[0] * co - v[2] * so) * R, c - (v[1] * cl - (v[0] * so + v[2] * co) * sl) * R, v[1] * sl + (v[0] * so + v[2] * co) * cl];
    g.clearRect(0, 0, W, W);
    const G = g.createRadialGradient(c - R * .3, c - R * .35, R * .1, c, c, R); G.addColorStop(0, '#18304f'); G.addColorStop(1, '#0b1322');
    g.fillStyle = G; g.beginPath(); g.arc(c, c, R, 0, 7); g.fill();
    g.strokeStyle = 'rgba(126,200,255,.35)'; g.lineWidth = px; g.stroke();
    const r = W / 380;
    for (const day of [0, 1]) {
      g.fillStyle = day ? '#8fa6c4' : '#33435e'; g.beginPath();
      for (const v of land) { if ((v[0] * S[0] + v[1] * S[1] + v[2] * S[2] > 0) != day) continue; const q = pr(v); if (q[2] > .02) { const z = r * (.5 + .6 * q[2]); g.rect(q[0] - z, q[1] - z, z * 2, z * 2); } }
      g.fill();
    }
    g.fillStyle = 'rgba(255,176,92,.85)'; g.beginPath();
    for (const s of stations) { const q = pr(s.v); if (q[2] > .03) { g.moveTo(q[0] + r, q[1]); g.arc(q[0], q[1], r * .95, 0, 6.3); } }
    g.fill();
    if (cur) { const q = pr(cur.v); if (q[2] > 0) { const w = still ? .4 : (now / 1400) % 1; g.strokeStyle = `rgba(255,255,255,${1 - w})`; g.lineWidth = 2 * px; g.beginPath(); g.arc(q[0], q[1], r * 3 + w * r * 16, 0, 7); g.stroke(); g.fillStyle = '#fff'; g.beginPath(); g.arc(q[0], q[1], r * 2, 0, 7); g.fill(); } }
    g.strokeStyle = 'rgba(242,246,251,.8)'; g.lineWidth = 1.5 * px; g.beginPath();
    for (const [a, b] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) { g.moveTo(c + a * r * 6, c + b * r * 6); g.lineTo(c + a * r * 13, c + b * r * 13); } g.stroke();
    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);
})();
