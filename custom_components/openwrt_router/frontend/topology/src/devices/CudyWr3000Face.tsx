/**
 * CudyWr3000Face — the gateway Cudy WR3000 v1 as live SVG.
 *
 * Geometry taken over from ha-switch-tl-sg3424/cudy-wr3000/build_router.py
 * (own drawing; LED set read from the device: status, internet, wan,
 * wifi2, wifi5, lan). LED states come from deviceModel.cudyLeds. Animation
 * is CSS only (topology.css) and stops under prefers-reduced-motion.
 */

import React from 'react';
import type { Gateway } from '../types';
import { CUDY_LEDS, cudyLeds, type CudyLedKey, type SwitchLed } from './deviceModel';

const BODY_X = 150, BODY_W = 740;
const TOP_Y = 168, TOP_H = 70, FRONT_H = 30;
const ANT_X = [215, 395, 645, 825];
const LED_Y = TOP_Y + 47;
const LED_X0 = 395, LED_DX = 50;
const INSET = 34;
const ledX = (i: number) => LED_X0 + i * LED_DX;

function Icon({ k, x, y }: { k: CudyLedKey; x: number; y: number }) {
  switch (k) {
    case 'status':
      return (
        <>
          <path d={`M${x - 4},${y - 1} a5,5 0 1 0 8,0`} className="cd-ico" />
          <line x1={x} y1={y - 6} x2={x} y2={y} className="cd-ico" />
        </>
      );
    case 'internet':
      return (
        <>
          <circle cx={x} cy={y} r={5} className="cd-ico" />
          <ellipse cx={x} cy={y} rx={2.2} ry={5} className="cd-ico" />
          <line x1={x - 5} y1={y} x2={x + 5} y2={y} className="cd-ico" />
        </>
      );
    case 'wan':
      return (
        <>
          <rect x={x - 5} y={y - 3} width={10} height={7} rx={1} className="cd-ico" />
          <path d={`M${x - 2},${y - 3} v-2 h4 v2`} className="cd-ico" />
        </>
      );
    case 'wifi2':
    case 'wifi5':
      return (
        <>
          <path d={`M${x - 6},${y - 2} q6,-6 12,0 M${x - 4},${y + 0.5} q4,-4 8,0`} className="cd-ico" />
          <circle cx={x} cy={y + 3} r={1} className="cd-icofill" />
        </>
      );
    case 'lan':
      return (
        <>
          <rect x={x - 6} y={y - 2} width={4} height={4} className="cd-ico" />
          <rect x={x + 2} y={y - 2} width={4} height={4} className="cd-ico" />
          <rect x={x - 2} y={y - 7} width={4} height={4} className="cd-ico" />
          <path d={`M${x},${y - 3} v2 M${x - 4},${y - 2} v-1 h8 v1`} className="cd-ico" />
        </>
      );
  }
}

const STATE_TEXT: Record<SwitchLed, string> = { off: 'aus', on: 'an', act: 'an, Aktivität' };

export function CudyWr3000Face({ gateway }: { gateway: Gateway }) {
  const leds = cudyLeds(gateway);
  const bx0 = BODY_X, bx1 = BODY_X + BODY_W;
  const vents: number[] = [];
  for (let x = bx0 + INSET + 40; x <= bx1 - INSET - 40; x += 26) vents.push(x);
  const summary = CUDY_LEDS.map(l => `${l.text}: ${STATE_TEXT[leds[l.key]]}`).join(' · ');

  return (
    <div className="dev-face dev-face--cudy">
      <svg viewBox="140 14 760 262" className="dev-face__svg" role="img" aria-label={`${gateway.model || 'Cudy WR3000'} – LEDs: ${summary}`}>
        <title>{summary}</title>
        <defs>
          <linearGradient id="cd-topg" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" style={{ stopColor: 'var(--dev-c38)' }} />
            <stop offset="1" style={{ stopColor: 'var(--dev-c39)' }} />
          </linearGradient>
          <linearGradient id="cd-antg" x1="0" y1="0" x2="1" y2="0">
            <stop offset="0" style={{ stopColor: 'var(--dev-c03)' }} />
            <stop offset=".45" style={{ stopColor: 'var(--dev-c40)' }} />
            <stop offset="1" style={{ stopColor: 'var(--dev-c03)' }} />
          </linearGradient>
        </defs>
        {ANT_X.map(x => (
          <g key={x}>
            <rect x={x - 9} y={22} width={18} height={TOP_Y - 6 - 22} rx={9} className="cd-ant" />
            <rect x={x - 11} y={TOP_Y - 16} width={22} height={20} rx={4} className="cd-hinge" />
          </g>
        ))}
        <path d={`M${bx0 + INSET},${TOP_Y} H${bx1 - INSET} L${bx1},${TOP_Y + TOP_H} H${bx0} Z`} className="cd-top" />
        <rect x={bx0} y={TOP_Y + TOP_H} width={BODY_W} height={FRONT_H} rx={4} className="cd-front" />
        <line x1={bx0 + 2} y1={TOP_Y + TOP_H + 0.5} x2={bx1 - 2} y2={TOP_Y + TOP_H + 0.5} className="cd-edge" />
        {[bx0 + 40, bx1 - 70].map(x => (
          <rect key={x} x={x} y={TOP_Y + TOP_H + FRONT_H - 1} width={30} height={5} rx={2} className="cd-foot" />
        ))}
        {vents.map(x => <line key={x} x1={x} y1={TOP_Y + 10} x2={x + 10} y2={TOP_Y + 10} className="cd-vent" />)}
        <text x={bx0 + 70} y={TOP_Y + 52} className="cd-brand">cudy</text>
        {CUDY_LEDS.map((l, i) => {
          const x = ledX(i);
          const st = leds[l.key];
          return (
            <g key={l.key}>
              <circle cx={x} cy={LED_Y} r={3.6} className="cd-led-off" />
              {st !== 'off' && (
                <g className={st === 'act' ? `dev-led dev-led--act dev-led--act${i % 3}` : 'dev-led'}>
                  <circle cx={x} cy={LED_Y} r={9} className="cd-led-glow" />
                  <circle cx={x} cy={LED_Y} r={5.2} className="cd-led-on" />
                  <circle cx={x - 1.6} cy={LED_Y - 1.6} r={1.6} className="cd-led-hi" />
                </g>
              )}
              <Icon k={l.key} x={x} y={LED_Y - 16} />
              <text x={x} y={LED_Y + 15} className="cd-lbl" textAnchor="middle">{l.label}</text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}
