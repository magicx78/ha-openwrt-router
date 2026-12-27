/**
 * layout.ts — Dynamic edge computation from DOM bounding boxes.
 *
 * Separation of concerns:
 *   This module ONLY computes SVG edge paths. It contains no React, no DOM
 *   access, and no rendering logic. Given node center positions (obtained
 *   by the render layer via getBoundingClientRect) it returns EdgeLayout
 *   objects that the ConnectionLayer renders.
 *
 *   Node positions are owned by CSS Flexbox — this module receives measured
 *   bounding boxes and converts them to SVG path strings.
 */

import type {
  TopologyData,
  EdgeLayout,
  EdgeKind,
} from './types';
import { isDerivedUplink } from './switch/switchModel';

// ── Constants ─────────────────────────────────────────────────────────────

/** Height of the client-strip row (used by TopologyView for spacing). */
export const CLIENT_STRIP_H = 52;

// ── Node bounds (measured from DOM, logical coords) ───────────────────────

export interface NodeBounds {
  cx: number; // center x in logical (pre-zoom) coordinates
  cy: number; // center y in logical (pre-zoom) coordinates
  w: number;  // width in logical coordinates
  h: number;  // height in logical coordinates
}

// ── Port anchors (drawn jacks) ────────────────────────────────────────────

/**
 * Logical x of every drawn jack, keyed `${nodeId}|${portKey}`: router ports
 * by lower-case name ("wan", "lan1"), switch ports as "if:<ifIndex>".
 */
export type PortAnchors = ReadonlyMap<string, number>;

export function portAnchorKey(nodeId: string, port: string): string {
  return `${nodeId}|${port}`;
}

/** Router port name → anchor key ("LAN1" → "lan1"); empty → undefined. */
export function routerPortKey(port: string | null | undefined): string | undefined {
  const k = (port ?? '').trim().toLowerCase();
  return k ? k : undefined;
}

export function switchPortKey(ifIndex: number | null | undefined): string | undefined {
  return typeof ifIndex === 'number' && Number.isFinite(ifIndex) ? `if:${ifIndex}` : undefined;
}

interface End { x: number; y: number; anchor?: string }

/**
 * Where a cable meets a card: under the jack of `port` when the card draws
 * it, else the card centre; on the edge that faces the other card.
 */
function cardEnd(nodeId: string, b: NodeBounds, port: string | undefined, faceDown: boolean, ports?: PortAnchors): End {
  const x = port != null ? ports?.get(portAnchorKey(nodeId, port)) : undefined;
  const y = faceDown ? b.cy + b.h / 2 : b.cy - b.h / 2;
  return x != null ? { x, y, anchor: port } : { x: b.cx, y };
}

/** Cubic cable between two cards, leaving each on the side facing the other. */
function cable(
  aId: string, a: NodeBounds, aPort: string | undefined,
  bId: string, b: NodeBounds, bPort: string | undefined,
  ports?: PortAnchors,
): { path: string; sourceAnchor?: string; targetAnchor?: string } {
  const down = b.cy >= a.cy;
  const s = cardEnd(aId, a, aPort, down, ports);
  const e = cardEnd(bId, b, bPort, !down, ports);
  const midY = (s.y + e.y) / 2;
  return {
    path: `M ${s.x} ${s.y} C ${s.x} ${midY}, ${e.x} ${midY}, ${e.x} ${e.y}`,
    sourceAnchor: s.anchor,
    targetAnchor: e.anchor,
  };
}

/** The gateway's WAN port (role "wan", else a port named wan…). */
export function wanPortKey(data: TopologyData): string | undefined {
  const ports = data.gateway.portStats ?? [];
  const p = ports.find(x => x.role === 'wan') ?? ports.find(x => /^wan/i.test(x.name ?? ''));
  return routerPortKey(p?.name);
}

// ── Edge computation from DOM bounds ──────────────────────────────────────

/**
 * Compute SVG edge paths from the bounding boxes of rendered nodes.
 *
 * Caller obtains bounding boxes via getBoundingClientRect() and divides by
 * the current zoom level to convert to logical (pre-zoom) coordinates.
 */
