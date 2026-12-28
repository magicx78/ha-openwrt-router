/**
 * tuneModel.ts — types and wording of the fleet Wi-Fi tuning
 * (docs/wifi-tuning.md). Pure: no React, no network. Both views read the
 * same answer of GET …/enterprise/wifi/tuning, so their numbers match.
 */

export type TuneState = 'unknown' | 'tuned' | 'improvable_auto' | 'improvable_admin';
export type StepClass = 'auto' | 'admin' | 'never';
export type Tone = 'ok' | 'warn' | 'bad' | 'unknown';

export interface TuneStep {
  router: string;
  radio: string;
  band: string;
  channel_now: number;
  channel: number;
  width_mhz: number;
  /** 'width': same channel, 160 → 80 MHz. Absent before 1.69.0. */
  kind?: 'channel' | 'width';
  width_now?: number;
  rollback_width?: number;
  class: StepClass;
  reasons: string[];
  source: 'fleet' | 'neighbours' | 'width';
  order: number | null;
  conflicts_before: number | null;
  conflicts_after: number | null;
  neighbours_now: number | null;
  neighbours_target: number | null;
  rollback_channel: number;
}

export interface NeighbourChannel {
  channel: number;
  networks: number;
  strongest_dbm: number | null;
  points: number;
}

export interface NeighbourRadio {
  router: string;
  radio: string;
  band: string;
  channel: number;
  scanned: boolean;
  age_s: number | null;
  networks: number | null;
  on_own_channel: number | null;
  failed: string | null;
}

export interface ScanRow {
  router: string;
  radio: string;
  band: string;
  outcome: string;
}

export type Heard = 'strong' | 'medium' | 'weak' | 'not_heard' | 'unknown';

export interface MeasuredPair {
  band: string;
  type: string;
  radios: string[];
  heard: Heard;
  signal_dbm: number | null;
}

export interface WidthMove {
  router: string;
  radio: string;
  channel_now: number;
  width_now: number;
  channel: number;
  width_mhz: number;
  dfs: boolean;
}

export interface Advice {
  area: 'width' | 'power' | 'roaming';
  kind: string;
  band?: string;
  radios?: string[];
  width_mhz?: number | null;
  left?: number;
  instead_of?: number;
  today?: number;
  moves?: WidthMove[];
  min_dbm?: number;
  max_dbm?: number;
  signal_dbm?: number | null;
  with?: string[];
  without?: string[];
  setting?: string;
  networks?: number;
  routers?: string[];
}

export type RoamState = 'ok' | 'hint' | 'fault' | 'unknown' | 'off';

/** One rule of the roaming check and the routers it is about. */
export interface RoamCheck {
  id: string;
  state: RoamState;
  routers: string[];
  mixed_default?: boolean;
  nowhere?: boolean;
}

/** One Wi-Fi network that two or more routers send. */
export interface RoamNetwork {
  /** Only administrators get the name. */
  name: string | null;
  number: number;
  routers: string[];
  senders: number;
  unread: string[];
  fast: boolean;
  neighbours: boolean;
  hints: boolean;
  state: RoamState;
  checks: RoamCheck[];
}

export interface Roaming {
  networks: RoamNetwork[];
  counts: Record<RoamState, number>;
}

export interface AutoJournal {
  router: string;
  radio: string;
  kind?: string;
  channel?: number;
  from: number;
  to: number;
  outcome: string;
}

export interface AutoRun {
  at: number;
  trigger: string;
  result: string;
  applied: number;
  journal: AutoJournal[];
}

/** The automatic channel choice: 'locked', 'off', 'on', 'paused' or 'running'. */
export interface Automation {
  released: boolean;
  writer: boolean;
  state: string;
  enabled?: boolean;
  /** May it make 160 MHz channels 80 MHz wide? Missing: yes. */
  narrow?: boolean;
  paused?: string | null;
  night?: string;
  runs?: AutoRun[];
  can_switch?: boolean;
}

