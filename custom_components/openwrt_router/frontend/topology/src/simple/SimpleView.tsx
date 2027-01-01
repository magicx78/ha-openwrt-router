/**
 * SimpleView — the panel for people who only want to know: does it work, what
 * is wrong, where is my device? One page, plain words, large targets. Every
 * number comes from the same snapshot as the expert view.
 */

import React, { useCallback, useEffect, useMemo, useState } from 'react';
import type { Client, TopologyData } from '../types';
import { useProblems } from '../useAlerts';
import { manufacturerText } from '../utils/clientName';
import { countLabel, valueOrDash } from '../utils/format';
import {
  IconAlerts, IconClients, IconGlobe, IconGuest, IconIoT, IconLaptop, IconOther, IconRouter, IconSearch, IconSmartphone, IconAP,
} from '../components/Icons';
import {
  CONNECTION_LABEL, PRESENCE_LABEL, connectionOf, devicesLabel, dropsLabel, findDevices, headline, listAge, internetInfo, plainProblems, receptionOf, routerList, todoLine, wifiInfo,
  type PlainProblem, type Tone,
} from './simpleModel';
import { KnownDevices } from '../records/KnownDevices';
import { RecordEdit, useRecordApi } from '../records/RecordForm';
import { recordFacts } from '../records/recordModel';
import { GuestWifiCard } from './GuestWifiCard';
import { Fold, FoldContext, type FoldState } from './Fold';
import { TaskList } from './TaskList';
import type { Topic } from './tasks';
import { EXPERT_TARGETS, type ExpertTarget } from './expertTargets';
import { isEnterpriseTabAvailable } from '../enterprise/registry';
import type { GuestApi } from './guestApi';
import { PauseCard } from '../pause/PauseCard';
import type { PauseApi } from '../pause/pauseApi';
import { InternetLogCard } from '../internetlog/InternetLogCard';
import type { LoadInternetLog } from '../internetlog/ilTypes';
import { ViewSwitch } from './ViewSwitch';
import type { ViewMode } from './viewMode';
import { TermLabel, TermList } from '../glossary/Glossary';
import { WeeklyCard } from '../weekly/WeeklyCard';
import type { WeeklyApi } from '../weekly/weeklyApi';
import { VpnCard } from '../vpn/VpnCard';
import type { VpnApi } from '../vpn/vpnApi';
import { FirewallCard } from '../firewall/FirewallCard';
import type { FirewallApi } from '../firewall/firewallApi';
import { OpeningsCard } from '../openings/OpeningsCard';
import type { OpeningsApi } from '../openings/openingsApi';
import { SecurityCard, type SecurityCardApi } from '../enterprise/security/SecurityCard';
import { WifiPasswordCard } from '../wifipass/WifiPassword';
import type { WifiPassApi } from '../wifipass/wifiPassApi';
import { DhcpCard } from '../dhcp/DhcpCard';
import { FixedAddress } from '../dhcp/FixedAddress';
import type { DhcpApi } from '../dhcp/dhcpApi';
import { ReplaceRouterCard } from '../replace/ReplaceRouter';
import type { ReplaceApi } from '../replace/replaceApi';
import { FirmwareCard } from '../firmware/FirmwareUpdates';
import type { FirmwareApi } from '../firmware/firmwareApi';
import { UsageCard } from '../usage/UsageCard';
import type { UsageApi } from '../usage/usageApi';
import { HealCard } from '../healing/HealCard';
import type { HealApi } from '../healing/healApi';
import { TuneCard } from '../wifitune/TuneCard';
import type { ConfigApi } from '../enterprise/config/configTypes';
import { BackupsCard } from '../backups/BackupsCard';
import type { TuneApi } from '../wifitune/tuneModel';
import { LinksCard } from '../links/LinksCard';
import type { LinksApi } from '../links/linksModel';
import { ChoiceCard } from '../choice/ChoiceCard';
import type { ChoiceApi } from '../choice/choiceModel';
import { TroubleCard } from '../trouble/TroubleCard';
import type { TroubleApi } from '../trouble/troubleModel';
import { PlacementCard } from '../placement/PlacementCard';
import { loadWalk } from '../placement/walkStore';
import type { PlacementApi } from '../placement/placementApi';
import { InternetHelp } from '../helpcheck/InternetHelp';
import type { HelpApi } from '../helpcheck/helpModel';
import { NightRestCard } from '../nightrest/NightRestCard';
import type { NightApi } from '../nightrest/nightApi';
import { SheetCard } from '../emergency/SheetCard';
import type { SheetApi } from '../emergency/sheetApi';
import { NewDevicesCard } from '../newcomers/NewDevicesCard';
import type { NewApi } from '../newcomers/newApi';
import type { NewFocus } from '../newcomers/newModel';
import { RouterRows } from '../whatif/WhatIf';
import type { WhatIfApi } from '../whatif/whatifModel';
import { ChangesCard } from '../changes/ChangesCard';
import type { ChangeApi } from '../changes/changeApi';
import { HappenedCard } from '../log/HappenedCard';
import type { LogApi } from '../log/logApi';
import { VacationCard } from '../vacation/VacationCard';
import type { VacationApi } from '../vacation/vacationApi';