export function computeEdgesFromBounds(
  data: TopologyData,
  bounds: Map<string, NodeBounds>,
  ports?: PortAnchors,
): EdgeLayout[] {
  const edges: EdgeLayout[] = [];

  const internet = bounds.get('internet');
  const gateway  = bounds.get(data.gateway.id);

  // Internet → Gateway
  if (internet && gateway) {
    // Straight line from the Internet node into the WAN jack (or the card centre)
    const down = gateway.cy >= internet.cy;
    const e = cardEnd(data.gateway.id, gateway, wanPortKey(data), !down, ports);
    const sy = down ? internet.cy + internet.h / 2 : internet.cy - internet.h / 2;
    edges.push({
      id:       'edge-internet-gw',
      sourceId: 'internet',
      targetId: data.gateway.id,
      kind:     'internet',
      path:     `M ${internet.cx} ${sy} L ${e.x} ${e.y}`,
      status:   'online',
      targetAnchor: e.anchor,
    });
  }

  // Gateway → switch (only when the snapshot has a gateway edge into it;
  // otherwise the switch card says "Anschluss unbekannt" and no line is drawn)
  const switches = data.switchNodes ?? [];
  const switchIds = new Set(switches.map(sw => sw.id));
  for (const sw of switches) {
    const swB = bounds.get(sw.id);
    if (!sw.uplink || !swB || !gateway) continue;
    const c = cable(
      data.gateway.id, gateway, routerPortKey(sw.uplink.gatewayPort),
      sw.id, swB, switchPortKey(sw.uplink.switchPort), ports,
    );
    edges.push({
      id:          `edge-gw-${sw.id}`,
      sourceId:    data.gateway.id,
      targetId:    sw.id,
      kind:        'switch-uplink',
      path:        c.path,
      sourceAnchor: c.sourceAnchor,
      targetAnchor: c.targetAnchor,
      status:      sw.reachable === false ? 'offline' : 'online',
      gatewayPort: sw.uplink.gatewayPort ?? undefined,
      provenance:  sw.uplink.provenance,
      switchPort:  sw.uplink.switchPort,
      conflict:    sw.uplink.conflict ?? undefined,
      derived:     isDerivedUplink(sw.uplink) || undefined,
    });
  }

  // Gateway / switch / parent-AP → each AP
  data.accessPoints.forEach(ap => {
    const apB = bounds.get(ap.id);
    if (!apB) return;

    // Behind a switch (managed or inferred): switch bottom → AP top.
    if (switchIds.has(ap.uplinkTo)) {
      const swB = bounds.get(ap.uplinkTo);
      if (!swB) return;
      const c = cable(
        ap.uplinkTo, swB, switchPortKey(ap.switchPort),
        ap.id, apB, routerPortKey(ap.apPort), ports,
      );
      edges.push({
        id:         `edge-${ap.uplinkTo}-${ap.id}`,
        sourceId:   ap.uplinkTo,
        targetId:   ap.id,
        kind:       'switch-uplink',
        path:       c.path,
        sourceAnchor: c.sourceAnchor,
        targetAnchor: c.targetAnchor,
        status:     ap.status,
        vlanId:     ap.primaryVlanId,
        apPort:     ap.apPort,
        provenance: ap.uplinkProvenance ?? 'inferred',
        switchPort: ap.switchPort ?? null,
        conflict:   ap.uplinkConflict,
        configuredMatches: ap.uplinkConfirmed,
        stale:      ap.uplinkStale,
      });
      return;
    }

    // LLDP-verified router↔router links get a distinct edge kind but reuse the
    // same geometry (gateway→AP cubic, or peer AP↔AP arc). The stable edge-id
    // scheme is preserved so hover-path highlighting keeps working unchanged.
    const isLldp = ap.uplinkType === 'router_uplink';

    if (ap.uplinkTo === data.gateway.id && gateway) {
      // Cubic S-curve: gateway jack → AP jack (card centres when the port is unknown)
      // only a port the snapshot names; no guessed WAN jack
      const apPort = ap.apPort;
      const c = cable(
        data.gateway.id, gateway, routerPortKey(isLldp ? (ap.lldpUplink?.fromPort ?? ap.gatewayPort) : ap.gatewayPort),
        ap.id, apB, routerPortKey(isLldp ? (ap.lldpUplink?.toPort ?? ap.apPort) : apPort), ports,
      );
      edges.push({
        id:              `edge-gw-${ap.id}`,
        sourceId:        data.gateway.id,
        targetId:        ap.id,
        kind:            (isLldp ? 'router-uplink' : 'gateway-wired') as EdgeKind,
        path:            c.path,
        sourceAnchor:    c.sourceAnchor,
        targetAnchor:    c.targetAnchor,
        status:          ap.status,
        vlanId:          ap.primaryVlanId,
        gatewayPort:     ap.gatewayPort,
        gatewayPortSpeed: ap.gatewayPortSpeed,
        apPort:          ap.apPort ?? (ap.uplinkType === 'wired' ? 'wan' : undefined),
        vlanTags:        ap.vlanTags,
        fromPort:        isLldp ? (ap.lldpUplink?.fromPort ?? ap.gatewayPort) : undefined,
        toPort:          isLldp ? (ap.lldpUplink?.toPort ?? ap.apPort) : undefined,
        lldp:            isLldp ? ap.lldpUplink : undefined,
        stale:           ap.uplinkStale,
      });
    } else {
      // Peer / mesh: quadratic arc between AP tops (also used for AP↔AP LLDP links)
      const parentB = bounds.get(ap.uplinkTo);
      if (parentB) {
        // a cable (LLDP) ends at its jacks; a mesh link has none
        const s = cardEnd(ap.uplinkTo, parentB, isLldp ? routerPortKey(ap.lldpUplink?.fromPort) : undefined, false, ports);
        const e = cardEnd(ap.id, apB, isLldp ? routerPortKey(ap.lldpUplink?.toPort) : undefined, false, ports);
        const midX    = (s.x + e.x) / 2;
        const arcPeakY = Math.min(s.y, e.y) - 48;
        edges.push({
          id:       `edge-${ap.uplinkTo}-${ap.id}`,
          sourceId: ap.uplinkTo,
          targetId: ap.id,
          kind:     (isLldp ? 'router-uplink' : 'ap-mesh') as EdgeKind,
          path:     `M ${s.x} ${s.y} Q ${midX} ${arcPeakY} ${e.x} ${e.y}`,
          sourceAnchor: s.anchor,
          targetAnchor: e.anchor,
          status:   ap.status,
          vlanId:   ap.primaryVlanId,
          fromPort: isLldp ? ap.lldpUplink?.fromPort : undefined,
          toPort:   isLldp ? ap.lldpUplink?.toPort : undefined,
          lldp:     isLldp ? ap.lldpUplink : undefined,
          stale:    ap.uplinkStale,
        });
      }
    }
  });

  return edges;
}

