/**
 * logTexts.ts — what the messages of routers and integration are called on the
 * log page. One entry per code of router_log_model.py; the Python test
 * tests/test_log_panel_texts.py reads this file (keep `  'key': 'text',`, one
 * per line, single quotes) and fails when a code has no text.
 */

export const LOG_TITLE: Record<string, string> = {
  'auth.ssh_failed': 'Falsche Anmeldung am Router (SSH)',
  'auth.web_failed': 'Falsche Anmeldung an der Router-Oberfläche',
  'auth.ssh_ok': 'Anmeldung am Router (SSH)',
  'auth.web_ok': 'Anmeldung an der Router-Oberfläche',
  'auth.other': 'Meldung eines Anmeldedienstes',
  'fw.drop': 'Firewall hat Pakete verworfen',
  'fw.reject': 'Firewall hat Pakete abgewiesen',
  'fw.accept': 'Firewall hat Pakete durchgelassen',
  'fw.other': 'Meldung der Firewall',
  'link.up': 'Kabel an einem Anschluss erkannt',
  'link.down': 'Kabel an einem Anschluss getrennt',
  'iface.up': 'Netzwerk-Schnittstelle gestartet',
  'iface.down': 'Netzwerk-Schnittstelle gestoppt',
  'iface.link_lost': 'Schnittstelle hat die Verbindung verloren',
  'system.oom_kill': 'Speicher voll: Router hat ein Programm beendet',
  'system.service_crash_loop': 'Ein Dienst stürzt immer wieder ab',
  'system.boot': 'Router neu gestartet',
  'log.restart': 'Router-Protokoll beginnt neu',
  'log.gap': 'Lücke: Der Router hat Meldungen überschrieben',
  'log.capped': 'Zu viele Meldungen an einem Tag, der Rest wurde nur gezählt',
  'dns.query_limit': 'Zu viele Namensabfragen gleichzeitig',
  'dns.no_servers': 'Kein DNS-Server bekannt',
  'dns.send_failed': 'Namensabfrage ließ sich nicht senden',
  'dns.rebind': 'Verdächtige Antwort auf eine Namensabfrage blockiert',
  'ddns.message': 'Meldung des DynDNS-Dienstes',
  'ddns.problem': 'DynDNS meldet ein Problem',
  'dhcp.nak': 'Adresse nicht vergeben',
  'dhcp.decline': 'Gerät lehnt eine Adresse ab, sie ist schon benutzt',
  'dhcp.no_address': 'Keine freie Adresse mehr für ein Gerät',
  'dhcp.name_conflict': 'Zwei Geräte benutzen denselben Namen',
  'dhcp.odhcpd_error': 'Fehler bei der Adressvergabe (IPv6)',
  'dhcp.ack': 'Gerät hat eine Adresse bekommen',
  'dhcp.request': 'Gerät fragt nach einer Adresse',
  'wifi.psk_mismatch': 'Falsches WLAN-Passwort',
  'wifi.handshake_failed': 'WLAN-Anmeldung abgebrochen',
  'wifi.assoc_rejected': 'Router hat ein WLAN-Gerät abgewiesen',
  'wifi.sae_failed': 'WLAN-Anmeldung (WPA3) fehlgeschlagen',
  'wifi.backhaul_auth_failed': 'Funkverbindung zwischen Routern: Anmeldung fehlgeschlagen',
  'wifi.ap_disabled': 'WLAN-Sender ausgeschaltet',
  'wifi.connected': 'Gerät im WLAN angemeldet',
  'wifi.disconnected': 'Gerät im WLAN abgemeldet',
  'wifi.inactivity': 'Gerät antwortet nicht mehr und wurde abgemeldet',
  'wifi.deauth': 'WLAN-Verbindung eines Geräts beendet',
  'wifi.disassoc': 'WLAN-Verbindung eines Geräts getrennt',
  'wifi.handshake_completed': 'WLAN-Anmeldung abgeschlossen',
  'wifi.steer_connected': 'Gerät an diesem Router angekommen',
  'wifi.steer_disconnected': 'Gerät hat diesen Router verlassen',
  'dfs.radar_detected': 'Radar erkannt, WLAN-Kanal wird verlassen',
  'dfs.cac_failed': 'Radarprüfung des Kanals fehlgeschlagen',
  'dfs.cac_start': 'Radarprüfung des Kanals gestartet',
  'dfs.cac_completed': 'Radarprüfung des Kanals abgeschlossen',
  'dfs.nop_finished': 'Sperrzeit eines Radarkanals beendet',
  'dfs.new_channel': 'Kanal wegen Radar gewechselt',
  'dfs.pre_cac_expired': 'Vorab-Radarprüfung abgelaufen',
};

/** What a field of a message is called. */
export const FIELD_NAME: Record<string, string> = {
  iface: 'Schnittstelle', name: 'Name', reason: 'Grund', method: 'Verfahren', channel: 'Kanal', zone: 'Firewall-Zone',
  proto: 'Protokoll', dpt: 'Port', dir: 'Richtung', user: 'Benutzer', from: 'Herkunft', ip: 'Adresse im Internet',
};
