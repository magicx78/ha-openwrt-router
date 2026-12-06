/* Variant A: router card close to the user's draft, flat rear panel, right-angled cables behind the cards. */
(function () {
  'use strict';
  const I = {
    router: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="13" width="18" height="7" rx="2"/><path d="M7 13V5M17 13V5"/><circle cx="7.5" cy="16.5" r=".6"/><circle cx="10.5" cy="16.5" r=".6"/><circle cx="13.5" cy="16.5" r=".6"/></svg>',
    switch: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="2" y="8" width="20" height="8" rx="1.5"/><path d="M5 12h1M8 12h1M11 12h1M14 12h1M17 12h2"/></svg>',
    globe: '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c3 3.5 3 14.5 0 18M12 3c-3 3.5-3 14.5 0 18"/></svg>',
    users: '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="9" cy="8" r="3.2"/><path d="M3 20c0-3.6 2.7-6 6-6s6 2.4 6 6"/><circle cx="17" cy="9" r="2.6"/><path d="M16 14.2c2.9.2 5 2.3 5 5.8"/></svg>',
    topo: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="9" y="3" width="6" height="5" rx="1"/><rect x="3" y="16" width="6" height="5" rx="1"/><rect x="15" y="16" width="6" height="5" rx="1"/><path d="M12 8v4M6 16v-4h12v4"/></svg>',
  };
  const STATUS = { online: 'Online', warning: 'Warnung', offline: 'Offline' };

  function head(n, c, icon) {
    return `<header class="head" data-drag tabindex="0" aria-label="${c.esc(n.name)} verschieben (Pfeiltasten)">` +
      `<span class="ico">${icon}</span><span class="title"><b>${c.esc(n.name)}</b><small>${c.esc(n.model)}</small></span>` +
      `<span class="pill st-${n.status}"><i></i>${STATUS[n.status]}</span></header>`;
  }
  function rear(n, c, ports, extra) {
    return `<div class="rear rear-${n.rearSide}"><span class="vents"></span><span class="jacks">` +
      ports.map((p) => `<span class="jw">${c.jack(n, p)}<span class="jl">${c.esc(p.label)}</span></span>`).join('') +
      `</span>${extra || ''}<span class="vents"></span></div>`;
  }
  const power = '<span class="pwr"><span class="dc"></span><span class="jl">POWER</span></span><span class="rst"><span class="pin"></span><span class="jl">RESET</span></span>';

  function gateway(n, c) {
    const pill = (v) => `<span class="vpill" style="--c:${c.vlans[v].color}" title="${c.esc(c.vlans[v].name)}">VLAN ${v}</span>`;
    const tile = (p) => {
      const e = c.edgeOf(n.id, p.name);
      return `<div class="tile ${p.up ? 'up' : 'down'}${p.role === 'wan' ? ' wan' : ''}"${e ? ` data-edge="${c.esc(e.id)}"` : ''}>` +
        `<div class="tl-h"><b>${c.esc(p.label)}</b><i class="dot"></i></div>` +
        `<div>Link: <em>${p.up ? 'Up' : 'Down'}</em></div><div>Speed: <em>${c.fmtSpeed(p.speed_mbps)}</em></div>` +
        `<div class="tl-v">VLAN: ${c.esc(p.purpose)}</div></div>`;
    };
    return head(n, c, I.router) +
      `<div class="kv3"><div><span>LAN</span><b class="mono">${c.esc(n.lanIp)}</b></div><div><span>WAN</span><b class="mono">${c.esc(n.wanIp)}</b></div><div><span>Uptime</span><b class="mono">${c.esc(n.uptime)}</b></div></div>` +
      `<div class="perf"><div><span>CPU</span><b data-bind="cpu:${n.id}">${n.cpu}%</b>${c.spark('cpu:' + n.id, n.cpuHist)}</div>` +
      `<div><span>RAM</span><b data-bind="mem:${n.id}">${n.mem}%</b>${c.spark('mem:' + n.id, n.memHist, true)}</div></div>` +
      `<div class="vlanrow"><span>VLAN</span>${n.vlans.map(pill).join('')}</div>` +
      `<div class="tiles">${n.ports.map(tile).join('')}</div>` +
      rear(n, c, n.ports, power) +
      `<footer class="foot"><span class="clients">${I.users}<b>${n.clients}</b> Clients</span>` +
      `<button type="button" class="btn-topo">${I.topo}Topology</button></footer>`;
  }

  function ap(n, c) {
    const bar = (k, v) => `<div class="bar"><span>${k.toUpperCase()}</span><b data-bind="${k}:${n.id}">${v}%</b><i class="track"><i data-bar="${k}:${n.id}" style="--v:${v / 100}"></i></i></div>`;
    return rear(n, c, n.ports, '<span class="pwr"><span class="dc"></span><span class="jl">POWER</span></span>') + head(n, c, I.router) +
      `<div class="kv2"><div><span>IP</span><b class="mono">${c.esc(n.lanIp)}</b></div><div><span>Uptime</span><b class="mono">${c.esc(n.uptime)}</b></div></div>` +
      `<div class="bars">${bar('cpu', n.cpu)}${bar('mem', n.mem)}</div>` +
      `<footer class="foot"><span class="clients">${I.users}<b>${n.clients}</b> Clients</span></footer>`;
  }

  function sw(n, c) {
    const odd = n.ports.filter((p, i) => i % 2 === 0), even = n.ports.filter((p, i) => i % 2 === 1);
    const row = (ps) => `<span class="jrow">${ps.map((p) => `<span class="jw">${c.jack(n, p)}<span class="jl">${c.esc(p.label)}</span></span>`).join('')}</span>`;
    const active = n.ports.filter((p) => p.up).length;
    return `<div class="rear rear-top sw-rear"><span class="jgrid">${row(odd)}${row(even)}</span></div>` + head(n, c, I.switch) +
      `<footer class="foot"><span class="clients">${I.users}<b>${n.clients}</b> Clients</span><span class="mono ports-on">${active}/24 Ports aktiv</span></footer>`;
  }

  function inet(n, c) {
    return `<header class="head" data-drag tabindex="0" aria-label="Internet verschieben"><span class="ico">${I.globe}</span>` +
      `<span class="title"><b>${c.esc(n.name)}</b><small>${c.esc(n.model)} · ${n.pingMs} ms</small></span></header>`;
  }

  window.TopoEngine.start({
    storageKey: 'topo-proto-a-layout',
    cableLayer: 'behind',
    anchorMode: 'edge',
    route: 'ortho',
    renderNode(n, c) {
      return n.kind === 'gateway' ? gateway(n, c) : n.kind === 'ap' ? ap(n, c) : n.kind === 'switch' ? sw(n, c) : inet(n, c);
    },
  });
})();