// ── Hover context computation ─────────────────────────────────────────────

/**
 * Given a hovered node id, returns which edges to highlight and which nodes
 * to dim. Called on every hover change.
 */
export function computeHoverContext(
  hoveredId: string | null,
  data: TopologyData,
  edges: EdgeLayout[],
): { highlightedEdges: Set<string>; dimmedNodes: Set<string> } {
  if (!hoveredId) {
    return { highlightedEdges: new Set(), dimmedNodes: new Set() };
  }

  const highlightedEdges = new Set<string>();
  const dimmedNodes      = new Set<string>();

  const switchIds = new Set((data.switchNodes ?? []).map(s => s.id));
  const allNodeIds = new Set<string>([
    'internet',
    data.gateway.id,
    ...switchIds,
    ...data.accessPoints.map(a => a.id),
  ]);
  const allEdgeIds = new Set(edges.map(e => e.id));

  const pathNodeIds = new Set<string>([hoveredId]);
  const pathEdgeIds = new Set<string>();

  if (hoveredId === data.gateway.id || hoveredId === 'internet') {
    pathNodeIds.add('internet');
    pathNodeIds.add(data.gateway.id);
    pathEdgeIds.add('edge-internet-gw');
  } else if (switchIds.has(hoveredId)) {
    // A switch: its way to the internet plus every AP hanging on it.
    pathNodeIds.add('internet');
    pathNodeIds.add(data.gateway.id);
    pathEdgeIds.add('edge-internet-gw');
    pathEdgeIds.add(`edge-gw-${hoveredId}`);
    for (const ap of data.accessPoints) {
      if (ap.uplinkTo !== hoveredId) continue;
      pathNodeIds.add(ap.id);
      pathEdgeIds.add(`edge-${hoveredId}-${ap.id}`);
    }
  } else {
    const ap = data.accessPoints.find(a => a.id === hoveredId);
    if (ap) {
      let current: string = ap.id;
      pathNodeIds.add(current);
      pathNodeIds.add('internet');
      pathNodeIds.add(data.gateway.id);
      pathEdgeIds.add('edge-internet-gw');

      while (true) {
        const currentAP = data.accessPoints.find(a => a.id === current);
        if (!currentAP) break;
        const edgeId = currentAP.uplinkTo === data.gateway.id
          ? `edge-gw-${current}`
          : `edge-${currentAP.uplinkTo}-${current}`;
        pathEdgeIds.add(edgeId);
        pathNodeIds.add(currentAP.uplinkTo);
        if (currentAP.uplinkTo === data.gateway.id) break;
        if (switchIds.has(currentAP.uplinkTo)) {
          pathEdgeIds.add(`edge-gw-${currentAP.uplinkTo}`);
          break;
        }
        current = currentAP.uplinkTo;
      }
    }
  }

  for (const edgeId of allEdgeIds) {
    if (pathEdgeIds.has(edgeId)) highlightedEdges.add(edgeId);
  }
  for (const nodeId of allNodeIds) {
    if (!pathNodeIds.has(nodeId)) dimmedNodes.add(nodeId);
  }

  return { highlightedEdges, dimmedNodes };
}

