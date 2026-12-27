/**
 * ConnectionLayer — renders topology edges as SVG path elements.
 *
 * Renders directly inside an <svg> parent (no wrapper svg here).
 * The parent SVG is owned by TopologyView and sized via the zoom wrapper.
 */

import React from 'react';
import { EdgeLayout } from '../types';
import { PROVENANCE_TEXT, conflictText, switchEdgeStyle, switchPortText } from '../switch/switchModel';

function speedLabel(mbps: number | null | undefined): string {
  if (!mbps) return '';
  if (mbps >= 2500) return '2.5G';
  if (mbps >= 1000) return '1G';
  if (mbps >= 100)  return '100M';
  return '10M';
}

// Point of a cubic Bézier at t (0 = start, 1 = end)
function cubicAt(path: string, t: number): { x: number; y: number } | null {
  const m = path.match(/M\s*([\d.]+)\s+([\d.]+)\s+C\s*([\d.]+)\s+([\d.]+),\s*([\d.]+)\s+([\d.]+),\s*([\d.]+)\s+([\d.]+)/);
  if (!m) return null;
  const [, x0, y0, cx1, cy1, cx2, cy2, x1, y1] = m.map(Number);
  const mt = 1 - t;
  return {
    x: mt*mt*mt*x0 + 3*mt*mt*t*cx1 + 3*mt*t*t*cx2 + t*t*t*x1,
    y: mt*mt*mt*y0 + 3*mt*mt*t*cy1 + 3*mt*t*t*cy2 + t*t*t*y1,
  };
}

const cubicMid = (path: string) => cubicAt(path, 0.5);

// Start / end endpoints of any path (works for cubic and quadratic).
function pathEnds(path: string): { start: { x: number; y: number }; end: { x: number; y: number } } | null {
  const nums = path.match(/-?[\d.]+/g)?.map(Number);
  if (!nums || nums.length < 4) return null;
  return {
    start: { x: nums[0], y: nums[1] },
    end:   { x: nums[nums.length - 2], y: nums[nums.length - 1] },
  };
}

// Linear interpolation between two points.
function lerp(a: { x: number; y: number }, b: { x: number; y: number }, t: number) {
  return { x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t };
}

/** A small port badge (rect + label) drawn at an SVG point. */
function PortBadge({ x, y, text, side }: { x: number; y: number; text: string; side: 'from' | 'to' }) {
  const w = Math.max(30, text.length * 7 + 8);
  return (
    <>
      <rect x={x - w / 2} y={y - 7} width={w} height={14} rx={3} className="edge-label-bg edge-port-badge-bg" />
      <text x={x} y={y + 3} className={`edge-label edge-port-badge edge-port-badge--${side}`}>{text}</text>
    </>
  );
}

interface Props {
  edges: EdgeLayout[];
  highlightedEdges: Set<string>;
  dimmedEdges: Set<string>;
  onEdgeHover?: (edgeId: string | null, x: number, y: number) => void;
  /** Tap / click on a cable: highlight it, the rest steps back (TopologyView). */
  onEdgeClick?: (edgeId: string) => void;
  vlanMode?: boolean;
}

export function ConnectionLayer({ edges, highlightedEdges, dimmedEdges, onEdgeHover, onEdgeClick, vlanMode }: Props) {
  return (
    <>
      {edges.map((edge, idx) => (
        <EdgeGroup
          key={edge.id}
          edge={edge}
          highlighted={highlightedEdges.has(edge.id)}
          dimmed={dimmedEdges.has(edge.id)}
          animIndex={idx}
          onEdgeHover={onEdgeHover}
          onEdgeClick={onEdgeClick}
          vlanMode={vlanMode}
        />
      ))}
    </>
  );
}

// ── Single edge ───────────────────────────────────────────────────────────

interface EdgeGroupProps {
  edge: EdgeLayout;
  highlighted: boolean;
  dimmed: boolean;
  animIndex: number;
  onEdgeHover?: (edgeId: string | null, x: number, y: number) => void;
  onEdgeClick?: (edgeId: string) => void;
  vlanMode?: boolean;
}

