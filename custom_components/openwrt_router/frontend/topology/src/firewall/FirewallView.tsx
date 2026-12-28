/** FirewallView — the Enterprise tab "Firewall": networks, forwardings and rules of every router, with a switch in each row. */

import React, { useState } from 'react';
import { BigSwitch } from '../brand/Controls';
import { TermList } from '../glossary/Glossary';
import { FindingItem } from './FirewallCard';
import { ROUTER, type Access, type FirewallApi, type FirewallData, type FirewallRouter, type Network, type Op, type Rule, type Verdict } from './firewallApi';
import {
  destText, draftOf, emptyDraft, firewallHead, fleetFindings, networkName, protocolText, readAtText, rolesOf, routersFor, routerStateText, ruleDetail,
  ruleName, sourceText, VERDICT_LABEL, type Roles,
} from './firewallModel';
import { AllowNote, ChangePanel, RoleSelect } from './parts';
import { RuleForm } from './RuleForm';
import { useFirewall, type Firewall } from './useFirewall';

interface Common {
  fw: Firewall;
  data: FirewallData;
  router: FirewallRouter;
  roles: Roles;
  locked: boolean;
  /** Ask for a change here, or on every router it fits on. */
  ask: (title: string, op: Op) => void;
}

const VERDICTS: Verdict[] = ['ACCEPT', 'REJECT', 'DROP'];

function Policy({ value, label, disabled, onChange }: { value: Verdict; label: string; disabled: boolean; onChange: (v: Verdict) => void }) {
  return (
    <select className="wall-cell-select" aria-label={label} value={value} disabled={disabled} onChange={e => onChange(e.target.value as Verdict)}>
      {VERDICTS.map(v => <option key={v} value={v}>{VERDICT_LABEL[v]}</option>)}
    </select>
  );
}