// ── Signal quality helper ─────────────────────────────────────────────────

export function signalQuality(dbm: number): 'excellent' | 'good' | 'fair' | 'poor' {
  if (dbm >= -55) return 'excellent';
  if (dbm >= -65) return 'good';
  if (dbm >= -75) return 'fair';
  return 'poor';
}

/** "-61 dBm", or "nicht gemessen" when the router sent no reading. */
export const signalText = (c: { signal: number; signalKnown?: boolean }): string =>
  c.signalKnown === false ? 'nicht gemessen' : `${c.signal} dBm`;

/** Mean of the measured signals, null without one. */
export function meanSignal(clients: ReadonlyArray<{ signal: number; signalKnown?: boolean }>): number | null {
  const known = clients.filter(c => c.signalKnown !== false).map(c => c.signal);
  return known.length > 0 ? Math.round(known.reduce((a, b) => a + b, 0) / known.length) : null;
}

/** German word for a signal quality (detail panel, client tooltip). */
export const SIGNAL_QUALITY_TEXT: Record<ReturnType<typeof signalQuality>, string> = {
  excellent: 'sehr gut',
  good: 'gut',
  fair: 'mäßig',
  poor: 'schlecht',
};

export function signalQualityText(dbm: number): string {
  return SIGNAL_QUALITY_TEXT[signalQuality(dbm)];
}

// ── Zoom onto one card ("Topologie" button, double click) ─────────────────

/**
 * Zoom for bringing one card into view: 2× at most, but the card (its width
 * at zoom 1, `nodeWidth`) keeps a margin of `pad` px on each side of the
 * view. On a phone this is about 1×: at 2× a 359 px card was 718 px wide
 * and half of it lay outside the screen.
 */
export function nodeZoomTarget(nodeWidth: number, viewWidth: number, minZoom = 0.25, maxZoom = 2, pad = 8): number {
  if (!(nodeWidth > 0) || !(viewWidth > 0)) return 1;
  const fit = (viewWidth - 2 * pad) / nodeWidth;
  return Math.max(minZoom, Math.min(maxZoom, fit));
}

export interface FitRect { left: number; top: number; right: number; bottom: number }

/**
 * Zoom and pan that show all of `rects` (canvas coordinates at zoom 1) in a
 * view of the given size, centered from left to right. Never larger than 1×;
 * null when there is nothing to show.
 */
export function fitTransform(
  rects: readonly FitRect[], viewWidth: number, viewHeight: number, minZoom = 0.25, pad = 16,
): { zoom: number; x: number; y: number } | null {
  if (rects.length === 0 || !(viewWidth > 2 * pad) || !(viewHeight > 2 * pad)) return null;
  const left = Math.min(...rects.map(r => r.left));
  const top = Math.min(...rects.map(r => r.top));
  const width = Math.max(...rects.map(r => r.right)) - left;
  const height = Math.max(...rects.map(r => r.bottom)) - top;
  if (!(width > 0) || !(height > 0)) return null;
  const zoom = Math.max(minZoom, Math.min(1, (viewWidth - 2 * pad) / width, (viewHeight - 2 * pad) / height));
  return { zoom, x: (viewWidth - width * zoom) / 2 - left * zoom, y: pad - top * zoom };
}
