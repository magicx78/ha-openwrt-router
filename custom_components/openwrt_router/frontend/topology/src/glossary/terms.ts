/**
 * terms.ts — every technical term the panel explains, in one place.
 *
 * Plain data and pure functions: no React, no DOM, so the dashboard cards can
 * use it too. `labels` are the exact German labels under which the panel shows
 * a term; a label listed here becomes tappable wherever <TermLabel> renders it.
 * Rules for the texts: docs/panel-glossary.md.
 */

export type Lang = 'de' | 'en';

export interface TermText {
  title: string;
  /** What it is, in everyday words. */
  text: string;
  /** What it means for the reader: a good value, or what to do. */
  tip?: string;
}

interface TermEntry {
  labels: readonly string[];
  see?: readonly string[];
  de: TermText;
  en: TermText;
}

const TERMS = {
  // ── WLAN ────────────────────────────────────────────────────────────────
  dbm: {
    labels: ['dBm'],
    see: ['signal', 'noise'],
    de: {
      title: 'dBm',
      text: 'Die Einheit für die Empfangsstärke im WLAN. Die Zahl ist immer negativ: Je näher sie an 0 liegt, desto besser ist der Empfang.',
      tip: 'Bis −65 ist gut, bis −75 mittel, darunter schwach. −50 ist also besser als −80.',
    },
    en: {
      title: 'dBm',
      text: 'The unit for Wi-Fi signal strength. The number is always negative: the closer to 0, the better the signal.',
      tip: 'Down to −65 is good, down to −75 is fair, below that is weak. So −50 is better than −80.',
    },
  },
  signal: {
    labels: ['Signal', 'Qualität', 'Empfang', 'Signalqualität', 'Signal (Mittel)', 'Signal Ø', 'Schwaches Signal', 'WLAN Signal'],
    see: ['dbm', 'band'],
    de: {
      title: 'Signal',
      text: 'Wie gut sich Gerät und Router per Funk hören. Wände, Decken, Metall und Entfernung machen das Signal schwächer.',
      tip: 'Bei schwachem Signal hilft es, näher an den Router zu gehen oder ihn freier aufzustellen.',
    },
    en: {
      title: 'Signal',
      text: 'How well the device and the router hear each other by radio. Walls, ceilings, metal and distance weaken the signal.',
      tip: 'If it is weak, move closer to the router or place the router more in the open.',
    },
  },
  rssi: {
    labels: [],
    see: ['dbm', 'signal'],
    de: {
      title: 'RSSI',
      text: 'Der technische Name für die Empfangsstärke: wie stark der Router ein Gerät hört, gemessen in dBm.',
      tip: 'Bis −65 dBm ist gut, bis −75 dBm mittel, darunter schwach.',
    },
    en: {
      title: 'RSSI',
      text: 'The technical name for signal strength: how strongly the router hears a device, measured in dBm.',
      tip: 'Down to −65 dBm is good, down to −75 dBm is fair, below that is weak.',
    },
  },
  band: {
    labels: ['Band', 'Funk', 'Funkband'],
    see: ['channel', 'signal'],
    de: {
      title: 'Funkband',
      text: 'WLAN sendet auf 2,4, 5 oder 6 GHz. 2,4 GHz reicht weiter und kommt besser durch Wände, 5 und 6 GHz sind schneller, aber mit weniger Reichweite.',
      tip: 'Für Fernseher und Laptop ist 5 GHz meist besser, für Sensoren und Steckdosen reicht 2,4 GHz.',
    },
    en: {
      title: 'Radio band',
      text: 'Wi-Fi uses 2.4, 5 or 6 GHz. 2.4 GHz reaches further and gets through walls better; 5 and 6 GHz are faster but have less range.',
      tip: '5 GHz usually suits TVs and laptops, 2.4 GHz is enough for sensors and smart plugs.',
    },
  },
  channel: {
    labels: ['Kanal'],
    see: ['channel-conflict', 'channel-width', 'band'],
    de: {
      title: 'Kanal',
      text: 'Ein Funkband ist in Kanäle geteilt, wie Fahrspuren auf einer Straße. Senden mehrere Router auf demselben Kanal, müssen sie sich abwechseln.',
      tip: 'Router, die sich gegenseitig empfangen, laufen am besten auf verschiedenen Kanälen.',
    },
    en: {
      title: 'Channel',
      text: 'A radio band is divided into channels, like lanes on a road. Routers that send on the same channel have to take turns.',
      tip: 'Routers within reach of each other work best on different channels.',
    },
  },
  'channel-width': {
    labels: ['Breite'],
    see: ['channel', 'channel-conflict'],
    de: {
      title: 'Kanalbreite',
      text: 'Wie viel Platz das WLAN im Funkband belegt, in MHz. Breiter ist schneller, stört sich aber leichter mit Nachbarn.',
      tip: 'Üblich sind 20 MHz bei 2,4 GHz und 80 MHz bei 5 GHz.',
    },
    en: {
      title: 'Channel width',
      text: 'How much room the Wi-Fi takes up in the radio band, in MHz. Wider is faster, but it clashes with neighbours more easily.',
      tip: '20 MHz on 2.4 GHz and 80 MHz on 5 GHz are common.',
    },
  },
  'channel-conflict': {
    labels: ['Kanalkonflikte', 'Vermeidbar', 'Unvermeidbar'],
    see: ['channel', 'airtime'],
    de: {
      title: 'Kanalkonflikt',
      text: 'Zwei Funkteile nutzen denselben oder einen überlappenden Kanal und können sich gegenseitig bremsen. „Vermeidbar“ heißt: Mit einer anderen Kanalverteilung wäre er weg. „Unvermeidbar“ heißt: In diesem Band reichen die Kanäle nicht für alle.',
    },
    en: {
      title: 'Channel conflict',
      text: 'Two radios use the same or an overlapping channel and can slow each other down. “Avoidable” means a different choice of channels would remove it. “Unavoidable” means the band does not have enough channels for everyone.',
    },
  },
  airtime: {
    labels: ['Auslastung', 'Airtime des größten Clients'],
    see: ['channel', 'retry'],
    de: {
      title: 'Funkzeit (Airtime)',
      text: 'Auf einem Kanal kann immer nur einer senden. Die Funkzeit sagt, wie viel Prozent der Zeit der Kanal belegt ist oder wie viel davon ein Gerät verbraucht.',
      tip: 'Ist der Kanal fast dauernd belegt, wird das WLAN für alle langsam, auch bei gutem Empfang.',
    },
    en: {
      title: 'Airtime',
      text: 'Only one device at a time can send on a channel. Airtime is the share of time the channel is busy, or the share one device uses.',
      tip: 'If the channel is busy almost all the time, Wi-Fi gets slow for everyone, even with a good signal.',
    },
  },
  noise: {
    labels: ['Noise'],
    see: ['dbm', 'signal'],
    de: {
      title: 'Rauschen (Noise)',
      text: 'Die Funkstörung, die immer da ist, etwa durch andere Geräte. Das WLAN-Signal muss deutlich stärker sein als dieses Rauschen.',
      tip: 'Hier ist weiter weg von 0 besser: −95 dBm ist ruhig, −75 dBm ist laut.',
    },
    en: {
      title: 'Noise',
      text: 'Radio interference that is always there, for example from other devices. The Wi-Fi signal has to be clearly stronger than the noise.',
      tip: 'Here, further from 0 is better: −95 dBm is quiet, −75 dBm is loud.',
    },
  },
  retry: {
    labels: ['Retry'],
    see: ['airtime', 'packet-loss'],
    de: {
      title: 'Wiederholungen (Retry)',
      text: 'Kommt ein Datenpaket per Funk nicht an, wird es noch einmal gesendet. Der Wert zeigt, wie oft das passiert.',
      tip: 'Einige Wiederholungen sind normal. Viele deuten auf Störungen oder schwachen Empfang hin.',
    },
    en: {
      title: 'Retries',
      text: 'When a data packet does not arrive over the air, it is sent again. This shows how often that happens.',
      tip: 'Some retries are normal. Many point to interference or a weak signal.',
    },
  },
  'tx-power': {
    labels: ['Sendeleistung'],
    see: ['signal', 'roaming'],
    de: {
      title: 'Sendeleistung',
      text: 'Wie laut der Router funkt. Mehr ist nicht immer besser: Das Gerät muss auch zurück bis zum Router funken können.',
    },
    en: {
      title: 'Transmit power',
      text: 'How loudly the router sends. More is not always better: the device must also be able to reach the router in return.',
    },
  },
  ssid: {
    labels: ['SSID', 'WLAN-Netze'],
    see: ['access-point', 'roaming'],
    de: {
      title: 'SSID (WLAN-Name)',
      text: 'Der Name eines WLANs, so wie er in der WLAN-Liste am Handy steht. Ein Router kann mehrere Namen ausstrahlen, zum Beispiel einen für Gäste.',
    },
    en: {
      title: 'SSID (Wi-Fi name)',
      text: 'The name of a Wi-Fi network as it appears in the list on your phone. One router can offer several names, for example one for guests.',
    },
  },
  wpa: {
    labels: [],
    see: ['ssid'],
    de: {
      title: 'WPA2 und WPA3',
      text: 'So ist das WLAN verschlüsselt. WPA3 ist neuer und sicherer, ältere Geräte können nur WPA2.',
      tip: 'WPA2 und WPA3 zusammen passt in den meisten Haushalten. Das alte WPA ohne Zahl braucht kaum noch ein Gerät.',
    },
    en: {
      title: 'WPA2 and WPA3',
      text: 'This is how the Wi-Fi is encrypted. WPA3 is newer and safer, older devices only know WPA2.',
      tip: 'WPA2 and WPA3 together suits most homes. Hardly any device still needs the old WPA without a number.',
    },
  },
  roaming: {
    labels: ['Roaming', 'Roaming rein', 'Roaming-Historie der Clients', 'Flattern'],
    see: ['access-point', 'signal', 'ssid'],
    de: {
      title: 'Roaming',
      text: 'Ein Gerät wechselt beim Herumlaufen von einem Router zum nächsten, ohne dass du etwas tun musst. Ob und wann es wechselt, entscheidet meist das Gerät selbst.',
      tip: 'Springt ein Gerät ständig hin und her („Flattern“), empfängt es oft zwei Router ähnlich stark.',
    },
    en: {
      title: 'Roaming',
      text: 'A device moves from one router to the next as you walk around, without you doing anything. The device itself usually decides whether and when to switch.',
      tip: 'If a device keeps jumping back and forth, it often hears two routers about equally well.',
    },
  },
  'neighbour-wifi': {
    labels: ['WLANs der Nachbarn'],
    see: ['channel', 'mesh'],
    de: {
      title: 'WLANs der Nachbarn',
      text: 'Fremde WLANs in Reichweite teilen sich die Kanäle mit dem eigenen. Viele starke Nachbarn auf einem Kanal machen ihn langsamer.',
      tip: 'Ein Administrator kann danach suchen lassen. Namen und Adressen der Nachbarn werden nicht gespeichert.',
    },
    en: {
      title: 'Neighbour Wi-Fi networks',
      text: 'Other Wi-Fi networks in range share the channels with yours. Many strong neighbours on one channel slow it down.',
      tip: 'An administrator can start a search. Names and addresses of the neighbours are not stored.',
    },
  },
  'way-back': {
    labels: ['Rückweg'],
    see: ['channel'],
    de: {
      title: 'Rückweg',
      text: 'Der Kanal, auf den ein Funkmodul zurückgestellt wird, wenn es nach einem Wechsel nicht wie erwartet wieder da ist.',
    },
    en: {
      title: 'Way back',
      text: 'The channel a radio is set back to when it does not come up as expected after a change.',
    },
  },
  mesh: {
    labels: ['Mesh', 'Mesh-Paare', 'Mesh (802.11s)'],
    see: ['uplink', 'access-point'],
    de: {
      title: 'Mesh',
      text: 'Mehrere Router bilden zusammen ein Netz und sind untereinander per Funk statt per Kabel verbunden.',
      tip: 'Ein Mesh-Paar muss auf demselben Kanal funken, das ist kein Fehler. Ein Kabel ist trotzdem schneller.',
    },
    en: {
      title: 'Mesh',
      text: 'Several routers form one network and are linked to each other by radio instead of by cable.',
      tip: 'A mesh pair has to share a channel; that is not a fault. A cable is still faster.',
    },
  },
  reconnect: {
    labels: ['Reconnects', 'Abbrüche je Klasse', 'Letzter Abbruch', 'Grund letzter Abbruch'],
    see: ['signal', 'availability'],
    de: {
      title: 'Abbruch und Neuverbindung (Reconnect)',
      text: 'Ein Gerät hat die WLAN-Verbindung verloren und sich neu angemeldet.',
      tip: 'Handys tun das zum Stromsparen oft von selbst. Auffällig ist es bei Geräten, die immer am selben Platz stehen.',
    },
    en: {
      title: 'Drop and reconnect',
      text: 'A device lost its Wi-Fi connection and signed in again.',
      tip: 'Phones often do this by themselves to save power. It stands out on devices that never move.',
    },
  },
  // ── Devices and addresses ───────────────────────────────────────────────
  gateway: {
    labels: ['Gateway'],
    see: ['wan', 'access-point'],
    de: {
      title: 'Gateway (Hauptrouter)',
      text: 'Der Router, über den das ganze Netz ins Internet geht. Fällt er aus, haben alle Geräte kein Internet.',
    },
    en: {
      title: 'Gateway (main router)',
      text: 'The router that connects the whole network to the internet. If it fails, no device has internet.',
    },
  },
  'access-point': {
    labels: ['Access Point', 'Access Points', 'AP'],
    see: ['gateway', 'uplink', 'ssid'],
    de: {
      title: 'Access Point (AP)',
      text: 'Ein Gerät, das WLAN ausstrahlt. Mehrere davon sorgen dafür, dass der Empfang im ganzen Haus reicht.',
    },
    en: {
      title: 'Access point (AP)',
      text: 'A device that provides Wi-Fi. Several of them make sure the signal reaches the whole house.',
    },
  },
  client: {
    labels: ['Client', 'Clients', 'Clients gesamt', 'Aktive Clients', 'CLIENTS NACH TYP'],
    see: ['access-point', 'mac'],
    de: {
      title: 'Client',
      text: 'Ein Gerät, das dein Netz benutzt: Handy, Laptop, Fernseher, Steckdose. Router zählen nicht dazu.',
    },
    en: {
      title: 'Client',
      text: 'A device that uses your network: phone, laptop, TV, smart plug. Routers do not count.',
    },
  },
  ip: {
    labels: ['IP', 'IP-Adresse', 'LAN IP', 'Management-IP'],
    see: ['dhcp', 'wan-ip', 'mac'],
    de: {
      title: 'IP-Adresse',
      text: 'Die Hausnummer eines Geräts im Netz, damit Daten dort ankommen. Der Router vergibt sie meist automatisch, sie kann sich ändern.',
    },
    en: {
      title: 'IP address',
      text: 'A device’s house number in the network, so data arrives in the right place. The router usually assigns it automatically, and it can change.',
    },
  },
  'wan-ip': {
    labels: ['WAN IP', 'WAN-IP'],
    see: ['wan', 'ddns', 'ip'],
    de: {
      title: 'WAN-IP',
      text: 'Die Adresse, die dein Hauptrouter auf der Internetseite hat. Bei vielen Anschlüssen ändert sie sich von Zeit zu Zeit.',
      tip: 'Zeige sie nicht öffentlich: Sie gehört zu deinem Anschluss.',
    },
    en: {
      title: 'WAN IP',
      text: 'The address your main router has on the internet side. On many connections it changes from time to time.',
      tip: 'Do not post it publicly: it belongs to your connection.',
    },
  },
  mac: {
    labels: ['MAC', 'MAC-Adresse', 'Nachbar-MAC'],
    see: ['ip'],
    de: {
      title: 'MAC-Adresse',
      text: 'Die Seriennummer eines Netzwerkanschlusses, zum Beispiel 02:00:5e:10:00:01. Daran erkennt das Netz ein Gerät wieder.',
      tip: 'Handys benutzen oft eine erfundene, „private“ MAC-Adresse. Dann ist der Hersteller nicht erkennbar.',
    },
    en: {
      title: 'MAC address',
      text: 'The serial number of a network interface, for example 02:00:5e:10:00:01. The network uses it to recognise a device.',
      tip: 'Phones often use a made-up “private” MAC address. The manufacturer then cannot be identified.',
    },
  },
  hostname: {
    labels: ['Hostname', 'Name im Netzwerk'],
    see: ['ip', 'mac'],
    de: {
      title: 'Hostname',
      text: 'Der Name, mit dem sich ein Gerät selbst im Netz meldet. Manche Geräte melden nur eine technische Bezeichnung oder gar keinen Namen.',
    },
    en: {
      title: 'Hostname',
      text: 'The name a device gives itself in the network. Some devices report only a technical label or no name at all.',
    },
  },
  dhcp: {
    labels: ['Lease bis', 'DHCP', 'DHCP-Fehler'],
    see: ['ip'],
    de: {
      title: 'DHCP und Lease',
      text: 'DHCP ist der Dienst im Router, der Geräten automatisch eine IP-Adresse gibt. Die Adresse ist nur geliehen (Lease) und wird vor Ablauf von selbst verlängert.',
    },
    en: {
      title: 'DHCP and lease',
      text: 'DHCP is the service in the router that gives devices an IP address automatically. The address is on loan (lease) and is renewed by itself before it runs out.',
    },
  },
  // ── Cables, ports, network areas ────────────────────────────────────────
  wan: {
    labels: ['WAN', 'WAN Aktivität', 'WAN Traffic', 'WAN-TRAFFIC', 'WAN jetzt', 'Anteil am WAN', 'Bezug zum WAN'],
    see: ['lan', 'gateway', 'rx-tx'],
    de: {
      title: 'WAN',
      text: 'Die Internetseite des Routers. Was über das WAN läuft, geht ins Internet oder kommt von dort.',
    },
    en: {
      title: 'WAN',
      text: 'The internet side of the router. Whatever goes over the WAN goes to the internet or comes from it.',
    },
  },
  lan: {
    labels: ['LAN'],
    see: ['wan', 'port'],
    de: {
      title: 'LAN',
      text: 'Dein eigenes Netz zu Hause, im engeren Sinn der Teil mit Kabeln. Daten zwischen zwei Geräten zu Hause bleiben im LAN.',
    },
    en: {
      title: 'LAN',
      text: 'Your own network at home, more narrowly the part with cables. Data between two devices at home stays in the LAN.',
    },
  },
  vlan: {
    labels: ['VLAN', 'VLANs', 'Zwischen VLANs'],
    see: ['trunk', 'port'],
    de: {
      title: 'VLAN',
      text: 'Ein abgetrennter Bereich im selben Netz, als hättest du mehrere Netze auf denselben Kabeln. So lassen sich zum Beispiel Gäste oder Kameras vom Rest trennen.',
      tip: 'Geräte in verschiedenen VLANs erreichen sich nur, wenn der Router es erlaubt.',
    },
    en: {
      title: 'VLAN',
      text: 'A separate area within the same network, as if you had several networks on the same cables. It can keep guests or cameras apart from the rest, for example.',
      tip: 'Devices in different VLANs reach each other only if the router allows it.',
    },
  },
  trunk: {
    labels: ['Trunk'],
    see: ['vlan', 'port'],
    de: {
      title: 'Trunk',
      text: 'Ein Kabel, das mehrere VLANs gleichzeitig trägt. Üblich zwischen Router, Switch und Access Points.',
    },
    en: {
      title: 'Trunk',
      text: 'One cable that carries several VLANs at once. Common between router, switch and access points.',
    },
  },
  port: {
    labels: ['Port', 'Ports', 'Port/Interface', 'Port (lokal ↔ remote)', 'Remote Port-ID'],
    see: ['link-speed', 'interface'],
    de: {
      title: 'Port',
      text: 'Eine Buchse für ein Netzwerkkabel am Router oder Switch. „Link“ heißt: Kabel steckt und am anderen Ende antwortet ein Gerät.',
    },
    en: {
      title: 'Port',
      text: 'A socket for a network cable on the router or switch. “Link” means the cable is plugged in and a device answers at the other end.',
    },
  },
  interface: {
    labels: ['Auslastung der Schnittstellen'],
    see: ['port', 'vlan'],
    de: {
      title: 'Schnittstelle (Interface)',
      text: 'Ein Anschluss des Routers aus Sicht seiner Software: eine Kabelbuchse, ein WLAN oder ein VLAN. Namen wie „lan1“ oder „br-lan“ kommen direkt vom Router.',
    },
    en: {
      title: 'Interface',
      text: 'A connection as the router’s software sees it: a cable socket, a Wi-Fi network or a VLAN. Names such as “lan1” or “br-lan” come straight from the router.',
    },
  },
  'port-forward': {
    labels: ['Portfreigaben'],
    see: ['upnp', 'wan-ip'],
    de: {
      title: 'Portfreigabe',
      text: 'Eine Tür im Router: Anfragen aus dem Internet an eine bestimmte Nummer (Port) lässt er zu einem Gerät im Heimnetz durch.',
      tip: 'Jede Freigabe ist auch für Fremde offen. Lass nur an, was du wirklich brauchst.',
    },
    en: {
      title: 'Port forwarding',
      text: 'A door in the router: requests from the internet to a certain number (port) are let through to a device in the home network.',
      tip: 'Every door is open to strangers too. Keep only what you really need.',
    },
  },
  upnp: {
    labels: ['UPnP'],
    see: ['port-forward'],
    de: {
      title: 'UPnP',
      text: 'Damit öffnen sich Geräte selbst einen Zugang aus dem Internet, ohne zu fragen. Spielkonsolen und Telefonie nutzen das.',
      tip: 'Bequem, aber auch Schadsoftware kann es nutzen. Wer es nicht braucht, schaltet es am Router aus.',
    },
    en: {
      title: 'UPnP',
      text: 'It lets devices open a way in from the internet by themselves, without asking. Game consoles and phone services use it.',
      tip: 'Handy, but malware can use it too. If you do not need it, switch it off on the router.',
    },
  },
  'link-speed': {
    labels: ['Link-Speed', 'Speed', 'Link'],
    see: ['port', 'rx-tx'],
    de: {
      title: 'Verbindungstempo (Link-Speed)',
      text: 'Das Höchsttempo, auf das sich zwei Geräte am Kabel geeinigt haben. Es sagt nicht, wie viel gerade übertragen wird.',
      tip: '1000 Mbit/s ist üblich. Nur 100 Mbit/s liegt oft an einem alten Gerät oder einem beschädigten Kabel.',
    },
    en: {
      title: 'Link speed',
      text: 'The top speed two devices have agreed on over the cable. It does not say how much is being transferred right now.',
      tip: '1000 Mbit/s is common. Only 100 Mbit/s is often caused by an old device or a damaged cable.',
    },
  },
  uplink: {
    labels: ['Uplink', 'Router-Uplink', 'Backhaul', 'Uplink-Port'],
    see: ['mesh', 'lldp', 'access-point'],
    de: {
      title: 'Uplink (Backhaul)',
      text: 'Die Verbindung eines Access Points zurück zum Hauptrouter, per Kabel oder per Funk. Alles, was seine Geräte laden, geht darüber.',
      tip: 'Ist der Uplink schwach, sind alle Geräte an diesem Access Point langsam.',
    },
    en: {
      title: 'Uplink (backhaul)',
      text: 'The connection from an access point back to the main router, by cable or by radio. Everything its devices load goes through it.',
      tip: 'If the uplink is weak, every device on that access point is slow.',
    },
  },
  lldp: {
    labels: ['LLDP', 'Nachbar', 'Chassis-ID'],
    see: ['uplink', 'port'],
    de: {
      title: 'LLDP',
      text: 'Router und Switches stellen sich damit gegenseitig vor: wer sie sind und an welchem Anschluss sie hängen. So weiß das Panel, welches Kabel wohin führt.',
    },
    en: {
      title: 'LLDP',
      text: 'Routers and switches use it to introduce themselves to each other: who they are and which port they use. That is how the panel knows where a cable leads.',
    },
  },
  confidence: {
    labels: ['Zuordnung', 'Vertrauen', 'Konfidenz'],
    see: ['lldp'],
    de: {
      title: 'Vertrauen in die Angabe',
      text: 'Wie sicher das Panel bei dieser Angabe ist. Manches meldet der Router direkt, anderes ist aus mehreren Hinweisen geschlossen.',
    },
    en: {
      title: 'Confidence',
      text: 'How sure the panel is about this detail. Some things come directly from the router, others are worked out from several clues.',
    },
  },
  firewall: {
    labels: ['Firewall'],
    see: ['port-forward', 'network-port'],
    de: {
      title: 'Firewall',
      text: 'Der Türsteher im Router. Sie entscheidet, welche Verbindungen aus dem Internet und zwischen deinen Netzen erlaubt sind.',
      tip: 'Von außen ist normalerweise alles zu, bis auf das, was du freigibst.',
    },
    en: {
      title: 'Firewall',
      text: 'The doorkeeper in the router. It decides which connections from the internet and between your networks are allowed.',
      tip: 'From outside, everything is normally closed except what you open.',
    },
  },
  'network-port': {
    labels: [],
    see: ['port-forward', 'firewall'],
    de: {
      title: 'Port-Nummer (TCP, UDP)',
      text: 'Eine Nummer, unter der ein Dienst auf einem Gerät erreichbar ist, wie die Türnummer in einem Haus. TCP und UDP sind zwei Arten, Daten zu schicken.',
      tip: 'Welche Nummer und Art ein Dienst braucht, steht in seiner Anleitung.',
    },
    en: {
      title: 'Port number (TCP, UDP)',
      text: 'A number under which a service on a device can be reached, like a door number in a building. TCP and UDP are two ways of sending data.',
      tip: 'The manual of a service says which number and kind it needs.',
    },
  },
  ssh: {
    labels: ['SSH-Zugang'],
    see: ['firewall'],
    de: {
      title: 'SSH',
      text: 'Ein verschlüsselter Weg, einem Router Befehle zu geben. Home Assistant nutzt ihn für das, was über die normale Abfrage nicht geht.',
      tip: 'Aus dem Internet sollte SSH nicht erreichbar sein.',
    },
    en: {
      title: 'SSH',
      text: 'An encrypted way to give a router commands. Home Assistant uses it for things the normal query cannot do.',
      tip: 'SSH should not be reachable from the internet.',
    },
  },
  acl: {
    labels: [],
    see: ['ssh', 'luci'],
    de: {
      title: 'Rechte am Router (rpcd, ACL)',
      text: 'rpcd ist der Dienst, den Home Assistant auf dem Router fragt. Die ACL ist seine Liste, was Home Assistant dort lesen und tun darf.',
      tip: 'Fehlen Rechte: In den Optionen des Routers „Zugriffsrechte auf dem Router aktuell halten“ einschalten.',
    },
    en: {
      title: 'Router permissions (rpcd, ACL)',
      text: 'rpcd is the service on the router that Home Assistant talks to. The ACL is its list of what Home Assistant may read and do there.',
      tip: 'If some are missing: switch on “Keep the access rights on the router up to date” in the options of the router.',
    },
  },
  luci: {
    labels: [],
    see: ['firmware'],
    de: {
      title: 'LuCI',
      text: 'Die eigene Bedienoberfläche des Routers im Browser. Du öffnest sie mit der Adresse des Routers.',
    },
    en: {
      title: 'LuCI',
      text: 'The router’s own control page in the browser. You open it with the address of the router.',
    },
  },
  backup: {
    labels: [],
    see: ['firmware'],
    de: {
      title: 'Backup (Sicherung)',
      text: 'Eine Kopie aller Einstellungen eines Routers. Damit lässt er sich nach einem Fehler oder Defekt wieder so einrichten wie vorher.',
      tip: 'Vor jeder größeren Änderung lohnt sich eine frische Sicherung.',
    },
    en: {
      title: 'Backup',
      text: 'A copy of all settings of a router. With it, the router can be set up as before after a mistake or a defect.',
      tip: 'A fresh backup is worth it before every larger change.',
    },
  },
  // ── VPN ─────────────────────────────────────────────────────────────────
  vpn: {
    labels: ['VPN'],
    see: ['vpn-peer', 'handshake'],
    de: {
      title: 'VPN',
      text: 'Ein verschlüsselter Tunnel durch das Internet in dein Netz. Damit erreichst du dein Zuhause von unterwegs, als wärst du dort. Das Panel zeigt Tunnel der Art WireGuard.',
    },
    en: {
      title: 'VPN',
      text: 'An encrypted tunnel through the internet into your network. It lets you reach your home while you are away as if you were there. The panel shows tunnels of the kind WireGuard.',
    },
  },
  wireguard: {
    labels: [],
    see: ['vpn', 'vpn-peer'],
    de: {
      title: 'WireGuard',
      text: 'Ein schnelles, modernes Verfahren für ein VPN. Handy und Router weisen sich mit Schlüsseln aus statt mit einem Passwort.',
    },
    en: {
      title: 'WireGuard',
      text: 'A fast, modern kind of VPN. Phone and router identify each other with keys instead of a password.',
    },
  },
  'vpn-peer': {
    labels: ['Gegenstelle'],
    see: ['vpn', 'endpoint'],
    de: {
      title: 'Gegenstelle',
      text: 'Das andere Ende eines VPN-Tunnels, etwa dein Handy, ein Laptop oder der Router an einem anderen Ort.',
    },
    en: {
      title: 'Peer',
      text: 'The other end of a VPN tunnel, such as your phone, a laptop or the router at another place.',
    },
  },
  handshake: {
    labels: ['Letzter Handshake'],
    see: ['vpn', 'keepalive'],
    de: {
      title: 'Handshake',
      text: 'Beide Enden des Tunnels begrüßen sich und vereinbaren neue Schlüssel. Solange Daten fließen, geschieht das etwa alle zwei Minuten.',
      tip: 'Bis 3 Minuten her: verbunden. Länger her heißt oft nur, dass das Gerät das VPN gerade nicht benutzt.',
    },
    en: {
      title: 'Handshake',
      text: 'Both ends of the tunnel greet each other and agree on new keys. While data flows this happens about every two minutes.',
      tip: 'Up to 3 minutes ago: connected. Longer ago often only means that the device is not using the VPN right now.',
    },
  },
  endpoint: {
    labels: ['Endpunkt'],
    see: ['vpn-peer'],
    de: {
      title: 'Endpunkt',
      text: 'Die Internet-Adresse, unter der die Gegenstelle zuletzt zu erreichen war. Bei einem Handy ändert sie sich mit jedem Netz.',
    },
    en: {
      title: 'Endpoint',
      text: 'The internet address at which the peer was last reached. For a phone it changes with every network.',
    },
  },
  'allowed-ips': {
    labels: ['Erlaubte Netze'],
    see: ['vpn-peer'],
    de: {
      title: 'Erlaubte Netze',
      text: 'Die Adressen, die über diese Gegenstelle laufen dürfen. Alles andere geht nicht durch diesen Tunnel.',
      tip: '0.0.0.0/0 steht für alle Adressen, also den ganzen Internetverkehr.',
    },
    en: {
      title: 'Allowed networks',
      text: 'The addresses that may travel through this peer. Everything else does not go through this tunnel.',
      tip: '0.0.0.0/0 stands for all addresses, so for all internet traffic.',
    },
  },
  keepalive: {
    labels: ['Keepalive'],
    see: ['handshake'],
    de: {
      title: 'Keepalive',
      text: 'Ein kleines Lebenszeichen in festem Abstand. Es hält die Verbindung offen, auch wenn gerade keine Daten fließen.',
      tip: 'Üblich sind 25 Sekunden. „Aus“ ist kein Fehler, dann ruht der Tunnel ohne Daten.',
    },
    en: {
      title: 'Keepalive',
      text: 'A small sign of life at a fixed interval. It keeps the connection open even when no data flows.',
      tip: '25 seconds is common. “Off” is no fault, the tunnel then rests while there is no data.',
    },
  },
  // ── Internet and measurements ───────────────────────────────────────────
  ping: {
    labels: ['Ping', 'Latenz', 'Latenz (Mittel)', 'Antwortzeit'],
    see: ['jitter', 'packet-loss'],
    de: {
      title: 'Ping (Latenz)',
      text: 'Wie lange eine kleine Anfrage hin und zurück braucht, in Millisekunden. Kleiner ist besser.',
      tip: 'Unter 30 ms merkst du nichts. Ab etwa 100 ms stockt es bei Videoanrufen und Spielen.',
    },
    en: {
      title: 'Ping (latency)',
      text: 'How long a small request takes to go there and back, in milliseconds. Lower is better.',
      tip: 'Below 30 ms you notice nothing. From about 100 ms, video calls and games start to lag.',
    },
  },
  jitter: {
    labels: ['Jitter'],
    see: ['ping', 'packet-loss'],
    de: {
      title: 'Jitter',
      text: 'Wie stark der Ping schwankt. Bei großen Schwankungen klingt Sprache am Telefon abgehackt, auch wenn der Ping im Mittel gut ist.',
    },
    en: {
      title: 'Jitter',
      text: 'How much the ping varies. Large swings make voices on a call sound choppy, even if the average ping is good.',
    },
  },
  'packet-loss': {
    labels: ['Paketverlust', 'Verlust'],
    see: ['ping', 'retry'],
    de: {
      title: 'Paketverlust',
      text: 'Daten reisen in kleinen Paketen. Der Wert zeigt, wie viele davon unterwegs verloren gehen.',
      tip: '0 % ist normal. Schon wenige Prozent auf Dauer machen Videoanrufe und Spiele ruckelig.',
    },
    en: {
      title: 'Packet loss',
      text: 'Data travels in small packets. This shows how many of them get lost on the way.',
      tip: '0% is normal. Even a few percent over a longer time makes calls and games stutter.',
    },
  },
  dns: {
    labels: ['DNS', 'DNS-Antwortzeit'],
    see: ['ip', 'ping'],
    de: {
      title: 'DNS',
      text: 'Das Telefonbuch des Internets: Es übersetzt einen Namen wie openwrt.org in eine IP-Adresse.',
      tip: 'Ist DNS gestört, laden Seiten nicht, obwohl die Leitung selbst funktioniert.',
    },
    en: {
      title: 'DNS',
      text: 'The phone book of the internet: it turns a name such as openwrt.org into an IP address.',
      tip: 'If DNS fails, pages do not load although the line itself works.',
    },
  },
  ddns: {
    labels: ['DuckDNS / DDNS', 'DynDNS'],
    see: ['wan-ip', 'dns'],
    de: {
      title: 'DDNS',
      text: 'Ein fester Internetname für deinen Anschluss, auch wenn sich seine Adresse ändert. Der Router meldet jede neue Adresse an den Dienst, zum Beispiel DuckDNS.',
    },
    en: {
      title: 'DDNS',
      text: 'A fixed internet name for your connection, even when its address changes. The router reports every new address to the service, for example DuckDNS.',
    },
  },
  'rx-tx': {
    labels: ['RX', 'TX', 'Gesendet (tx) jetzt', 'Empfangen (rx) jetzt', 'Datenrate Ø RX', 'Download jetzt', 'Upload jetzt'],
    see: ['wan', 'link-speed'],
    de: {
      title: 'Empfangen und Gesendet (RX, TX)',
      text: 'RX heißt empfangen, TX heißt gesendet, gemeint ist immer die Sicht des genannten Geräts. Download ist, was aus dem Internet kommt, Upload, was dorthin geht.',
      tip: '8 Mbit/s sind 1 Megabyte pro Sekunde.',
    },
    en: {
      title: 'Received and sent (RX, TX)',
      text: 'RX means received and TX means sent, always from the point of view of the device named. Download is what comes from the internet, upload is what goes there.',
      tip: '8 Mbit/s equal 1 megabyte per second.',
    },
  },
  'top-talker': {
    labels: ['TOP TALKER (SEIT VERBINDUNG)', 'Top Talkers (1 Stunde, Download)', 'Top Traffic'],
    see: ['rx-tx', 'client'],
    de: {
      title: 'Top Talker',
      text: 'Die Geräte, die am meisten Daten übertragen. Ist das Internet langsam, steht der Grund oft hier ganz oben.',
    },
    en: {
      title: 'Top talkers',
      text: 'The devices that transfer the most data. If the internet is slow, the reason is often at the top of this list.',
    },
  },
  p95: {
    labels: ['P95 geteilt (Halbduplex)'],
    see: ['rx-tx', 'airtime'],
    de: {
      title: 'P95',
      text: 'Ein Wert, unter dem 95 von 100 Messungen liegen. Er zeigt die übliche Spitzenlast, ohne dass ein einzelner Ausreißer das Bild verzerrt.',
    },
    en: {
      title: 'P95',
      text: 'A value that 95 out of 100 measurements stay below. It shows the usual peak load without one outlier distorting the picture.',
    },
  },
  // ── Router ──────────────────────────────────────────────────────────────
  firmware: {
    labels: ['Firmware', 'OpenWrt'],
    see: ['uptime'],
    de: {
      title: 'Firmware (OpenWrt)',
      text: 'Das Betriebssystem des Routers. OpenWrt ist ein freies System, das auf vielen Routern läuft.',
      tip: 'Neue Versionen schließen Sicherheitslücken. Vor einem Update eine Sicherung anlegen.',
    },
    en: {
      title: 'Firmware (OpenWrt)',
      text: 'The router’s operating system. OpenWrt is a free system that runs on many routers.',
      tip: 'New versions close security holes. Make a backup before updating.',
    },
  },
  uptime: {
    labels: ['Uptime'],
    see: ['firmware'],
    de: {
      title: 'Uptime (Laufzeit)',
      text: 'Wie lange der Router seit dem letzten Start läuft. Eine kurze Zeit, ohne dass du ihn neu gestartet hast, deutet auf Stromausfall oder Absturz hin.',
    },
    en: {
      title: 'Uptime',
      text: 'How long the router has been running since it last started. A short time without a restart by you points to a power cut or a crash.',
    },
  },
  cpu: {
    labels: ['CPU', 'CPU Verlauf (1h)'],
    see: ['ram'],
    de: {
      title: 'CPU (Prozessor)',
      text: 'Wie viel seiner Rechenzeit der Router seit der letzten Abfrage gebraucht hat. Kurze Spitzen sind normal.',
      tip: 'Bleibt der Wert lange über 80 %, kann der Router langsam werden.',
    },
    en: {
      title: 'CPU (processor)',
      text: 'How much of its processor time the router has used since the last check. Short peaks are normal.',
      tip: 'If it stays above 80% for long, the router can become slow.',
    },
  },
  ram: {
    labels: ['RAM'],
    see: ['cpu'],
    de: {
      title: 'RAM (Arbeitsspeicher)',
      text: 'Der Kurzzeitspeicher des Routers. Er darf gut gefüllt sein, ein Teil wird nur zum Beschleunigen benutzt.',
      tip: 'Bleibt er dauerhaft über 85 %, können Dienste abstürzen.',
    },
    en: {
      title: 'RAM (memory)',
      text: 'The router’s short-term memory. It may be fairly full, because part of it is only used to speed things up.',
      tip: 'If it stays above 85%, services may crash.',
    },
  },
  // ── Judgements and tools ────────────────────────────────────────────────
  score: {
    labels: ['Score', 'Health Score', 'Flotten-Score', 'Qualitätswert', 'Sicherheits-Bewertung'],
    see: ['coverage', 'incident'],
    de: {
      title: 'Score (Punktzahl)',
      text: 'Eine Note von 0 bis 100, die mehrere Messwerte zusammenfasst. 100 ist am besten.',
      tip: 'Ein einzelner niedriger Wert ist kein Grund zur Sorge. Wichtiger ist, ob er über Tage sinkt.',
    },
    en: {
      title: 'Score',
      text: 'A mark from 0 to 100 that sums up several measurements. 100 is best.',
      tip: 'A single low value is no reason to worry. It matters more whether it drops over days.',
    },
  },
  availability: {
    labels: ['Verfügbarkeit'],
    see: ['coverage', 'reconnect'],
    de: {
      title: 'Verfügbarkeit',
      text: 'In wie viel Prozent der beobachteten Zeit das Gerät verbunden war.',
      tip: 'Bei Handys und Laptops ist ein niedriger Wert normal, sie sind oft unterwegs oder schlafen.',
    },
    en: {
      title: 'Availability',
      text: 'The share of the observed time in which the device was connected.',
      tip: 'A low value is normal for phones and laptops, which are often away or asleep.',
    },
  },
  coverage: {
    labels: ['Messabdeckung', 'Überwachungsabdeckung', 'Zeitabdeckung', 'Abdeckung', 'Lücken'],
    see: ['score'],
    de: {
      title: 'Abdeckung',
      text: 'Wie viel der Zeit oder der Geräte wirklich gemessen wurde. Fehlt viel, sind die übrigen Werte weniger aussagekräftig.',
    },
    en: {
      title: 'Coverage',
      text: 'How much of the time, or how many of the devices, was really measured. If a lot is missing, the other values say less.',
    },
  },
  incident: {
    labels: ['Offene Incidents', 'Wichtigste offene Incidents', 'WLAN-Incidents', 'Infrastruktur-Incidents'],
    see: ['score'],
    de: {
      title: 'Incident (Vorfall)',
      text: 'Ein erkanntes Problem mit Anfang und Ende. Mehrere Meldungen, die zusammengehören, werden zu einem Vorfall zusammengefasst.',
    },
    en: {
      title: 'Incident',
      text: 'A detected problem with a beginning and an end. Several messages that belong together are combined into one incident.',
    },
  },
  syslog: {
    labels: ['Syslog-Empfänger', 'Log-Pfad'],
    de: {
      title: 'Syslog',
      text: 'Das Tagebuch des Routers. Er kann seine Einträge an einen Empfänger im Netz schicken, damit sie einen Neustart überstehen.',
    },
    en: {
      title: 'Syslog',
      text: 'The router’s diary. It can send its entries to a receiver in the network so that they survive a restart.',
    },
  },
  'archive-encryption': {
    labels: ['Archiv-Verschlüsselung'],
    see: ['drift'],
    de: {
      title: 'Archiv-Verschlüsselung',
      text: 'Ein Archiv ist die Sicherung eines Routers mit allen Passwörtern und Schlüsseln. Verschlüsselt lässt es sich nur mit deiner Passphrase oder dem Notfall-Code öffnen. Gesichert wird weiter von selbst.',
      tip: 'Den Notfall-Code auf Papier aufbewahren, nicht in Home Assistant. Sind Passphrase und Code beide verloren, bleiben die Archive für immer zu.',
    },
    en: {
      title: 'Archive encryption',
      text: 'An archive is the backup of a router with all its passwords and keys. Once encrypted it opens only with your passphrase or the recovery code. Backups keep running by themselves.',
      tip: 'Keep the recovery code on paper, not in Home Assistant. If passphrase and code are both lost, the archives stay closed for good.',
    },
  },
  drift: {
    labels: ['Drift', 'Änderungen am Router'],
    see: ['rollback'],
    de: {
      title: 'Änderungen am Router (Drift)',
      text: 'Die Einstellungen des Routers sind anders als beim bestätigten Stand. Das kann eine gewollte Änderung sein oder etwas, das niemand bemerkt hat.',
    },
    en: {
      title: 'Changes on the router (drift)',
      text: 'The router’s settings differ from the confirmed state. This may be a change someone wanted, or one nobody noticed.',
    },
  },
  rollback: {
    labels: ['Rollback'],
    see: ['drift', 'playbook'],
    de: {
      title: 'Rollback (Zurücknehmen)',
      text: 'Eine Änderung wird rückgängig gemacht und der Zustand davor wiederhergestellt.',
    },
    en: {
      title: 'Rollback',
      text: 'A change is undone and the state before it is restored.',
    },
  },
  playbook: {
    labels: ['Playbook'],
    see: ['rollback', 'cooldown'],
    de: {
      title: 'Playbook',
      text: 'Eine feste Anleitung für einen bestimmten Fehler: was geprüft wird, welcher Schritt helfen soll und wie der Erfolg kontrolliert wird.',
    },
    en: {
      title: 'Playbook',
      text: 'A fixed set of instructions for one kind of fault: what to check, which step should help and how success is verified.',
    },
  },
  cooldown: {
    labels: ['Abklingzeit'],
    see: ['circuit-breaker', 'playbook'],
    de: {
      title: 'Abklingzeit',
      text: 'Eine Pause nach einer Aktion. In dieser Zeit wird nichts erneut versucht, damit der Router zur Ruhe kommt.',
    },
    en: {
      title: 'Cooldown',
      text: 'A pause after an action. Nothing is tried again during this time, so the router can settle.',
    },
  },
  'circuit-breaker': {
    labels: ['Schutzschalter offen', 'Schutzschalter und Sperren'],
    see: ['cooldown'],
    de: {
      title: 'Schutzschalter',
      text: 'Wie die Sicherung im Stromkasten: Schlagen Reparaturen mehrmals fehl, werden weitere gestoppt. „Offen“ heißt, er hat ausgelöst.',
    },
    en: {
      title: 'Circuit breaker',
      text: 'Like the fuse box at home: if repairs fail several times, further ones are stopped. “Open” means it has tripped.',
    },
  },
} as const satisfies Record<string, TermEntry>;

