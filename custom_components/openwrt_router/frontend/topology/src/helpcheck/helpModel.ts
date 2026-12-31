/**
 * helpModel.ts — "Mein Internet geht nicht": the answer in plain words.
 *
 * The backend decides (internet_help.py), this file only words it. The one
 * thing decided here is what the backend cannot say: it does not answer at all.
 * No React, no DOM: node --test imports it.
 */

export type HelpTone = 'ok' | 'warn' | 'bad' | 'unknown';

export interface HelpStep {
  id: string;
  state: string;
  place?: string;
  router?: string | null;
  weak?: boolean;
  /** Router and place are from before a failed poll. */
  stale?: boolean;
  /** Last reception in dBm, only with `stale`. */
  last_signal?: number | null;
  paused?: boolean;
  online?: boolean | null;
  down?: string[];
  total?: number;
  value?: string;
}

export interface HelpOutage { start: number; end: number | null; ongoing: boolean }

export interface HelpResult {
  cause: string;
  names: string[];
  steps: HelpStep[];
  outage: HelpOutage | null;
}

export interface HelpApi {
  /** Does this browser reach the internet? Two addresses, nothing personal in the request. */
  deviceOnline(): Promise<boolean>;
  check(deviceOnline: boolean): Promise<HelpResult>;
}

export interface HelpAnswer {
  tone: HelpTone;
  /** The one sentence. */
  title: string;
  /** What to do, in this order. */
  todo: string[];
}

const RESTART_MODEM = 'Ziehe den Stecker des Modems, warte 10 Sekunden und stecke ihn wieder ein. Danach dasselbe mit dem Hauptrouter. Warte dann 5 Minuten.';
const CALL_PROVIDER = 'Geht es danach nicht, rufe deinen Internetanbieter an. Du kannst ihm die Datei aus dem „Internet-Protokoll“ schicken.';
/** Pulling the plug is the last step, and never while firmware is being installed. */
const UNPLUG_IF_NO_UPDATE = 'Hilft das nicht und läuft dort kein Update: Stecker ziehen, 10 Sekunden warten, wieder einstecken. Warte dann 5 Minuten.';
const WIFI_AGAIN = 'Schalte am Gerät das WLAN aus und wieder ein.';

/** Causes with a working internet at home. */
const AT_HOME_OK = ['ok', 'device', 'weak', 'paused', 'outside', 'ha_offline', 'main_silent', 'slow'];

export function quoted(names: readonly string[]): string {
  return names.map(n => `„${n}“`).join(', ');
}