interface Props {
  data: TopologyData;
  guest?: GuestApi;
  pause?: PauseApi;
  internetLog?: LoadInternetLog;
  /** Weekly report; absent in the standalone dev mode. */
  weekly?: WeeklyApi;
  /** VPN status; the card is absent while no router has a VPN. */
  vpn?: VpnApi;
  /** Open ports; the card shows itself to administrators only. */
  openings?: OpeningsApi;
  firewall?: FirewallApi;
  /** Security Center; the card hides itself without the right to read it. */
  security?: SecurityCardApi;
  wifiPass?: WifiPassApi;
  /** Addresses (DHCP); shown to administrators only. */
  dhcp?: DhcpApi;
  /** Replacing a broken router; the card shows itself to administrators only. */
  replace?: ReplaceApi;
  /** Router updates; shown to administrators only. */
  firmware?: FirmwareApi;
  /** Internet usage; absent in tests and without a backend. */
  usage?: UsageApi;
  heal?: HealApi;
  /** Fleet Wi-Fi tuning; absent in tests of other cards. */
  tune?: TuneApi;
  backups?: ConfigApi;
  /** Router tests; absent in tests of other cards. */
  links?: LinksApi;
  choice?: ChoiceApi;
  /** Devices that keep dropping out. */
  trouble?: TroubleApi;
  /** Help with placing the routers; administrators only. */
  placement?: PlacementApi;
  /** "Mein Internet geht nicht"; absent in tests of other cards. */
  help?: HelpApi;
  /** Wi-Fi night rest; the card hides itself from users while it is off. */
  night?: NightApi;
  /** Printed emergency sheet. */
  sheet?: SheetApi;
  /** New devices; administrators only. */
  newDevices?: NewApi;
  /** A message about a new device was tapped. */
  newFocus?: NewFocus | null;
  /** What stops working without a router; without it the router rows are plain. */
  whatIf?: WhatIfApi;
  /** Changes with their way back; administrators only. */
  changes?: ChangeApi;
  /** The log; administrators only. */
  log?: LogApi;
  /** Holiday mode; the card hides itself from users while it is off. */
  vacation?: VacationApi;
  onViewChange: (view: ViewMode) => void;
  /** Opens the expert view at a place; the chosen view stays the one the panel starts with. */
  onOpenExpert: (target: ExpertTarget) => void;
}

/** Time for the cards to load before the page says that nothing has to be done. */
const SETTLE_MS = 4000;
/** Devices shown before "Alle … Geräte anzeigen". */
const FIRST_DEVICES = 8;
const FIRST_NAMES = 4;

const TONE_SIGN: Record<Tone, string> = { ok: '✓', warn: '!', bad: '✕', unknown: '?' };

function DeviceIcon({ category }: { category: Client['category'] }) {
  switch (category) {
    case 'smartphone': return <IconSmartphone size={18} />;
    case 'laptop':     return <IconLaptop size={18} />;
    case 'iot':        return <IconIoT size={18} />;
    case 'guest':      return <IconGuest size={18} />;
    default:           return <IconOther size={18} />;
  }
}

function Tile({ icon, tone, title, value }: { icon: React.ReactNode; tone: Tone; title: string; value: string }) {
  return (
    <div className={`simple-tile simple-tone--${tone}`}>
      <span className="simple-tile__icon" aria-hidden="true">{icon}</span>
      <span className="simple-tile__title">{title}</span>
      <span className="simple-tile__value">{value}</span>
    </div>
  );
}

