/* SHEAradio for the web: a globe you can lean into, the program's own station book, a genre dial, Shea FM, and a little static in between. */
(() => {
  const $ = id => document.getElementById(id), cv = $('globe'), g = cv.getContext('2d'), RAD = Math.PI / 180;
  const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const unit = (la, lo) => [Math.cos(la * RAD) * Math.sin(lo * RAD), Math.sin(la * RAD), Math.cos(la * RAD) * Math.cos(lo * RAD)];
  const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text) e.textContent = text; return e; };
  const store = { get(k, d) { try { return JSON.parse(localStorage.getItem('shea.' + k)) ?? d; } catch { return d; } }, set(k, v) { try { localStorage.setItem('shea.' + k, JSON.stringify(v)); } catch {} } };
  const plain = t => t.normalize('NFKD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
  const mark = u => { let h = 2166136261; for (let i = 0; i < u.length; i++) h = Math.imul(h ^ u.charCodeAt(i), 16777619); return (h >>> 0).toString(36); };

  /* the map */
  const bits = Uint8Array.from(atob(LAND), c => c.charCodeAt(0)), land = [];
  for (let y = 4; y < 172; y += 2) {
    const la = 89.5 - y, step = Math.max(1, Math.round(2 / Math.max(Math.cos(la * RAD), .12)));
    for (let x = 0; x < 360; x += step) { const i = y * 360 + x; if (bits[i >> 3] >> (7 - i % 8) & 1) land.push(unit(la, x - 179.5)); }
  }
  const raw = new Int16Array(Uint8Array.from(atob(LINES), c => c.charCodeAt(0)).buffer), pts = new Float32Array(raw.length / 2 * 3), fine = new Uint8Array(raw.length / 2);
  for (let i = 0; i < fine.length; i++) { fine[i] = raw[i * 2 + 1] & 1; const v = unit((raw[i * 2 + 1] & ~1) / 32767 * 180, raw[i * 2] / 32767 * 180); pts.set(v, i * 3); }
  const towns = CITIES.map(c => [c[0], unit(c[1], c[2])]);

  /* the stations */
  const FM = { name: 'Shea FM', url: 'shea:fm', la: 46.6, lo: -112.04, place: 'Helena, Montana', g: [], fm: true, v: unit(46.6, -112.04), key: 'sheafm', hay: 'shea fm helena montana' };
  let genres = [], all = [FM], pool = all, genre = -1, words = '', favs = new Set(store.get('favs', []));
  let lat = 46, lon = -100, zoom = 1, vla = 0, vlo = 0, fly = null, cur = null, near = [], ni = 0, on = false, spun = false, rest = 0, tries = 0, chosen = false, dirty = 0;
  const hls = !!document.createElement('audio').canPlayType('application/vnd.apple.mpegurl');
  const make = r => ({ name: r[0], url: r[1], la: r[2], lo: r[3], place: r[4], g: r[5], id: r[6], v: unit(r[2], r[3]), key: mark(r[1]) });
  const total = () => { $('count').textContent = `${(all.length - 1).toLocaleString()} stations on this globe. The terminal version has even more, and they keep playing when a browser will not.`; };
  function sift() {
    const q = plain(words).split(/\s+/).filter(Boolean);
    pool = all.filter(s => (genre === -1 || (genre === -2 ? favs.has(s.key) : s.g.includes(genre))) && (!q.length || q.every(w => (s.hay ||= plain(s.name + ' ' + s.place)).includes(w))));
    rank(); show(); dirty = 9;
  }
  const FIRST = ['Jazz', 'Classic Rock', 'Country', 'Classical', 'Pop', 'Hip Hop', 'Soul and Funk', 'Electronic', 'Ambient and Chill', 'Latin', 'Folk', 'Oldies', 'World', 'News'];
  function chips() {
    const n = genres.map(() => 0); for (const s of all) for (const i of s.g) n[i]++;
    const order = genres.map((_, i) => i).filter(i => n[i] > 9).sort((a, b) => n[b] - n[a]), box = $('genres'), wide = box.dataset.all;
    const chip = (i, text, count) => { const b = el('button', 'chip', text); b.type = 'button'; b.setAttribute('aria-pressed', genre === i); if (count) b.append(el('small', '', count.toLocaleString())); b.onclick = () => { genre = genre === i ? -1 : i; chips(); sift(); if (genre !== -1 && on && pool.length) { tries = 0; choose(near[0]); } }; return b; };
    const list = wide ? [...order].sort((a, b) => genres[a].localeCompare(genres[b])) : FIRST.map(n => genres.indexOf(n)).filter(i => order.includes(i));
    if (genre >= 0 && !list.includes(genre)) list.push(genre);
    box.replaceChildren(chip(-1, 'Everything'), ...(favs.size ? [chip(-2, 'Favorites', favs.size)] : []), ...list.map(i => chip(i, genres[i], n[i])));
    if (order.length > 12) { const b = el('button', 'chip more', wide ? 'Fewer genres' : `All ${order.length} genres`); b.type = 'button'; b.onclick = () => { box.dataset.all = wide ? '' : 1; chips(); }; box.append(b); }
  }
  function show() {
    const list = words ? pool.slice(0, 60) : near;
    $('listing').textContent = !pool.length ? 'Nothing by that name. Try fewer words, or another genre.' : words ? `${pool.length.toLocaleString()} found${pool.length > 60 ? ', the first 60 here' : ''}` : 'Closest to the middle of the globe';
    $('list').replaceChildren(...list.map(s => {
      const li = el('li'), b = el('button', 'row'), f = el('button', 'fav', favs.has(s.key) ? '\u2605' : '\u2606');
      b.type = f.type = 'button'; b.append(el('b', '', s.name), el('span', '', s.place)); if (s === cur) b.setAttribute('aria-current', 'true');
      b.onclick = () => choose(s);
      f.setAttribute('aria-label', `Favorite: ${s.name}`); f.setAttribute('aria-pressed', favs.has(s.key));
      f.onclick = () => { favs.has(s.key) ? favs.delete(s.key) : favs.add(s.key); store.set('favs', [...favs]); f.textContent = favs.has(s.key) ? '\u2605' : '\u2606'; f.setAttribute('aria-pressed', favs.has(s.key)); chips(); };
      li.append(b, f); return li;
    }));
  }

  /* sound: an ordinary audio element for stations, a noise generator for the space between them */
  const au = new Audio(); let ac, hiss, dead = 0;
  const vol = () => $('vol').value / 100, say = t => { $('state').textContent = t; };
  function noise(level) {
    if (!ac) return;
    hiss.gain.cancelScheduledValues(ac.currentTime); hiss.gain.setTargetAtTime(level * vol() * .16, ac.currentTime, level ? .05 : .5);
  }
  function wake() {
    if (!ac) {
      ac = new (window.AudioContext || window.webkitAudioContext)();
      const b = ac.createBuffer(1, ac.sampleRate * 3, ac.sampleRate), d = b.getChannelData(0); let l = 0;
      for (let i = 0; i < d.length; i++) { l += (Math.random() * 2 - 1 - l) * .28; d[i] = l * (.7 + .3 * Math.sin(i / 2100)) + (Math.random() < .0004 ? Math.random() - .5 : 0); }
      const s = ac.createBufferSource(); s.buffer = b; s.loop = true; hiss = ac.createGain(); hiss.gain.value = 0; s.connect(hiss).connect(ac.destination); s.start();
    }
    ac.resume(); on = true; $('power').textContent = 'Switch off';
  }
  function power() {
    if (!on) { wake(); if (cur) play(cur); else tune(); return; }
    on = false; $('power').textContent = 'Switch on'; clearTimeout(dead); au.pause(); au.removeAttribute('src'); noise(0); say('Switched off');
  }
  function rank() {
    const c = unit(lat, lon);
    near = pool.map(s => [s.v[0] * c[0] + s.v[1] * c[1] + s.v[2] * c[2], s]).sort((a, b) => b[0] - a[0]).slice(0, 40).map(x => x[1]); ni = 0;
  }

  /* Shea FM: original jams from the program's own synthesizer, with DJ Shea in between */
  const pick = a => a[Math.random() * a.length | 0];
  let deck = [];
  function spin() {
    if (!deck.length) for (const j of [...FMJAMS].sort(() => Math.random() - .5)) deck.push(['assets/dj/' + pick(FMTALK) + '.mp3', 'DJ Shea is talking'], ['assets/jams/' + j[0] + '.mp3', `Playing: ${j[1]}`]);
    const [src, what] = deck.shift(); au.src = src; au.volume = vol(); $('place').textContent = `Helena, Montana. ${what}`; au.play().catch(() => {});
  }
  au.addEventListener('ended', () => { if (on && cur && cur.fm) spin(); });
  const station = s => `${location.origin}${location.pathname}#listen=${s.key}`;
  function play(s) {
    cur = s; dirty = 9; $('name').textContent = s.name; $('place').textContent = [s.place, s.g.slice(0, 3).map(i => genres[i]).join(', ')].filter(Boolean).join('. '); $('send').hidden = $('talk').hidden = false; $('talk').hidden = !s.fm;
    document.querySelectorAll('#list .row').forEach(b => b.removeAttribute('aria-current')); show();
    if (!on) { say('Press Switch on to hear it'); return; }
    if ('mediaSession' in navigator) navigator.mediaSession.metadata = new MediaMetadata({ title: s.name, artist: s.place, album: 'SHEAradio', artwork: [{ src: 'assets/images/shearadio-icon.png' }] });
    clearTimeout(dead);
    if (s.fm) { deck = []; noise(0); spin(); return; }
    say('Tuning'); noise(1); au.src = s.url; au.volume = vol();
    au.play().catch(() => {});
    dead = setTimeout(() => { if (on && au.readyState < 3) skip(); }, 10000);
  }
  function skip() {
    if (chosen) { chosen = false; noise(.4); say('That one is not answering right now'); return; }
    if (tries++ < 8 && near.length > 1) { ni = (ni + 1) % near.length; play(near[ni]); } else { noise(.4); say('Nothing but static here. Spin again.'); tries = 0; }
  }
  function choose(s) { chosen = true; tries = 0; if (!on) wake(); goto(s); play(s); }
  au.addEventListener('playing', () => {
    tries = 0; chosen = false; clearTimeout(dead); say(cur && cur.fm ? 'On the air, from us to you' : 'On the air'); noise(0);
    if (cur && cur.id) fetch('https://de1.api.radio-browser.info/json/url/' + cur.id).catch(() => {});
  });
  au.addEventListener('error', () => { if (on && au.getAttribute('src')) { if (cur && cur.fm) setTimeout(() => { if (on && cur.fm && deck.length) spin(); else say('Shea FM is off the air'); }, 400); else skip(); } });
  const tune = () => { rank(); show(); tries = 0; chosen = false; if (near.length) play(near[0]); };
  $('power').onclick = power;
  $('next').onclick = () => { if (!near.length) return; ni = (ni + 1) % near.length; tries = 0; chosen = false; play(near[ni]); goto(near[ni]); };
  $('dice').onclick = () => { const s = pick(pool); if (!s) return; chosen = false; goto(s, () => { rank(); near = [s, ...near.filter(q => q !== s)].slice(0, 40); tries = 0; play(s); }); if (on) noise(1); };
  $('sheafm').onclick = () => { if (!all.includes(FM)) return; choose(FM); };
  $('talk').onclick = () => { if (cur && cur.fm) { if (!on) wake(); deck.unshift(['assets/dj/' + pick(FMTALK) + '.mp3', 'DJ Shea is talking']); spin(); } };
  $('vol').value = store.get('vol', 70);
  $('vol').oninput = () => { au.volume = vol(); store.set('vol', +$('vol').value); };
  let typing = 0;
  $('find').oninput = () => { clearTimeout(typing); typing = setTimeout(() => { words = $('find').value.trim(); sift(); }, 160); };

  /* send it to a phone or a mailbox */
  const dlg = $('sendto');
  $('send').onclick = () => {
    const text = `I'm listening to ${cur.name}${cur.place ? ' (' + cur.place + ')' : ''} on SHEAradio.`, url = station(cur);
    if (navigator.share && matchMedia('(pointer: coarse)').matches) { navigator.share({ title: cur.name, text, url }).catch(() => {}); return; }
    $('sendwhat').textContent = cur.name; $('sendmail').href = `mailto:?subject=${encodeURIComponent(cur.name + ' on SHEAradio')}&body=${encodeURIComponent(text + '\n\n' + url)}`; $('sendsms').href = `sms:?&body=${encodeURIComponent(text + ' ' + url)}`;
    $('sendcopy').textContent = 'Copy the link'; $('sendcopy').onclick = () => navigator.clipboard.writeText(text + ' ' + url).then(() => { $('sendcopy').textContent = 'Copied'; }, () => { $('sendcopy').textContent = url; });
    dlg.showModal();
  };
  dlg.addEventListener('click', e => { if (e.target === dlg) dlg.close(); });

  /* motion */
  function goto(s, then) { vla = vlo = 0; spun = false; fly = { a: lat, b: lon, c: s.la, d: lon + ((s.lo - lon + 540) % 360 - 180), t: performance.now(), then, n: still ? 1 : 1400 }; }
  const lean = f => { zoom = Math.max(1, Math.min(14, zoom * f)); dirty = 9; };
  $('closer').onclick = () => lean(1.5); $('farther').onclick = () => lean(1 / 1.5);
  cv.addEventListener('wheel', e => { if (!e.ctrlKey && document.activeElement !== cv && !drag && !cur && !spun) return; e.preventDefault(); lean(Math.exp(-e.deltaY * (e.ctrlKey ? .01 : .0016))); }, { passive: false });
  let drag = null, pinch = 0; const fingers = new Map();
  const K = () => 57.3 / (cv.clientWidth * .46 * zoom);
  cv.onpointerdown = e => { cv.setPointerCapture(e.pointerId); fingers.set(e.pointerId, [e.clientX, e.clientY]); pinch = 0; drag = [e.clientX, e.clientY, performance.now()]; vla = vlo = 0; fly = null; };
  cv.onpointermove = e => {
    if (!drag) return;
    fingers.set(e.pointerId, [e.clientX, e.clientY]); dirty = 9;
    if (fingers.size === 2) { const [a, b] = [...fingers.values()], d = Math.hypot(a[0] - b[0], a[1] - b[1]); if (pinch) lean(d / pinch); pinch = d; return; }
    const n = performance.now(), dt = Math.max(n - drag[2], 8) / 1000, dx = (e.clientX - drag[0]) * K(), dy = (e.clientY - drag[1]) * K();
    lat = Math.max(-85, Math.min(85, lat + dy)); lon -= dx / Math.max(Math.cos(lat * RAD), .3);
    vla = vla * .6 + dy / dt * .4; vlo = vlo * .6 - dx / dt * .4; drag = [e.clientX, e.clientY, n]; if ((Math.abs(dx) + Math.abs(dy)) * zoom > .05) { spun = true; if (on) noise(.8); }
  };
  cv.onpointerup = cv.onpointercancel = e => { fingers.delete(e.pointerId); pinch = 0; drag = fingers.size ? [...[...fingers.values()][0], performance.now()] : null; rest = performance.now(); };
  cv.onkeydown = e => {
    const k = { ArrowLeft: [0, -60], ArrowRight: [0, 60], ArrowUp: [45, 0], ArrowDown: [-45, 0] }[e.key];
    if (k) { e.preventDefault(); fly = null; vla += k[0] / zoom; vlo += k[1] / zoom; spun = true; rest = performance.now(); if (on) noise(.8); }
    else if (e.key === '+' || e.key === '=') lean(1.3); else if (e.key === '-') lean(1 / 1.3);
  };

  function sun() {
    const d = Date.now() / 864e5 + 2440587.5 - 2451545, m = (357.529 + .98560028 * d) * RAD, q = 280.459 + .98564736 * d, l = (q + 1.915 * Math.sin(m)) * RAD, e = 23.44 * RAD;
    const ra = Math.atan2(Math.cos(e) * Math.sin(l), Math.cos(l)) / RAD, st = (18.697374558 + 24.06570982441908 * d) % 24 * 15;
    return unit(Math.asin(Math.sin(e) * Math.sin(l)) / RAD, ra - st);
  }
  const INK = ['rgba(190,214,242,.85)', 'rgba(150,172,204,.55)', 'rgba(150,172,204,.28)', 'rgba(84,158,226,.6)'];
  let last = performance.now(), drawn = 0;
  function frame(now) {
    requestAnimationFrame(frame);
    const dt = Math.min((now - last) / 1000, .1); last = now;
    if (fly) {
      const p = Math.min((now - fly.t) / fly.n, 1), s = p * p * (3 - 2 * p); lat = fly.a + (fly.c - fly.a) * s; lon = fly.b + (fly.d - fly.b) * s; dirty = 2;
      if (p >= 1) { const f = fly.then; fly = null; if (f) f(); else if (!words) { const k = cur; rank(); if (k) near = [k, ...near.filter(q => q !== k)].slice(0, 40); show(); } }
    } else if (!drag) {
      lat = Math.max(-85, Math.min(85, lat + vla * dt)); lon += vlo * dt; const f = Math.exp(-dt * 3); vla *= f; vlo *= f;
      if (!on && !spun && !cur && !still) { lon += dt * 4; dirty = 2; }
      if (Math.abs(vla) + Math.abs(vlo) > .05) dirty = 2;
      if (spun && (Math.abs(vla) + Math.abs(vlo)) * zoom < 1.5 && now - rest > 350) { spun = false; words = $('find').value = ''; if (pool !== all || genre === -1) sift(); tune(); }
    }
    const px = Math.min(devicePixelRatio || 1, 2), W = Math.round(cv.clientWidth * px); if (cv.width !== W) { cv.width = cv.height = W; dirty = 2; }
    if (!dirty && now - drawn < (cur && !still ? 33 : 900)) return;                   // nothing moved: let the laptop rest
    dirty = Math.max(dirty - 1, 0); drawn = now;
    const R = W * .46 * zoom, c = W / 2, la = lat * RAD, lo = lon * RAD, cl = Math.cos(la), sl = Math.sin(la), co = Math.cos(lo), so = Math.sin(lo), S = sun(), round = W * .46;
    const pr = v => [c + (v[0] * co - v[2] * so) * R, c - (v[1] * cl - (v[0] * so + v[2] * co) * sl) * R, v[1] * sl + (v[0] * so + v[2] * co) * cl];
    g.clearRect(0, 0, W, W); g.save();
    g.beginPath(); g.arc(c, c, round, 0, 7); g.clip();
    const G = g.createRadialGradient(c - R * .3, c - R * .35, R * .1, c, c, R); G.addColorStop(0, '#18304f'); G.addColorStop(1, '#0b1322');
    g.fillStyle = G; g.fillRect(0, 0, W, W);
    const r = W / 380 * Math.min(Math.sqrt(zoom), 1.8), edge = 1 / zoom, front = zoom > 1.1 ? Math.sqrt(Math.max(0, 1 - 2.1 * edge * edge)) : .02;
    if (zoom < 5) for (const day of [0, 1]) {
      g.fillStyle = day ? '#6f86a6' : '#2b3a54'; g.globalAlpha = Math.min(1, 1.6 - zoom * .3); g.beginPath();
      for (const v of land) { if ((v[0] * S[0] + v[1] * S[1] + v[2] * S[2] > 0) != day) continue; const q = pr(v); if (q[2] > front) { const z = r * (.4 + .5 * q[2]); g.rect(q[0] - z, q[1] - z, z * 2, z * 2); } }
      g.fill();
    }
    g.globalAlpha = 1;
    for (let k = 0; k < 4; k++) {                                                       // coasts, borders, states, rivers
      if (k > 1 && zoom < 2.2) break;
      g.strokeStyle = INK[k]; g.lineWidth = (k ? .8 : 1.1) * px; g.beginPath();
      for (let h = 0, i = 0; h < HEADS.length; i += HEADS[h + 1], h += 2) {
        if (HEADS[h] >> 1 !== k || (HEADS[h] & 1 && zoom < 1.8)) continue;
        let pen = false;
        for (let j = i, e = i + HEADS[h + 1]; j < e; j++) {
          if (fine[j] && zoom < 2.2) continue;
          const a = pts[j * 3], b = pts[j * 3 + 1], d = pts[j * 3 + 2], q = a * so + d * co;
          if (b * sl + q * cl < front) { pen = false; continue; }
          const x = c + (a * co - d * so) * R, y = c - (b * cl - q * sl) * R; pen ? g.lineTo(x, y) : g.moveTo(x, y); pen = true;
        }
      }
      g.stroke();
    }
    const quiet = genre !== -1 || words; g.fillStyle = quiet ? '#ffb05c' : 'rgba(255,176,92,.8)'; g.beginPath();
    const z = r * (quiet ? .95 : .62);
    for (const s of pool) { const v = s.v, q = v[0] * so + v[2] * co; if (v[1] * sl + q * cl > front) g.rect(c + (v[0] * co - v[2] * so) * R - z, c - (v[1] * cl - q * sl) * R - z, z * 2, z * 2); }
    g.fill();
    if (zoom > 1.7) {                                                                  // names, biggest towns first, never on top of each other
      g.font = `${Math.round(11.5 * px)}px "Avenir Next", "Segoe UI", sans-serif`; const taken = []; let left = 16;
      for (const [name, v] of towns.slice(0, Math.min(700, 30 * zoom ** 1.6))) {
        const q = pr(v); if (q[2] < front || Math.hypot(q[0] - c, q[1] - c) > round * .9) continue;
        const wd = g.measureText(name).width + 8 * px, box = [q[0], q[1] - 9 * px, q[0] + wd, q[1] + 7 * px];
        if (taken.some(t => box[0] < t[2] && box[2] > t[0] && box[1] < t[3] && box[3] > t[1])) continue;
        taken.push(box); g.fillStyle = 'rgba(9,12,19,.55)'; g.fillRect(...box.slice(0, 2), wd, 16 * px); g.fillStyle = '#dbe5f2'; g.fillText(name, q[0] + 4 * px, q[1] + 3 * px); if (!--left) break;
      }
    }
    { const q = pr(FM.v); if (q[2] > front) { g.fillStyle = '#7ec8ff'; g.beginPath(); g.arc(q[0], q[1], r * 2.1, 0, 7); g.fill(); } }
    if (cur) { const q = pr(cur.v); if (q[2] > 0) { const w = still ? .4 : (now / 1400) % 1; g.strokeStyle = `rgba(255,255,255,${1 - w})`; g.lineWidth = 2 * px; g.beginPath(); g.arc(q[0], q[1], r * 3 + w * r * 16, 0, 7); g.stroke(); g.fillStyle = '#fff'; g.beginPath(); g.arc(q[0], q[1], r * 2, 0, 7); g.fill(); } }
    g.strokeStyle = 'rgba(242,246,251,.8)'; g.lineWidth = 1.5 * px; g.beginPath(); const x = W / 380;
    for (const [a, b] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) { g.moveTo(c + a * x * 6, c + b * x * 6); g.lineTo(c + a * x * 13, c + b * x * 13); } g.stroke();
    g.restore(); g.strokeStyle = 'rgba(126,200,255,.35)'; g.lineWidth = px; g.beginPath(); g.arc(c, c, round, 0, 7); g.stroke();
  }

  /* opening the book: what ships with the page first, then the whole thing */
  all = [FM, ...STARTER.map(r => make([...r.slice(0, 5), [], r[6]]))]; pool = all; total(); rank(); show(); chips();
  const link = () => { const m = location.hash.match(/listen=(\w+)/), s = m && all.find(q => q.key === m[1]); if (s) { genre = -1; words = ''; goto(s); play(s); } return !!s; };
  link(); addEventListener('hashchange', link);
  fetch('stations.json').then(r => r.json()).then(d => {
    genres = d.genres; all = [FM, ...d.rows.filter(r => hls || !r[7]).map(make)]; if (cur && !cur.fm) cur = all.find(s => s.key === cur.key) || cur;
    chips(); sift(); total(); if (!cur) link();
  }).catch(() => {});
  requestAnimationFrame(frame);
})();