export function helpAnswer({ cause, names }: Pick<HelpResult, 'cause' | 'names'>): HelpAnswer {
  switch (cause) {
    case 'ok':
      return {
        tone: 'ok', title: 'Zu Hause läuft alles: WLAN, Router und Internet sind in Ordnung.',
        todo: [
          'Klappt es an einem anderen Gerät nicht, schalte dort das WLAN aus und wieder ein oder starte es neu.',
          'Geht nur eine Seite oder App nicht, hat wahrscheinlich ihr Anbieter eine Störung.',
        ],
      };
    case 'device':
      return {
        tone: 'bad', title: 'Es liegt an diesem Gerät. Das Internet zu Hause läuft.',
        todo: [WIFI_AGAIN, 'Schalte VPN und Werbeblocker auf dem Gerät aus.', 'Starte das Gerät neu.'],
      };
    case 'paused':
      return {
        tone: 'bad', title: 'Für dieses Gerät ist das Internet gerade pausiert.',
        todo: ['Die Pause lässt sich hier unter „Internet-Pause“ beenden, wenn du das darfst. Sonst frage den, der sie eingeschaltet hat.'],
      };
    case 'outside':
      return {
        tone: 'warn', title: 'Dein Gerät ist gerade nicht in deinem Heimnetz. Zu Hause läuft das Internet.',
        todo: ['Bist du zu Hause, schalte am Gerät das WLAN ein und wähle dein WLAN.', 'Bist du unterwegs, liegt es am Mobilfunk oder am fremden WLAN.'],
      };
    case 'weak':
      return {
        tone: 'warn', title: 'Dein Gerät hat schlechten WLAN-Empfang. Das Internet selbst läuft.',
        todo: [
          names.length > 0 ? `Geh näher an den Router ${quoted(names)}.` : 'Geh näher an einen Router.',
          'Ist ein anderer Router näher, schalte das WLAN am Gerät aus und wieder ein. Dann sucht es sich den besseren.',
        ],
      };
    case 'wifi_off':
      return {
        tone: 'bad', title: 'Das WLAN ist ausgeschaltet. Das Internet selbst läuft.',
        todo: ['Schalte das WLAN in Home Assistant wieder ein oder bitte den Administrator darum.', 'Kommt dein WLAN von einem anderen Gerät, prüfe, ob dieses Strom hat.'],
      };
    case 'router_down':
      return {
        tone: 'bad',
        title: names.length === 1
          ? `Der Router ${quoted(names)} antwortet nicht. Das Internet selbst läuft.`
          : `Diese Router antworten nicht: ${quoted(names)}. Das Internet selbst läuft.`,
        todo: [
          'Prüfe dort Strom und Kabel.',
          UNPLUG_IF_NO_UPDATE,
          'Bis dahin geh näher an einen anderen Router.',
        ],
      };
    case 'main_down':
      return {
        tone: 'bad',
        title: names.length > 0 ? `Der Hauptrouter ${quoted(names)} antwortet nicht.` : 'Der Hauptrouter antwortet nicht.',
        todo: [
          'Prüfe, ob er Strom hat und seine Lampen leuchten.',
          UNPLUG_IF_NO_UPDATE,
        ],
      };
    case 'all_routers_down':
      return {
        tone: 'bad', title: 'Kein Router antwortet.',
        todo: [
          'Prüfe, ob der Strom ausgefallen oder eine Steckdosenleiste aus ist.',
          'Laufen alle Router, prüfe das Netzwerkkabel am Gerät, auf dem Home Assistant läuft.',
          UNPLUG_IF_NO_UPDATE,
        ],
      };
    case 'line_down':
      return {
        tone: 'bad', title: 'Dein Router läuft, bekommt aber keine Verbindung zum Internetanbieter.',
        todo: ['Prüfe das Kabel zwischen Router und Modem oder Anschlussdose.', RESTART_MODEM, CALL_PROVIDER],
      };
    case 'provider':
      return {
        tone: 'bad', title: 'Es liegt wahrscheinlich am Internetanbieter: Dein Router ist verbunden, aber aus dem Internet kommt keine Antwort.',
        todo: ['Warte ein paar Minuten, viele Störungen gehen von selbst vorbei.', RESTART_MODEM, CALL_PROVIDER],
      };
    case 'no_answer':
      return {
        tone: 'bad', title: 'Aus dem Internet kommt keine Antwort.',
        todo: [RESTART_MODEM, CALL_PROVIDER],
      };
    case 'dns':
      return {
        tone: 'bad', title: 'Das Internet ist da, aber der Router findet keine Internetseiten.',
        todo: [
          'Starte den Hauptrouter neu: Stecker ziehen, 10 Sekunden warten, wieder einstecken.',
          'Bleibt es so, bitte den Administrator, den DNS-Server im Hauptrouter zu prüfen.',
        ],
      };
    case 'ha_offline':
      return {
        tone: 'warn', title: 'Das Internet läuft. Nur Home Assistant selbst kommt nicht hinaus.',
        todo: [
          'Dein Handy und andere Geräte sind davon nicht betroffen.',
          'Bitte den Administrator, die Netzwerk-Einstellungen von Home Assistant zu prüfen. Oft hilft ein Neustart.',
        ],
      };
    case 'update_running':
      return {
        tone: 'warn',
        title: names.length === 1
          ? `Der Router ${quoted(names)} wird gerade aktualisiert und antwortet deshalb nicht.`
          : `Diese Router werden gerade aktualisiert und antworten deshalb nicht: ${quoted(names)}.`,
        todo: [
          'Warte, bis das Update fertig ist. Das dauert meist 5 bis 10 Minuten.',
          'Trenne den Router so lange nicht vom Strom. Das kann ihn unbrauchbar machen.',
        ],
      };
    case 'main_silent':
      return {
        tone: 'warn', title: 'Das Internet läuft, aber der Hauptrouter antwortet Home Assistant nicht.',
        todo: ['Wurde er gerade neu gestartet, warte 5 Minuten.', 'Bleibt es so, sage dem Administrator Bescheid.'],
      };
    case 'slow':
      return {
        tone: 'warn', title: 'Das Internet läuft, reagiert aber gerade langsam.',
        todo: ['Oft lädt ein anderes Gerät gerade viel. Das steht unter „Internet-Nutzung“.', 'Meist gibt sich das von selbst.'],
      };
    case 'no_router':
      return {
        tone: 'unknown', title: 'Gerade antwortet kein Router, deshalb lässt sich nichts prüfen.',
        todo: [],
      };
    case 'unclear':
    default:
      return {
        tone: 'unknown', title: 'Es lässt sich nicht sicher sagen, woran es liegt.',
        todo: [RESTART_MODEM, CALL_PROVIDER],
      };
  }
}

