/**
 * AlertsView — lists every open problem, one row each (rule alerts, then
 * devices whose status no alert covers), plus uncounted hints. The rows and
 * the number come from useProblems, like the status bar's.
 */

import React from 'react';
import { TopologyData, AccessPoint, Client, NodeStatus } from '../types';
import { useProblems, Alert } from '../useAlerts';
import { signalQualityText } from '../layout';
import { countLabel } from '../utils/format';
import { StatusDot } from './StatusDot';
import { IconRouter, IconAP, IconSmartphone, IconLaptop, IconIoT, IconGuest, IconOther } from './Icons';

interface Props {
  data: TopologyData;
  onSelectGateway: () => void;
  onSelectAP: (ap: AccessPoint) => void;
  onSelectClient: (client: Client) => void;
  /** Below the problems, also when there are none (internet log). */
  children?: React.ReactNode;
}

function ClientIcon({ category }: { category: Client['category'] }) {
  const s = 14;
  switch (category) {
    case 'smartphone': return <IconSmartphone size={s} />;
    case 'laptop':     return <IconLaptop size={s} />;
    case 'iot':        return <IconIoT size={s} />;
    case 'guest':      return <IconGuest size={s} />;
    default:           return <IconOther size={s} />;
  }
}

export function AlertsView({ data, onSelectGateway, onSelectAP, onSelectClient, children }: Props) {
  const { critical, warning, statusGateway, statusAPs, statusClients, hints, total } = useProblems(data);
  const offlineClients = statusClients.filter(c => c.status === 'offline');
  const warningClients = statusClients.filter(c => c.status === 'warning');

  // Build AP name lookup
  const apNames = new Map<string, string>();
  apNames.set(data.gateway.id, data.gateway.name);
  data.accessPoints.forEach(ap => apNames.set(ap.id, ap.name));

  // Lookup maps for click handlers
  const apById = new Map(data.accessPoints.map(ap => [ap.id, ap]));
  const clientById = new Map(data.clients.map(c => [c.id, c]));

  function handleAlertClick(alert: Alert) {
    if (alert.nodeType === 'gateway') { onSelectGateway(); return; }
    if (alert.nodeType === 'ap') { const ap = apById.get(alert.nodeId); if (ap) onSelectAP(ap); return; }
    if (alert.nodeType === 'client') { const cl = clientById.get(alert.nodeId); if (cl) onSelectClient(cl); }
  }

  if (total === 0 && hints.length === 0) {
    return (
      <div className="topo-view">
        <div className="view-header">
          <span className="view-title">Alarme</span>
          <span className="view-count">0 Probleme</span>
        </div>
        <div className="alert-empty">
          <div className="alert-empty__icon">✓</div>
          <div className="alert-empty__text">Alle Geräte online — keine Alarme</div>
        </div>
        {children}
      </div>
    );
  }

  return (
    <div className="topo-view">
      <div className="view-header">
        <span className="view-title">Alarme</span>
        <span className={`view-count${total > 0 ? ' alert-count' : ''}`}>
          {countLabel(total, 'Problem', 'Probleme')}
          {hints.length > 0 && ` · ${countLabel(hints.length, 'Hinweis', 'Hinweise')}`}
        </span>
      </div>

      {/* ── Anomaly alerts: critical ── */}
      {critical.length > 0 && (
        <AlertSection heading={`${critical.length} kritisch`} severity="offline">
          {critical.map(alert => (
            <AnomalyRow key={alert.id} alert={alert} onClick={() => handleAlertClick(alert)} />
          ))}
        </AlertSection>
      )}

      {/* ── Anomaly alerts: warning ── */}
      {warning.length > 0 && (
        <AlertSection heading={countLabel(warning.length, 'Warnung', 'Warnungen')} severity="warning">
          {warning.map(alert => (
            <AnomalyRow key={alert.id} alert={alert} onClick={() => handleAlertClick(alert)} />
          ))}
        </AlertSection>
      )}

      {/* ── Status-based: gateway ── */}
      {statusGateway && (
        <AlertSection heading={`Gateway ${data.gateway.status}`} severity={data.gateway.status}>
          <AlertNodeRow
            icon={<IconRouter size={16} />}
            name={data.gateway.name}
            sub={data.gateway.model + ' · ' + data.gateway.ip}
            status={data.gateway.status}
            onClick={onSelectGateway}
          />
        </AlertSection>
      )}

      {/* ── Warning APs ── */}
      {statusAPs.length > 0 && (
        <AlertSection heading={countLabel(statusAPs.length, 'AP mit Warnung', 'APs mit Warnung')} severity="warning">
          {statusAPs.map(ap => (
            <AlertNodeRow
              key={ap.id}
              icon={<IconAP size={15} />}
              name={ap.name}
              sub={ap.model + ' · ' + ap.ip}
              status="warning"
              onClick={() => onSelectAP(ap)}
            />
          ))}
        </AlertSection>
      )}

      {/* ── Offline clients ── */}
      {offlineClients.length > 0 && (
        <AlertSection heading={countLabel(offlineClients.length, 'Client offline', 'Clients offline')} severity="offline">
          {offlineClients.map(c => (
            <AlertClientRow
              key={c.id}
              client={c}
              apName={apNames.get(c.apId) ?? c.apId}
              onClick={() => onSelectClient(c)}
            />
          ))}
        </AlertSection>
      )}

      {/* ── Warning clients ── */}
      {warningClients.length > 0 && (
        <AlertSection heading={countLabel(warningClients.length, 'Client mit Warnung', 'Clients mit Warnung')} severity="warning">
          {warningClients.map(c => (
            <AlertClientRow
              key={c.id}
              client={c}
              apName={apNames.get(c.apId) ?? c.apId}
              onClick={() => onSelectClient(c)}
            />
          ))}
        </AlertSection>
      )}

      {/* ── Hints (severity info): listed, not counted as problems ── */}
      {hints.length > 0 && (
        <AlertSection heading={countLabel(hints.length, 'Hinweis (kein Problem)', 'Hinweise (keine Probleme)')} severity="info">
          {hints.map(alert => (
            <AnomalyRow key={alert.id} alert={alert} onClick={() => handleAlertClick(alert)} />
          ))}
        </AlertSection>
      )}
      {children}
    </div>
  );
}

