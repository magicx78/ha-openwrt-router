/* Variant B: bolder – device drawn with a top face and front panel, ring gauges,
 * port-to-port curved cables above the cards with a glow trail and pulses in both directions. */
(function () {
  'use strict';
  const STATUS = { online: 'online', warning: 'Warnung', offline: 'offline' };

  const ring = (n, k, label) =>
    `<span class="ring" data-bar="${k}:${n.id}" style="--v:${n[k === 'cpu' ? 'cpu' : 'mem'] / 100}">` +
    `<b data-bind="${k}:${n.id}">${n[k === 'cpu' ? 'cpu' : 'mem']}%</b><small>${label}</small></span>`;

  function head(n, c, sub) {
    return `<header class="head" data-drag tabindex="0" aria-label="${c.esc(n.name)} verschieben (Pfeiltasten)">` +
      `<span class="status-orb st-${n.status}" title="${STATUS[n.status]}"><i></i></span>` +
      `<span class="title"><b>${c.esc(n.name)}</b><small>${c.esc(sub)}</small></span>` +
      `<span class="grip" aria-hidden="true">⠿</span></header>`;
  }

  /* device: top face (trapezoid) + front panel with the jacks; side = where the panel faces */
  function device(n, c, ports, opt) {
    const o = opt || {};
    const jw = (p) => `<span class="jw">${c.jack(n, p)}<span class="jl">${c.esc(p.label)}</span></span>`;
    const leds = `<span class="toprow"><span class="brand">${c.esc(o.brand || 'OpenWrt')}</span><span class="sled-row">` +
      ports.slice(0, 8).map((p) => `<i class="sled${p.up ? ' on' : ''}"></i>`).join('') + '</span></span>';
    const top = `<span class="dev-top">${o.noTopText ? '' : leds}</span>`;
    const front = `<span class="dev-front">${o.rows ? o.rows : `<span class="jacks">${ports.map(jw).join('')}</span>`}` +
      `${o.noPower ? '' : '<span class="pwr"><i></i></span>'}</span>`;
    return `<div class="dev dev-${n.rearSide}">${n.rearSide === 'bottom' ? top + front : front + top}</div>`;
  }

  function vlanBar(n, c) {
    return `<div class="vbar">` + n.vlans.map((v) =>
      `<span style="--c:${c.vlans[v].color}"><b>${v}</b> ${c.esc(c.vlans[v].name)}</span>`).join('') + '</div>';
  }

  function gateway(n, c) {
    return head(n, c, `${n.model} · up ${n.uptime}`) +
      `<div class="metrics">${ring(n, 'cpu', 'CPU')}${ring(n, 'mem', 'RAM')}` +
      `<span class="big"><b>${n.clients}</b><small>Clients</small></span>` +
      `<span class="wanrate"><small>WAN live</small><b class="mono" data-rate="e-wan">—</b></span></div>` +
      `<div class="ips mono"><span>LAN <b>${c.esc(n.lanIp)}</b></span><span>WAN <b>${c.esc(n.wanIp)}</b></span></div>` +
      vlanBar(n, c) +
      `<div class="portnotes">${n.ports.map((p) => `<span class="${p.up ? 'up' : 'down'}"><b>${c.esc(p.label)}</b> ${p.up ? c.fmtSpeed(p.speed_mbps) : 'kein Link'} · ${c.esc(p.purpose)}</span>`).join('')}</div>` +
      device(n, c, n.ports, { brand: 'CUDY' });
  }

  function ap(n, c) {
    return device(n, c, n.ports, { brand: n.model.startsWith('FRITZ') ? 'FRITZ!' : 'CUDY' }) +
      head(n, c, `${n.lanIp} · up ${n.uptime}`) +
      `<div class="metrics sm">${ring(n, 'cpu', 'CPU')}${ring(n, 'mem', 'RAM')}<span class="big"><b>${n.clients}</b><small>Clients</small></span></div>`;
  }

  function sw(n, c) {
    const jw = (p) => `<span class="jw">${c.jack(n, p)}</span>`;
    const odd = n.ports.filter((p, i) => i % 2 === 0), even = n.ports.filter((p, i) => i % 2 === 1);
    const rows = `<span class="jgrid"><span class="jrow">${odd.map(jw).join('')}</span><span class="jrow">${even.map(jw).join('')}</span></span>`;
    const active = n.ports.filter((p) => p.up).length;
    return device(n, c, n.ports, { rows, noTopText: true, noPower: true }) +
      head(n, c, `${n.model} · ${active}/24 Ports aktiv · ${n.clients} Clients`);
  }

  function inet(n, c) {
    return `<header class="head" data-drag tabindex="0" aria-label="Internet verschieben"><span class="globe" aria-hidden="true"><i></i><i></i></span>` +
      `<span class="title"><b>${c.esc(n.name)}</b><small>${c.esc(n.model)} · ${n.pingMs} ms</small></span></header>`;
  }

  window.TopoEngine.start({
    storageKey: 'topo-proto-b-layout',
    cableLayer: 'above',
    anchorMode: 'jack',
    route: 'bezier',
    renderNode(n, c) {
      const inner = n.kind === 'gateway' ? gateway(n, c) : n.kind === 'ap' ? ap(n, c) : n.kind === 'switch' ? sw(n, c) : inet(n, c);
      return `<div class="card">${inner}</div>`;
    },
  });
})();