/** Home Assistant did not answer: only what this device sees itself. */
export function unreachableAnswer(connected: boolean, online: boolean): HelpAnswer {
  if (!connected) {
    return {
      tone: 'bad', title: 'Dein Gerät ist mit keinem Netz verbunden.',
      todo: ['Schalte am Gerät den Flugmodus aus und das WLAN ein.', 'Wähle dein WLAN aus und prüfe dann noch einmal.'],
    };
  }
  if (online) {
    return {
      tone: 'warn', title: 'Dein Gerät hat Internet, erreicht aber Home Assistant nicht.',
      todo: [
        'Bist du zu Hause, prüfe, ob dein Gerät im WLAN ist und nicht nur mobile Daten nutzt.',
        'Bist du unterwegs, ist zu Hause vielleicht das Internet oder der Strom weg.',
      ],
    };
  }
  return {
    tone: 'bad', title: 'Dein Gerät erreicht weder das Internet noch Home Assistant.',
    todo: [WIFI_AGAIN, 'Hilft das nicht, prüfe, ob der Hauptrouter Strom hat und seine Lampen leuchten.'],
  };
}

const clock = (at: number): string =>
  new Date(at * 1000).toLocaleTimeString('de-DE', { hour: '2-digit', minute: '2-digit' });

/** What else is worth knowing, below the sentence. */
export function helpHints(result: HelpResult): string[] {
  const hints: string[] = [];
  const atHome = AT_HOME_OK.includes(result.cause);
  const { outage } = result;
  if (outage?.ongoing && !atHome) hints.push(`Das Internet ist seit ${clock(outage.start)} Uhr weg.`);
  if (outage && !outage.ongoing && outage.end !== null && atHome) {
    hints.push(`Vorhin war das Internet kurz weg: von ${clock(outage.start)} bis ${clock(outage.end)} Uhr.`);
  }
  const internet = result.steps.find(s => s.id === 'internet');
  if (internet?.state === 'bad' && result.steps.some(s => s.id === 'device' && s.online === true)) {
    hints.push('Dein Gerät kommt trotzdem ins Internet, wahrscheinlich über mobile Daten.');
  }
  return hints;
}

const STEP_LABEL: Record<string, string> = {
  device: 'Dieses Gerät', wifi: 'WLAN', router: 'Router', internet: 'Internet',
};

function deviceText(s: HelpStep): string {
  if (s.paused) return 'Internet pausiert';
  if (s.place === 'outside') return 'nicht im Heimnetz';
  // An old place is said as old; its reception was not measured again.
  const place = s.place === 'wifi' && s.stale
    ? (s.router ? `zuletzt im WLAN von „${s.router}“, Empfang nicht neu gemessen` : 'zuletzt im WLAN, Empfang nicht neu gemessen')
    : s.place === 'wifi'
    ? (s.router ? `im WLAN von „${s.router}“` : 'im WLAN')
    : s.place === 'home' ? 'im Heimnetz' : null;
  const finding = s.weak ? 'schlechter Empfang' : s.online === true ? 'kommt ins Internet' : s.online === false ? 'kommt nicht ins Internet' : null;
  return [place, finding].filter(Boolean).join(', ') || 'nicht erkannt';
}

const WIFI_TEXT: Record<string, string> = { ok: 'eingeschaltet', warn: 'ausgeschaltet', bad: 'ausgeschaltet', unknown: 'nicht prüfbar' };

const INTERNET_TEXT: Record<string, string> = {
  ok: 'läuft',
  slow: 'läuft, aber langsam',
  no_names: 'läuft, aber der Router findet keine Internetseiten',
  router_only: 'läuft, vom Router aus geprüft',
  hidden: 'nicht prüfbar, solange der Router schweigt',
  line_down: 'keine Verbindung zum Anbieter',
  provider: 'keine Antwort',
  no_answer: 'keine Antwort',
};

export interface StepView { id: string; tone: HelpTone; label: string; text: string }

export function stepView(s: HelpStep): StepView {
  const down = s.down ?? [];
  const text = s.id === 'device' ? deviceText(s)
    : s.id === 'wifi' ? WIFI_TEXT[s.state] ?? 'nicht prüfbar'
      : s.id === 'router' ? (down.length === 0 ? 'alle antworten' : `keine Antwort von ${quoted(down)}`)
        : INTERNET_TEXT[s.value ?? ''] ?? 'nicht prüfbar';
  const tone = (['ok', 'warn', 'bad'] as const).find(t => t === s.state) ?? 'unknown';
  return { id: s.id, tone, label: STEP_LABEL[s.id] ?? s.id, text };
}