export interface TuneData {
  measured: { pairs: MeasuredPair[]; counts: Record<Heard, number>; harmless: number; measured: number };
  advice: Advice[];
  /** Missing with an older backend. */
  roaming?: Roaming;
  state: TuneState;
  routers: number;
  radios: number;
  conflicts: number;
  after_auto: number;
  after_all: number;
  counts: Record<StepClass, number>;
  steps: TuneStep[];
  neighbours: {
    known: boolean;
    radios: NeighbourRadio[];
    bands: { band: string; channels: NeighbourChannel[] }[];
    scan: { running: boolean; started_at: number | null; radios: ScanRow[] };
  };
  automation: Automation;
  can_scan: boolean;
  /** WiFi RF (the optional radio analysis): 'off', 'not_ready' or 'ready'. */
  status?: string;
}

export interface TuneApi {
  load(): Promise<TuneData>;
  scan(): Promise<{ started: boolean; reason: string | null }>;
  setAuto(enabled: boolean): Promise<Automation>;
  setNarrow(enabled: boolean): Promise<Automation>;
  runAuto(): Promise<Automation & { started: boolean }>;
}

const BAND: Record<string, string> = { '2.4g': '2,4 GHz', '5g': '5 GHz', '6g': '6 GHz' };
export const bandName = (band: string): string => BAND[band] ?? 'Band unbekannt';

export const plural = (n: number, one: string, many: string): string => `${n} ${n === 1 ? one : many}`;

export const CLASS_LABEL: Record<StepClass, string> = {
  auto: 'Sicher automatisch',
  admin: 'Entscheidet eine Fachperson',
  never: 'Nie automatisch',
};

export const CLASS_HINT: Record<StepClass, string> = {
  auto: 'Normale Funkmodule, Zielkanal überall erlaubt und ohne Radar. In dieser Reihenfolge wird es nach keinem Schritt schlechter.',
  admin: 'Technisch möglich, aber mit einem Risiko, das eine Person abwägen muss.',
  never: 'Diese Funkmodule tragen die Verbindung zwischen zwei Routern. Ein falscher Kanal trennt den Router vom Netz.',
};

/** Why a step is not automatic: [short for the list, plain sentence]. */
export const REASON_TEXT: Record<string, [string, string]> = {
  mesh_link: ['Mesh-Verbindung', 'Über dieses Funkmodul sind zwei Router per Funk verbunden. Beide Seiten müssten gleichzeitig wechseln.'],
  repeater_uplink: ['Verbindung des Repeaters', 'Über dieses Funkmodul hängt ein Repeater am Netz.'],
  uplink_parent_possible: ['Repeater auf demselben Kanal', 'Ein Repeater funkt auf demselben Kanal und hängt vielleicht an diesem Router. Er müsste dem Wechsel folgen.'],
  router_held: ['Router zurückgestellt', 'Dieser Router ist gerade im Wartungsmodus.'],
  ambiguous_radio: ['Funkmodul nicht eindeutig', 'Name und Funkmodul lassen sich nicht sicher zuordnen.'],
  dfs_target: ['Radarkanal (DFS)', 'Auf dem Zielkanal muss der Router auf Wetterradar achten. Er schweigt vor dem Senden mindestens eine Minute und kann den Kanal wieder verlassen müssen.'],
  channel_not_universal: ['Kanal nicht sicher erlaubt', 'Es ist nicht bekannt, ob dieses Gerät den Zielkanal benutzen darf.'],
  width_switched_off: ['Kanalbreite abgewählt', 'Die Automatik darf die Kanalbreite nicht verändern. Das ist unter „Automatische Kanalwahl“ so eingestellt.'],
  channel_outside_auto: ['Kanal außerhalb der Automatik', 'Das Gerät darf den Zielkanal benutzen. Die Automatik stellt aber nur die Kanäle 1, 6, 11 und 36 bis 48 ein.'],
  band_not_proven: ['Plan nicht bewiesen', 'Für dieses Band ist nicht bewiesen, dass der Plan der beste ist.'],
  neighbours_worse: ['Mehr Nachbarn auf dem Zielkanal', 'Auf dem Zielkanal hört dieser Router deutlich mehr fremde WLANs als heute.'],
  needs_whole_plan: ['Nur zusammen sinnvoll', 'Allein würde dieser Wechsel eine neue Störung schaffen. Er lohnt sich nur zusammen mit den anderen Änderungen.'],
};

