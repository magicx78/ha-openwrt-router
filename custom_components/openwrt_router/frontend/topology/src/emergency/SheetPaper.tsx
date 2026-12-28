/**
 * SheetPaper — the emergency sheet itself, for somebody without technical
 * knowledge and without internet. The same markup is the preview, the print
 * and the saved file, so it holds no button, no script and no picture.
 * Passwords and customer numbers are never known here: blanks for a pen.
 */

import React from 'react';
import type { SheetData } from './sheetApi';
import { placeOf, type SheetDevice } from './sheetModel';

const Blank = () => <span className="nsheet-blank" />;
const Fill = ({ text }: { text: string }) => (text ? <>{text}</> : <Blank />);

function Where({ name, place }: { name: string; place: string }) {
  return <><strong>{name}</strong> <span className="nsheet-where">Ort: <Fill text={place} /></span></>;
}

export function SheetPaper({ devices, data, now }: { devices: SheetDevice[]; data: SheetData; now: Date }) {
  const n = data.notes;
  const [main, ...others] = devices;
  if (!main) return null;
  const modemName = n.modem_place ? 'Modem (Kasten vom Anbieter)' : 'Modem (Kasten vom Anbieter), falls es eines gibt';
  const modem = <Where name={modemName} place={n.modem_place} />;
  const router = <Where name={`Hauptrouter „${main.name}“`} place={placeOf(main, data)} />;
  return (
    <article className="nsheet">
      <h1>Notfallblatt: Das Internet geht nicht</h1>
      <p>Für alle im Haus. Du brauchst kein Technikwissen, nur etwas Geduld.</p>

      <section>
        <h2>1. Kurz nachsehen</h2>
        <ul>
          <li><strong>Nur ein Gerät betroffen?</strong> Schalte dort das WLAN aus und wieder ein. Hilft das nicht, starte das Gerät neu.</li>
          {others.length > 0 && <li><strong>Nur ein Raum betroffen?</strong> Starte nur den Router in der Nähe neu: Stecker ziehen, 30 Sekunden warten, einstecken, 5 Minuten warten.</li>}
          <li><strong>Alles betroffen?</strong> Leuchtet am Hauptrouter keine Lampe, prüfe Steckdose und Sicherung. Sonst mach mit Punkt 2 weiter.</li>
        </ul>
      </section>

      <section>
        <h2>2. In dieser Reihenfolge neu starten</h2>
        <p><strong>Nur den Stromstecker ziehen. Drücke nie auf „Reset“,</strong> sonst sind alle Einstellungen weg.</p>
        <ol className="nsheet-steps">
          <li>Stecker ziehen: {router}</li>
          {!n.no_modem && <li>Stecker ziehen: {modem}</li>}
          <li>30 Sekunden warten.</li>
          {!n.no_modem && <li>Zuerst das <strong>Modem</strong> einstecken. 5 Minuten warten.</li>}
          <li>{n.no_modem ? 'Den' : 'Dann den'} <strong>Hauptrouter</strong> einstecken. 5 Minuten warten.</li>
          <li>Internet ausprobieren.</li>
          {others.length > 0 && <li>Fehlt noch irgendwo das WLAN? Starte die anderen Geräte einzeln neu, in der Reihenfolge der Tabelle.</li>}
        </ol>
      </section>

      <section>
        <h2>3. Wo steht was?</h2>
        <p>Nach einem Stromausfall gilt dieselbe Reihenfolge: {n.no_modem ? '' : 'erst das Modem, dann '}in der Tabelle von oben nach unten.</p>
        <table className="nsheet-devices">
          <thead><tr><th>Nr.</th><th>Gerät</th><th>Ort</th><th>Muss vorher laufen</th></tr></thead>
          <tbody>
            {devices.map((d, i) => (
              <tr key={d.key}>
                <td>{i + 1}</td>
                <td><strong>{d.name}</strong>{d.main && ' (Hauptrouter)'}</td>
                <td><Fill text={placeOf(d, data)} /></td>
                <td>{d.after ?? (n.no_modem ? '–' : 'Modem')}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <section>
        <h2>4. Es geht immer noch nicht: anrufen</h2>
        <p>Das Festnetz geht dann oft auch nicht. Nimm ein Handy, auch für den Notruf.</p>
        <table className="nsheet-calls">
          <tbody>
            <tr><th>Wer hilft</th><td><Fill text={n.helper} /></td><th>Telefon</th><td><Fill text={n.helper_phone} /></td></tr>
            <tr><th>Anbieter</th><td><Fill text={n.provider} /></td><th>Telefon</th><td><Fill text={n.provider_phone} /></td></tr>
            <tr><th>Kundennummer</th><td><Blank /></td><th>Vertrag auf</th><td><Blank /></td></tr>
          </tbody>
        </table>
        <p>Sag am Telefon: „Wir haben kein Internet. {n.no_modem ? 'Den Router habe' : 'Modem und Router habe'} ich schon neu gestartet.“</p>
      </section>

      <section>
        <h2>5. Von Hand eintragen</h2>
        <div className="nsheet-hand">
          <p>WLAN-Name: <Blank /></p>
          <p>WLAN-Passwort: <Blank /></p>
        </div>
        <p>Steht hier ein Passwort, häng das Blatt so auf, dass Fremde es nicht lesen können.</p>
      </section>

      <footer>
        <p>
          <strong>Für jemanden mit Technikwissen:</strong>{' '}
          {devices.map(d => [d.name, d.model, d.ip].filter(Boolean).join(', ')).join(' · ')}
        </p>
        <p>Stand: {now.toLocaleDateString('de-DE', { day: '2-digit', month: '2-digit', year: 'numeric' })}. Nach einer Änderung am Netz neu drucken.</p>
      </footer>
    </article>
  );
}