function Networks({ fw, router, roles, locked, ask }: Common) {
  const cell = (net: Network | null, field: 'input' | 'output' | 'forward', value: Verdict, what: string) => (
    <td data-label={what}>
      <Policy
        value={value} label={`${what}: ${net?.zone ?? 'Grundeinstellung'}`} disabled={locked}
        onChange={v => ask(`${what} bei „${net?.zone ?? 'Grundeinstellung'}“: ${VERDICT_LABEL[v]}?`, { op: 'policy', zone: net?.zone ?? null, [field]: v })}
      />
    </td>
  );
  return (
    <div className="weekly-scroll" role="region" aria-label={`Netze auf ${router.name}`} tabIndex={0}>
      <table className="weekly-table wall-table">
        <thead><tr>
          <th scope="col">Netz (Zone)</th><th scope="col">Wofür</th><th scope="col">Schnittstellen</th><th scope="col">Adressen</th>
          <th scope="col">An den Router</th><th scope="col">Vom Router</th><th scope="col">Innerhalb der Zone</th><th scope="col">NAT</th>
        </tr></thead>
        <tbody>
          {router.networks.map(n => (
            <tr key={n.zone}>
              <th scope="row">{n.zone}{!n.live && <span className="wall-dim"> (hier unbenutzt)</span>}</th>
              <td data-label="Wofür">{n.role === 'internet'
                ? 'Internet'
                : <RoleSelect zone={n.zone} role={n.role} chosen={n.role_chosen} disabled={locked} onChange={role => fw.setRole(n.zone, role)} />}
              </td>
              <td data-label="Schnittstellen">{[...n.interfaces, ...n.devices].join(', ') || '—'}</td>
              <td data-label="Adressen">{n.addresses.join(', ') || '—'}</td>
              {cell(n, 'input', n.input, 'An den Router')}
              {cell(n, 'output', n.output, 'Vom Router')}
              {cell(n, 'forward', n.forward, 'Innerhalb der Zone')}
              <td data-label="NAT">{n.masq ? 'an' : 'aus'}</td>
            </tr>
          ))}
          {router.defaults && (
            <tr>
              <th scope="row">Grundeinstellung</th>
              <td colSpan={3} className="wall-dim wall-edit">gilt, wenn nichts anderes passt</td>
              {cell(null, 'input', router.defaults.input, 'An den Router')}
              {cell(null, 'output', router.defaults.output, 'Vom Router')}
              {cell(null, 'forward', router.defaults.forward, 'Zwischen Zonen')}
              <td>—</td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  );
}

function decidedBy(row: Access, router: FirewallRouter): string {
  if (row.by === null) return 'entschieden durch die Grundeinstellung';
  const rule = router.rules?.find(r => r.key === row.by);
  return rule ? `entschieden durch die Regel „${ruleName(rule)}“` : 'entschieden durch eine Weiterleitung';
}

function Matrix({ router, roles, locked, ask }: Common) {
  const dests = [...router.networks.map(n => n.zone), ROUTER];
  const sources = router.networks.filter(n => n.role !== 'internet');
  return (
    <div className="weekly-scroll" role="region" aria-label={`Wer darf wohin auf ${router.name}`} tabIndex={0}>
      <table className="weekly-table wall-table">
        <thead><tr><th scope="col">Von / nach</th>{dests.map(d => <th key={d} scope="col">{d === ROUTER ? 'Router selbst' : d}</th>)}</tr></thead>
        <tbody>
          {sources.map(src => (
            <tr key={src.zone}>
              <th scope="row">{src.zone}</th>
              {dests.map(dest => {
                const row = router.access.find(a => a.src === src.zone && a.dest === dest);
                if (!row) return <td key={dest} className="wall-none">—</td>;
                const text = `${sourceText(src.zone, roles)} dürfen ${destText(dest, roles)}`;
                return (
                  <td key={dest} data-label={`nach ${dest === ROUTER ? 'Router selbst' : dest}`} title={decidedBy(row, router)}>
                    <div className="wall-cell">
                      <BigSwitch on={row.allowed} label={text} disabled={locked} onChange={allow => ask(allow ? `${text}?` : `${sourceText(src.zone, roles)} dürfen nicht mehr ${destText(dest, roles)}?`, { op: 'access', src: src.zone, dest, allow })} />
                      <span className="wall-dim">{row.allowed ? 'ja' : 'nein'}{row.exceptions.length > 0 && `, ${row.exceptions.length} Ausn.`}</span>
                    </div>
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

const ends = (zone: string | null, router: boolean): string => (zone === null ? (router ? 'Router selbst' : 'Router') : zone === '*' ? 'alle' : zone);

function Rules({ data, router, locked, ask, onEdit }: Common & { onEdit: (rule: Rule) => void }) {
  const [standard, setStandard] = useState(false);
  const rules = router.rules ?? [];
  const shown = rules.filter(r => standard || r.owner !== 'standard');
  const hidden = rules.length - shown.length;
  return (
    <>
      {shown.length === 0 ? <div className="settings-info">Keine eigenen Regeln.</div> : (
        <div className="weekly-scroll" role="region" aria-label={`Regeln auf ${router.name}`} tabIndex={0}>
          <table className="weekly-table wall-table">
            <thead><tr>
              <th scope="col">An</th><th scope="col">Name</th><th scope="col">Aktion</th><th scope="col">Von</th><th scope="col">Nach</th>
              <th scope="col">Protokoll</th><th scope="col">Bedingungen</th><th scope="col">Bearbeiten</th>
            </tr></thead>
            <tbody>
              {shown.map(rule => {
                const name = ruleName(rule);
                const at = rules.indexOf(rule);
                return (
                  <tr key={rule.key} className={rule.enabled ? undefined : 'wall-off'}>
                    <td data-label="An">{rule.owner === 'ports'
                      ? (rule.enabled ? 'an' : 'aus')
                      : <BigSwitch on={rule.enabled} label={`Regel ${name}`} disabled={locked} onChange={on => ask(on ? `Regel „${name}“ einschalten?` : `Regel „${name}“ ausschalten?`, { op: 'enable', key: rule.key, on })} />}
                    </td>
                    <th scope="row">{name}</th>
                    <td data-label="Aktion">{VERDICT_LABEL[rule.target as Verdict] ?? rule.target}</td>
                    <td data-label="Von">{ends(rule.src, false)}</td>
                    <td data-label="Nach">{ends(rule.dest, true)}</td>
                    <td data-label="Protokoll">{protocolText(rule)}</td>
                    <td data-label="Bedingungen" className="wall-wrap">{ruleDetail(rule, data.devices, false)}{rule.more.length > 0 && ` (${rule.more.join(', ')})`}</td>
                    <td className="wall-edit">
                      {rule.owner === 'ports' ? <span className="wall-dim">unter „Portfreigaben“</span> : (
                        <div className="wall-cell">
                          {rule.owner === 'standard' ? <span className="wall-dim">Standardregel</span> : (
                            <>
                              <button type="button" className="wall-text" disabled={locked} aria-label={`Regel ${name} ändern`} onClick={() => onEdit(rule)}>Ändern</button>
                              <button type="button" className="wall-text" disabled={locked} aria-label={`Regel ${name} löschen`} onClick={() => ask(`Regel „${name}“ löschen?`, { op: 'delete', key: rule.key })}>Löschen</button>
                            </>
                          )}
                          <button type="button" className="wall-text" disabled={locked || at === 0} aria-label={`Regel ${name} nach oben`} onClick={() => ask(`Regel „${name}“ eine Stelle früher prüfen?`, { op: 'move', key: rule.key, to: 'up' })}>↑</button>
                          <button type="button" className="wall-text" disabled={locked || at === rules.length - 1} aria-label={`Regel ${name} nach unten`} onClick={() => ask(`Regel „${name}“ eine Stelle später prüfen?`, { op: 'move', key: rule.key, to: 'down' })}>↓</button>
                        </div>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      {(hidden > 0 || standard) && (
        <button type="button" className="weekly-button" aria-expanded={standard} onClick={() => setStandard(s => !s)}>
          {standard ? 'Standardregeln ausblenden' : `Standardregeln von OpenWrt zeigen (${hidden})`}
        </button>
      )}
    </>
  );
}

function RouterBlock(common: Common) {
  const { data, router, roles, locked, ask } = common;
  // undefined = closed, null = a new rule
  const [form, setForm] = useState<Rule | null | undefined>(undefined);
  const state = routerStateText(router);
  const zones = router.networks.map(n => n.zone);
  const list = (items: string[] | undefined) => (items ?? []).join(', ');
  const first = router.networks.find(n => n.role === 'guest') ?? router.networks.find(n => n.role !== 'internet') ?? router.networks[0];
  if (router.state === 'unreadable' || router.state === 'unreachable' || router.state === 'none') {
    return <section className="settings-card"><h3 className="settings-card__heading">{router.name}</h3><div className="weekly-gaps"><p>{state}</p></div></section>;
  }
  return (
    <section className="settings-card wall-router">
      <h3 className="settings-card__heading">{router.name}{router.gateway && ' (Internet-Router)'}</h3>
      {state && <div className="weekly-gaps"><p>{state}</p></div>}
      <h4>Wer darf wohin</h4>
      <Matrix {...common} />
      <h4>Regeln, in der Reihenfolge der Prüfung</h4>
      <Rules {...common} onEdit={setForm} />
      {form === undefined
        ? <button type="button" className="weekly-button btn-go" disabled={locked} onClick={() => setForm(null)}>Neue Regel</button>
        : (
          <div className="wall-panel wall-panel--ask">
            <strong>{form ? `Regel „${ruleName(form)}“ ändern` : `Neue Regel auf ${router.name}`}</strong>
            <RuleForm
              key={form?.key ?? 'new'} draft={form ? draftOf(form) : emptyDraft(first?.zone ?? '*', ROUTER)} editing={form !== null} enabled={form?.enabled ?? true}
              zones={zones} roles={roles} devices={data.devices} disabled={locked}
              onSave={(values, top) => {
                ask(form ? `Regel „${values.name}“ ändern?` : `Regel „${values.name}“ anlegen?`, { op: 'rule', ...(form ? { key: form.key } : { first: top }), values });
                setForm(undefined);
              }}
              onCancel={() => setForm(undefined)}
            />
          </div>
        )}
      <h4>Weiterleitungen</h4>
      {(router.forwardings ?? []).length === 0 ? <div className="settings-info">Keine Weiterleitung eingerichtet.</div> : (
        <ul className="wall-forwardings">
          {router.forwardings!.map(f => {
            const name = `${f.src === '*' ? 'alle' : f.src} nach ${f.dest === '*' ? 'alle' : f.dest}`;
            return (
              <li key={f.key} className="wall-line">
                <BigSwitch on={f.enabled} label={`Weiterleitung ${name}`} disabled={locked} onChange={on => ask(on ? `Weiterleitung ${name} einschalten?` : `Weiterleitung ${name} ausschalten?`, { op: 'enable', key: f.key, on })} />
                <span className="wall-line__text">{name}{f.family !== 'any' && (f.family === 'ipv4' ? ', nur IPv4' : ', nur IPv6')}</span>
                <button type="button" className="wall-text" disabled={locked} aria-label={`Weiterleitung ${name} löschen`} onClick={() => ask(`Weiterleitung ${name} löschen?`, { op: 'delete', key: f.key })}>Löschen</button>
              </li>
            );
          })}
        </ul>
      )}
      <div className="settings-info">Eine neue Weiterleitung legst du oben mit dem Schalter in „Wer darf wohin“ an.</div>
      <h4>Netze und Grundeinstellung</h4>
      <Networks {...common} />
      {(router.unassigned?.length ?? 0) > 0 && <div className="weekly-gaps"><p>Ohne Zone, für die gilt nur die Grundeinstellung: {list(router.unassigned)}.</p></div>}
      {(router.includes?.length ?? 0) > 0 && <div className="settings-info">Eigene Regeldateien, nicht ausgewertet: {list(router.includes)}.</div>}
      <div className="settings-info">Gelesen am {readAtText(router.read_at)} Uhr.</div>
    </section>
  );
}

function Differences({ data, roles }: { data: FirewallData; roles: Roles }) {
  if (data.routers.filter(r => r.networks.length > 0).length < 2) return null;
  const name = (id: string) => data.routers.find(r => r.id === id)?.name ?? id;
  return (
    <section className="settings-card">
      <h3 className="settings-card__heading">Unterschiede zwischen den Routern</h3>
      {data.differences.length === 0 ? <div className="settings-info">Router mit denselben Netzen entscheiden gleich.</div> : (
        <ul className="wall-points">
          {data.differences.map(d => (
            <li key={`${d.src}-${d.dest}`}>
              {networkName(d.src, roles)} {destText(d.dest, roles)}:{' '}
              {Object.entries(d.answers).map(([id, ok]) => `${name(id)} ${ok ? 'erlaubt' : 'gesperrt'}`).join(', ')}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

export function FirewallView({ api, initial = null }: { api: FirewallApi; initial?: FirewallData | null }) {
  const fw = useFirewall(api, initial);
  const [picked, setPicked] = useState<string | null>(null);
  const [everywhere, setEverywhere] = useState(false);
  const { data, error, busy } = fw;
  const roles = data ? rolesOf(data.routers) : {};
  const locked = busy || data?.run?.state === 'running';
  const head = data && firewallHead(data);
  const router = data?.routers.find(r => r.id === picked) ?? data?.routers[0];
  const findings = data ? fleetFindings(data) : [];
  return (
    <div className="weekly--expert wall wall--expert">
      {error && !fw.request && !data?.run && <div className="weekly-gaps" role="status"><p>{error} {data && 'Angezeigt wird der letzte Stand.'}</p></div>}
      {!data && !error && <div className="view-empty" role="status">Wird geprüft …</div>}
      {head && <div className={`weekly-verdict weekly-verdict--${head.tone}`}><strong>{head.title}.</strong> {head.sub}</div>}
      {data && <ChangePanel fw={fw} roles={roles} />}
      {data && findings.length > 0 && (
        <section className="settings-card">
          <h3 className="settings-card__heading">Hinweise</h3>
          <ul className="simple-list wall-findings">{findings.map(f => <FindingItem key={f.id} finding={f} fw={fw} roles={roles} locked={locked} several={data.routers.length > 1} />)}</ul>
        </section>
      )}
      {data && data.routers.length > 1 && router && (
        <div className="wall-choice">
          <label>
            Router
            <select className="weekly-select" value={router.id} onChange={e => setPicked(e.target.value)}>
              {data.routers.map(r => <option key={r.id} value={r.id}>{r.name}</option>)}
            </select>
          </label>
          <label className="wall-check">
            <input type="checkbox" checked={everywhere} onChange={e => setEverywhere(e.target.checked)} />
            Änderungen auf allen Routern mit demselben Netz oder derselben Regel machen
          </label>
        </div>
      )}
      {data && router && (
        <RouterBlock
          key={router.id} fw={fw} data={data} router={router} roles={roles} locked={locked}
          ask={(title, op) => fw.ask({ title, routers: everywhere ? routersFor(data, op) : [router.id], ops: [op] })}
        />
      )}
      {data && <Differences data={data} roles={roles} />}
      {(data || error) && (
        <div><button type="button" className="weekly-button" disabled={locked} onClick={fw.refresh}>{busy ? 'Einen Moment …' : 'Neu einlesen'}</button></div>
      )}
      <AllowNote fw={fw} />
      <div className="settings-info">Begriffe: <TermList ids={['port-forward', 'wan-ip']} /></div>
      <div className="settings-info">
        Geprüft werden zuerst die Regeln für alle Netze, dann die des Netzes, dann die Weiterleitungen, zuletzt die
        Grundeinstellung. Die erste passende Regel entscheidet. Neue Zonen legst du in der Oberfläche des Routers an.
      </div>
    </div>
  );
}