export const reasonShort = (code: string): string => REASON_TEXT[code]?.[0] ?? 'Weiterer Grund';
export const reasonLong = (code: string): string => REASON_TEXT[code]?.[1] ?? 'Ein weiterer Grund, den diese Version des Panels nicht kennt.';

export const SCAN_OUTCOME: Record<string, string> = {
  scanned: 'gesucht',
  uplink_radio: 'ausgelassen: trägt eine Verbindung zwischen Routern',
  uplink_unknown: 'ausgelassen: Rolle des Funkmoduls unbekannt',
  cac_unknown: 'ausgelassen: Radarkanal',
  cac_active: 'ausgelassen: Radarprüfung läuft',
  rate_limit_radio: 'ausgelassen: in der letzten Stunde schon gesucht',
  rate_limit_router: 'ausgelassen: Router braucht eine Pause',
  not_reached: 'nicht mehr drangekommen, bitte später noch einmal',
  no_interface: 'ausgelassen: kein WLAN auf diesem Funkmodul',
  failed_before: 'dieses Funkmodul kann nicht suchen',
  invalid_argument: 'dieses Funkmodul kann nicht suchen',
  not_found: 'dieser Router kann nicht suchen',
  permission: 'dem Router fehlt das Recht zum Suchen',
  timeout: 'Router hat nicht rechtzeitig geantwortet',
  unreachable: 'Router nicht erreichbar',
};
export const scanOutcome = (code: string): string => SCAN_OUTCOME[code] ?? 'nicht gesucht';

export const SCAN_WARNING =
  'Während der Suche kann das WLAN eines Funkmoduls für wenige Sekunden stocken. Funkmodule mit einer Verbindung '
  + 'zwischen Routern und Funkmodule auf Radarkanälen werden nie durchsucht. Die Suche läuft Router für Router und '
  + 'dauert einige Minuten. Namen und Adressen fremder WLANs werden nicht gespeichert und nicht angezeigt.';

/** What the automatic channel choice does right now, for everybody. */
export function autoText(d: TuneData): string {
  const a = d.automation;
  if (a.state === 'locked') return 'Die automatische Kanalwahl ist in dieser Version gesperrt. Es wird nichts an den Routern verändert, auch nicht nachts.';
  if (a.state === 'paused') return 'Die automatische Kanalwahl pausiert, weil ein Kanalwechsel nicht geklappt hat. Ein Administrator sieht nach und schaltet sie wieder ein.';
  if (a.state === 'running') return 'Die automatische Kanalwahl prüft gerade einen Kanalwechsel.';
  if (a.state !== 'on') return 'Die automatische Kanalwahl ist ausgeschaltet. Es wird nichts an den Routern verändert, auch nicht nachts.';
  if (d.counts.auto === 0) return 'Die automatische Kanalwahl ist eingeschaltet. Im Moment gibt es keinen Kanalwechsel, den sie sicher selbst machen kann. Sie verändert deshalb nichts.';
  return `Die automatische Kanalwahl ist eingeschaltet. Sie stellt nachts um ${a.night ?? '03:30'} Uhr höchstens ein Funkmodul um und nimmt die Änderung zurück, wenn danach etwas nicht stimmt.`;
}

const AUTO_STATE: Record<string, string> = {
  locked: 'gesperrt',
  off: 'ausgeschaltet',
  on: 'eingeschaltet',
  paused: 'pausiert',
  running: 'läuft gerade',
};
export const autoState = (state: string): string => AUTO_STATE[state] ?? 'unbekannt';

