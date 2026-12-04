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
): EdgeLayout[] {
  const edges: EdgeLayout[] = [];

  const internet = bounds.get('internet');
  const gateway  = bounds.get(data.gateway.id);

  // Internet → Gateway
  if (internet && gateway) {
    edges.push({
      id:       'edge-internet-gw',
      sourceId: 'internet',
      targetId: data.gateway.id,
      kind:     'internet',
      path:     `M ${internet.cx} ${internet.cy + internet.h / 2} L ${gateway.cx} ${gateway.cy - gateway.h / 2}`,
      status:   'online',
    });
  }

  // Gateway → switch (only when the snapshot has a gateway edge into it;
  // otherwise the switch card says "Anschluss unbekannt" and no line is drawn)
  const switches = data.switchNodes ?? [];
  const switchIds = new Set(switches.map(sw => sw.id));
  for (const sw of switches) {
    const swB = bounds.get(sw.id);
    if (!sw.uplink || !swB || !gateway) continue;
    const sx = gateway.cx, sy = gateway.cy + gateway.h / 2;
    const ex = swB.cx,     ey = swB.cy - swB.h / 2;
    const midY = (sy + ey) / 2;
    edges.push({
      id:          `edge-gw-${sw.id}`,
      sourceId:    data.gateway.id,
      targetId:    sw.id,
      kind:        'switch-uplink',
      path:        `M ${sx} ${sy} C ${sx} ${midY}, ${ex} ${midY}, ${ex} ${ey}`,
      status:      sw.reachable === false ? 'offline' : 'online',
      gatewayPort: sw.uplink.gatewayPort ?? undefined,
      provenance:  sw.uplink.provenance,
      switchPort:  sw.uplink.switchPort,
      conflict:    sw.uplink.conflict ?? undefined,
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
      const sx = swB.cx, sy = swB.cy + swB.h / 2;
      const ex = apB.cx, ey = apB.cy - apB.h / 2;
      const midY = (sy + ey) / 2;
      edges.push({
        id:         `edge-${ap.uplinkTo}-${ap.id}`,
        sourceId:   ap.uplinkTo,
        targetId:   ap.id,
        kind:       'switch-uplink',
        path:       `M ${sx} ${sy} C ${sx} ${midY}, ${ex} ${midY}, ${ex} ${ey}`,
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
      // Cubic S-curve: gateway bottom → AP top
      const sx = gateway.cx, sy = gateway.cy + gateway.h / 2;
      const ex = apB.cx,     ey = apB.cy - apB.h / 2;
      const midY = (sy + ey) / 2;
      edges.push({
        id:              `edge-gw-${ap.id}`,
        sourceId:        data.gateway.id,
        targetId:        ap.id,
        kind:            (isLldp ? 'router-uplink' : 'gateway-wired') as EdgeKind,
        path:            `M ${sx} ${sy} C ${sx} ${midY}, ${ex} ${midY}, ${ex} ${ey}`,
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
        const sx = parentB.cx, sy = parentB.cy - parentB.h / 2;
        const ex = apB.cx,     ey = apB.cy - apB.h / 2;
        const midX    = (sx + ex) / 2;
        const arcPeakY = Math.min(sy, ey) - 48;
        edges.push({
          id:       `edge-${ap.uplinkTo}-${ap.id}`,
          sourceId: ap.uplinkTo,
          targetId: ap.id,
          kind:     (isLldp ? 'router-uplink' : 'ap-mesh') as EdgeKind,
          path:     `M ${sx} ${sy} Q ${midX} ${arcPeakY} ${ex} ${ey}`,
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
