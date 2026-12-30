/**
 * TopologyView — main composition root.
 *
 * Architecture:
 *   Layout:    CSS Flexbox — nodes flow naturally, no fixed pixel positions
 *   SVG lines: computed from DOM bounding boxes via useLayoutEffect
 *   Zoom/Pan:  CSS transform on wrapper (scale + translate), wheel + drag
 *   State:     React hooks
 *   Data:      TopologyData prop
 */

import React, { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { TopologyData, FilterType, AccessPoint, Client, Gateway, EdgeLayout, PortStat } from './types';
import { useProblems } from './useAlerts';
import { useGhostDevices, formatLastSeen } from './useGhostDevices';
import { computeEdgesFromBounds, computeHoverContext, fitTransform, NodeBounds, nodeZoomTarget, portAnchorKey } from './layout';
import { apHiddenByFilter, cardMatchesSearch } from './utils/topologyFilter';
import {
  Offsets, dragTo, hasOffsets, hasOwnLayout, keyStep, loadMotionOff, loadOffsets, offsetsKey,
  passedThreshold, sameOffsets, saveMotionOff, saveOffsets, withOffset,
} from './routercard/nodeOffsets';
import type { LayoutApi } from './routercard/layoutApi';
import { ConnectionLayer } from './components/ConnectionLayer';
import { InternetNode, internetState } from './components/InternetNode';
import { GatewayNode } from './components/GatewayNode';
import { APNode } from './components/APNode';
import { ClientStrip } from './components/ClientStrip';
import { DetailPanel, DetailPanelActions } from './components/DetailPanel';
import { StatusBar } from './components/StatusBar';
import { Sidebar, SidebarTab } from './components/Sidebar';
import { EdgeTooltip } from './components/EdgeTooltip';
import { NodeTooltip } from './components/NodeTooltip';
import { DevicesView } from './components/DevicesView';
import { WiringView } from './components/WiringView';
import { ClientsView } from './components/ClientsView';
import { PauseCard } from './pause/PauseCard';
import type { PauseApi } from './pause/pauseApi';
import { AlertsView } from './components/AlertsView';
import { InternetLogCard } from './internetlog/InternetLogCard';
import type { LoadInternetLog } from './internetlog/ilTypes';
import { TrafficView } from './components/TrafficView';
import { SettingsView } from './components/SettingsView';
import { CompareView } from './components/CompareView';
import { Minimap, MinimapNode } from './components/Minimap';
import { ContextMenu, ContextMenuEntry } from './components/ContextMenu';
import { APClientList } from './components/APClientList';
import { GlobalFooter } from './components/GlobalFooter';
import { DiagnoseView } from './components/DiagnoseView';
import { EnterpriseView } from './components/EnterpriseView';
import { hasEnterpriseTabs, isEnterpriseTabAvailable, openEnterpriseTab } from './enterprise/registry';
import { routerIdOfEntry } from './utils/routerNames';
import { SwitchNodeCard } from './switch/SwitchNodeCard';
import type { IntelApi } from './api';
import type { ViewMode } from './simple/viewMode';
import type { ExpertSection } from './simple/expertTargets';
import { TermLabel } from './glossary/Glossary';

type SelectedEntity =
  | { type: 'gateway'; data: Gateway }
  | { type: 'ap'; data: AccessPoint; clients: Client[] }
  | { type: 'client'; data: Client; apName: string }
  | { type: 'port'; data: PortStat; routerName: string }
  | null;

export type GroupBy = 'none' | 'type' | 'vlan' | 'status';

function groupAPs(aps: AccessPoint[], by: GroupBy): Array<{ label: string; items: AccessPoint[] }> {
  if (by === 'none') return [{ label: '', items: aps }];
  const map = new Map<string, AccessPoint[]>();
  for (const ap of aps) {
    const key =
      by === 'type'   ? (ap.uplinkType === 'wired' ? 'Kabelgebunden' : 'Mesh')
    : by === 'vlan'   ? (ap.primaryVlanId != null ? `VLAN ${ap.primaryVlanId}` : 'Kein VLAN')
    :                   (ap.status === 'online' ? 'Online' : ap.status === 'warning' ? 'Warnung' : 'Offline');
    if (!map.has(key)) map.set(key, []);
    map.get(key)!.push(ap);
  }
  return Array.from(map.entries()).map(([label, items]) => ({ label, items }));
}

interface Props {
  data: TopologyData;
  /** Network intelligence API (P7); absent in the standalone dev mode. */
  intel?: IntelApi;
  internetLog?: LoadInternetLog;
  pause?: PauseApi;
  /** Router positions saved for everyone; absent = this browser only. */
  layout?: LayoutApi;
  /** Tab to start with (the view "Einfach" links to "Alarme"). */
  initialTab?: SidebarTab;
  /** Part of that tab to start with. */
  initialSection?: ExpertSection;
  /** Opened by a button in "Einfach" that is gone now: the keyboard goes on at the active tab. */
  jumped?: boolean;
  /** Switch to the view "Einfach"; absent = no switch shown. */
  onViewChange?: (view: ViewMode) => void;
}

const MIN_ZOOM  = 0.25;
const MAX_ZOOM  = 3.0;
const ZOOM_STEP = 0.12;

export function TopologyView({ data, intel, internetLog, pause, layout, initialTab = 'topology', initialSection, jumped = false, onViewChange }: Props) {
  // ── Sidebar + active tab ─────────────────────────────────────────────────
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [activeTab, setActiveTab] = useState<SidebarTab>(initialTab);
  // Holds until the first tab is left.
  const [section, setSection] = useState(initialSection);
  useEffect(() => { if (activeTab !== initialTab) setSection(undefined); }, [activeTab, initialTab]);
  const root = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (jumped && initialTab !== 'enterprise') root.current?.querySelector<HTMLElement>('.sidebar-item.active')?.focus();
  }, []); // Enterprise focuses its own tab
  const showEnterprise = hasEnterpriseTabs();
  useEffect(() => {
    if (activeTab === 'enterprise' && !showEnterprise) setActiveTab('topology');
  }, [activeTab, showEnterprise]);
  // Diagnose tab (P7): router preselected from a node's warning symbol.
  const [diagnoseRouter, setDiagnoseRouter] = useState<string | null>(null);
  const openDiagnose = useCallback((entryId?: string) => {
    setDiagnoseRouter(entryId ?? null);
    setActiveTab('diagnose');
  }, []);

  // Security Center from a shield on a node; without the tab the shield is no button.
  const openSecurity = isEnterpriseTabAvailable('security')
    ? () => {
      openEnterpriseTab({ tab: 'security', objectType: null, objectId: null, versionId: null, routerId: null });
      setActiveTab('enterprise');
    }
    : undefined;

  // ── Edge hover tooltip ────────────────────────────────────────────────────
  const [hoveredEdge, setHoveredEdge] = useState<{ edgeId: string; x: number; y: number } | null>(null);

  const onEdgeHover = useCallback((edgeId: string | null, x: number, y: number) => {
    setHoveredEdge(edgeId ? { edgeId, x, y } : null);
  }, []);

  // ── Traffic overlay mode ─────────────────────────────────────────────────
  const [trafficMode, setTrafficMode] = useState(false);

  // ── WLAN Heatmap toggle ──────────────────────────────────────────────────
  const [heatmapMode, setHeatmapMode] = useState(false);

  // ── Ghost Mode ───────────────────────────────────────────────────────────
  const [ghostMode, setGhostMode] = useState(false);

  // ── VLAN Overlay mode ────────────────────────────────────────────────────
  const [vlanMode, setVlanMode] = useState(false);

  // ── Health mode ───────────────────────────────────────────────────────────
  const [healthMode, setHealthMode] = useState(false);
  const ghosts = useGhostDevices(data.accessPoints, data.clients, ghostMode);

  // ── Zoom / Pan ──────────────────────────────────────────────────────────
  const [zoom, setZoom] = useState(1.0);
  const [pan,  setPan]  = useState({ x: 0, y: 0 });
  const [dragging,   setDragging]   = useState(false);
  const [zoomFlying, setZoomFlying] = useState(false);
  const lastPos = useRef<{ x: number; y: number } | null>(null);
  const zoomFlyTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  // Keep refs in sync so wheel handler (captured by addEventListener) reads
  // the latest zoom/pan without stale closure.
  const zoomRef = useRef(zoom);
  const panRef  = useRef(pan);
  zoomRef.current = zoom;
  panRef.current  = pan;

  // ── DOM refs ────────────────────────────────────────────────────────────
  const scrollRef  = useRef<HTMLDivElement>(null);
  const wrapperRef = useRef<HTMLDivElement>(null);
  // Map of node-id → anchor <div> element for bounds measurement
  const nodeRefs = useRef<Map<string, HTMLDivElement | null>>(new Map());

  // ── Moved router cards (routercard/nodeOffsets.ts) ───────────────────────
  // The flex layout still places every card; a moved card keeps an offset on
  // top of its place. This browser's arrangement wins over the shared one.
  const [offsets, setOffsets] = useState<Offsets>(() => loadOffsets());
  const offsetsRef = useRef(offsets);
  offsetsRef.current = offsets;
  const [movingId, setMovingId] = useState<string | null>(null);
  const [motionOff, setMotionOff] = useState(() => loadMotionOff());
  // A tapped cable stays highlighted until the next tap elsewhere or Escape.
  const [pinnedEdgeId, setPinnedEdgeId] = useState<string | null>(null);

  // null until the shared arrangement is known: nothing is stored before, so
  // the shared one never becomes this browser's own by accident.
  const [shared, setShared] = useState<Offsets | null>(layout ? null : {});
  const [layoutError, setLayoutError] = useState(false);
  const touched = useRef(false);
  useEffect(() => {
    if (!layout) return;
    let gone = false;
    layout.load().catch((): Offsets => ({})).then(found => {
      if (gone) return;
      if (!hasOwnLayout() && !touched.current) setOffsets(found);
      setShared(found);
    });
    return () => { gone = true; };
  }, [layout]);

  useEffect(() => {
    if (!movingId && shared) saveOffsets(offsets, undefined, shared);
  }, [offsets, movingId, shared]);

  // a move still running when the panel goes away must not leave window listeners behind
  const nodeDragEnd = useRef<(() => void) | null>(null);
  useEffect(() => () => { nodeDragEnd.current?.(); }, []);

  /** Pointer down on a card head: after a few pixels the card follows the pointer. */
  const startNodeDrag = useCallback((id: string) => (e: React.PointerEvent<HTMLElement>) => {
    if (e.button !== 0) return;
    if ((e.target as HTMLElement).closest('button, a, input, select')) return;
    const sx = e.clientX, sy = e.clientY;
    const base = offsetsRef.current[id] ?? { x: 0, y: 0 };
    let moved = false;
    let frame = 0;
    let last = { x: sx, y: sy };
    const apply = () => {
      frame = 0;
      const o = dragTo(base, last.x - sx, last.y - sy, zoomRef.current);
      setOffsets(cur => withOffset(cur, id, o.x, o.y));
    };
    const onMove = (ev: PointerEvent) => {
      last = { x: ev.clientX, y: ev.clientY };
      if (!moved) {
        if (!passedThreshold(last.x - sx, last.y - sy)) return;
        moved = true;
        touched.current = true;
        setMovingId(id);
        setHoveredNodeId(null);
      }
      ev.preventDefault();
      if (!frame) frame = requestAnimationFrame(apply);
    };
    const onUp = () => {
      nodeDragEnd.current = null;
      window.removeEventListener('pointermove', onMove);
      window.removeEventListener('pointerup', onUp);
      window.removeEventListener('pointercancel', onUp);
      if (!moved) return;
      if (frame) cancelAnimationFrame(frame);
      apply();
      setMovingId(null);
      // the click that ends a move must not also select the card
      const swallow = (ev: MouseEvent) => { ev.stopPropagation(); ev.preventDefault(); };
      window.addEventListener('click', swallow, { capture: true, once: true });
      setTimeout(() => window.removeEventListener('click', swallow, { capture: true }), 0);
    };
    window.addEventListener('pointermove', onMove, { passive: false });
    window.addEventListener('pointerup', onUp);
    window.addEventListener('pointercancel', onUp);
    nodeDragEnd.current = () => {
      window.removeEventListener('pointermove', onMove);
      window.removeEventListener('pointerup', onUp);
      window.removeEventListener('pointercancel', onUp);
      if (frame) cancelAnimationFrame(frame);
    };
  }, []);

  /** Arrow keys on a focused card head move the card (Shift: further). */
  const nudgeNode = useCallback((id: string) => (e: React.KeyboardEvent<HTMLElement>) => {
    const step = keyStep(e.key, e.shiftKey);
    if (!step || e.target !== e.currentTarget) return;
    e.preventDefault();
    e.stopPropagation();
    touched.current = true;
    setOffsets(cur => {
      const o = cur[id] ?? { x: 0, y: 0 };
      return withOffset(cur, id, o.x + step.x, o.y + step.y);
    });
  }, []);

  const resetLayout = useCallback(() => setOffsets(shared ?? {}), [shared]);
  const ownLayout = !sameOffsets(offsets, shared ?? {});
  /** Administrators: save what is shown for everyone, or drop the shared one. */
  const shareLayout = useCallback((next: Offsets) => {
    setLayoutError(false);
    layout?.save(next).then(saved => { setShared(saved); setOffsets(saved); }, () => setLayoutError(true));
  }, [layout]);
  const canShare = layout?.isAdmin() === true && shared !== null;
  const toggleMotion = useCallback(() => {
    setMotionOff(m => !m);
  }, []);
  useEffect(() => { saveMotionOff(motionOff); }, [motionOff]);

  const onEdgeClick = useCallback((edgeId: string) => {
    setPinnedEdgeId(cur => (cur === edgeId ? null : edgeId));
  }, []);
  useEffect(() => {
    if (!pinnedEdgeId) return;
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') setPinnedEdgeId(null); };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [pinnedEdgeId]);

  const moveStyle = (id: string): React.CSSProperties | undefined => {
    const o = offsets[id];
    return o ? { transform: `translate(${o.x}px, ${o.y}px)` } : undefined;
  };
  const moveClass = (id: string): string =>
    offsets[id] ? (movingId === id ? ' is-moved is-moving' : ' is-moved') : '';

  // ── Dynamic SVG state ────────────────────────────────────────────────────
  const [edges,   setEdges]   = useState<EdgeLayout[]>([]);
  const [svgSize, setSvgSize] = useState({ w: 800, h: 600 });

  // ── Minimap state — node bounds + container size ─────────────────────────
  const [minimapNodes, setMinimapNodes] = useState<MinimapNode[]>([]);
  const [containerSize, setContainerSize] = useState({ w: 800, h: 600 });

  // ── Expanded AP client list state ─────────────────────────────────────────
  const [expandedApId, setExpandedApId] = useState<string | null>(null);

  // ── Context menu state ────────────────────────────────────────────────────
  const [contextMenu, setContextMenu] = useState<{
    nodeId: string;
    kind: 'gateway' | 'ap';
    x: number;
    y: number;
  } | null>(null);

// ── CPU history ring buffer (accumulates cpuLoad across polls) ──────────
  const CPU_HISTORY_MAX = 20;
  const cpuHistoryRef = useRef<number[]>([]);
  const lastCpuSampleTsRef = useRef<string | null>(null);

  useEffect(() => {
    if (data.gateway.cpuLoad == null) return;

  // Append once per backend snapshot to avoid duplicate samples on local UI re-renders.
    if (lastCpuSampleTsRef.current === data.timestamp) return;

    lastCpuSampleTsRef.current = data.timestamp;
    cpuHistoryRef.current = [
      ...cpuHistoryRef.current,
      data.gateway.cpuLoad,
    ].slice(-CPU_HISTORY_MAX);
  }, [data.timestamp, data.gateway.cpuLoad]);

  // ── Filter / search / hover / selection ─────────────────────────────────
  const [filter,      setFilter]      = useState<FilterType>('all');
  const [searchQuery, setSearchQuery] = useState('');
  const [groupBy,     setGroupBy]     = useState<GroupBy>('none');

  // ── AP exit animation tracking ────────────────────────────────────────────
  const [exitingApIds, setExitingApIds] = useState<Set<string>>(new Set());
  const prevHiddenRef = useRef<Set<string>>(new Set());
  const [hoveredNodeId, setHoveredNodeId] = useState<string | null>(null);
  const [selectedEntity, setSelectedEntity] = useState<SelectedEntity>(null);

  // ── Fit view ─────────────────────────────────────────────────────────────
  const fitView = useCallback(() => {
    const sc = scrollRef.current;
    const wrapper = sc?.querySelector('.topo-zoom-wrapper');
    if (!sc || !wrapper) return;
    // Rects relative to the wrapper, back at zoom 1; its own offset (scroll
    // position, current pan) drops out.
    const origin = wrapper.getBoundingClientRect();
    const z = zoomRef.current;
    const rects = [...nodeRefs.current.values()]
      .flatMap(el => (el ? [el.getBoundingClientRect()] : []))
      .filter(b => b.width > 0 && b.height > 0)
      .map(b => ({
        left: (b.left - origin.left) / z, right: (b.right - origin.left) / z,
        top: (b.top - origin.top) / z, bottom: (b.bottom - origin.top) / z,
      }));
    const fit = fitTransform(rects, sc.clientWidth, sc.clientHeight, 0.15);
    sc.scrollTo(0, 0);
    setZoom(fit ? fit.zoom : 1.0);
    setPan(fit ? { x: fit.x, y: fit.y } : { x: 0, y: 0 });
  }, []);

  // ── Minimap pan: click on minimap → center that logical point in viewport ─
  const onMinimapPan = useCallback((logicalX: number, logicalY: number) => {
    const sc = scrollRef.current;
    if (!sc) return;
    setPan({
      x: sc.clientWidth  / 2 - logicalX * zoomRef.current,
      y: sc.clientHeight / 2 - logicalY * zoomRef.current,
    });
  }, []);

  // ── Pan canvas to center a node in the viewport ───────────────────────────
  const panToNode = useCallback((nodeId: string) => {
    const el = nodeRefs.current.get(nodeId);
    const sc = scrollRef.current;
    if (!el || !sc) return;
    const er = el.getBoundingClientRect();
    const sr = sc.getBoundingClientRect();
    const nodeCX = er.left + er.width  / 2 - sr.left;
    const nodeCY = er.top  + er.height / 2 - sr.top;
    setPan(p => ({
      x: p.x + sr.width  / 2 - nodeCX,
      y: p.y + sr.height / 2 - nodeCY,
    }));
  }, []);

  // ── Double-click zoom: fly to node at 2×, or reset if already zoomed in ──
  const zoomToNode = useCallback((nodeId: string) => {
    const el = nodeRefs.current.get(nodeId);
    const sc = scrollRef.current;
    if (!el || !sc) return;

    const er = el.getBoundingClientRect();
    const sr = sc.getBoundingClientRect();
    // 2× at most, but never wider than the view (a phone card was 718 px at 2×)
    const TARGET = nodeZoomTarget(er.width / zoomRef.current, sr.width, MIN_ZOOM);
    if (TARGET > 1.05 && zoomRef.current >= TARGET - 0.05) {
      setZoomFlying(true);
      setZoom(1.0);
      setPan({ x: 0, y: 0 });
    } else {
      const logX = (er.left + er.width  / 2 - sr.left - panRef.current.x) / zoomRef.current;
      const logY = (er.top  + er.height / 2 - sr.top  - panRef.current.y) / zoomRef.current;
      setZoomFlying(true);
      setZoom(TARGET);
      setPan({ x: sr.width / 2 - logX * TARGET, y: sr.height / 2 - logY * TARGET });
    }
    if (zoomFlyTimerRef.current) clearTimeout(zoomFlyTimerRef.current);
    zoomFlyTimerRef.current = setTimeout(() => setZoomFlying(false), 400);
  }, []);

  // ── Wheel zoom (must be non-passive to call preventDefault) ─────────────
  useEffect(() => {
    return () => {
      if (zoomFlyTimerRef.current) {
        clearTimeout(zoomFlyTimerRef.current);
      }
    };
  }, []);

  useEffect(() => {
    const el = scrollRef.current;
    if (!el) return;
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      const rect      = el.getBoundingClientRect();
      const mouseX    = e.clientX - rect.left;
      const mouseY    = e.clientY - rect.top;
      const factor    = e.deltaY < 0 ? (1 + ZOOM_STEP) : (1 - ZOOM_STEP);
      const currZoom  = zoomRef.current;
      const currPan   = panRef.current;
      const newZoom   = Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, currZoom * factor));
      // Zoom toward cursor: keep logical point under cursor fixed
      const newPanX   = mouseX - (mouseX - currPan.x) / currZoom * newZoom;
      const newPanY   = mouseY - (mouseY - currPan.y) / currZoom * newZoom;
      setZoom(newZoom);
      setPan({ x: newPanX, y: newPanY });
    };
    el.addEventListener('wheel', onWheel, { passive: false });
    return () => el.removeEventListener('wheel', onWheel);
  }, []); // stable: uses refs internally

  // Keep a ref to data so recomputeEdges stays stable across data-only updates.
  // Edge positions depend on DOM layout (zoom, node count), not on data values.
  const dataRef = useRef(data);
  dataRef.current = data;

  // Stable node fingerprint — only changes when nodes are added/removed or an
  // AP moves to another parent (a switch line starts at another node then).
  const apIdKey = [
    ...data.accessPoints.map(a => `${a.id}>${a.uplinkTo}`),
    ...(data.switchNodes ?? []).map(s => `${s.id}${s.uplink ? '^' : ''}`),
  ].join(',');
  // Cables end at drawn jacks: re-measure when a card moves or its ports change.
  const offKey = offsetsKey(offsets);
  const portLayoutKey = [data.gateway, ...data.accessPoints]
    .map(r => `${r.id}:${(r.portStats ?? []).map(p => p.name).join('/')}`)
    .join(',');

  // ── Recompute edge paths from DOM bounding boxes ─────────────────────────
  const recomputeEdges = useCallback(() => {
    const wrapperEl = wrapperRef.current;
    if (!wrapperEl) return;
    const d  = dataRef.current;
    const wr = wrapperEl.getBoundingClientRect();
    const z  = zoomRef.current;

    const bounds = new Map<string, NodeBounds>();
    nodeRefs.current.forEach((el, id) => {
      if (!el) return;
      const r = el.getBoundingClientRect();
      bounds.set(id, {
        cx: (r.left - wr.left) / z + (r.width  / z) / 2,
        cy: (r.top  - wr.top)  / z + (r.height / z) / 2,
        w:   r.width  / z,
        h:   r.height / z,
      });
    });

    // Drawn jacks (router cards, switch face): logical x of each port
    const ports = new Map<string, number>();
    nodeRefs.current.forEach((el, id) => {
      if (!el) return;
      el.querySelectorAll('[data-port-anchor]').forEach(a => {
        const key = a.getAttribute('data-port-anchor');
        if (!key) return;
        const r = a.getBoundingClientRect();
        if (r.width === 0 && r.height === 0) return;
        ports.set(portAnchorKey(id, key), (r.left - wr.left) / z + (r.width / z) / 2);
      });
    });

    setSvgSize({ w: wrapperEl.offsetWidth, h: wrapperEl.offsetHeight });
    setEdges(computeEdgesFromBounds(d, bounds, ports));

    const mmNodes: MinimapNode[] = [];
    const ib = bounds.get('internet');
    if (ib) mmNodes.push({ id: 'internet', cx: ib.cx, cy: ib.cy, status: 'online', kind: 'internet' });
    const gb = bounds.get(d.gateway.id);
    if (gb) mmNodes.push({ id: d.gateway.id, cx: gb.cx, cy: gb.cy, status: d.gateway.status, kind: 'gateway' });
    (d.switchNodes ?? []).forEach(sw => {
      const b = bounds.get(sw.id);
      if (b) mmNodes.push({ id: sw.id, cx: b.cx, cy: b.cy, status: sw.reachable === false ? 'offline' : 'online', kind: 'switch' });
    });
    d.accessPoints.forEach(ap => {
      const b = bounds.get(ap.id);
      if (b) mmNodes.push({ id: ap.id, cx: b.cx, cy: b.cy, status: ap.status, kind: 'ap' });
    });
    setMinimapNodes(mmNodes);

    const sc = scrollRef.current;
    if (sc) setContainerSize({ w: sc.clientWidth, h: sc.clientHeight });
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [zoom, apIdKey, offKey, portLayoutKey]); // data-only updates do NOT rebuild this fn

  // Run after every render where deps changed (before paint = no flash)
  useLayoutEffect(() => {
    recomputeEdges();
  }, [recomputeEdges]);

  // Also recompute on container resize (e.g. panel open/close, window resize)
  // one observer per card set: offsets change every frame while moving, the
  // layout effect above already covers that, so the observer calls the latest fn
  const recomputeRef = useRef(recomputeEdges);
  recomputeRef.current = recomputeEdges;
  useEffect(() => {
    const ro = new ResizeObserver(() => recomputeRef.current());
    if (wrapperRef.current) ro.observe(wrapperRef.current);
    if (scrollRef.current)  ro.observe(scrollRef.current);
    // a card that grows or shrinks (VLAN row wraps, client list) moves its jacks
    nodeRefs.current.forEach(el => { if (el) ro.observe(el); });
    return () => ro.disconnect();
  }, [apIdKey, portLayoutKey]);

  // ── Hover context ────────────────────────────────────────────────────────
  // A tapped cable wins over hover: it and its two ends stay lit, the rest steps back.
  const pinnedEdge = pinnedEdgeId ? edges.find(e => e.id === pinnedEdgeId) ?? null : null;
  const hoverCtx = pinnedEdge
    ? {
        highlightedEdges: new Set([pinnedEdge.id]),
        dimmedNodes: new Set(
          ['internet', data.gateway.id, ...(data.switchNodes ?? []).map(s => s.id), ...data.accessPoints.map(a => a.id)]
            .filter(id => id !== pinnedEdge.sourceId && id !== pinnedEdge.targetId),
        ),
      }
    : computeHoverContext(movingId ? null : hoveredNodeId, data, edges);
  const focusActive = pinnedEdge !== null || (hoveredNodeId !== null && !movingId);
  const dimmedEdges = new Set(
    edges
      .filter(e => !hoverCtx.highlightedEdges.has(e.id) && focusActive)
      .map(e => e.id),
  );
  // Jacks at the ends of highlighted cables light up on their cards
  const litPorts = new Map<string, Set<string>>();
  const lightPort = (node: string, port?: string) => {
    if (!port) return;
    const set = litPorts.get(node) ?? new Set<string>();
    set.add(port);
    litPorts.set(node, set);
  };
  for (const e of edges) {
    if (!hoverCtx.highlightedEdges.has(e.id)) continue;
    lightPort(e.sourceId, e.sourceAnchor);
    lightPort(e.targetId, e.targetAnchor);
  }

  // ── Pointer drag to pan ──────────────────────────────────────────────────
  const onPointerDown = useCallback((e: React.PointerEvent<HTMLDivElement>) => {
    if (e.button !== 0) return;
    // Don't start pan when clicking on interactive elements
    if ((e.target as HTMLElement).closest('.node-card, .edge-hit, .client-strip, .status-bar, .topo-sidebar, .minimap, button, input')) return;
    lastPos.current = { x: e.clientX, y: e.clientY };
    setDragging(true);
    e.currentTarget.setPointerCapture(e.pointerId);
  }, []);

  const onPointerMove = useCallback((e: React.PointerEvent<HTMLDivElement>) => {
    if (!lastPos.current) return;
    const z  = zoomRef.current;
    const dx = (e.clientX - lastPos.current.x) / z;
    const dy = (e.clientY - lastPos.current.y) / z;
    lastPos.current = { x: e.clientX, y: e.clientY };
    setPan(p => ({ x: p.x + dx, y: p.y + dy }));
  }, []);

  const onPointerUp = useCallback(() => {
    setDragging(false);
    lastPos.current = null;
  }, []);

  // ── Filter / client helpers ──────────────────────────────────────────────
  const clientsForAP = useCallback(
    (apId: string): Client[] => {
      let clients = data.clients.filter(c => c.apId === apId);
      if (filter === 'aps')      return [];
      if (filter === 'warnings') clients = clients.filter(c => c.status !== 'online');
      if (searchQuery) {
        clients = clients.filter(
          c =>
            c.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
            c.hostname.toLowerCase().includes(searchQuery.toLowerCase()) ||
            c.ip.includes(searchQuery),
        );
      }
      return clients;
    },
    [data.clients, filter, searchQuery],
  );

  // A running search dims every card it does not find anything on.
  const outOfSearch = (node: { id: string; name: string; ip?: string }): boolean =>
    !cardMatchesSearch(searchQuery, [node.name, node.ip], searchQuery.trim() ? clientsForAP(node.id).length : 0);

  const gwClients = data.clients.filter(c => c.apId === data.gateway.id);
  const routerName = (id: string): string =>
    id === data.gateway.id ? data.gateway.name : data.accessPoints.find(a => a.id === id)?.name ?? id;

  // ── Detect newly-hidden APs → play exit animation before removing ─────────
  useEffect(() => {
    const currentlyHidden = new Set(
      data.accessPoints
        .filter(ap => apHiddenByFilter(filter, ap, clientsForAP(ap.id).length))
        .map(ap => ap.id),
    );
    const newlyHidden = new Set<string>();
    for (const id of currentlyHidden) {
      if (!prevHiddenRef.current.has(id)) newlyHidden.add(id);
    }
    prevHiddenRef.current = currentlyHidden;
    if (newlyHidden.size === 0) return;

    setExitingApIds(prev => new Set([...prev, ...newlyHidden]));
    const t = setTimeout(() => {
      setExitingApIds(prev => {
        const next = new Set(prev);
        newlyHidden.forEach(id => next.delete(id));
        return next;
      });
    }, 240);
    return () => clearTimeout(t);
  }, [filter, searchQuery, data.accessPoints, clientsForAP]);

  const selectGateway = () => setSelectedEntity({ type: 'gateway', data: data.gateway });
  const selectAP = (ap: AccessPoint) =>
    setSelectedEntity({ type: 'ap', data: ap, clients: clientsForAP(ap.id) });
  const selectClient = (client: Client) => {
    const ap = data.accessPoints.find(a => a.id === client.apId);
    setSelectedEntity({ type: 'client', data: client, apName: ap?.name ?? client.apId });
  };
  const selectGatewayPort = (port: PortStat) =>
    setSelectedEntity({ type: 'port', data: port, routerName: data.gateway.name });
  const selectAPPort = (ap: AccessPoint) => (port: PortStat) =>
    setSelectedEntity({ type: 'port', data: port, routerName: ap.name });

  const totalNodes  = data.accessPoints.length + 1; // +1 for gateway
  const onlineNodes = [data.gateway, ...data.accessPoints].filter(n => n.status === 'online').length;
  // The open client or port as the newest snapshot has it, e.g. right after a device got a name.
  const shownEntity = useMemo<SelectedEntity>(() => {
    if (selectedEntity?.type === 'client') {
      return { ...selectedEntity, data: data.clients.find(c => c.id === selectedEntity.data.id) ?? selectedEntity.data };
    }
    if (selectedEntity?.type === 'port') {
      const router = [data.gateway, ...data.accessPoints].find(r => r.name === selectedEntity.routerName);
      return { ...selectedEntity, data: router?.portStats?.find(p => p.name === selectedEntity.data.name) ?? selectedEntity.data };
    }
    return selectedEntity;
  }, [selectedEntity, data]);
  // Same count as the "Alarme" tab and the footer.
  const { total: problemCount, criticalCount } = useProblems(data);
  const clientNames = useMemo(
    () => new Map(data.clients.map(c => [c.mac.toUpperCase(), c.name])),
    [data.clients],
  );
  // Open critical + warning root incidents of all routers (snapshot badges, P7).
  const diagnoseCount = [data.gateway, ...data.accessPoints].reduce(
    (n, r) => n + (r.incidents ? r.incidents.critical + r.incidents.warning : 0),
    0,
  );

  // Highlight a client in the topology graph (called from TrafficView Top Talker)
  const highlightClient = useCallback((clientId: string) => {
    const client = data.clients.find(c => c.id === clientId);
    if (!client) return;
    const ap = data.accessPoints.find(a => a.id === client.apId);
    setSelectedEntity({ type: 'client', data: client, apName: ap?.name ?? client.apId });
    setActiveTab('topology');
  }, [data]);

  // ── Ref setter helper ────────────────────────────────────────────────────
  const setNodeRef = (id: string) => (el: HTMLDivElement | null) => {
    if (el) {
      nodeRefs.current.set(id, el);
    } else {
      nodeRefs.current.delete(id);
    }
  };

  /** "Zeitreise" of one router; no entry without the tab or its Core id. */
  const timeMachineItems = useCallback((entryId: string | undefined): ContextMenuEntry[] => {
    const routerId = routerIdOfEntry(entryId);
    if (routerId === null || !isEnterpriseTabAvailable('timemachine')) return [];
    return [{
      icon: '🕘',
      label: 'Zeitreise',
      onClick: () => {
        openEnterpriseTab({ tab: 'timemachine', objectType: null, objectId: null, versionId: null, routerId });
        setActiveTab('enterprise');
      },
    }];
  }, []);

  // ── Context menu item builders ────────────────────────────────────────────
  const buildGatewayMenuItems = useCallback((): ContextMenuEntry[] => [
    { icon: '🔍', label: 'Details', onClick: () => selectGateway() },
    { icon: '◎', label: 'Fokus', onClick: () => { selectGateway(); panToNode(data.gateway.id); } },
    { separator: true },
    { icon: '⚠', label: 'Alarme', onClick: () => setActiveTab('alerts') },
    { icon: '▦', label: 'VLANs ein/aus', onClick: () => setVlanMode(m => !m) },
    ...timeMachineItems(data.gateway.entryId),
  ], [data.gateway.id, data.gateway.entryId, panToNode, timeMachineItems]);

  const buildAPMenuItems = useCallback((ap: AccessPoint): ContextMenuEntry[] => [
    { icon: '🔍', label: 'Details', onClick: () => selectAP(ap) },
    { icon: '◎', label: 'Fokus', onClick: () => { selectAP(ap); panToNode(ap.id); } },
    { separator: true },
    { icon: '👥', label: 'Clients', onClick: () => setActiveTab('clients') },
    { icon: '⚠', label: 'Alarme', onClick: () => setActiveTab('alerts') },
    ...timeMachineItems(ap.entryId),
  ], [panToNode, timeMachineItems]);

  const contextMenuItems = useCallback((): ContextMenuEntry[] => {
    if (!contextMenu) return [];
    if (contextMenu.kind === 'gateway') return buildGatewayMenuItems();
    const ap = data.accessPoints.find(a => a.id === contextMenu.nodeId);
    return ap ? buildAPMenuItems(ap) : [];
  }, [contextMenu, buildGatewayMenuItems, buildAPMenuItems, data.accessPoints]);

  // ── Render ───────────────────────────────────────────────────────────────
  // ── Focus mode class — applied when any node is hovered ─────────────────
  const hasActiveFocus = focusActive;

  const appClass = [
    'topo-app',
    trafficMode ? 'traffic-mode'  : '',
    vlanMode    ? 'vlan-mode'     : '',
    healthMode  ? 'health-mode'   : '',
    motionOff   ? 'owl-no-motion' : '',
    movingId    ? 'is-moving-node' : '',
    `inet-${internetState(data.gateway.pingMs)}`,  // colours the Internet edge
  ].filter(Boolean).join(' ');

  return (
    <div ref={root} className={appClass}>
      {/* ── Left sidebar ─────────────────────────────────────── */}
      <Sidebar
        open={sidebarOpen}
        activeTab={activeTab}
        warningCount={problemCount}
        diagnoseCount={diagnoseCount}
        showDiagnose={intel !== undefined}
        showEnterprise={showEnterprise}
        onToggle={() => setSidebarOpen(o => !o)}
        onTabChange={setActiveTab}
      />

      {/* ── Main column ─────────────────────────────────────── */}
      <div className="topo-main">
        <StatusBar
          filter={filter}
          searchQuery={searchQuery}
          totalNodes={totalNodes}
          onlineNodes={onlineNodes}
          totalClients={data.clients.filter(c => !c.stale).length}
          lastSeenClients={data.clients.filter(c => c.stale).length}
          warningCount={problemCount}
          criticalCount={criticalCount}
          pingMs={data.gateway.pingMs}
          trafficMode={trafficMode}
          heatmapMode={heatmapMode}
          ghostMode={ghostMode}
          vlanMode={vlanMode}
          healthMode={healthMode}
          groupBy={groupBy}
          topologyControls={activeTab === 'topology'}
          onFilterChange={setFilter}
          onSearchChange={setSearchQuery}
          onFitView={fitView}
          onToggleTraffic={() => setTrafficMode(m => !m)}
          onToggleHeatmap={() => setHeatmapMode(m => !m)}
          onToggleGhost={() => setGhostMode(m => !m)}
          onToggleVlan={() => setVlanMode(m => !m)}
          onToggleHealth={() => setHealthMode(m => !m)}
          onGroupByChange={setGroupBy}
          layoutMoved={ownLayout}
          onResetLayout={resetLayout}
          onShareLayout={canShare && ownLayout ? () => shareLayout(offsets) : undefined}
          onClearSharedLayout={canShare && !ownLayout && hasOffsets(shared ?? {}) ? () => shareLayout({}) : undefined}
          layoutError={layoutError}
          motionOff={motionOff}
          onToggleMotion={toggleMotion}
          onViewChange={onViewChange}
        />

        {/* Heatmap legend: hangs from a zero-height anchor right below the
            status bar, so it never covers the bar when that wraps to
            several lines (was position: fixed at top: 52px). */}
        <div className="heatmap-legend-anchor">
          {heatmapMode && activeTab === 'topology' && (
            <div className="heatmap-legend">
              <div className="heatmap-legend__title"><TermLabel text="WLAN Signal" /></div>
              <div className="heatmap-legend__rows">
                <div className="heatmap-legend__row" data-heatmap="excellent">
                  <span className="heatmap-legend__swatch" />
                  <span className="heatmap-legend__label">Ausgezeichnet</span>
                  <span className="heatmap-legend__dbm">≥ −65 dBm</span>
                </div>
                <div className="heatmap-legend__row" data-heatmap="good">
                  <span className="heatmap-legend__swatch" />
                  <span className="heatmap-legend__label">Gut</span>
                  <span className="heatmap-legend__dbm">≥ −75 dBm</span>
                </div>
                <div className="heatmap-legend__row" data-heatmap="fair">
                  <span className="heatmap-legend__swatch" />
                  <span className="heatmap-legend__label">Schwach</span>
                  <span className="heatmap-legend__dbm">≥ −80 dBm</span>
                </div>
                <div className="heatmap-legend__row" data-heatmap="poor">
                  <span className="heatmap-legend__swatch" />
                  <span className="heatmap-legend__label">Kritisch</span>
                  <span className="heatmap-legend__dbm">&lt; −80 dBm</span>
                </div>
              </div>
              <div className="heatmap-legend__hint">Ø-Signal der verbundenen Clients</div>
            </div>
          )}
        </div>

        {/* ── Non-topology views ───────────────────────────────── */}
        {activeTab === 'devices' && (
          <DevicesView
            data={data}
            onSelectGateway={selectGateway}
            onSelectAP={ap => setSelectedEntity({ type: 'ap', data: ap, clients: data.clients.filter(c => c.apId === ap.id) })}
          />
        )}
        {activeTab === 'wiring' && (
          <WiringView
            data={data}
            onSelectAP={ap => setSelectedEntity({ type: 'ap', data: ap, clients: data.clients.filter(c => c.apId === ap.id) })}
          />
        )}
        {activeTab === 'clients' && (
          <ClientsView data={data} onSelectClient={selectClient}>
            {pause && <PauseCard api={pause} refreshKey={data.timestamp} />}
          </ClientsView>
        )}
        {activeTab === 'traffic' && (
          <TrafficView data={data} onHighlightClient={highlightClient} />
        )}
        {activeTab === 'alerts' && (
          <AlertsView
            data={data}
            onSelectGateway={selectGateway}
            onSelectAP={ap => setSelectedEntity({ type: 'ap', data: ap, clients: data.clients.filter(c => c.apId === ap.id) })}
            onSelectClient={selectClient}
          >
            {internetLog && <InternetLogCard load={internetLog} refreshKey={data.timestamp} expert />}
          </AlertsView>
        )}
        {activeTab === 'diagnose' && (
          <DiagnoseView
            api={intel}
            initialTab={section}
            refreshKey={data.timestamp}
            routerFilter={diagnoseRouter}
            onRouterFilterChange={setDiagnoseRouter}
            onBack={() => setActiveTab('topology')}
            clientNames={clientNames}
          />
        )}
        {activeTab === 'enterprise' && <EnterpriseView />}
        {activeTab === 'settings' && <SettingsView onViewChange={onViewChange} />}
        {activeTab === 'compare' && <CompareView data={data} />}

        {/* ── Topology zoom/pan canvas ─────────────────────────── */}
        <div
          ref={scrollRef}
          className={`topo-scroll${hasActiveFocus ? ' has-focus' : ''}${activeTab !== 'topology' ? ' topo-scroll--hidden' : ''}`}
          onPointerDown={onPointerDown}
          onPointerMove={onPointerMove}
          onPointerUp={onPointerUp}
          onPointerCancel={onPointerUp}
          onClick={e => {
            if (pinnedEdgeId) setPinnedEdgeId(null);
            if (e.currentTarget === e.target) setSelectedEntity(null);
          }}
        >
          {/* Zoom wrapper — transform applied here */}
          <div
            ref={wrapperRef}
            className={`topo-zoom-wrapper${dragging ? ' dragging' : ''}${zoomFlying ? ' zoom-flying' : ''}`}
            style={{ transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoom})` }}
          >
            {/* SVG connections layer — absolute overlay, behind flex nodes */}
            <svg
              className="connections-svg"
              viewBox={`0 0 ${svgSize.w} ${svgSize.h}`}
              aria-hidden="true"
            >
              <ConnectionLayer
                edges={edges}
                highlightedEdges={hoverCtx.highlightedEdges}
                dimmedEdges={dimmedEdges}
                onEdgeHover={!dragging && !movingId ? onEdgeHover : undefined}
                onEdgeClick={!dragging && !movingId ? onEdgeClick : undefined}
                vlanMode={vlanMode}
              />
            </svg>

            {/* ── Flexbox layout tree ── */}
            <div className="topo-layout">

              {/* Row 1: Internet */}
              <div className="topo-row topo-row--internet">
                <div ref={setNodeRef('internet')} style={{ width: 'fit-content' }}>
                  <InternetNode pingMs={data.gateway.pingMs} />
                </div>
              </div>

              {/* Row 2: Gateway (+ optional gateway client strip below) */}
              <div className="topo-row topo-row--gateway">
                <div className={`topo-col-gateway${moveClass(data.gateway.id)}`} style={moveStyle(data.gateway.id)}>
                  <div ref={setNodeRef(data.gateway.id)} style={{ width: 'fit-content' }}>
                    <GatewayNode
                      gateway={{ ...data.gateway, cpuHistory: cpuHistoryRef.current }}
                      selected={selectedEntity?.type === 'gateway'}
                      dimmed={hoverCtx.dimmedNodes.has(data.gateway.id) || outOfSearch(data.gateway)}
                      onSelect={selectGateway}
                      onHover={setHoveredNodeId}
                      onContextMenu={(x, y) => setContextMenu({ nodeId: data.gateway.id, kind: 'gateway', x, y })}
                      onDoubleClick={() => zoomToNode(data.gateway.id)}
                      clientCount={gwClients.length}
                      vlanMode={vlanMode}
                      healthMode={healthMode}
                      onSelectPort={selectGatewayPort}
                      onOpenDiagnose={intel ? () => openDiagnose(data.gateway.entryId) : undefined}
                      onOpenSecurity={openSecurity}
                      highlightedPorts={litPorts.get(data.gateway.id)}
                      onTopology={() => zoomToNode(data.gateway.id)}
                      onDragStart={startNodeDrag(data.gateway.id)}
                      onDragKey={nudgeNode(data.gateway.id)}
                    />
                  </div>
                  {clientsForAP(data.gateway.id).length > 0 && (
                    <ClientStrip
                      clients={clientsForAP(data.gateway.id)}
                      dimmed={hoverCtx.dimmedNodes.has(data.gateway.id) || outOfSearch(data.gateway)}
                      onSelectClient={selectClient}
                      vlanMode={vlanMode}
                      searchHits={searchQuery.trim() !== ''}
                    />
                  )}
                </div>
              </div>

              {/* Row 2.5: switches (managed over SNMP, or inferred) */}
              {data.switchNodes && data.switchNodes.length > 0 && (
                <div className="topo-row topo-row--switches">
                  {data.switchNodes.map(sw => (
                    <div key={sw.id} className="topo-col-switch">
                      <div ref={setNodeRef(sw.id)} className="topo-switch-anchor">
                        <SwitchNodeCard
                          sw={sw}
                          gatewayId={data.gateway.id}
                          accessPoints={data.accessPoints}
                          routerName={routerName}
                          dimmed={hoverCtx.dimmedNodes.has(sw.id) || outOfSearch({ id: sw.id, name: sw.label, ip: sw.host })}
                          onHover={setHoveredNodeId}
                          onDoubleClick={() => zoomToNode(sw.id)}
                        />
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {/* Row 3: Access Points — flat or grouped */}
              {(() => {
                const renderAPCol = (ap: AccessPoint) => {
                  const apClients = clientsForAP(ap.id);
                  const isHidden = apHiddenByFilter(filter, ap, apClients.length);
                  const isExiting = exitingApIds.has(ap.id);
                  if (isHidden && !isExiting) return null;
                  return (
                    <div key={ap.id} className={`topo-col-ap${isExiting ? ' ap-exiting' : ''}${moveClass(ap.id)}`} style={moveStyle(ap.id)}>
                      <div ref={setNodeRef(ap.id)} style={{ width: 'fit-content' }}>
                        <APNode
                          ap={ap}
                          clients={apClients}
                          selected={selectedEntity?.type === 'ap' && selectedEntity.data.id === ap.id}
                          dimmed={hoverCtx.dimmedNodes.has(ap.id) || outOfSearch(ap)}
                          expanded={expandedApId === ap.id}
                          onSelect={() => selectAP(ap)}
                          onHover={setHoveredNodeId}
                          onContextMenu={(x, y) => setContextMenu({ nodeId: ap.id, kind: 'ap', x, y })}
                          onDoubleClick={() => zoomToNode(ap.id)}
                          onToggleExpand={() => setExpandedApId(id => id === ap.id ? null : ap.id)}
                          heatmap={heatmapMode}
                          vlanMode={vlanMode}
                          healthMode={healthMode}
                          onSelectPort={selectAPPort(ap)}
                          onOpenDiagnose={intel ? () => openDiagnose(ap.entryId) : undefined}
                          onOpenSecurity={openSecurity}
                          highlightedPorts={litPorts.get(ap.id)}
                          onTopology={() => zoomToNode(ap.id)}
                          onDragStart={startNodeDrag(ap.id)}
                          onDragKey={nudgeNode(ap.id)}
                        />
                      </div>
                      {expandedApId === ap.id ? (
                        <APClientList clients={apClients} onSelectClient={selectClient} />
                      ) : (
                        <ClientStrip
                          clients={apClients}
                          dimmed={hoverCtx.dimmedNodes.has(ap.id) || outOfSearch(ap)}
                          onSelectClient={selectClient}
                          vlanMode={vlanMode}
                          searchHits={searchQuery.trim() !== ''}
                        />
                      )}
                    </div>
                  );
                };

                const ghostCols = ghosts.aps.map(gAP => (
                  <div key={`ghost-${gAP.id}`} className="topo-col-ap ghost-node">
                    <div className="ap-card node-card ghost-ap">
                      <div className="ap-card__header">
                        <div className="ghost-ap__icon">👻</div>
                        <div style={{ flex: 1, minWidth: 0 }}>
                          <div className="ap-card__name">{gAP.name}</div>
                          <div className="ap-card__ip">{gAP.ip}</div>
                        </div>
                      </div>
                      <div className="ghost-ap__lastseen">
                        Zuletzt gesehen: {formatLastSeen(gAP.lastSeenMs)}
                      </div>
                    </div>
                  </div>
                ));

                const groups = groupAPs(data.accessPoints, groupBy);
                return groupBy === 'none' ? (
                  <div className="topo-row topo-row--aps">
                    {groups[0].items.map(renderAPCol)}
                    {ghostCols}
                  </div>
                ) : (
                  <div className="topo-groups">
                    {groups.map(g => (
                      <div key={g.label} className="ap-group">
                        <div className="ap-group__label">{g.label}</div>
                        <div className="ap-group__row">
                          {g.items.map(renderAPCol)}
                        </div>
                      </div>
                    ))}
                    {ghostCols.length > 0 && (
                      <div className="ap-group">
                        <div className="ap-group__label">Verschwunden</div>
                        <div className="ap-group__row">{ghostCols}</div>
                      </div>
                    )}
                  </div>
                );
              })()}

            </div>{/* end .topo-layout */}
          </div>{/* end .topo-zoom-wrapper */}

          {/* Minimap — bottom-right overview, only in topology tab */}
          {activeTab === 'topology' && minimapNodes.length > 0 && (
            <Minimap
              nodes={minimapNodes}
              canvasW={svgSize.w}
              canvasH={svgSize.h}
              pan={pan}
              zoom={zoom}
              containerW={containerSize.w}
              containerH={containerSize.h}
              onPanTo={onMinimapPan}
            />
          )}
        </div>{/* end .topo-scroll */}

        {/* Footer — in the flex flow below the canvas, never position:fixed
            (fixed is relative to the browser window and covered HA's sidebar) */}
        <GlobalFooter data={data} onHighlightClient={highlightClient} />

        {/* Detail panel (slides in from right / up from bottom on mobile) */}
        <DetailPanel
          entity={shownEntity}
          onClose={() => setSelectedEntity(null)}
          accessPoints={data.accessPoints}
          actions={{
            onFocusNode:   (id) => { zoomToNode(id); },
            onShowClients: ()   => { setActiveTab('clients'); },
            onShowAlerts:  ()   => { setActiveTab('alerts'); },
            onToggleVlan:  ()   => { setVlanMode(m => !m); },
          } satisfies DetailPanelActions}
        />
      </div>{/* end .topo-main */}

      {/* Edge hover tooltip — fixed overlay, outside zoom transform */}
      {hoveredEdge && !dragging && (
        <EdgeTooltip
          edgeId={hoveredEdge.edgeId}
          x={hoveredEdge.x}
          y={hoveredEdge.y}
          edges={edges}
          data={data}
        />
      )}

      {/* VLAN Overlay — floating legend panel when vlanMode is active */}
      {vlanMode && activeTab === 'topology' && (() => {
        const vlans = data.gateway.vlans ?? [];
        return (
          <div className="vlan-overlay">
            <div className="vlan-overlay__title">VLANs ({vlans.length})</div>
            {vlans.length === 0 ? (
              <div className="vlan-overlay__empty">Keine VLANs erkannt</div>
            ) : (
              <div className="vlan-overlay__list">
                {vlans.map(v => (
                  <div key={v.id} className="vlan-overlay__row" data-vlan={v.id}>
                    <span className={`vlan-overlay__dot${v.status === 'up' ? ' up' : v.status === 'down' ? ' down' : ''}`} />
                    <span className="vlan-overlay__id">VLAN {v.id}</span>
                    <span className="vlan-overlay__iface">{v.interface}</span>
                    <span className={`vlan-overlay__status${v.status === 'up' ? ' up' : v.status === 'down' ? ' down' : ''}`}>{v.status}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        );
      })()}

      {/* Node hover tooltip — appears beside the hovered gateway / AP card */}
      {hoveredNodeId && !dragging && (() => {
        const el = nodeRefs.current.get(hoveredNodeId);
        if (!el) return null;
        const rect = el.getBoundingClientRect();
        return (
          <NodeTooltip nodeId={hoveredNodeId} data={data} anchorRect={rect} />
        );
      })()}

      {/* Right-click context menu */}
      {contextMenu && (
        <ContextMenu
          x={contextMenu.x}
          y={contextMenu.y}
          items={contextMenuItems()}
          onClose={() => setContextMenu(null)}
        />
      )}
    </div>
  );
}