const AUTO_RESULT: Record<string, string> = {
  done: 'umgestellt',
  nothing_to_do: 'nichts zu tun',
  fleet_incomplete: 'nichts geändert, weil nicht alle Router erreichbar waren',
  vacation: 'nichts geändert, weil der Urlaubsmodus an ist',
  night_rest: 'nichts geändert, weil die WLAN-Nachtruhe gerade ein Funkmodul ausgeschaltet hat',
  state_changed: 'nichts geändert, der Kanal wurde inzwischen von anderer Stelle umgestellt',
  rolled_back: 'Wechsel hat nicht geklappt, der alte Kanal ist wieder eingestellt',
  rollback_failed: 'Wechsel hat nicht geklappt, und der alte Kanal ließ sich nicht wieder einstellen',
  write_refused: 'der Router hat den Wechsel abgelehnt',
  no_writer: 'nichts geändert',
  write_path_not_released: 'gesperrt',
};
export const autoResult = (code: string): string => AUTO_RESULT[code] ?? 'unbekanntes Ergebnis';

/** One line of a run: what was (or should have been) changed where. */
export function journalText(j: AutoJournal): string {
  if (j.kind === 'width') return `${j.router} ${j.radio}: Kanal ${j.channel ?? '—'}, Breite ${j.from} → ${j.to} MHz`;
  return `${j.router} ${j.radio}: Kanal ${j.from} → ${j.to}`;
}

export const WIDTH_STEP_HINT =
  'Der Kanal bleibt, nur die Breite halbiert sich. Das nimmt eine Überschneidung mit einer eigenen Station weg, kostet aber Spitzentempo '
  + 'für Geräte direkt am Router. Auf einem Radarkanal schweigt das Funkmodul danach eine bis zehn Minuten, weil es neu auf Radar achtet.';

export const AUTO_WIDTH_WARNING =
  'Dazu gehört auch, ein 160 MHz breites 5-GHz-Funkmodul auf 80 MHz zu stellen, wenn das eine Überschneidung mit einer eigenen Station '
  + 'wegnimmt. Auf einem Radarkanal ist dieses Funkmodul danach bis zu zehn Minuten still.';

export const AUTO_ON_WARNING =
  'Eingeschaltet stellt die Integration nachts höchstens einen Kanal um, und nur einen Wechsel der Gruppe „Sicher automatisch“. '
  + 'Beim Wechsel verlieren die Geräte an diesem Funkmodul für einige Sekunden das WLAN. Klappt er nicht, wird der alte Kanal '
  + 'wieder eingestellt und die Automatik pausiert. Jede Änderung erscheint als Benachrichtigung in Home Assistant.';

export const RF_OFF_TEXT =
  'Die Abstimmung der Kanäle läuft auch ohne die genauere WLAN-Funkanalyse. Die ist im Moment ausgeschaltet. '
  + 'Ein Administrator schaltet sie hier ein: Einstellungen → Geräte & Dienste → OpenWrt Router → Konfigurieren → '
  + '„WLAN-Funkanalyse“, für jeden Router einzeln. Dann sieht man zusätzlich, wie voll die Kanäle wirklich sind.';

export function stepText(s: TuneStep): string {
  if (s.kind === 'width') return `${s.router}, ${bandName(s.band)}: Kanal ${s.channel} bleibt, Breite ${s.width_now ?? '—'} → ${s.width_mhz} MHz`;
  return `${s.router}, ${bandName(s.band)}: Kanal ${s.channel_now} → ${s.channel}`;
}

export interface Headline {
  tone: Tone;
  title: string;
  text: string;
}

