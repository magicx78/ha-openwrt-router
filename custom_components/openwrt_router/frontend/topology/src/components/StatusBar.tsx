import React from 'react';
import { FilterType } from '../types';
import { GroupBy } from '../TopologyView';
import { IconSearch, IconFitView, IconTraffic, IconVlan } from './Icons';
import { countLabel } from '../utils/format';
import type { ViewMode } from '../simple/viewMode';
import { FilterFold } from './FilterFold';

// Simple heatmap icon (signal waves)
function IconHeatmap({ size = 15 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round">
      <circle cx="8" cy="10" r="2" />
      <path d="M5 8a4 4 0 0 1 6 0" />
      <path d="M3 6a7 7 0 0 1 10 0" />
    </svg>
  );
}

interface Props {
  filter: FilterType;
  searchQuery: string;
  totalNodes: number;
  onlineNodes: number;
  totalClients: number;
  /** Devices of routers that do not answer: last seen, not counted as connected. */
  lastSeenClients?: number;
  /** All open problems (critical ones included). */
  warningCount: number;
  /** The critical ones among them: only they turn the pill red. */
  criticalCount?: number;
  pingMs: number | null | undefined;
  trafficMode: boolean;
  heatmapMode: boolean;
  ghostMode: boolean;
  vlanMode: boolean;
  healthMode: boolean;
  groupBy: GroupBy;
  topologyControls?: boolean;
  onFilterChange: (f: FilterType) => void;
  onSearchChange: (q: string) => void;
  onFitView: () => void;
  onToggleTraffic: () => void;
  onToggleHeatmap: () => void;
  onToggleGhost: () => void;
  onToggleVlan: () => void;
  onToggleHealth: () => void;
  onGroupByChange: (g: GroupBy) => void;
  /** A router card was moved: offer "Anordnung zurücksetzen". */
  layoutMoved?: boolean;
  onResetLayout?: () => void;
  /** Administrators: save the shown arrangement for everyone / remove the saved one. */
  onShareLayout?: () => void;
  onClearSharedLayout?: () => void;
  layoutError?: boolean;
  /** Animations switched off by the owner (prefers-reduced-motion always wins). */
  motionOff?: boolean;
  onToggleMotion?: () => void;
  /** Switch to the view "Einfach"; absent = no switch shown. */
  onViewChange?: (view: ViewMode) => void;
}

// Motion icon (a dot with speed lines); struck through while motion is off
function IconMotion({ size = 15, off }: { size?: number; off?: boolean }) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round">
      <circle cx="10.5" cy="8" r="2.5" />
      <path d="M1.5 5.5h4M1 8h4.5M1.5 10.5h4" />
      {off && <path d="M2 14L14 2" />}
    </svg>
  );
}

const FILTERS: { key: FilterType; label: string }[] = [
  { key: 'all',      label: 'Alle' },
  { key: 'aps',      label: 'APs' },
  { key: 'clients',  label: 'Clients' },
  { key: 'warnings', label: 'Warnungen' },
];

