/**
 * choiceModel.ts — types and wording of "which device is not on its best
 * router" (docs/router-choice.md). Pure: no React, no network. Both views
 * read the same answer of GET …/enterprise/wifi/router_choice.
 */

export type Tone = 'ok' | 'warn' | 'bad' | 'unknown';
export type Kind = 'better' | 'restless' | 'weak';

export interface ChoiceDevice {
  name: string | null;
  /** Last two groups of the MAC; the whole address is never sent. */
  id: string;
  kind: Kind;
  router: string;
  band: string | null;
  signal_dbm: number;
  better_router: string | null;
  better_dbm: number | null;
  /** Another router could be compared for this device. */
  compared: boolean;
  sign_ins_24h: number;
  routers: string[];
  cause: string;
  cause_router: string | null;
}

export interface ChoiceData {
  state: 'hints' | 'weak_only' | 'ok' | 'single' | 'unknown';
  routers: number;
  total: number;
  compared: number;
  counts: Record<Kind, number>;
  devices: ChoiceDevice[];
  gaps: { no_steering: string[]; two_radios: string[]; steering_nowhere: boolean };
}

export interface ChoiceApi { load: () => Promise<ChoiceData> }

export const deviceName = (d: ChoiceDevice): string => (d.name ? `${d.name} (…${d.id})` : `Unbekanntes Gerät (…${d.id})`);

export function joinNames(names: string[]): string {
  return names.length < 2 ? names.join('') : `${names.slice(0, -1).join(', ')} und ${names[names.length - 1]}`;
}

export function choiceHead(d: ChoiceData): { tone: Tone; title: string; text: string } {
  const n = d.counts.better + d.counts.restless;
  if (d.state === 'hints') {
    return {
      tone: 'warn',
      title: n === 1 ? 'Ein Gerät ist nicht gut verbunden' : `${n} Geräte sind nicht gut verbunden`,
      text: 'Ein anderer Router wäre besser, oder das Gerät meldet sich ständig neu an.',
    };
  }
  if (d.state === 'weak_only') {
    return { tone: 'ok', title: 'Kein Gerät am falschen Router gefunden', text: 'Einige Geräte haben aber schwachen Empfang.' };
  }
  if (d.state === 'ok') return { tone: 'ok', title: 'Kein Gerät am falschen Router gefunden', text: '' };
  return { tone: 'unknown', title: 'Noch keine Aussage möglich', text: 'Im Moment meldet kein Router ein Gerät im WLAN.' };
}

/** What is going on with one device, in one sentence. */
export function deviceText(d: ChoiceDevice): string {
  if (d.kind === 'better') return `Verbunden mit „${d.router}“, bei „${d.better_router}“ wäre der Empfang deutlich besser.`;
  if (d.kind === 'restless') {
    return d.routers.length > 1
      ? `Springt zwischen ${joinNames(d.routers)}: ${d.sign_ins_24h} Anmeldungen in 24 Stunden.`
      : `Meldet sich an „${d.router}“ ständig neu an: ${d.sign_ins_24h} Anmeldungen in 24 Stunden.`;
  }
  return d.compared
    ? `Schwacher Empfang an „${d.router}“. Auch die anderen Router hören es nicht deutlich besser.`
    : `Schwacher Empfang an „${d.router}“. Ob ein anderer Router besser wäre, ist nicht gemessen.`;
}

/** What to do about it: first what the user can do alone. */
export function deviceAdvice(d: ChoiceDevice): string {
  if (d.kind === 'weak') return 'Das Gerät oder den Router etwas umstellen. Hilft das nicht, fehlt dort ein Router in der Nähe.';
  const first = 'WLAN am Gerät kurz aus- und wieder einschalten.';
  switch (d.cause) {
    case 'no_steering':
      return `${first} Kommt es wieder: Auf „${d.cause_router}“ fehlt der Dienst, der Geräte zum besseren Router schickt.`;
    case 'two_radios':
      return `${first} Kommt es wieder: „${d.cause_router}“ sendet dasselbe WLAN doppelt, ein Sender davon kann aus.`;
    case 'no_hint':
      return `${first} In diesem WLAN sagen die Router den Geräten nicht, wo es besser ist.`;
    case 'device':
      return `${first} Die Router geben ihm Hinweise, aber das Gerät entscheidet selbst.`;
    default:
      return first;
  }
}

/** Who has to act: the routers' settings or the device. For "Experte". */
export function causeLabel(d: ChoiceDevice): string {
  switch (d.cause) {
    case 'no_steering': return `Router: usteer fehlt auf ${d.cause_router}`;
    case 'two_radios': return `Router: gleiches Netz auf zwei Funkmodulen, ${d.cause_router}`;
    case 'no_hint': return `Router: 802.11v aus, ${d.cause_router}`;
    case 'device': return 'Gerät: bekommt Hinweise, bleibt trotzdem';
    case 'position': return 'Standort: schwacher Empfang';
    default: return 'Unklar';
  }
}

export const kindLabel = (kind: Kind): string => (
  kind === 'better' ? 'Besserer Router da' : kind === 'restless' ? 'Meldet sich oft neu an' : 'Schwacher Empfang'
);

/** What is missing at the routers, whether or not a device shows it now. */
export function gapTexts(g: ChoiceData['gaps']): string[] {
  const out: string[] = [];
  if (g.steering_nowhere) {
    out.push('Auf keinem Router läuft usteer. Der Dienst schickt Geräte zum besseren Router. Ohne ihn entscheidet jedes Gerät allein.');
  }
  if (g.no_steering.length > 0) {
    out.push(`usteer fehlt auf ${joinNames(g.no_steering)}. Die anderen Router können Geräte nicht dorthin schicken, und von dort wird kein Gerät weitergeschickt.`);
  }
  if (g.two_radios.length > 0) {
    out.push(`Dasselbe Netz läuft auf zwei Funkmodulen desselben Bands: ${joinNames(g.two_radios)}. Manche Geräte springen dann zwischen beiden.`);
  }
  return out;
}

export const comparedText = (d: ChoiceData): string => (
  `Für ${d.compared} von ${d.total} Geräten ist der Empfang auch an einem anderen Router gemessen. Bei den übrigen ist offen, ob ein anderer Router besser wäre.`
);

export const bandName = (band: string | null): string => (
  band === '2.4g' ? '2,4 GHz' : band === '5g' ? '5 GHz' : band === '6g' ? '6 GHz' : '–'
);