/** One sentence for everybody. Never says "good" without data. */
export function tuneHeadline(d: TuneData): Headline {
  const avoidable = Math.max(d.conflicts - d.after_all, 0);
  if (d.state === 'unknown') {
    return { tone: 'unknown', title: 'Noch nichts bekannt', text: 'Von den Routern liegen noch keine WLAN-Daten vor.' };
  }
  if (d.state === 'tuned') {
    return d.conflicts === 0
      ? { tone: 'ok', title: 'Gut abgestimmt', text: 'Die WLAN-Stationen stören sich gegenseitig nicht.' }
      : {
        tone: 'ok',
        title: 'So gut, wie es geht',
        text: `Es gibt mehr WLAN-Stationen als freie Kanäle. ${plural(d.conflicts, 'Überschneidung bleibt', 'Überschneidungen bleiben')}, besser geht es mit einer anderen Kanalwahl nicht.`,
      };
  }
  if (d.state === 'improvable_auto') {
    return {
      tone: 'warn',
      title: 'Lässt sich verbessern',
      text: `${plural(d.counts.auto, 'Änderung wäre', 'Änderungen wären')} sicher und ohne Fachwissen möglich.`,
    };
  }
  return {
    tone: 'warn',
    title: 'Lässt sich verbessern, aber nicht von selbst',
    text: avoidable > 0
      ? `${plural(avoidable, 'Überschneidung ließe', 'Überschneidungen ließen')} sich vermeiden. Dafür muss eine Fachperson entscheiden.`
      : 'Die möglichen Änderungen muss eine Fachperson entscheiden.',
  };
}

/** The busiest neighbour channel of a band, or null. */
export function busiest(channels: NeighbourChannel[]): NeighbourChannel | null {
  return channels.reduce<NeighbourChannel | null>((best, c) => (best === null || c.points > best.points ? c : best), null);
}

export function neighbourLine(d: TuneData): string {
  if (d.neighbours.scan.running) return 'Die Suche läuft gerade.';
  if (!d.neighbours.known) return 'Noch nicht gesucht.';
  const parts = d.neighbours.bands.map(b => {
    const top = busiest(b.channels);
    return top ? `${bandName(b.band)}: am meisten los auf Kanal ${top.channel}` : null;
  }).filter(Boolean);
  return parts.length > 0 ? parts.join(' · ') : 'Keine fremden WLANs gefunden.';
}

export function ageText(seconds: number | null): string {
  if (seconds === null) return '—';
  if (seconds < 3600) return `vor ${Math.max(1, Math.round(seconds / 60))} Min.`;
  if (seconds < 86400) return `vor ${Math.round(seconds / 3600)} Std.`;
  return `vor ${Math.round(seconds / 86400)} Tagen`;
}

export function tuneError(status: number | null): string {
  if (status === 403) return 'Die WLAN-Abstimmung dürfen nur Administratoren sehen.';
  if (status === 404) return 'Die WLAN-Abstimmung gibt es erst nach einem Neustart von Home Assistant.';
  if (status === 503) return 'Die WLAN-Abstimmung startet noch. Bitte gleich noch einmal versuchen.';
  return 'Die WLAN-Abstimmung lässt sich gerade nicht laden.';
}

export const HEARD_LABEL: Record<Heard, string> = {
  strong: 'hören sich stark',
  medium: 'hören sich mittel',
  weak: 'hören sich schwach',
  not_heard: 'hören sich nicht',
  unknown: 'nicht gemessen',
};

export const AREA_TITLE: Record<Advice['area'], string> = {
  width: 'Kanalbreite',
  power: 'Sendeleistung',
  roaming: 'Roaming',
};

export const AREA_EMPTY: Record<Advice['area'], string> = {
  width: 'Kein Hinweis: Schmalere Kanäle brächten bei dieser Kanalbelegung nichts.',
  power: 'Kein Hinweis. Verglichen wird nur, wo die Router ihre Sendeleistung melden.',
  roaming: 'Kein Hinweis. Geprüft wird, ob die Client-Steuerung (usteer) auf allen WLAN-Routern antwortet und ob ein WLAN-Name überall dieselben Einstellungen für den Wechsel hat (802.11r, k und v).',
};