// ── Helpers ───────────────────────────────────────────────────────────────

function AlertSection({ heading, severity, children }: {
  heading: string;
  severity: NodeStatus | 'info';
  children: React.ReactNode;
}) {
  return (
    <div className="alert-section">
      <div className={`alert-section__heading alert-section__heading--${severity}`}>{heading}</div>
      {children}
    </div>
  );
}

function AnomalyRow({ alert, onClick }: { alert: Alert; onClick: () => void }) {
  return (
    <div className={`alert-row alert-anomaly alert-anomaly--${alert.severity}`} onClick={onClick}>
      <div className="alert-row__icon">
        <span className={`anomaly-icon anomaly-icon--${alert.severity}`}>
          {alert.severity === 'critical' ? '✕' : alert.severity === 'info' ? 'i' : '!'}
        </span>
      </div>
      <div className="alert-row__info">
        <div className="alert-row__name">{alert.message}</div>
        <div className="alert-row__sub">{alert.nodeName}</div>
      </div>
    </div>
  );
}

function AlertNodeRow({ icon, name, sub, status, onClick }: {
  icon: React.ReactNode;
  name: string;
  sub: string;
  status: NodeStatus;
  onClick: () => void;
}) {
  return (
    <div className={`alert-row alert-row--${status}`} onClick={onClick}>
      <div className="alert-row__icon">{icon}</div>
      <div className="alert-row__info">
        <div className="alert-row__name">{name}</div>
        <div className="alert-row__sub">{sub}</div>
      </div>
      <StatusDot status={status} />
    </div>
  );
}

function AlertClientRow({ client, apName, onClick }: {
  client: Client;
  apName: string;
  onClick: () => void;
}) {
  return (
    <div className={`alert-row alert-row--${client.status}`} onClick={onClick}>
      <div className="alert-row__icon">
        <ClientIcon category={client.category} />
      </div>
      <div className="alert-row__info">
        <div className="alert-row__name">{client.name !== client.mac ? client.name : client.hostname || client.mac}</div>
        {/* a client gets "warning" only for its signal (api.ts signalStatus) */}
        <div className="alert-row__sub">
          {client.status === 'warning' && client.signal ? `Signal ${signalQualityText(client.signal)}: ${client.signal} dBm · ` : ''}
          {client.ip || client.mac} · {apName}
        </div>
      </div>
      <StatusDot status={client.status} />
    </div>
  );
}
