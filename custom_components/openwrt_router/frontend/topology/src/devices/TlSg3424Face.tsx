/**
 * TlSg3424Face — front panel of the TP-Link TL-SG3424 as live SVG.
 *
 * Geometry taken over from ha-switch-tl-sg3424/build.py (own drawing after
 * the front panel sketch in TP-Link's Quick Installation Guide, 1000 × 100
 * device units = 440 × 44 mm). The LEDs come from the same port data as the
 * port grid: Link/Act lit with link and flickering with traffic, 1000Mbps
 * lit on a gigabit link, Power lit and System blinking while the switch
 * answers. Animation is CSS only (topology.css) and stops under
 * prefers-reduced-motion. Each jack is a button: tapping it selects the port.
 */

import React from 'react';
import type { SwitchPort } from '../types';
import { LED_GLYPH, ledState, portNumber } from '../switch/switchModel';
import { switchActLed, switchGigLed } from './deviceModel';

export interface FaceMarks {
  gateway: boolean;
  routers: string[];
  conflicts: unknown[];
}

interface Props {
  ports: SwitchPort[];
  reachable: boolean | undefined;
  marks: Map<number, FaceMarks>;
  selected: number | null;
  onSelect: (ifIndex: number) => void;
  describe: (ifIndex: number) => string | null;
  label: string;
}

// ── geometry (device units) ────────────────────────────────────────────────
const DW = 1000, DH = 100;
const LED_X0 = 170, LED_DX = 10.2;
const ROW_EVEN_ACT = 40.5, ROW_EVEN_1G = 54.5, ROW_ODD_ACT = 68, ROW_ODD_1G = 82;
const NUM_EVEN_Y = 49.5, NUM_ODD_Y = 77;
const PWR: [number, number] = [148, 42];
const SYS: [number, number] = [148, 78];
const CONSOLE = { x: 321, y: 47, w: 36, h: 32 };
const BLOCKS_X = [373, 521, 669];
const BLOCK_W = 136, JACK_W = 29, JACK_GAP = 4;
const TOP_Y = 24, BOT_Y = 55, JACK_H = 22;
const SFP = { x: 818, y: 55, w: 33, h: 24 };
const PORTS = Array.from({ length: 24 }, (_, i) => i + 1);

function ledPos(port: number, kind: 'act' | '1g'): [number, number] {
  const col = Math.floor((port - 1) / 2);
  const x = LED_X0 + col * LED_DX;
  const even = port % 2 === 0;
  const y = even ? (kind === 'act' ? ROW_EVEN_ACT : ROW_EVEN_1G) : (kind === 'act' ? ROW_ODD_ACT : ROW_ODD_1G);
  return [x, y];
}

function jackRect(port: number): [number, number, number, number] {
  const idx = Math.floor((port - 1) / 2);
  const block = Math.floor(idx / 4), col = idx % 4;
  const x = BLOCKS_X[block] + 2 + col * (JACK_W + JACK_GAP) + 1.5;
  return [x, port % 2 === 0 ? TOP_Y : BOT_Y, JACK_W, JACK_H];
}

const f = (n: number) => Number(n.toFixed(2));

/** RJ45 outline as in the data sheet sketch; flip = latch on top (upper row). */
function Rj45({ x, y, w, h, flip }: { x: number; y: number; w: number; h: number; flip: boolean }) {
  const nh = h * 0.16, nw = w * 0.36, st = h * 0.1, sx = w * 0.07;
  const nx0 = x + (w - nw) / 2, nx1 = x + (w + nw) / 2;
  let d: string, pinsY: number;
  if (flip) {
    const yb = y + h, ys = y + nh + st, yn = y + nh, yt = y;
    d = `M${f(x)},${f(yb)} V${f(ys)} H${f(x + sx)} V${f(yn)} H${f(nx0)} V${f(yt)} H${f(nx1)} V${f(yn)} H${f(x + w - sx)} V${f(ys)} H${f(x + w)} V${f(yb)} Z`;
    pinsY = y + h - 5.2;
  } else {
    const yb = y, ys = y + h - nh - st, yn = y + h - nh, yt = y + h;
    d = `M${f(x)},${f(yb)} V${f(ys)} H${f(x + sx)} V${f(yn)} H${f(nx0)} V${f(yt)} H${f(nx1)} V${f(yn)} H${f(x + w - sx)} V${f(ys)} H${f(x + w)} V${f(yb)} Z`;
    pinsY = y + 1.8;
  }
  return (
    <>
      <path d={d} className="sg-jack" />
      {Array.from({ length: 8 }, (_, i) => (
        <rect key={i} x={f(x + 4 + i * (w - 8) / 8 + 0.4)} y={f(pinsY)} width={f((w - 8) / 8 - 0.9)} height={3.4} className="sg-pin" />
      ))}
    </>
  );
}