const ROAMING_SETTING: Record<string, string> = {
  r: 'Schneller Wechsel (802.11r)',
  k: 'Nachbarliste für Geräte (802.11k)',
  v: 'Wechselvorschläge (802.11v)',
};

/** One piece of advice: [title, what it means and what to weigh]. */
export function adviceText(a: Advice): [string, string] {
  const band = bandName(a.band ?? '');
  switch (a.kind) {
    case 'narrow_24':
      return [
        `${band}: breiter Kanal auf ${plural(a.radios?.length ?? 0, 'Funkmodul', 'Funkmodulen')}`,
        'Auf 2,4 GHz gibt es nur drei Kanäle, die sich nicht überlappen. Ein 40 MHz breiter Kanal belegt zwei davon und stört die anderen Stationen. Üblich sind 20 MHz.',
      ];
    case 'narrow_band':
      return [
        `${band}: mit ${a.width_mhz ?? '—'} MHz blieben ${a.left} statt ${a.instead_of} Überschneidungen`,
        `Heute sind es ${a.today}. Schmalere Kanäle schaffen Platz für mehr Stationen nebeneinander, die Höchstgeschwindigkeit ganz nah am Router sinkt dafür. Bei vielen Stationen ist das meist der bessere Tausch.`,
      ];
    case 'power_spread':
      return [
        `${band}: Sendeleistung zwischen ${a.min_dbm} und ${a.max_dbm} dBm`,
        'Die Stationen senden sehr unterschiedlich stark. Geräte bleiben dann gern an der lauten Station hängen, auch wenn eine andere näher ist. Ähnliche Werte helfen beim Wechsel zwischen den Stationen.',
      ];
    case 'power_cochannel':
      return [
        `${band}: zwei laute Stationen auf einem Kanal hören sich stark (${a.signal_dbm ?? '—'} dBm)`,
        'Beide teilen sich die Sendezeit. Weniger Sendeleistung an einer oder beiden verkleinert den Bereich, in dem sie sich stören. Die Reichweite sinkt dabei auch.',
      ];
    case 'usteer_partial':
      return [
        `Client-Steuerung antwortet auf ${a.with?.length ?? 0} von ${(a.with?.length ?? 0) + (a.without?.length ?? 0)} WLAN-Routern`,
        'usteer lenkt Geräte zur besten Station, wenn alle Stationen mitmachen. Läuft es nur auf einem Teil, fehlen ihm die anderen als Ziel. Das kann Absicht sein, zum Beispiel während eines Tests.',
      ];
    case 'roaming_mixed':
      return [
        `${ROAMING_SETTING[a.setting ?? ''] ?? 'Einstellung für den Wechsel'} nur auf einem Teil der WLAN-Router`,
        `Betroffen: ${plural(a.networks ?? 0, 'WLAN-Name', 'WLAN-Namen')}. Geräte wechseln am ruhigsten, wenn derselbe WLAN-Name überall gleich eingestellt ist. Ältere Geräte kommen mit 802.11r nicht immer zurecht, „überall aus“ ist also auch in Ordnung.`,
      ];
    case 'roaming_domain':
      return [
        'Schneller Wechsel (802.11r) mit verschiedenen Mobility Domains',
        `Betroffen: ${plural(a.networks ?? 0, 'WLAN-Name', 'WLAN-Namen')} auf ${(a.routers ?? []).join(', ')}. Der schnelle Wechsel klappt nur zwischen Stationen mit derselben Mobility Domain. Ohne eigenen Eintrag nimmt OpenWrt für denselben WLAN-Namen überall denselben Wert.`,
      ];
    default:
      return ['Weiterer Hinweis', 'Ein Hinweis, den diese Version des Panels nicht kennt.'];
  }
}

