/**
 * WiringView — port-to-port wiring schematic for the whole mesh.
 *
 * Shows every router-to-router connection as a row:
 *   Source : Port → Target : Port + Medium (Kabel/WLAN/Mesh) + VLAN tags + Status
 *
 * Built directly from the per-AP uplink fields already present in
 * `accessPoints[]` (gatewayPort, apPort, vlanTags, gatewayPortSpeed,
 * uplinkType, backhaulSignal). No extra backend call needed.
 */

import React, { useMemo } from 'react';
import type { TopologyData, AccessPoint } from '../types';
import { vlanColor } from '../utils/vlanColor';
import { conflictText, provenanceText, switchPortText, uplinkProvenanceText } from '../switch/switchModel';
import { TermLabel } from '../glossary/Glossary';

interface Props {
  data: TopologyData;
  onSelectAP: (ap: AccessPoint) => void;
}

interface WiringRow {
  key: string;
  ap?: AccessPoint;          // absent for a gateway → switch row
  fromName: string;
  fromPort: string;
  toName: string;
  toPort: string;
  medium: 'wired' | 'wifi' | 'mesh';
  vlans: number[];
  speedLabel: string;
  statusLabel: string;
  detail?: string;
  isUnconfigured?: boolean;  // target uses default OpenWrt hostname (likely fresh device)
  undirected?: boolean;      // measured link, direction unknown: no source/target
}

function formatSpeed(mbps: number | null | undefined): string {
  if (mbps == null) return '';
  if (mbps >= 2500) return '2.5G';
  if (mbps >= 1000) return '1G';
  if (mbps >= 100)  return '100M';
  if (mbps >= 10)   return '10M';
  return `${mbps}M`;
}

function shortPort(name: string | undefined | null): string {
  if (!name) return '—';
  if (/^wan/i.test(name)) return 'WAN';
  if (/^sta/i.test(name)) return 'STA';
  const m = name.match(/^lan(\d+)$/i);
  if (m) return `LAN${m[1]}`;
  return name.toUpperCase();
}

function mediumLabel(m: WiringRow['medium']): string {
  if (m === 'wired') return 'Kabel';
  if (m === 'wifi')  return 'WLAN';
  return 'Mesh?';
}

/** Default OpenWrt hostname → likely a freshly-flashed, unconfigured router. */
function isDefaultHostname(name: string): boolean {
  const n = (name || '').trim().toLowerCase();
  return n === 'openwrt' || n === 'lede';
}

