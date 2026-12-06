/* Shared engine for both prototypes: render, drag + remember positions, zoom,
 * cable routing, cable highlight, mock traffic. JS only moves nodes and sets
 * CSS variables/classes; every animation itself is CSS. Classic script so the
 * page also opens without a build step. */
(function () {
  'use strict';

  const SVGNS = 'http://www.w3.org/2000/svg';
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  function fmtRate(bps) {
    if (bps == null) return '—';
    if (bps >= 1e9) return (bps / 1e9).toFixed(1).replace('.', ',') + ' Gbit/s';
    if (bps >= 1e6) return (bps / 1e6).toFixed(1).replace('.', ',') + ' Mbit/s';
    return Math.round(bps / 1e3) + ' kbit/s';
  }
  const fmtSpeed = (m) => (m == null ? '—' : m >= 1000 ? m / 1000 + ' Gbit/s' : m + ' Mbit/s');

  function sparkPoints(vals, w, h, area) {
    const n = vals.length;
    const pts = vals.map((v, i) => `${((i / (n - 1)) * w).toFixed(1)},${(h - (v / 100) * (h - 2) - 1).toFixed(1)}`);
    return area ? `0,${h} ${pts.join(' ')} ${w},${h}` : pts.join(' ');
  }

  function storageGet(k) { try { return JSON.parse(localStorage.getItem(k) || 'null'); } catch (e) { return null; } }
  function storageSet(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* private mode */ } }
  function storageDel(k) { try { localStorage.removeItem(k); } catch (e) { /* ignore */ } }

  /* ---------- path builders ---------- */
  function roundedPath(pts, r) {
    const p = pts.filter((q, i) => i === 0 || Math.abs(q.x - pts[i - 1].x) > 0.5 || Math.abs(q.y - pts[i - 1].y) > 0.5);
    let d = `M${p[0].x.toFixed(1)},${p[0].y.toFixed(1)}`;
    for (let i = 1; i < p.length - 1; i++) {
      const a = p[i - 1], b = p[i], c = p[i + 1];
      const l1 = Math.hypot(b.x - a.x, b.y - a.y), l2 = Math.hypot(c.x - b.x, c.y - b.y);
      const rr = Math.min(r, l1 / 2, l2 / 2);
      const s = { x: b.x + ((a.x - b.x) / l1) * rr, y: b.y + ((a.y - b.y) / l1) * rr };
      const e = { x: b.x + ((c.x - b.x) / l2) * rr, y: b.y + ((c.y - b.y) / l2) * rr };
      d += ` L${s.x.toFixed(1)},${s.y.toFixed(1)} Q${b.x.toFixed(1)},${b.y.toFixed(1)} ${e.x.toFixed(1)},${e.y.toFixed(1)}`;
    }
    const z = p[p.length - 1];
    return d + ` L${z.x.toFixed(1)},${z.y.toFixed(1)}`;
  }

  function orthoPath(a, b, lane) {
    const out = 20;
    const p1 = { x: a.x + a.dx * out, y: a.y + a.dy * out };
    const p2 = { x: b.x + b.dx * out, y: b.y + b.dy * out };
    let pts;
    if (a.dy && b.dy) {
      let my;
      if (a.dy === b.dy) my = (a.dy > 0 ? Math.max(p1.y, p2.y) : Math.min(p1.y, p2.y)) + a.dy * lane;
      else my = (p1.y + p2.y) / 2 + lane;
      pts = [a, p1, { x: p1.x, y: my }, { x: p2.x, y: my }, p2, b];
    } else if (a.dx && b.dx) {
      const mx = (p1.x + p2.x) / 2 + lane;
      pts = [a, p1, { x: mx, y: p1.y }, { x: mx, y: p2.y }, p2, b];
    } else if (a.dx) {
      pts = [a, p1, { x: p2.x, y: p1.y }, p2, b];
    } else {
      pts = [a, p1, { x: p1.x, y: p2.y }, p2, b];
    }
    return roundedPath(pts, 12);
  }

  function bezierPath(a, b) {
    const dist = Math.hypot(b.x - a.x, b.y - a.y);
    const k = Math.max(60, dist * 0.42);
    return `M${a.x.toFixed(1)},${a.y.toFixed(1)} C${(a.x + a.dx * k).toFixed(1)},${(a.y + a.dy * k).toFixed(1)} ` +
      `${(b.x + b.dx * k).toFixed(1)},${(b.y + b.dy * k).toFixed(1)} ${b.x.toFixed(1)},${b.y.toFixed(1)}`;
  }

  /* ---------- engine ---------- */
  function start(opts) {
    const data = window.TOPO_MOCK;
    const W = data.world.w, H = data.world.h;
    const stage = document.querySelector('.stage');
    const sizer = stage.querySelector('.sizer');
    const world = stage.querySelector('.world');
    const info = document.querySelector('.infobar');
    const nodes = new Map(data.nodes.map((n) => [n.id, n]));
    const defaults = new Map(data.nodes.map((n) => [n.id, { ...n.pos }]));
    const edgeByPort = new Map();
    data.edges.forEach((e) => { edgeByPort.set(e.from, e); edgeByPort.set(e.to, e); });

    // remembered positions
    const saved = storageGet(opts.storageKey) || {};
    data.nodes.forEach((n) => { if (saved[n.id]) n.pos = { ...saved[n.id] }; });

    // motion switch (remembered)
    const root = document.documentElement;
    if (storageGet('topo-proto-no-motion')) root.classList.add('owl-no-motion');

    /* render */
    const ctx = {
      esc, fmtSpeed, fmtRate, vlans: data.vlans,
      edgeOf: (nodeId, port) => edgeByPort.get(`${nodeId}:${port}`),
      jack(node, port, extraCls) {
        const e = edgeByPort.get(`${node.id}:${port.name}`);
        const cls = ['jack', port.up ? 'up' : 'down', e ? 'cabled' : '', port.speed_mbps === 100 ? 'fe' : '', extraCls || ''].join(' ');
        const vlan = port.vlanIds && port.vlanIds.length === 1 ? port.vlanIds[0] : port.vlanIds && port.vlanIds.length ? 'trunk' : 'none';
        const col = e ? (e.vlans.length > 1 ? 'var(--vlan-trunk)' : e.vlans.length ? data.vlans[e.vlans[0]].color : 'var(--vlan-wan)') : '';
        const title = `${node.name} ${port.label}: ${port.up ? 'Link ' + fmtSpeed(port.speed_mbps) : 'kein Link'}`;
        return `<span class="${cls}" data-port="${esc(node.id)}:${esc(port.name)}" data-vlan="${vlan}"` +
          (e ? ` data-edge="${esc(e.id)}" tabindex="0" role="button"` : '') +
          (col ? ` style="--c:${col}"` : '') + ` title="${esc(title)}" aria-label="${esc(title)}"><i class="led led-link"></i><i class="led led-act"></i><span class="plug"></span></span>`;
      },
      spark(key, vals, area) {
        return `<svg class="spark${area ? ' area' : ''}" viewBox="0 0 100 24" preserveAspectRatio="none" aria-hidden="true">` +
          `<polyline data-spark="${esc(key)}" data-area="${area ? 1 : 0}" points="${sparkPoints(vals, 100, 24, area)}"/></svg>`;
      },
    };

    const svg = document.createElementNS(SVGNS, 'svg');
    svg.setAttribute('class', 'cables');
    svg.setAttribute('width', W);
    svg.setAttribute('height', H);
    svg.setAttribute('aria-hidden', 'true');
    const nodeLayer = document.createElement('div');
    nodeLayer.className = 'nodes';
    if (opts.cableLayer === 'above') { world.append(nodeLayer, svg); } else { world.append(svg, nodeLayer); }
    world.style.width = W + 'px';
    world.style.height = H + 'px';

    data.nodes.forEach((n, i) => {
      const el = document.createElement('article');
      el.className = `node node-${n.kind} st-${n.status}`;
      el.dataset.id = n.id;
      el.style.setProperty('--i', i);
      el.innerHTML = opts.renderNode(n, ctx);
      nodeLayer.appendChild(el);
      n.el = el;
      place(n);
    });

    const cableEls = new Map();
    data.edges.forEach((e) => {
      const g = document.createElementNS(SVGNS, 'g');
      g.setAttribute('class', `cable k-${e.kind}${e.inferred ? ' inferred' : ''}`);
      g.dataset.edge = e.id;
      g.style.setProperty('--c', e.vlans.length > 1 ? 'var(--vlan-trunk)' : e.vlans.length ? data.vlans[e.vlans[0]].color : 'var(--vlan-wan)');
      for (const part of ['c-glow', 'c-line', 'c-flow down', 'c-flow up', 'c-hit']) {
        const p = document.createElementNS(SVGNS, 'path');
        p.setAttribute('class', part);
        if (part === 'c-glow') p.setAttribute('pathLength', '1'); // lets CSS draw the cable in
        g.appendChild(p);
      }
      svg.appendChild(g);
      cableEls.set(e.id, g);
    });

    /* geometry */
    const jackOff = new Map();
    // Offsets via the offsetParent chain: unscaled and unaffected by running
    // appear/hover transforms, so a measurement mid-animation is still right.
    function measure() {
      data.nodes.forEach((n) => {
        n.w = n.el.offsetWidth;
        n.h = n.el.offsetHeight;
        n.el.querySelectorAll('.jack').forEach((j) => {
          let x = j.offsetWidth / 2, y = j.offsetHeight / 2, el = j;
          while (el && el !== n.el) { x += el.offsetLeft; y += el.offsetTop; el = el.offsetParent; if (el) { x += el.clientLeft; y += el.clientTop; } }
          const o = { x, y, h: j.offsetHeight };
          jackOff.set(j.dataset.port, o);
          // length of the cable stub from the jack to the card edge (variant A draws it in CSS)
          j.style.setProperty('--stub', Math.max(0, n.rearSide === 'bottom' ? n.h - o.y : o.y).toFixed(0) + 'px');
        });
      });
    }

    function anchor(end, other) {
      const [id, port] = end.split(':');
      const n = nodes.get(id);
      if (port) {
        const o = jackOff.get(end);
        const dy = n.rearSide === 'bottom' ? 1 : -1;
        const x = n.pos.x + o.x;
        if (opts.anchorMode === 'jack') return { x, y: n.pos.y + o.y, dx: 0, dy };
        return { x, y: n.pos.y + (dy > 0 ? n.h : 0), dx: 0, dy };
      }
      // whole node (internet, mesh): edge that faces the other end
      const on = nodes.get(other.split(':')[0]);
      const cx = n.pos.x + n.w / 2, cy = n.pos.y + n.h / 2;
      const ox = on.pos.x + on.w / 2, oy = on.pos.y + on.h / 2;
      if (Math.abs(ox - cx) > Math.abs(oy - cy) * 1.6) {
        const dx = ox > cx ? 1 : -1;
        return { x: dx > 0 ? n.pos.x + n.w : n.pos.x, y: cy, dx, dy: 0 };
      }
      const dy = oy > cy ? 1 : -1;
      return { x: cx, y: dy > 0 ? n.pos.y + n.h : n.pos.y, dx: 0, dy };
    }

    function drawCables() {
      data.edges.forEach((e, i) => {
        const a = anchor(e.from, e.to), b = anchor(e.to, e.from);
        const d = opts.route === 'bezier' ? bezierPath(a, b) : orthoPath(a, b, ((i % 3) - 1) * 10);
        cableEls.get(e.id).querySelectorAll('path').forEach((p) => p.setAttribute('d', d));
      });
    }

    function place(n) { n.el.style.transform = `translate(${n.pos.x}px, ${n.pos.y}px)`; }

    /* zoom */
    let scale = 1;
    function setScale(s) {
      scale = Math.max(0.3, Math.min(1.25, s));
      world.style.transform = `scale(${scale})`;
      sizer.style.width = W * scale + 'px';
      sizer.style.height = H * scale + 'px';
      const z = document.querySelector('[data-zoom-label]');
      if (z) z.textContent = Math.round(scale * 100) + ' %';
    }
    const fitScale = () => Math.min(1, (stage.clientWidth - 8) / W);
    setScale(window.innerWidth < 700 ? Math.max(0.45, fitScale()) : Math.max(fitScale(), 0.6));

    /* highlight */
    let sticky = null;
    function hi(edgeId) {
      world.querySelectorAll('.hi').forEach((el) => el.classList.remove('hi'));
      if (!edgeId) { delete world.dataset.hi; info.hidden = true; return; }
      const e = data.edges.find((x) => x.id === edgeId);
      world.dataset.hi = edgeId;
      cableEls.get(edgeId).classList.add('hi');
      [e.from, e.to].forEach((end) => {
        const [id, port] = end.split(':');
        nodes.get(id).el.classList.add('hi');
        if (port) { const j = world.querySelector(`.jack[data-port="${id}:${port}"]`); if (j) j.classList.add('hi'); }
      });
      world.querySelectorAll(`[data-edge="${edgeId}"]`).forEach((el) => el.classList.add('hi'));
      renderInfo(e);
      info.hidden = false;
    }
    function label(end) {
      const [id, port] = end.split(':');
      const n = nodes.get(id);
      const p = port && n.ports.find((q) => q.name === port);
      return `<b>${esc(n.name)}</b>${p ? ` <span class="mono">${esc(p.label)}</span>` : ''}`;
    }
    function renderInfo(e) {
      const chips = e.vlans.map((v) => `<span class="chip" style="--c:${data.vlans[v].color}">${v} ${esc(data.vlans[v].name)}</span>`).join('');
      info.innerHTML = `<div class="ib-route">${label(e.from)} <span class="ib-arrow" aria-hidden="true">⇄</span> ${label(e.to)}</div>` +
        `<div class="ib-meta"><span class="mono">${e.kind === 'mesh' ? 'Funk ' : ''}${fmtSpeed(e.speed)}</span>${chips}` +
        `<span class="mono rate">↓ ${fmtRate(e.rateDown)} · ↑ ${fmtRate(e.rateUp)}</span>` +
        `<span class="src${e.inferred ? ' inferred' : ''}">${esc(e.source)}</span></div>` +
        `<button type="button" class="ib-close" aria-label="Hervorhebung aufheben">✕</button>`;
    }
    world.addEventListener('pointerover', (ev) => {
      if (sticky || ev.pointerType === 'touch') return;
      const t = ev.target.closest('[data-edge]');
      hi(t ? t.dataset.edge : null);
    });
    world.addEventListener('pointerleave', () => { if (!sticky) hi(null); });
    world.addEventListener('click', (ev) => {
      if (dragMoved) return;
      const t = ev.target.closest('[data-edge]');
      if (t) {
        sticky = sticky === t.dataset.edge ? null : t.dataset.edge;
        hi(sticky);
      } else if (!ev.target.closest('.node')) { sticky = null; hi(null); }
    });
    world.addEventListener('focusin', (ev) => { const t = ev.target.closest('[data-edge]'); if (t) hi(t.dataset.edge); });
    world.addEventListener('keydown', (ev) => {
      const t = ev.target.closest('.jack[data-edge]');
      if (t && (ev.key === 'Enter' || ev.key === ' ')) { ev.preventDefault(); sticky = t.dataset.edge; hi(sticky); }
    });
    info.addEventListener('click', (ev) => { if (ev.target.closest('.ib-close')) { sticky = null; hi(null); } });
    document.addEventListener('keydown', (ev) => { if (ev.key === 'Escape') { sticky = null; hi(null); } });

    /* drag (pointer events: mouse, pen, touch) */
    let drag = null, dragMoved = false, raf = 0;
    const redraw = () => { if (!raf) raf = requestAnimationFrame(() => { raf = 0; drawCables(); }); };
    world.addEventListener('pointerdown', (ev) => {
      const h = ev.target.closest('[data-drag]');
      if (!h || ev.button > 0) return;
      const n = nodes.get(h.closest('.node').dataset.id);
      drag = { n, sx: ev.clientX, sy: ev.clientY, ox: n.pos.x, oy: n.pos.y, id: ev.pointerId, h };
      dragMoved = false;
      try { h.setPointerCapture(ev.pointerId); } catch (e) { /* synthetic or already released pointer */ }
    });
    world.addEventListener('pointermove', (ev) => {
      if (!drag || ev.pointerId !== drag.id) return;
      const dx = (ev.clientX - drag.sx) / scale, dy = (ev.clientY - drag.sy) / scale;
      if (!dragMoved && Math.hypot(dx, dy) < 4) return;
      if (!dragMoved) {
        dragMoved = true;
        drag.n.el.classList.add('dragging');
        world.classList.add('is-dragging');
        // cables of the dragged node stay prominent while it moves
        data.edges.forEach((e) => {
          if ([e.from, e.to].some((end) => end.split(':')[0] === drag.n.id)) cableEls.get(e.id).classList.add('attached');
        });
      }
      const n = drag.n;
      n.pos.x = Math.round(Math.max(0, Math.min(W - n.w, drag.ox + dx)));
      n.pos.y = Math.round(Math.max(0, Math.min(H - n.h, drag.oy + dy)));
      place(n);
      redraw();
    });
    const endDrag = (ev) => {
      if (!drag || ev.pointerId !== drag.id) return;
      drag.n.el.classList.remove('dragging');
      world.classList.remove('is-dragging');
      cableEls.forEach((g) => g.classList.remove('attached'));
      if (dragMoved) save();
      drag = null;
      setTimeout(() => { dragMoved = false; }, 0);
    };
    world.addEventListener('pointerup', endDrag);
    world.addEventListener('pointercancel', endDrag);
    // keyboard move on the handle
    world.addEventListener('keydown', (ev) => {
      const h = ev.target.closest('[data-drag]');
      const step = ev.shiftKey ? 40 : 10;
      const m = { ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, -step], ArrowDown: [0, step] }[ev.key];
      if (!h || !m) return;
      ev.preventDefault();
      const n = nodes.get(h.closest('.node').dataset.id);
      n.pos.x = Math.max(0, Math.min(W - n.w, n.pos.x + m[0]));
      n.pos.y = Math.max(0, Math.min(H - n.h, n.pos.y + m[1]));
      place(n); redraw(); save();
    });
    function save() {
      const o = {};
      data.nodes.forEach((n) => { o[n.id] = n.pos; });
      storageSet(opts.storageKey, o);
      document.body.classList.add('has-custom-layout');
    }
    if (Object.keys(saved).length) document.body.classList.add('has-custom-layout');

    /* toolbar */
    document.addEventListener('click', (ev) => {
      const b = ev.target.closest('[data-action]');
      if (!b) return;
      const a = b.dataset.action;
      if (a === 'reset') {
        storageDel(opts.storageKey);
        document.body.classList.remove('has-custom-layout');
        world.classList.add('is-resetting');
        data.nodes.forEach((n) => { n.pos = { ...defaults.get(n.id) }; place(n); });
        drawCables();
        setTimeout(() => world.classList.remove('is-resetting'), 450);
      } else if (a === 'zoom-in') setScale(scale + 0.1);
      else if (a === 'zoom-out') setScale(scale - 0.1);
      else if (a === 'fit') setScale(fitScale());
      else if (a === 'motion') {
        const off = root.classList.toggle('owl-no-motion');
        storageSet('topo-proto-no-motion', off);
        b.setAttribute('aria-pressed', String(!off));
      } else if (a === 'plain') {
        b.setAttribute('aria-pressed', String(!root.classList.toggle('owl-plain')));
      }
    });
    const mb = document.querySelector('[data-action="motion"]');
    if (mb) mb.setAttribute('aria-pressed', String(!root.classList.contains('owl-no-motion')));

    /* mock traffic: random walk every 2.5 s, written as CSS variables */
    const durFor = (bps) => (bps < 2e4 ? 0 : Math.max(0.5, Math.min(6, 9 - Math.log10(bps) * 1.05)));
    const clientPorts = [];
    data.nodes.forEach((n) => (n.ports || []).forEach((p) => {
      if (p.up && !edgeByPort.has(`${n.id}:${p.name}`)) clientPorts.push({ key: `${n.id}:${p.name}`, bps: 1e5 + Math.random() * 3e6 });
    }));
    function setAct(key, bps) {
      const j = world.querySelector(`.jack[data-port="${key}"]`);
      if (!j) return;
      const d = durFor(bps);
      j.classList.toggle('idle', d === 0);
      j.style.setProperty('--act-dur', (d ? d * 0.22 : 1).toFixed(2) + 's');
    }
    function tick(first) {
      data.edges.forEach((e) => {
        if (!first) {
          e.rateDown = Math.max(5e3, e.rateDown * (0.6 + Math.random() * 0.8));
          e.rateUp = Math.max(2e3, e.rateUp * (0.6 + Math.random() * 0.8));
          if (e.rateDown > e.speed * 1e6 * 0.9) e.rateDown = e.speed * 1e6 * 0.5;
        }
        const g = cableEls.get(e.id);
        const dd = durFor(e.rateDown), du = durFor(e.rateUp);
        g.style.setProperty('--down-dur', (dd || 1) + 's');
        g.style.setProperty('--up-dur', (du || 1) + 's');
        g.classList.toggle('idle-down', dd === 0);
        g.classList.toggle('idle-up', du === 0);
        const load = Math.min(1, (e.rateDown + e.rateUp) / (e.speed * 1e6 * 0.15));
        g.style.setProperty('--load', load.toFixed(2));
        [e.from, e.to].forEach((end) => { if (end.includes(':')) setAct(end, e.rateDown + e.rateUp); });
        world.querySelectorAll(`[data-rate="${e.id}"]`).forEach((el) => { el.textContent = `↓ ${fmtRate(e.rateDown)}  ↑ ${fmtRate(e.rateUp)}`; });
        if (world.dataset.hi === e.id) renderInfo(e);
      });
      clientPorts.forEach((c) => { if (!first) c.bps = Math.max(0, c.bps * (0.3 + Math.random() * 1.4)); setAct(c.key, c.bps); });
      if (!first) {
        data.nodes.forEach((n) => {
          if (!n.cpuHist) return;
          n.cpu = Math.max(1, Math.min(99, Math.round(n.cpu + (Math.random() - 0.5) * 8)));
          n.mem = Math.max(1, Math.min(99, Math.round(n.mem + (Math.random() - 0.5) * 2)));
          n.cpuHist.push(n.cpu); n.cpuHist.shift();
          n.memHist.push(n.mem); n.memHist.shift();
          for (const [k, vals, v] of [['cpu', n.cpuHist, n.cpu], ['mem', n.memHist, n.mem]]) {
            const pl = n.el.querySelector(`[data-spark="${k}:${n.id}"]`);
            if (pl) pl.setAttribute('points', sparkPoints(vals, 100, 24, pl.dataset.area === '1'));
            const t = n.el.querySelector(`[data-bind="${k}:${n.id}"]`);
            if (t) t.textContent = v + '%';
            const bar = n.el.querySelector(`[data-bar="${k}:${n.id}"]`);
            if (bar) bar.style.setProperty('--v', v / 100);
          }
        });
      }
    }
    tick(true);
    setInterval(() => { if (!document.hidden) tick(false); }, 2500);

    /* initial geometry once fonts are in */
    const relayout = () => { measure(); drawCables(); };
    relayout();
    (document.fonts ? document.fonts.ready : Promise.resolve()).then(relayout);
    let rt = 0;
    window.addEventListener('resize', () => { clearTimeout(rt); rt = setTimeout(relayout, 150); });
    world.classList.add('ready');
  }

  window.TopoEngine = { start };
})();