/** One LED: dark disc, plus a lit core with glow when on. */
function Led({ x, y, state, variant, r = 2.6 }: { x: number; y: number; state: 'off' | 'on' | 'act' | 'blink'; variant?: number; r?: number }) {
  if (state === 'off') return <circle cx={f(x)} cy={f(y)} r={r} className="sg-led-off" />;
  const cls = state === 'act' ? `dev-led dev-led--act dev-led--act${variant ?? 0}` : state === 'blink' ? 'dev-led dev-led--blink' : 'dev-led';
  return (
    <>
      <circle cx={f(x)} cy={f(y)} r={f(r + 0.2)} className="sg-led-base" />
      <g className={cls}>
        <circle cx={f(x)} cy={f(y)} r={f(r * 1.75)} className="sg-led-glow" />
        <circle cx={f(x)} cy={f(y)} r={r} className="sg-led-on" />
      </g>
    </>
  );
}

export function TlSg3424Face({ ports, reachable, marks, selected, onSelect, describe, label }: Props) {
  const byNumber = new Map<number, SwitchPort>();
  for (const p of ports) {
    const n = portNumber(p);
    if (n >= 1 && n <= 24 && !byNumber.has(n)) byNumber.set(n, p);
  }
  const up = reachable !== false;
  const x0 = LED_X0 - 3, x1 = LED_X0 + 11 * LED_DX + 3;

  return (
    <div className="dev-face dev-face--sg3424">
      <svg viewBox={`-2 -2 ${DW + 4} ${DH + 4}`} className="dev-face__svg" role="group" aria-label={`Frontansicht ${label}`}>
        <rect x={0} y={0} width={DW} height={DH} rx={3} className="sg-case" />
        <rect x={1.5} y={1.5} width={DW - 3} height={DH - 3} rx={2.5} className="sg-bezel" />
        <path d="M3,4 h11 q-6,0 -6,6 v80 q0,6 6,6 h-11 z" className="sg-earshade" />
        <rect x={14} y={4} width={112} height={92} rx={7} className="sg-logoplate" />
        <text x={33} y={27} className="sg-brand">TP-LINK</text>
        <text x={34} y={38} className="sg-model">TL-SG3424</text>
        <g transform="translate(33,62)">
          <rect x={0} y={-7.2} width={13} height={9} rx={4.5} className="sg-jsbadge" />
          <text x={2.2} y={0} className="sg-jsjet">Jet</text>
          <text x={14} y={0} className="sg-js">Stream</text>
        </g>
        <text x={33} y={75} className="sg-sub">L2 Managed Switch</text>
        <path d="M126,4 h866 a4,4 0 0 1 4,4 v84 a4,4 0 0 1 -4,4 h-866 z" className="sg-panel" />
        <rect x={133} y={8} width={857} height={84} rx={2} className="sg-inset" />

        {/* Power / System */}
        <text x={PWR[0]} y={PWR[1] - 6} className="sg-lbl" textAnchor="middle">Power</text>
        <text x={SYS[0]} y={SYS[1] - 6} className="sg-lbl" textAnchor="middle">System</text>
        <Led x={PWR[0]} y={PWR[1]} r={2.9} state={up ? 'on' : 'off'} />
        <Led x={SYS[0]} y={SYS[1]} r={2.9} state={up ? 'blink' : 'off'} />

        {/* LED matrix */}
        <path d={`M${f(x0)},33 v-3 h${f((x1 - x0) / 2 - 15)} m30,0 h${f((x1 - x0) / 2 - 15)} v3`} className="sg-bracket" />
        <text x={f((x0 + x1) / 2)} y={31.2} className="sg-lbl" textAnchor="middle">Link/Act</text>
        <path d={`M${f(x0)},89 v3 h${f((x1 - x0) / 2 - 17)} m34,0 h${f((x1 - x0) / 2 - 17)} v-3`} className="sg-bracket" />
        <text x={f((x0 + x1) / 2)} y={93.2} className="sg-lbl" textAnchor="middle">1000Mbps</text>
        <line x1={f(x0)} y1={61.2} x2={f(x1)} y2={61.2} className="sg-dash" />
        {PORTS.map(n => {
          const p = byNumber.get(n);
          const [ax, ay] = ledPos(n, 'act');
          const [gx, gy] = ledPos(n, '1g');
          const act = p ? switchActLed(p, reachable) : 'off';
          const gig = p ? switchGigLed(p, reachable) : false;
          const ny = n % 2 === 0 ? NUM_EVEN_Y : NUM_ODD_Y;
          return (
            <g key={`led${n}`}>
              <Led x={ax} y={ay} state={act} variant={n % 3} />
              <Led x={gx} y={gy} state={gig ? 'on' : 'off'} />
              <text x={f(ax)} y={f(ny + 1.6)} className="sg-num" textAnchor="middle">{n}</text>
            </g>
          );
        })}

        {/* Console */}
        <rect x={CONSOLE.x} y={CONSOLE.y} width={CONSOLE.w} height={CONSOLE.h} rx={1} className="sg-blockframe" />
        <Rj45 x={CONSOLE.x + 5} y={CONSOLE.y + 6} w={CONSOLE.w - 10} h={CONSOLE.h - 11} flip={false} />
        <text x={CONSOLE.x + CONSOLE.w / 2} y={CONSOLE.y + CONSOLE.h + 7} className="sg-lbl" textAnchor="middle">Console</text>

        {/* Port blocks */}
        {BLOCKS_X.map(bx => (
          <rect key={bx} x={bx} y={TOP_Y - 3} width={BLOCK_W} height={BOT_Y + JACK_H - TOP_Y + 6} rx={1.2} className="sg-blockframe" />
        ))}
        {PORTS.map(n => {
          const p = byNumber.get(n);
          const [x, y, w, h] = jackRect(n);
          const top = n % 2 === 0;
          const ty = top ? y - 3.2 : y + h + 8.4;
          const m = p ? marks.get(p.ifIndex) : undefined;
          const state = p ? ledState(p, reachable) : 'unknown';
          const glyph = p ? LED_GLYPH[state] : '';
          const conflict = !!m && m.conflicts.length > 0;
          const isSel = p != null && selected === p.ifIndex;
          const text = p ? describe(p.ifIndex) ?? `Port ${n}` : `Port ${n} · keine Daten`;
          const markGlyphs = [
            m?.gateway ? { g: '▲', c: 'gw' } : null,
            m && m.routers.length > 0 ? { g: '▼', c: 'router' } : null,
            conflict ? { g: '!', c: 'conflict' } : null,
          ].filter(Boolean) as { g: string; c: string }[];
          const my = top ? 14.5 : 92;
          const select = () => { if (p) onSelect(p.ifIndex); };
          return (
            <g
              key={`jack${n}`}
              className={['sg-port', p ? '' : 'sg-port--nodata', conflict ? 'sg-port--conflict' : '', isSel ? 'sg-port--selected' : ''].filter(Boolean).join(' ')}
              role="button"
              tabIndex={p ? 0 : -1}
              aria-label={text}
              aria-pressed={isSel}
              data-port-anchor={p ? `if:${p.ifIndex}` : undefined}
              onClick={e => { e.stopPropagation(); select(); }}
              onKeyDown={e => {
                if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); e.stopPropagation(); select(); }
              }}
            >
              <title>{text}</title>
              <rect x={f(x - 1.5)} y={f(y - 1.5)} width={w + 3} height={h + 3} rx={1.5} className="sg-port__hit" />
              <Rj45 x={x} y={y} w={w} h={h} flip={top} />
              {glyph && <text x={f(x + w / 2)} y={f(y + h / 2 + 3.2)} className="sg-port__glyph" textAnchor="middle">{glyph}</text>}
              <text x={f(x + w / 2)} y={f(ty)} className="sg-num" textAnchor="middle">{n}</text>
              {markGlyphs.length > 0 && (
                <text x={f(x + w / 2)} y={my} className="sg-mark" textAnchor="middle">
                  {markGlyphs.map((mg, i) => (
                    <tspan key={i} className={`sg-mark--${mg.c}`}>{mg.g}</tspan>
                  ))}
                </text>
              )}
            </g>
          );
        })}

        {/* SFP 21F–24F (combo with 21–24) */}
        <rect x={SFP.x - 2} y={SFP.y - 2} width={4 * SFP.w + 4} height={SFP.h + 4} rx={1} className="sg-blockframe" />
        {[0, 1, 2, 3].map(i => {
          const x = SFP.x + i * SFP.w;
          return (
            <g key={`sfp${i}`}>
              <rect x={f(x + 0.6)} y={SFP.y} width={f(SFP.w - 1.2)} height={SFP.h} className="sg-sfp" />
              <rect x={x + 3} y={SFP.y + 3} width={SFP.w - 6} height={SFP.h - 6} className="sg-sfpin" />
              <rect x={x + 5} y={SFP.y + SFP.h - 6.5} width={SFP.w - 10} height={2} className="sg-sfpspring" />
              <text x={f(x + SFP.w / 2)} y={SFP.y - 5} className="sg-num" textAnchor="middle">{21 + i}F</text>
            </g>
          );
        })}
        {[10, 90].map(y => (
          <g key={`screw${y}`}>
            <circle cx={7.5} cy={y} r={2} className="sg-screw" />
            <circle cx={DW - 7.5} cy={y} r={2} className="sg-screw" />
          </g>
        ))}
      </svg>
    </div>
  );
}