export function StatusBar({
  filter,
  searchQuery,
  totalNodes,
  onlineNodes,
  totalClients,
  lastSeenClients,
  warningCount,
  criticalCount = 0,
  pingMs,
  trafficMode,
  heatmapMode,
  ghostMode,
  vlanMode,
  healthMode,
  groupBy,
  topologyControls = true,
  onFilterChange,
  onSearchChange,
  onFitView,
  onToggleTraffic,
  onToggleHeatmap,
  onToggleGhost,
  onToggleVlan,
  onToggleHealth,
  onGroupByChange,
  layoutMoved = false,
  onShareLayout,
  onClearSharedLayout,
  layoutError = false,
  onResetLayout,
  motionOff = false,
  onToggleMotion,
  onViewChange,
}: Props) {
  const allOnline = onlineNodes === totalNodes;
  const healthClass = warningCount === 0 ? 'health-ok' : criticalCount === 0 ? 'health-warn' : 'health-crit';
  const healthLabel = warningCount === 0 ? 'OK' : countLabel(warningCount, 'Problem', 'Probleme');

  return (
    <div className="status-bar">
      {/* ── Health banner ─────────────────────────────────────── */}
      <div className={`status-bar__health ${healthClass}`} title="Offene Probleme, gezählt wie im Tab „Alarme“">
        <span className="status-bar__health-dot" />
        <span>{healthLabel}</span>
      </div>

      <span className="status-bar__divider" />

      {/* ── Stats ──────────────────────────────────────────────── */}
      <div className="status-bar__stats">
        <span className="status-bar__stat">
          Nodes&nbsp;<strong className={allOnline ? '' : 'warn'}>{onlineNodes}/{totalNodes}</strong>
        </span>
        <span className="status-bar__stat">
          Clients&nbsp;<strong>{totalClients}</strong>
        </span>
        {!!lastSeenClients && (
          <span className="status-bar__stat" title="Ihr Router antwortet gerade nicht: alter Stand, nicht mitgezählt">
            Zuletzt gesehen&nbsp;<strong>{lastSeenClients}</strong>
          </span>
        )}
        {pingMs != null && pingMs > 0 && (
          <span className="status-bar__stat status-bar__stat--ping">
            Ping&nbsp;<strong>{pingMs}&nbsp;ms</strong>
          </span>
        )}
      </div>

      {/* ── Back to the view "Einfach" (every tab) ────────────────── */}
      {onViewChange && (
        <button
          type="button"
          className="status-bar__simple"
          title="Einfache Ansicht: das Wichtigste in Alltagssprache. Zurück geht es dort oben rechts mit „Experte“."
          aria-label="Einfache Ansicht"
          onClick={() => onViewChange('simple')}
        >
          Einfach
        </button>
      )}

      {topologyControls && (
        <>
          <span className="status-bar__divider" />

          {/* ── Search ───────────────────────────────────────────── */}
          <label className="status-bar__search">
            <IconSearch size={13} />
            <input
              type="text"
              aria-label="Gerät suchen"
              placeholder="Gerät suchen…"
              value={searchQuery}
              onChange={e => onSearchChange(e.target.value)}
            />
          </label>

          <FilterFold active={(filter !== 'all' ? 1 : 0) + [healthMode, heatmapMode, ghostMode, vlanMode, trafficMode, groupBy !== 'none'].filter(Boolean).length}>
          {/* ── Filters ──────────────────────────────────────────── */}
          <div className="status-bar__filters">
            {FILTERS.map(f => (
              <button
                key={f.key}
                className={`filter-btn ${filter === f.key ? 'active' : ''}`}
                aria-pressed={filter === f.key}
                onClick={() => onFilterChange(f.key)}
              >
                {f.label}
                {f.key === 'warnings' && warningCount > 0 && (
                  <span className="filter-btn__badge">{warningCount}</span>
                )}
              </button>
            ))}
          </div>

          <span className="status-bar__gap" />

          {/* ── Health mode toggle ───────────────────────────────── */}
          <button
            className={`status-bar__action${healthMode ? ' active' : ''}`}
            aria-pressed={healthMode}
            aria-label="Health-Modus"
            onClick={onToggleHealth}
            title={healthMode ? 'Health-Modus ausschalten' : 'Health-Modus einschalten'}
          >
            <span style={{ fontSize: 13, lineHeight: 1 }}>♥</span>
          </button>

          {/* ── Heatmap toggle ───────────────────────────────────── */}
          <button
            className={`status-bar__action${heatmapMode ? ' active' : ''}`}
            aria-pressed={heatmapMode}
            aria-label="WLAN-Heatmap"
            onClick={onToggleHeatmap}
            title={heatmapMode ? 'Heatmap ausschalten' : 'WLAN Heatmap einschalten'}
          >
            <IconHeatmap size={15} />
          </button>

          {/* ── Ghost toggle ─────────────────────────────────────── */}
          <button
            className={`status-bar__action${ghostMode ? ' active' : ''}`}
            aria-pressed={ghostMode}
            aria-label="Ghost-Modus (verschwundene Geräte)"
            onClick={onToggleGhost}
            title={ghostMode ? 'Ghost-Modus ausschalten' : 'Verschwundene Geräte anzeigen'}
          >
            <span style={{ fontSize: 13, lineHeight: 1 }}>👻</span>
          </button>

          {/* ── VLAN toggle ──────────────────────────────────────── */}
          <button
            className={`status-bar__action${vlanMode ? ' active' : ''}`}
            aria-pressed={vlanMode}
            aria-label="VLAN-Overlay"
            onClick={onToggleVlan}
            title={vlanMode ? 'VLAN-Overlay ausschalten' : 'VLAN-Overlay einschalten'}
          >
            <IconVlan size={15} />
          </button>

          {/* ── Traffic toggle ───────────────────────────────────── */}
          <button
            className={`status-bar__action${trafficMode ? ' active' : ''}`}
            aria-pressed={trafficMode}
            aria-label="Traffic-Overlay"
            onClick={onToggleTraffic}
            title={trafficMode ? 'Traffic-Overlay ausschalten' : 'Traffic-Overlay einschalten'}
          >
            <IconTraffic size={15} />
          </button>

          {/* ── Grouping selector ────────────────────────────────── */}
          <select
            className={`status-bar__select${groupBy !== 'none' ? ' active' : ''}`}
            value={groupBy}
            onChange={e => onGroupByChange(e.target.value as GroupBy)}
            title="APs gruppieren"
          >
            <option value="none">Gruppe: Aus</option>
            <option value="type">Nach Typ</option>
            <option value="vlan">Nach VLAN</option>
            <option value="status">Nach Status</option>
          </select>

          {/* ── Motion on/off (router LEDs, cable trails …) ───────── */}
          {onToggleMotion && (
            <button
              className={`status-bar__action${motionOff ? ' active' : ''}`}
              onClick={onToggleMotion}
              aria-pressed={motionOff}
              title={motionOff ? 'Bewegung einschalten' : 'Bewegung ausschalten'}
              aria-label={motionOff ? 'Bewegung einschalten' : 'Bewegung ausschalten'}
            >
              <IconMotion size={15} off={motionOff} />
            </button>
          )}

          {/* ── Reset moved router cards ─────────────────────────── */}
          {layoutMoved && onResetLayout && (
            <button
              className="status-bar__action status-bar__reset"
              onClick={onResetLayout}
              title="Verschobene Router wieder an ihren Platz stellen"
            >
              Anordnung zurücksetzen
            </button>
          )}
          {onShareLayout && (
            <button
              className="status-bar__action status-bar__reset"
              onClick={onShareLayout}
              title="Alle Browser ohne eigene Anordnung zeigen die Router dann so"
            >
              Für alle speichern
            </button>
          )}
          {onClearSharedLayout && (
            <button
              className="status-bar__action status-bar__reset"
              onClick={onClearSharedLayout}
              title="Die für alle gespeicherte Anordnung entfernen"
            >
              Anordnung für alle entfernen
            </button>
          )}
          {layoutError && <span className="status-bar__note" role="alert">Anordnung nicht gespeichert</span>}

          {/* ── Fit-view button ──────────────────────────────────── */}
          <button
            className="status-bar__action"
            onClick={onFitView}
            title="Ansicht anpassen"
            aria-label="Ansicht anpassen"
          >
            <IconFitView size={15} />
          </button>
          </FilterFold>
        </>
      )}

    </div>
  );
}