export function WiringView({ data, onSelectAP }: Props) {
  const rows = useMemo<WiringRow[]>(() => {
    // Uplinks are not all rooted at the gateway: an AP cabled behind another AP
    // (a chain, which LLDP reports accurately) has that AP as its source. Resolve
    // the real upstream node instead of labelling every row with the gateway.
    const nameById = new Map<string, string>([[data.gateway.id, data.gateway.name]]);
    for (const peer of data.accessPoints) nameById.set(peer.id, peer.name);
    const switches = data.switchNodes ?? [];
    for (const sw of switches) nameById.set(sw.id, sw.label);
    const switchIds = new Set(switches.map(sw => sw.id));

    // Gateway → switch: one row per switch with a known connection, and one
    // per managed switch without ("Anschluss unbekannt"). "hinter" because the
    // gateway's tables prove "behind that port", not a direct cable.
    const switchRows: WiringRow[] = switches
      .filter(sw => sw.uplink || sw.managed)
      .map(sw => {
        const u = sw.uplink;
        const conflicts = (u?.conflict ?? []).map(conflictText);
        return {
          key: `switch-${sw.id}`,
          fromName: data.gateway.name,
          fromPort: u?.gatewayPort ? shortPort(u.gatewayPort) : '—',
          toName: sw.label,
          toPort: u ? switchPortText(u.switchPort) : '—',
          medium: 'wired' as const,
          vlans: [],
          speedLabel: '',
          statusLabel: u ? `${uplinkProvenanceText(u)}${conflicts.length ? ' ⚠' : ''}` : 'Anschluss unbekannt',
          detail: [
            u?.gatewayPort ? `${sw.label} hinter ${shortPort(u.gatewayPort)} (${uplinkProvenanceText(u)})` : `${sw.label}: Anschluss unbekannt`,
            ...conflicts,
          ].join('\n'),
        };
      });

    return [...switchRows, ...[...data.accessPoints]
      .map<WiringRow>((ap) => {
        // Behind a switch: the switch port and how the line is known.
        if (switchIds.has(ap.uplinkTo)) {
          const provenance = ap.uplinkProvenance ?? 'inferred';
          const conflicts = (ap.uplinkConflict ?? []).map(conflictText);
          return {
            key: ap.id,
            ap,
            fromName: nameById.get(ap.uplinkTo) ?? 'Switch',
            fromPort: switchPortText(ap.switchPort),
            toName: isDefaultHostname(ap.name) ? (ap.ip ? `${ap.ip} (unkonfiguriert)` : 'Unkonfiguriert') : ap.name,
            toPort: shortPort(ap.apPort),
            medium: 'wired' as const,
            vlans: ap.vlanTags ?? [],
            speedLabel: '',
            statusLabel: `${provenanceText(provenance, ap.uplinkConfirmed)}${conflicts.length ? ' ⚠' : ''}`,
            detail: [`Über ${nameById.get(ap.uplinkTo) ?? 'Switch'}, ${switchPortText(ap.switchPort)} (${provenanceText(provenance, ap.uplinkConfirmed)})`, ...conflicts].join('\n'),
            isUnconfigured: isDefaultHostname(ap.name),
          };
        }
        // Medium-Mapping (semantisch korrekt):
        //   uplinkType='wired'    (Backend lan_uplink)   → 'wired' "Kabel"
        //   uplinkType='repeater' (Backend wifi_uplink)  → 'wifi'  "WLAN" (verifiziert)
        //   uplinkType='mesh'     (Backend mesh_member)  → 'mesh'  "Mesh?" (unverifiziert)
        //   uplinkType='router_uplink' (Backend router_uplink/LLDP) → 'wired' (Ethernet, verifiziert)
        const medium: WiringRow['medium'] =
          ap.uplinkType === 'wired'         ? 'wired'
          : ap.uplinkType === 'router_uplink' ? 'wired'
          : ap.uplinkType === 'repeater'      ? 'wifi'
          : 'mesh';

        const speed = formatSpeed(ap.gatewayPortSpeed);
        const linkUp = ap.gatewayPortUp;
        // backhaulSignalKnown=true heißt der Wert kommt vom Backend (wifi_uplink edge),
        // nicht vom -60-Sentinel. mesh_member-Edges (Subnet-Fallback) haben kein Signal.
        // Mock-/altes Backend ohne Flag: behandle in plausibler RSSI-Range als echt.
        const hasRealSignal =
          ap.backhaulSignalKnown === true
          || (ap.backhaulSignalKnown === undefined
              && typeof ap.backhaulSignal === 'number'
              && ap.backhaulSignal < 0
              && ap.backhaulSignal !== -60);

        const statusLabel =
          medium === 'wired'
            ? (speed ? `${speed} ${linkUp === false ? '✗' : '✓'}` : (linkUp === false ? 'down' : 'up'))
          : medium === 'wifi'
            ? (hasRealSignal ? `${ap.backhaulSignal} dBm` : 'verbunden')
          : (ap.ip ? `vermutet · ${ap.ip}` : 'vermutet');

        const targetIsDefault = isDefaultHostname(ap.name);
        const displayName = targetIsDefault
          ? (ap.ip ? `${ap.ip} (unkonfiguriert)` : 'Unkonfiguriert')
          : ap.name;

        // Port-Anzeige:
        //  - wired (Backend lan_uplink): apPort='wan' → "WAN"
        //  - wifi  (Backend wifi_uplink, repeater_override): apPort=null  → "STA"
        //  - mesh  (Backend mesh_member, subnet_fallback):   apPort=null  → "—" (kein STA-Beweis)
        const toPortName =
          ap.apPort
          ?? (medium === 'wifi' ? 'sta' : null);

        return {
          key: ap.id,
          ap,
          fromName: nameById.get(ap.uplinkTo) ?? data.gateway.name,
          fromPort: shortPort(ap.gatewayPort),
          toName: displayName,
          toPort: shortPort(toPortName),
          medium,
          vlans: ap.vlanTags ?? [],
          speedLabel: speed,
          statusLabel,
          detail: medium === 'mesh'
            ? `Unverifiziert: nur über Subnet erkannt${ap.ip ? ` (${ap.ip})` : ''}`
            : medium === 'wifi' && hasRealSignal
              ? `WLAN-Backhaul · ${ap.backhaulSignal} dBm`
              : undefined,
          isUnconfigured: targetIsDefault,
        };
      })
      .concat((data.unknownDirectionLinks ?? []).map((l): WiringRow => ({
        key: `undirected-${l.id}`,
        fromName: nameById.get(l.a) ?? l.a,
        fromPort: shortPort(l.aPort),
        toName: nameById.get(l.b) ?? l.b,
        toPort: shortPort(l.bPort),
        medium: l.wireless ? 'wifi' : 'wired',
        vlans: l.vlanTags ?? [],
        speedLabel: '',
        statusLabel: 'Richtung unbekannt',
        detail: 'Verbindung gemessen (LLDP), Richtung nicht belegt',
        undirected: true,
      })))
      .sort((a, b) => {
        // Wired first, then wifi, then mesh; within each, source-port order
        const mediumRank = (m: WiringRow['medium']) => (m === 'wired' ? 0 : m === 'wifi' ? 1 : 2);
        const dm = mediumRank(a.medium) - mediumRank(b.medium);
        if (dm !== 0) return dm;
        return a.fromPort.localeCompare(b.fromPort, undefined, { numeric: true });
      })];
  }, [data]);

  const wiredCount = rows.filter(r => r.medium === 'wired').length;
  const wifiCount  = rows.filter(r => r.medium === 'wifi').length;
  const meshCount  = rows.filter(r => r.medium === 'mesh').length;

  return (
    <div className="topo-view">
      <div className="view-header">
        <span className="view-title">Verkabelung</span>
        <span className="view-count">
          {wiredCount} Kabel · {wifiCount} WLAN{meshCount > 0 ? ` · ${meshCount} unverifiziert` : ''}
        </span>
      </div>

      {rows.length === 0 ? (
        <div className="wiring-empty">Keine Verbindungen erkannt.</div>
      ) : (
        <div className="wiring-table" role="table">
          <div className="wiring-row wiring-row--head" role="row">
            <div role="columnheader">Quelle</div>
            <div role="columnheader"><TermLabel text="Port" /></div>
            <div role="columnheader" />
            <div role="columnheader">Ziel</div>
            <div role="columnheader"><TermLabel text="Port" /></div>
            <div role="columnheader">Medium</div>
            <div role="columnheader"><TermLabel text="VLANs" /></div>
            <div role="columnheader">Status</div>
          </div>

          {rows.map(r => (
            <div
              key={r.key}
              role="row"
              className={`wiring-row wiring-row--${r.medium}${r.isUnconfigured ? ' wiring-row--unconfigured' : ''}${r.ap ? ' row-open' : ''}`}
              title={r.detail ?? `${r.fromName} ${r.fromPort} → ${r.toName} ${r.toPort}`}
            >
              <div role="cell" className="wiring-cell wiring-cell--src">{r.fromName}</div>
              <div role="cell" className="wiring-cell wiring-cell--port">{r.fromPort}</div>
              <div role="cell" className="wiring-cell wiring-cell--arrow">{r.undirected ? '↔' : '→'}</div>
              <div role="cell" className="wiring-cell wiring-cell--dst">
                {r.ap ? <button type="button" className="row-open__btn" onClick={() => onSelectAP(r.ap!)}>{r.toName}</button> : r.toName}
              </div>
              <div role="cell" className="wiring-cell wiring-cell--port">{r.toPort}</div>
              <div role="cell" className={`wiring-cell wiring-cell--medium wiring-medium--${r.medium}`}>
                {mediumLabel(r.medium)}
              </div>
              <div role="cell" className="wiring-cell wiring-cell--vlans">
                {r.vlans.length === 0 ? (
                  <span className="wiring-vlan-empty">—</span>
                ) : (
                  r.vlans.map(id => (
                    <span
                      key={id}
                      data-vlan={id}
                      style={{ '--vlan-color': vlanColor(id) } as React.CSSProperties}
                      className="vlan-badge vlan-badge--colored vlan-badge--up wiring-vlan"
                      title={`VLAN ${id}${r.vlans.length > 1 ? ' (Trunk)' : ''}`}
                    >
                      <span className="vlan-badge__id">{id}</span>
                    </span>
                  ))
                )}
              </div>
              <div role="cell" className="wiring-cell wiring-cell--status">{r.statusLabel}</div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