function namesText(names: string[]): string {
  const rest = names.length - FIRST_NAMES;
  return rest > 0 ? `${names.slice(0, FIRST_NAMES).join(', ')} und ${rest} weitere` : names.join(', ');
}

function ProblemCard({ problem }: { problem: PlainProblem }) {
  return (
    <li className={`simple-problem simple-tone--${problem.tone}`}>
      <span className="simple-sign" aria-hidden="true">{TONE_SIGN[problem.tone]}</span>
      <div>
        <div className="simple-problem__title">{problem.title}</div>
        <div className="simple-problem__names">{namesText(problem.names)}</div>
        <div className="simple-problem__advice">{problem.advice}</div>
        {problem.folded && problem.folded.length > 0 && (
          <details className="simple-problem__single">
            <summary>Einzelne Meldungen ({problem.folded.length})</summary>
            <ul>{problem.folded.map(line => <li key={line}>{line}</li>)}</ul>
          </details>
        )}
      </div>
    </li>
  );
}

function DeviceRow({ client, routerName }: { client: Client; routerName: string }) {
  const reception = receptionOf(client);
  const [open, setOpen] = useState(false);
  const drops = dropsLabel(client);
  const dropsSince = client.recentDrops ? new Date(client.recentDrops.since) : null;
  const facts: Array<[string, string]> = [
    ...recordFacts(client.record),
    [client.stale ? 'Zuletzt verbunden mit' : 'Verbunden mit', routerName],
    ['Verbindung', CONNECTION_LABEL[connectionOf(client)]],
    ...(reception ? [['Empfang', reception] as [string, string]] : []),
    ...(drops && dropsSince && !Number.isNaN(dropsSince.getTime())
      ? [['Kurze Abbrüche', `${drops} seit ${dropsSince.toLocaleTimeString('de-DE', { hour: '2-digit', minute: '2-digit' })} Uhr`] as [string, string]] : []),
    ['Hersteller', manufacturerText(client)],
    ['IP-Adresse', valueOrDash(client.ip)],
    ['MAC-Adresse', valueOrDash(client.mac)],
  ];
  return (
    <li>
      <details className="simple-device" onToggle={e => setOpen(e.currentTarget.open)}>
        <summary>
          <span className="simple-device__icon" aria-hidden="true"><DeviceIcon category={client.category} /></span>
          <span className="simple-device__text">
            <span className="simple-device__name">{client.name}</span>
            <span className="simple-device__sub">
              {CONNECTION_LABEL[connectionOf(client)]} · {routerName}
              {client.stale && ` · ${PRESENCE_LABEL.lastSeen}`}
              {drops && ` · ${drops}`}
            </span>
          </span>
          {reception && <span className={`simple-reception simple-reception--${reception}`}>Empfang {reception}</span>}
        </summary>
        <dl className="simple-facts">
          {facts.map(([k, v]) => <div key={k}><dt><TermLabel text={k} /></dt><dd>{v}</dd></div>)}
        </dl>
        {open && <FixedAddress mac={client.mac} />}
        <RecordEdit mac={client.mac} record={client.record} shownName={client.name} />
      </details>
    </li>
  );
}

const HELP: ReadonlyArray<readonly [string, string]> = [
  ['Das Internet geht nicht', 'Tippe oben auf „Mein Internet geht nicht“. Dann werden dein Gerät, WLAN, Router und Internet geprüft, und du liest, woran es liegt und was du tun kannst. Damit auch andere sich helfen können, wenn gar nichts mehr geht: Drucke das „Notfallblatt“ aus.'],
  ['Das WLAN ist langsam', 'Suche dein Gerät in der Liste. Steht dort „Empfang schwach“, geh näher an einen Router. Bei gutem Empfang lädt oft ein anderes Gerät gerade viel: Das steht unter „Internet-Nutzung“.'],
  ['Mein Gerät fehlt in der Liste', 'Prüfe, ob es eingeschaltet und im WLAN angemeldet ist. Neue Geräte erscheinen nach ein bis zwei Minuten.'],
  ['Ich kenne ein Gerät nicht', 'Viele Geräte melden sich nur mit einem technischen Namen. Tippe es an: Hersteller und Router helfen beim Erkennen. Der Hersteller ist oft der des Funkchips und nicht die Marke auf dem Gerät. „Privat-MAC“ heißt: Das Gerät versteckt seine echte Adresse, das machen viele Handys. Dann ist kein Hersteller erkennbar. Weißt du, was es ist, gib ihm einen Namen (nur Administratoren). Unter „Neue Geräte“ kann dich dein Handy künftig fragen. Bleibt es fremd, frage den Administrator.'],
];