export type TermId = keyof typeof TERMS;

export const TERM_IDS = Object.keys(TERMS) as TermId[];

const entry = (id: TermId): TermEntry => TERMS[id];

const BY_LABEL = new Map<string, TermId>(
  TERM_IDS.flatMap(id => entry(id).labels.map(l => [l.toLowerCase(), id] as const)),
);

/** Home Assistant's language → a language the glossary has. Unset means German, like the panel. */
export function glossaryLang(language: string | null | undefined): Lang {
  return !language || /^de\b/i.test(language) ? 'de' : 'en';
}

/**
 * The term behind a label of the panel, or null. Only exact labels count (a
 * bracket at the end, "Paketverlust (24 Std.)", is ignored): a wrong
 * explanation is worse than none.
 */
export function termForLabel(label: string): TermId | null {
  const key = label.trim().toLowerCase();
  return BY_LABEL.get(key) ?? BY_LABEL.get(key.replace(/\s*\([^()]*\)$/, '')) ?? null;
}

export function termText(id: TermId, lang: Lang): TermText {
  return entry(id)[lang];
}

export function relatedTerms(id: TermId): TermId[] {
  return (entry(id).see ?? []) as TermId[];
}

export function termLabels(id: TermId): readonly string[] {
  return entry(id).labels;
}

/** All terms from A to Z in the given language. */
export function sortedTerms(lang: Lang): TermId[] {
  return [...TERM_IDS].sort((a, b) => termText(a, lang).title.localeCompare(termText(b, lang).title, lang));
}