export const ROAM_STATE_LABEL: Record<RoamState, string> = {
  ok: 'passt',
  hint: 'Hinweis',
  fault: 'passt nicht',
  unknown: 'nicht lesbar',
  off: 'nicht eingerichtet',
};

export const ROAM_OFF_TEXT = 'Schneller Wechsel, Nachbarliste und Wechselvorschläge sind auf allen Stationen aus. Für Netze mit fest stehenden Geräten ist das in Ordnung.';

/** What a passed rule says, per rule. */
const ROAM_OK: Record<string, string> = {
  fast_everywhere: 'Schneller Wechsel (802.11r) ist auf allen Stationen an',
  domain: 'Überall dieselbe Mobility Domain',
  encryption: 'Überall dieselbe Verschlüsselung',
  ft_keys: 'Die Schlüssel für den schnellen Wechsel passen zur Verschlüsselung',
  ft_path: 'Der schnelle Wechsel läuft überall auf demselben Weg',
  deadline: 'Überall dieselbe Frist für die Neuanmeldung',
  mfp: 'Schutz der Verwaltungsdaten (802.11w) überall gleich',
  neighbours_everywhere: 'Nachbarliste für Geräte (802.11k) ist auf allen Stationen an',
  hints_everywhere: 'Wechselvorschläge (802.11v) sind auf allen Stationen an',
  steering: 'Client-Steuerung (usteer) antwortet auf allen Routern dieses WLANs',
};

/** One rule of the roaming check: [title, explanation or null]. */
export function roamCheckText(c: RoamCheck): [string, string | null] {
  if (c.state === 'ok') return [ROAM_OK[c.id] ?? 'Geprüft, ohne Auffälligkeit', null];
  if (c.state === 'unknown') {
    return c.id === 'steering'
      ? ['Client-Steuerung (usteer): Stand noch nicht gelesen', null]
      : [`Nicht prüfbar: ${ROAM_OK[c.id] ?? 'eine Regel'}`, 'Mindestens ein Router meldet seine WLAN-Einstellungen nicht.'];
  }
  switch (c.id) {
    case 'fast_everywhere':
      return ['Schneller Wechsel (802.11r) fehlt auf einem Teil der Stationen', 'Zwischen einer Station mit und einer ohne muss sich das Gerät ganz neu anmelden. Das dauert länger und kann ein Gespräch kurz unterbrechen.'];
    case 'domain':
      return c.mixed_default
        ? ['Mobility Domain nur auf einem Teil fest eingetragen', 'Ohne Eintrag leitet OpenWrt den Wert aus dem WLAN-Namen ab. Ob er zum eingetragenen Wert passt, ist von hier nicht zu sehen. Am sichersten steht überall derselbe Wert.']
        : ['Verschiedene Mobility Domains', 'Der schnelle Wechsel klappt nur zwischen Stationen mit demselben Wert.'];
    case 'encryption':
      return ['Verschiedene Verschlüsselung', 'Geräte merken sich die Verschlüsselung eines WLANs. Ist sie an einer Station anders, melden sie sich dort neu an oder gar nicht.'];
    case 'ft_keys':
      return ['WPA3 mit lokal erzeugten Schlüsseln', 'Die Einstellung „PMK lokal erzeugen“ wirkt nur bei WPA2. Geräte mit WPA3 können damit nicht schnell wechseln. Für WPA3 gehört sie ausgeschaltet.'];
    case 'ft_path':
      return ['Schneller Wechsel teils über Funk, teils über das Kabel', 'Am verträglichsten ist „über Funk“ auf allen Stationen.'];
    case 'deadline':
      return ['Verschiedene Fristen für die Neuanmeldung', 'Die Frist sagt, wie lange ein Gerät für den Wechsel Zeit hat. Überall derselbe Wert vermeidet Wechsel, die an nur einer Station scheitern.'];
    case 'mfp':
      return ['Schutz der Verwaltungsdaten (802.11w) verschieden eingestellt', 'Manche Geräte wechseln nicht zu einer Station, die den Schutz anders verlangt als die bisherige.'];
    case 'neighbours_everywhere':
      return ['Nachbarliste für Geräte (802.11k) fehlt auf einem Teil der Stationen', 'An diesen Stationen erfährt ein Gerät nicht, welche anderen Stationen es gibt, und muss selbst alle Kanäle absuchen.'];
    case 'hints_everywhere':
      return ['Wechselvorschläge (802.11v) fehlen auf einem Teil der Stationen', 'Diese Stationen können einem Gerät keine bessere Station vorschlagen.'];
    case 'hint_option':
      return ['Wechselvorschläge nur scheinbar eingeschaltet', 'Gesetzt ist „ieee80211v“. Diese Einstellung kennt OpenWrt nicht. Wechselvorschläge schaltet nur „bss_transition“ ein.'];
    case 'steering':
      return c.nowhere
        ? ['Keine Client-Steuerung', 'Nachbarliste oder Wechselvorschläge sind an, aber kein Dienst füllt die Liste und schickt Vorschläge. Dafür gibt es usteer.']
        : ['Client-Steuerung (usteer) fehlt auf einem Teil der Router', 'Dort bleibt die Nachbarliste leer, und niemand schickt Wechselvorschläge.'];
    case 'old_wpa':
      return ['Das erste WPA ist noch erlaubt', 'Neben WPA2 ist auch das alte WPA von 2003 zugelassen. Kaum ein Gerät braucht es noch. „Nur WPA2“ oder „WPA2 und WPA3“ ist sicherer. Sehr alte Geräte können sich danach nicht mehr anmelden.'];
    case 'key_retries':
      return ['Schlüssel-Nachrichten werden nicht wiederholt', 'Der Schutz gegen den KRACK-Angriff von 2017 ist an. Geht bei schwachem Empfang eine Nachricht der Anmeldung verloren, scheitert die Anmeldung, statt wiederholt zu werden. Aktuelle Geräte schützen sich selbst und brauchen die Einstellung nicht.'];
    case 'old_key_lists':
      return ['Alte Schlüssellisten für den schnellen Wechsel', 'Auf diesen Stationen stehen von Hand eingetragene Listen (r0kh, r1kh). Mit „PMK lokal erzeugen“ werden sie nicht benutzt. Ohne sie steht auch kein Schlüssel mehr in der Konfiguration.'];
    default:
      return ['Weiterer Hinweis', 'Ein Hinweis, den diese Version des Panels nicht kennt.'];
  }
}