export function SimpleView({ data, guest, pause, internetLog, weekly, vpn, openings, firewall, security, wifiPass, dhcp, replace, firmware, usage, heal, tune, backups, links, choice, trouble, placement, help, night, sheet, newDevices, newFocus, whatIf, changes, log, vacation, onViewChange, onOpenExpert }: Props) {
  const [query, setQuery] = useState('');
  // The page was reloaded in the middle of a walk: go on there.
  const [walkRuns] = useState(() => loadWalk() !== null);
  const [showAll, setShowAll] = useState(false);
  const [showOthers, setShowOthers] = useState(false);
  const records = useRecordApi();
  const connected = useMemo(() => new Set(data.clients.map(c => c.mac.toLowerCase())), [data.clients]);
  const problems = useProblems(data);
  const plain = useMemo(() => plainProblems(problems, data), [problems, data]);
  const head = headline(data, plain);
  const net = internetInfo(data);
  const wifi = wifiInfo(data);
  // Every line on the page reports itself; tasks open one by its topic.
  const [folds, setFolds] = useState<ReadonlyMap<string, FoldState>>(() => new Map());
  const report = useCallback((id: string, state: FoldState | null) => setFolds(prev => {
    const next = new Map(prev);
    if (state) next.set(id, state); else next.delete(id);
    return next;
  }), []);
  const [wanted, setWanted] = useState<{ topic: Topic; n: number } | null>(null);
  const openTopic = useCallback((topic: Topic) => setWanted(prev => ({ topic, n: (prev?.n ?? 0) + 1 })), []);
  // A task opens its line once; a line that comes back later stays closed.
  useEffect(() => { if (data.noRouters) setWanted(null); }, [data.noRouters]);
  const expert = useCallback((topic: Topic) => {
    const target = EXPERT_TARGETS[topic];
    if (!target || (target.module && !isEnterpriseTabAvailable(target.module))) return null;
    return () => onOpenExpert(target);
  }, [onOpenExpert]);
  const page = useMemo(() => ({ report, wanted, expert }), [report, wanted, expert]);
  const lines = useMemo(() => new Map([...folds.values()].flatMap(f => (f.topic ? [[f.topic, f.title] as const] : []))), [folds]);
  const warnings = [...folds.values()].filter(f => f.attention).length;
  // The cards load on their own; a warning among them must not come after an all-clear.
  const [settled, setSettled] = useState(false);
  useEffect(() => {
    const timer = window.setTimeout(() => setSettled(true), SETTLE_MS);
    return () => window.clearTimeout(timer);
  }, []);
  const todo = todoLine(data, plain, warnings, settled);
  const routers = routerList(data);
  const running = routers.filter(r => r.tone !== 'bad').length;
  const devices = useMemo(() => findDevices(data.clients, query), [data.clients, query]);
  const routerNames = new Map(routers.map(r => [r.id, r.name]));
  const searching = query.trim() !== '';
  const shown = searching || showAll ? devices : devices.slice(0, FIRST_DEVICES);
  const updated = new Date(data.timestamp);
  const age = listAge(data);

  return (
    <FoldContext.Provider value={page}>
    <div className="topo-app simple-app">
      <header className="simple-head">
        <span className="simple-head__title">Mein Netzwerk</span>
        <ViewSwitch view="simple" onChange={onViewChange} />
      </header>

      <main className="simple-main">
        <section className={`simple-hero simple-tone--${head.tone}`} role="status">
          <span className="simple-sign simple-sign--big" aria-hidden="true">{TONE_SIGN[head.tone]}</span>
          <div>
            <div className="simple-hero__title">{head.title}</div>
            <div className="simple-hero__sub">{head.sub}</div>
            {todo && <div className="simple-hero__todo">{todo}</div>}
          </div>
        </section>

        <section className="simple-tiles" aria-label="Überblick">
          <Tile icon={<IconGlobe size={22} />} tone={net.tone} title="Internet" value={net.label} />
          <Tile icon={<IconAP size={22} />} tone={wifi.tone} title="WLAN" value={wifi.label} />
          <Tile
            icon={<IconRouter size={22} />}
            tone={routers.length === 0 ? 'unknown' : running < routers.length ? 'bad' : 'ok'}
            title="Router"
            value={routers.length === 0 ? '—' : `${running} von ${routers.length} laufen`}
          />
          <Tile icon={<IconClients size={22} />} tone={data.noRouters ? 'unknown' : 'ok'} title="Geräte" value={devicesLabel(data)} />
          <Tile
            icon={<IconAlerts size={22} />}
            tone={problems.criticalCount > 0 ? 'bad' : problems.total > 0 ? 'warn' : 'ok'}
            title="Probleme"
            value={problems.total === 0 ? 'Keine' : countLabel(problems.total, 'Problem', 'Probleme')}
          />
        </section>

        {help && <InternetHelp api={help} />}

        {plain.length > 0 && (
          <section className="simple-card">
            <h2>{problems.total > 0 ? 'Was ist los?' : 'Gut zu wissen'}</h2>
            <ul className="simple-list">
              {plain.map(p => <ProblemCard key={p.key} problem={p} />)}
            </ul>
            <button type="button" className="simple-link" onClick={() => onOpenExpert({ tab: 'alerts' })}>Alle Einzelheiten in der Expertenansicht</button>
          </section>
        )}

        {!data.noRouters && <TaskList lines={lines} onOpen={openTopic} />}

        <section className="simple-card simple-devices">
          <h2>Geräte</h2>
          {age && <p className="simple-note">{age}</p>}
          <label className="simple-search">
            <IconSearch size={18} />
            <input
              type="search"
              aria-label="Gerät suchen"
              placeholder="Name, MAC- oder IP-Adresse"
              value={query}
              onChange={e => setQuery(e.target.value)}
            />
          </label>
          {searching && devices.length > 0 && (
            <div className="simple-note" role="status">{countLabel(devices.length, 'Gerät', 'Geräte')} gefunden</div>
          )}
          {devices.length === 0 ? (
            <div className="simple-note" role="status">
              {searching ? 'Kein verbundenes Gerät passt dazu. Ausgeschaltete Geräte stehen nicht in der Liste.' : 'Gerade ist kein Gerät verbunden.'}
            </div>
          ) : (
            <ul className="simple-list">
              {shown.map(c => <DeviceRow key={c.id} client={c} routerName={routerNames.get(c.apId) ?? 'Router unbekannt'} />)}
            </ul>
          )}
          {!searching && devices.length > FIRST_DEVICES && (
            <button type="button" className="simple-link" aria-expanded={showAll} onClick={() => setShowAll(s => !s)}>
              {showAll ? 'Weniger anzeigen' : `Alle ${devices.length} Geräte anzeigen`}
            </button>
          )}
          {records && !data.noRouters && (
            <div>
              <button type="button" className="simple-link" aria-expanded={showOthers} onClick={() => setShowOthers(s => !s)}>
                {showOthers ? 'Weitere Geräte ausblenden' : 'Kabelgeräte und ausgeschaltete Geräte zeigen'}
              </button>
              {showOthers && <KnownDevices query={query} hidden={connected} refreshKey={data.timestamp} />}
            </div>
          )}
        </section>

        {!data.noRouters && <h2 className="simple-more">Mehr über dein Netzwerk</h2>}

        {newDevices && !data.noRouters && <Fold topic="newdevices" hint="Dein Handy fragt, wenn ein unbekanntes Gerät ins Netz kommt" opened={!!newFocus}><NewDevicesCard api={newDevices} guest={guest} refreshKey={data.timestamp} focus={newFocus} /></Fold>}

        {changes && !data.noRouters && <Fold topic="changes" hint="Was am Netz geändert wurde, mit einem Tipp zurück"><ChangesCard api={changes} refreshKey={data.timestamp} /></Fold>}

        {guest && <Fold topic="guest" hint="WLAN für Besuch, mit QR-Code zum Verbinden"><GuestWifiCard api={guest} /></Fold>}

        {wifiPass && !data.noRouters && <Fold topic="wifipass" hint="Ein neues Passwort auf allen Routern zugleich"><WifiPasswordCard api={wifiPass} /></Fold>}

        {dhcp && !data.noRouters && <Fold topic="dhcp" hint="Einem Gerät immer dieselbe Adresse geben"><DhcpCard api={dhcp} /></Fold>}

        {night && !data.noRouters && <Fold topic="night" hint="WLANs nachts aus, morgens wieder an"><NightRestCard api={night} refreshKey={data.timestamp} /></Fold>}

        {vacation && !data.noRouters && <Fold topic="vacation" hint="Vor der Reise antippen: sparsamer, strenger, nur Wichtiges"><VacationCard api={vacation} refreshKey={data.timestamp} /></Fold>}

        {usage && !data.noRouters && <Fold topic="usage"><UsageCard api={usage} /></Fold>}

        {pause && <Fold topic="pause" hint="Einem Gerät das Internet sperren und wieder freigeben"><PauseCard api={pause} refreshKey={data.timestamp} /></Fold>}

        {routers.length > 0 && (
          <Fold
            topic="routers"
            quiet
            title="Router"
            tone={running < routers.length ? 'bad' : 'ok'}
            status={running < routers.length ? `${running} von ${routers.length} laufen` : routers.length === 1 ? 'Der Router läuft' : `Alle ${routers.length} laufen`}
          >
            <RouterRows routers={routers} api={data.noRouters ? undefined : whatIf} />
          </Fold>
        )}

        {replace && <Fold topic="replace" hint="Ein neuer übernimmt die Aufgaben eines kaputten"><ReplaceRouterCard api={replace} /></Fold>}

        {placement && !data.noRouters && <Fold topic="placement" hint="Mit dem Handy durchs Haus: wo ist der Empfang gut?" opened={walkRuns}><PlacementCard api={placement} /></Fold>}

        {links && !data.noRouters && <Fold topic="links"><LinksCard api={links} /></Fold>}

        {trouble && !data.noRouters && <Fold topic="trouble"><TroubleCard api={trouble} /></Fold>}

        {choice && !data.noRouters && <Fold topic="choice"><ChoiceCard api={choice} /></Fold>}

        {sheet && !data.noRouters && <Fold topic="sheet" hint="Zum Ausdrucken: was tun, wenn das Internet weg ist"><SheetCard api={sheet} topology={data} /></Fold>}

        {log && !data.noRouters && <Fold topic="happened" quiet hint="Änderungen, Ausfälle und Probleme der letzten Tage"><HappenedCard api={log} /></Fold>}

        {internetLog && !data.noRouters && <Fold topic="internetlog" hint="Wann und wie lange das Internet weg war"><InternetLogCard load={internetLog} refreshKey={data.timestamp} /></Fold>}

        {weekly && <Fold topic="weekly" quiet><WeeklyCard api={weekly} /></Fold>}

        {security && !data.noRouters && <Fold topic="security"><SecurityCard client={security} /></Fold>}

        {firewall && !data.noRouters && <Fold topic="firewall" hint="Welches Netz wohin darf: Heimnetz, Gäste, Smart Home"><FirewallCard api={firewall} /></Fold>}

        {openings && !data.noRouters && <Fold topic="openings"><OpeningsCard api={openings} /></Fold>}

        {vpn && !data.noRouters && <VpnCard api={vpn} wrap={Fold} />}

        {firmware && <Fold topic="firmware" quiet hint="Neue Software für deine Router"><FirmwareCard api={firmware} /></Fold>}

        {backups && !data.noRouters && <Fold topic="backups"><BackupsCard api={backups} /></Fold>}

        {heal && !data.noRouters && <Fold topic="heal"><HealCard api={heal} /></Fold>}

        {tune && !data.noRouters && <Fold topic="tune" quiet><TuneCard api={tune} /></Fold>}

        <section className="simple-card simple-help-card">
          <h2>Hilfe</h2>
          {HELP.map(([q, a]) => (
            <details key={q} className="simple-help">
              <summary>{q}</summary>
              <p>{a}</p>
            </details>
          ))}
          <details className="simple-help">
            <summary>Was bedeutet dieses Wort?</summary>
            <TermList />
          </details>
        </section>

        {!Number.isNaN(updated.getTime()) && (
          <footer className="simple-note simple-foot">
            Stand {updated.toLocaleTimeString('de-DE', { hour: '2-digit', minute: '2-digit' })} Uhr, wird alle 30 Sekunden erneuert.
          </footer>
        )}
      </main>
    </div>
    </FoldContext.Provider>
  );
}