function EdgeGroup({ edge, highlighted, dimmed, animIndex, onEdgeHover, onEdgeClick, vlanMode }: EdgeGroupProps) {
  const cls = [
    'edge-group',
    `edge-group--${edge.kind}`,
    dimmed && !highlighted ? 'edge-dimmed' : '',
    highlighted            ? 'edge-highlighted' : '',
    edge.status === 'warning' ? 'edge-warning' : '',
    edge.stale             ? 'edge-stale' : '',
  ]
    .filter(Boolean)
    .join(' ');

  // Staggered enter: each edge delays slightly after the previous
  const style = { '--edge-delay': `${0.08 + animIndex * 0.06}s` } as React.CSSProperties;
  const vlanAttr = vlanMode && edge.vlanId != null ? edge.vlanId : undefined;

  // Transparent wide hit area — pointer-events: all overrides the parent SVG's
  // pointer-events: none so only these explicit hit paths receive mouse events.
  const hitPath = onEdgeHover ? (
    <path
      className="edge-hit"
      d={edge.path}
      fill="none"
      stroke="transparent"
      strokeWidth={18}
      style={{ pointerEvents: 'all', cursor: 'crosshair' }}
      onMouseMove={(e) => onEdgeHover(edge.id, e.clientX, e.clientY)}
      onClick={(e) => { e.stopPropagation(); onEdgeClick?.(edge.id); }}
      onMouseLeave={() => onEdgeHover(null, 0, 0)}
    />
  ) : null;

  // B-style cable: a soft glow under the line and a light trail running along
  // it (pathLength 1: the same pace on every length). A mesh link is no cable.
  const glow = <path className="edge-glow" d={edge.path} />;
  const trail = edge.kind === 'ap-mesh' ? null : <path className="edge-trail" d={edge.path} pathLength={1} />;

  if (edge.kind === 'internet') {
    return (
      <g className={cls} style={style}>
        {glow}
        <path className="edge-internet-bg"   d={edge.path} />
        <path className="edge-internet-flow" d={edge.path} />
        {trail}
        {hitPath}
      </g>
    );
  }

  if (edge.kind === 'gateway-wired') {
    // The labels sit next to the port and the device: in the middle of a long
    // cable the switch card would cover them.
    const ends = edge.gatewayPort ? pathEnds(edge.path) : null;
    const nearT = ends ? Math.min(0.3, 26 / Math.max(1, Math.hypot(ends.end.x - ends.start.x, ends.end.y - ends.start.y))) : 0;
    const gwAt = ends ? cubicAt(edge.path, nearT) : null;
    const apAt = ends ? cubicAt(edge.path, 1 - nearT) : null;
    const vlanText = edge.vlanTags && edge.vlanTags.length > 0
      ? edge.vlanTags.length > 1
        ? `T:${edge.vlanTags.join(',')}`     // Trunk
        : `V${edge.vlanTags[0]}`             // Untagged single VLAN
      : null;
    const gwLabel = edge.gatewayPort
      ? [
          edge.gatewayPort.toUpperCase(),
          vlanText,
          edge.gatewayPortSpeed ? speedLabel(edge.gatewayPortSpeed) : null,
        ].filter(Boolean).join(' · ')
      : null;
    const apLabel = edge.apPort ? edge.apPort.toUpperCase() : null;
    // Width estimate: 6.5px per char + 12px padding, capped at 120
    const gwLabelW = gwLabel ? Math.min(120, Math.round(gwLabel.length * 6.5) + 12) : 0;
    const apLabelW = apLabel ? Math.max(40, apLabel.length * 7 + 8) : 0;

    return (
      <g className={cls} style={style} data-vlan={vlanAttr}>
        {glow}
        <path className="edge-wired-bg"   d={edge.path} />
        <path className="edge-wired-flow" d={edge.path} />
        {gwAt && gwLabel && (
          <>
            {/* Gateway-side label */}
            <rect
              x={gwAt.x - gwLabelW / 2} y={gwAt.y - 7}
              width={gwLabelW} height={14}
              rx={3} className="edge-label-bg"
            />
            <text x={gwAt.x} y={gwAt.y + 3} className="edge-label edge-label--gw">
              {gwLabel}
            </text>
            {/* AP-side label */}
            {apAt && apLabel && (
              <>
                <rect
                  x={apAt.x - apLabelW / 2} y={apAt.y - 7}
                  width={apLabelW} height={14}
                  rx={3} className="edge-label-bg"
                />
                <text x={apAt.x} y={apAt.y + 3} className="edge-label edge-label--ap">
                  {apLabel}
                </text>
              </>
            )}
          </>
        )}
        {trail}
        {hitPath}
      </g>
    );
  }

  if (edge.kind === 'router-uplink') {
    const ends = pathEnds(edge.path);
    const mid = cubicMid(edge.path) ?? (ends ? lerp(ends.start, ends.end, 0.5) : null);
    const oneWay = edge.lldp?.direction === 'one_way';
    const hasConflict = (edge.lldp?.conflicts?.length ?? 0) > 0;
    // from-port badge near the source end, to-port badge near the target end.
    const fromPos = ends ? lerp(ends.start, ends.end, 0.16) : null;
    const toPos   = ends ? lerp(ends.start, ends.end, 0.84) : null;
    const flowCls = `edge-router-flow${oneWay ? ' edge-router-flow--oneway' : ''}`;

    return (
      <g className={`${cls}${oneWay ? ' edge-oneway' : ''}`} style={style} data-vlan={vlanAttr}>
        {glow}
        <path className="edge-router-bg"   d={edge.path} />
        <path className={flowCls} d={edge.path} />
        {mid && (
          <>
            <rect
              x={mid.x - 20} y={mid.y - 24}
              width={40} height={14} rx={7}
              className="edge-lldp-badge-bg"
            />
            <text x={mid.x} y={mid.y - 14} className="edge-lldp-badge">LLDP</text>
          </>
        )}
        {fromPos && edge.fromPort && (
          <PortBadge x={fromPos.x} y={fromPos.y} text={edge.fromPort.toUpperCase()} side="from" />
        )}
        {toPos && edge.toPort && (
          <PortBadge x={toPos.x} y={toPos.y} text={edge.toPort.toUpperCase()} side="to" />
        )}
        {mid && oneWay && (
          <text x={mid.x} y={mid.y + 20} className="edge-oneway-hint">
            <title>Nur von einer Seite gesehen (one-way)</title>
            ◃ einseitig
          </text>
        )}
        {mid && hasConflict && (
          <g className="edge-conflict-marker">
            <circle cx={mid.x + 26} cy={mid.y - 17} r={7} className="edge-conflict-dot" />
            <text x={mid.x + 26} y={mid.y - 13} className="edge-conflict-icon">!</text>
            <title>LLDP-Port weicht von Bridge-FDB ab</title>
          </g>
        )}
        {trail}
        {hitPath}
      </g>
    );
  }

  if (edge.kind === 'switch-uplink') {
    // Line style tells how the link is known (contract 7.4):
    //   solid = gemessen · solid + "eingetragen" = owner entry ·
    //   long dashes + "abgeleitet" = from both MAC tables ·
    //   dashed + "?" = vermutet · "!" marker = contradiction (text in <title>).
    // 1.57.0: a line the switch's MAC table measured says "gemessen", and one
    // that confirms the owner's entry "gemessen, bestätigt Eintragung".
    const st = switchEdgeStyle(edge.provenance, edge.conflict, edge.configuredMatches, edge.derived);
    const ends = pathEnds(edge.path);
    const mid = cubicMid(edge.path) ?? (ends ? lerp(ends.start, ends.end, 0.5) : null);
    const fromGateway = edge.id.startsWith('edge-gw-');
    // gateway → switch: gateway port near the gateway, switch port near the switch.
    // switch → AP: several lines leave the switch close together, so the switch
    // port and the provenance share one badge at the middle of the line.
    const gwPos = ends && fromGateway && edge.gatewayPort ? lerp(ends.start, ends.end, 0.14) : null;
    const swPos = ends && fromGateway ? lerp(ends.start, ends.end, 0.86) : null;
    const swText = switchPortText(edge.switchPort).toUpperCase();
    const apBadge = st.badge ?? (st.provenance === 'observed' ? PROVENANCE_TEXT.observed : null);
    const badge = fromGateway ? st.badge : [swText, apBadge].filter(Boolean).join(' · ');
    const badgeW = badge ? Math.max(16, Math.round(badge.length * 5.6) + 12) : 0;
    const conflictTitle = (edge.conflict ?? []).map(conflictText).join('\n');
    return (
      <g
        className={`${cls} edge-switch--${st.provenance}${st.conflict ? ' edge-switch--conflict' : ''}`}
        style={style}
        data-vlan={vlanAttr}
      >
        {glow}
        <path className="edge-switch-bg" d={edge.path} />
        <path className={`edge-switch-line${st.dashed ? ' edge-switch-line--dashed' : st.derived ? ' edge-switch-line--derived' : ''}`} d={edge.path} />
        {gwPos && edge.gatewayPort && (
          <PortBadge x={gwPos.x} y={gwPos.y} text={edge.gatewayPort.toUpperCase()} side="from" />
        )}
        {swPos && <PortBadge x={swPos.x} y={swPos.y} text={swText} side="to" />}
        {mid && badge && (
          <>
            <rect
              x={mid.x - badgeW / 2} y={mid.y - 7}
              width={badgeW} height={14} rx={7}
              className={`edge-switch-badge-bg edge-switch-badge-bg--${st.provenance}`}
            />
            <text x={mid.x} y={mid.y + 1} className={`edge-switch-badge edge-switch-badge--${st.provenance}`}>
              {badge}
            </text>
          </>
        )}
        {mid && st.conflict && (
          <g className="edge-conflict-marker">
            <circle cx={mid.x + badgeW / 2 + 10} cy={mid.y} r={7} className="edge-conflict-dot" />
            <text x={mid.x + badgeW / 2 + 10} y={mid.y + 1} className="edge-conflict-icon">!</text>
            <title>{conflictTitle}</title>
          </g>
        )}
        {trail}
        {hitPath}
      </g>
    );
  }

  // ap-mesh
  return (
    <g className={cls} style={style} data-vlan={vlanAttr}>
      {glow}
      <path className="edge-mesh-bg"   d={edge.path} />
      <path className="edge-mesh-flow" d={edge.path} />
      {trail}
        {hitPath}
    </g>
  );
}