/** The heading of one network; the name only where the backend sent it. */
export const roamNetworkTitle = (n: RoamNetwork): string => (n.name ? `WLAN „${n.name}“` : `WLAN ${n.number}`);

/** The roaming check in one sentence, for everybody; null: nothing to say. */
export function roamLine(d: TuneData): string | null {
  const c = d.roaming?.counts;
  if (!c || !d.roaming || d.roaming.networks.length === 0) return null;
  const open = c.fault + c.hint;
  if (open > 0) return `${plural(open, 'WLAN', 'WLANs')} mit Hinweisen für eine Fachperson`;
  if (c.unknown > 0) return 'Nicht bei allen Routern lesbar';
  return c.ok > 0 ? 'Eingerichtet, die Einstellungen der Router passen zusammen' : 'Nicht eingerichtet';
}

/** How much the stations really disturb each other, for everybody. */
export function measuredLine(d: TuneData): string {
  const total = d.measured.pairs.length;
  if (total === 0) return 'Keine Überschneidungen.';
  if (d.measured.measured === 0) return 'Noch nicht gemessen. Das zeigt erst eine Suche nach Nachbar-WLANs.';
  const rest = total - d.measured.measured;
  return `${d.measured.harmless} von ${total} Überschneidungen sind harmlos, weil sich die Stationen kaum hören`
    + (rest > 0 ? `. ${rest} noch nicht gemessen.` : '.');
}
