/* Shea's Rolodex. Cards hang on a spindle below the picture; `pos` is the card standing up, in fractions while it turns. */
(() => {
  const $ = id => document.getElementById(id), box = $('rolodex'), wheel = $('wheel'), n = CARDS.length;
  if (!box || !n) return;
  const still = matchMedia('(prefers-reduced-motion: reduce)'), tabs = [...new Set(CARDS.map(c => c.tab))];
  const wrap = i => ((i % n) + n) % n, near = (i, p) => p + ((i - p) % n + n * 1.5) % n - n / 2;      // the copy of card i closest to p
  let pos = 0, goal = 0, raf = 0, last = 0, drag = null, seen = false;
  const print = CARDS.map(() => 0), live = new Map();
  const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text) e.textContent = text; return e; };
  const label = c => [c.text, c.date].filter(Boolean).join(', ') || 'Shea';

  function media(card, i, front) {
    const p = CARDS[i].prints[print[i]], win = card.querySelector('.photo'), src = 'assets/cards/' + (p.v || p.s);
    if (win.dataset.src !== src) {
      win.dataset.src = src;
      const m = el(p.v ? 'video' : 'img');
      if (p.v) { m.muted = m.loop = m.playsInline = true; m.preload = 'metadata'; m.setAttribute('aria-label', label(CARDS[i])); } else m.alt = `Shea: ${label(CARDS[i])}`;
      m.width = p.w; m.height = p.h; m.draggable = false; m.src = src; win.replaceChildren(m);
    }
    const v = win.querySelector('video');
    if (v) { if (front && seen && !still.matches) v.play().catch(() => {}); else v.pause(); }
  }
  function make(i) {
    const c = CARDS[i], card = el('div', 'card'), face = el('div', 'face'), tab = el('span', 'tab', c.tab), foot = el('div', 'foot');
    tab.style.left = `${6 + tabs.indexOf(c.tab) * (80 / Math.max(tabs.length - 1, 1))}%`;
    const win = el('button', 'photo'); win.type = 'button'; win.tabIndex = -1; win.setAttribute('aria-label', `Enlarge: ${label(c)}`);
    win.addEventListener('click', () => { if (!(drag && drag.moved)) open(i); });
    foot.append(el('span', 'text', c.text || 'Shea'), el('span', 'date', c.date));
    if (c.prints.length > 1) {
      const row = el('span', 'prints');
      c.prints.forEach((_, k) => {
        const b = el('button'); b.type = 'button'; b.tabIndex = -1; b.setAttribute('aria-label', `Print ${k + 1} of ${c.prints.length}`); b.setAttribute('aria-pressed', k === print[i]);
        b.addEventListener('click', () => { print[i] = k; row.querySelectorAll('button').forEach((q, j) => q.setAttribute('aria-pressed', j === k)); media(card, i, true); });
        row.append(b);
      });
      foot.append(row);
    }
    face.append(win, foot); card.append(tab, face, el('div', 'back')); wheel.append(card);
    return card;
  }
  /* angle of a card d places behind the front one: a tight fan behind, a long fall forward, then a heap at the bottom */
  const angle = d => d >= 0 ? Math.min(d, 8) * 5 : d > -1 ? d * 104 : -104 + Math.max(d + 1, -4) * 3;

  function draw() {
    const front = Math.round(pos), want = new Set();
    for (let k = front - 3; k <= front + 7; k++) {
      const i = wrap(k), d = k - pos; want.add(i);
      let card = live.get(i); if (!card) live.set(i, card = make(i));
      const a = angle(d), up = Math.abs(d) < .5;
      card.style.transform = `rotateX(${a.toFixed(2)}deg)`;
      card.style.zIndex = String(d >= 0 ? 50 - Math.round(d * 4) : 60 + Math.round(d * 4));
      card.style.setProperty('--shade', d >= 0 ? Math.min(d * .11, .62) : 0);
      card.classList.toggle('front', up); card.inert = !up;
      card.querySelectorAll('.photo, .prints button').forEach(b => { b.tabIndex = up ? 0 : -1; });
      if (seen && d > -1.6 && d < 3.6) media(card, i, up && !raf);
    }
    for (const [i, card] of live) if (!want.has(i)) { card.remove(); live.delete(i); }
    box.style.setProperty('--turn', `${(pos * 46).toFixed(1)}px`);
  }
  function told() {
    const c = CARDS[wrap(goal)];
    $('rolo-say').textContent = `${wrap(goal) + 1} of ${n}`;
    $('rolo-live').textContent = `${label(c)}. ${c.tab}, card ${wrap(goal) + 1} of ${n}.`;
    $('rolo-tabs').querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', b.textContent === c.tab));
  }
  function step(t) {
    const dt = Math.min((t - last) / 1000, .05), gap = goal - pos; last = t;
    if (Math.abs(gap) < .004) { pos = goal; raf = 0; draw(); return; }
    pos += Math.sign(gap) * Math.min(Math.abs(gap), Math.max(Math.abs(gap) * 7, .9) * dt);
    raf = requestAnimationFrame(step); draw();
  }
  function go(k) {
    goal = k; told();
    if (still.matches) { pos = goal; draw(); return; }
    if (Math.abs(goal - pos) > 14) pos = goal - Math.sign(goal - pos) * 14;                              // far away: riffle through the last few
    if (!raf) { last = performance.now(); raf = requestAnimationFrame(step); }
  }
  const turn = d => go(Math.round(goal) + d);

  for (const t of tabs) { const b = el('button', '', t); b.type = 'button'; b.addEventListener('click', () => go(near(CARDS.findIndex(c => c.tab === t), Math.round(pos)))); $('rolo-tabs').append(b); }
  $('rolo-prev').addEventListener('click', () => turn(-1));
  $('rolo-next').addEventListener('click', () => turn(1));
  $('rolo-spin').addEventListener('click', () => turn((Math.random() < .5 ? -1 : 1) * (9 + Math.floor(Math.random() * Math.max(n / 2 - 9, 1)))));
  box.addEventListener('keydown', e => {
    const d = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1, PageDown: 5, PageUp: -5 }[e.key];
    if (d) { e.preventDefault(); turn(d); }
  });
  /* drag sideways or, with a mouse, up and down as well. Both knobs are part of it. */
  box.addEventListener('pointerdown', e => { if (e.button) return; drag = { x: e.clientX, y: e.clientY, from: pos, moved: false, touch: e.pointerType === 'touch' }; });
  addEventListener('pointermove', e => {
    if (!drag || drag.done) return;
    const dx = drag.x - e.clientX, dy = drag.touch ? 0 : e.clientY - drag.y, d = Math.abs(dx) > Math.abs(dy) ? dx : dy;
    if (!drag.moved && Math.abs(d) < 7) return;
    drag.moved = true; cancelAnimationFrame(raf); raf = 0;
    pos = drag.from + d / 190; goal = Math.round(pos); draw(); told();
  });
  const drop = () => { if (!drag || drag.done) return; const d = drag; d.done = true; if (d.moved) go(Math.round(pos + Math.sign(pos - d.from) * .3)); setTimeout(() => { if (drag === d) drag = null; }, 0); };
  addEventListener('pointerup', drop); addEventListener('pointercancel', drop);
  document.querySelectorAll('.knob').forEach(k => k.addEventListener('click', () => { if (!(drag && drag.moved)) turn(+k.dataset.d); }));

  const dlg = $('rolo-big');
  function open(i) {
    const p = CARDS[i].prints[print[i]], m = el(p.v ? 'video' : 'img');
    if (p.v) { m.controls = m.loop = m.playsInline = true; m.src = 'assets/cards/' + p.v; } else { m.src = 'assets/cards/' + p.l; m.alt = `Shea: ${label(CARDS[i])}`; }
    dlg.querySelector('figure').replaceChildren(m, el('figcaption', '', label(CARDS[i])));
    dlg.showModal(); if (p.v) m.play().catch(() => {});
  }
  dlg.addEventListener('click', e => { if (e.target.tagName !== 'VIDEO') dlg.close(); });
  dlg.addEventListener('close', () => dlg.querySelector('figure').replaceChildren());

  /* photos are fetched, and clips move, only while the Rolodex is in sight */
  new IntersectionObserver(es => { seen = es[0].isIntersecting; draw(); }, { rootMargin: '300px' }).observe(box);
  draw(); told();
})();
