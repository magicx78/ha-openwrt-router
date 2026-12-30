/**
 * words.ts — technical words in running text. A label explains itself when it
 * is tapped (terms.ts, exact labels only); in a sentence of "Einfach" the word
 * stays plain, and the line "Begriffe:" below the card explains it (Fold.tsx).
 * Both languages stand side by side, because the panel shows one of them.
 */

import type { TermId } from './terms.ts';

/** In the order of the line. A name such as "Beispiel-Gateway" is no word.
 *  No lookbehind: Safari before 16.4 cannot even load a file that has one. */
const WORDS: ReadonlyArray<readonly [TermId, RegExp]> = [
  ['vpn', /VPN/],
  ['wireguard', /WireGuard/],
  ['ddns', /DynDNS|DuckDNS/],
  ['port-forward', /Portfreigabe|[Pp]ort forward/],
  ['network-port', /\b(TCP|UDP)\b|\b[Pp]ort\s+\d/],
  ['firewall', /[Ff]irewall/],
  ['upnp', /UPnP|NAT-PMP/],
  ['wan-ip', /WAN[- ]IP/],
  ['ip', /\bIPv?[46]?\b/],
  ['mac', /\bMACs?\b/],
  ['dhcp', /DHCP/],
  ['dns', /\bDNS\b/],
  ['vlan', /VLAN/],
  ['wan', /\bWAN\b/],
  ['lan', /\bLAN\b/],
  ['gateway', /(?:^|[^-\p{L}])Gateway/u],
  ['access-point', /Access[- ]Point/i],
  ['mesh', /(?:^|[^-\p{L}])Mesh/iu],
  ['ssid', /SSID/],
  ['wpa', /\bWPA/],
  ['roaming', /(?:^|\P{L})roaming/iu],
  ['channel', /(?:^|\P{L})(Kan[aä]l|channel)/iu],
  ['band', /\b[GM]Hz\b/],
  ['dbm', /\bdBm\b/],
  ['rssi', /RSSI/],
  ['cpu', /\bCPU\b/],
  ['ram', /\bRAM\b/],
  ['firmware', /Firmware/i],
  ['backup', /backup/i],
  ['ssh', /\bSSH\b/],
  ['luci', /LuCI/],
  ['acl', /\bACL\b|rpcd/],
];

/** The terms a text uses, each once. */
export function termsIn(text: string): TermId[] {
  return WORDS.filter(([, word]) => word.test(text)).map(([id]) => id);
}
