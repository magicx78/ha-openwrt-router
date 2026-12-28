/**
 * SwitchTable — a table whose lines are switched where they stand: the button
 * comes first, the question opens right below the line. Rare columns wait
 * behind "Alle Spalten zeigen", so it fits a tablet; a phone gets one block
 * per line. For port forwards, VPN accesses and DynDNS entries ("Experte").
 */

import React, { useState } from 'react';
import { TermLabel } from '../glossary/Glossary';
import { useSwitchControl, type SwitchProps } from './SwitchControl';

export interface SwitchColumn {
  label: string;
  /** Only shown on request. */
  rare?: boolean;
}

export interface SwitchLine {
  key: string;
  /** Switched off: shown dimmed. */
  off?: boolean;
  /** null = nothing to switch here. */
  control: SwitchProps | null;
  /** Said instead of the button. */
  noControl?: string;
  /** One per column; the first is the name of the line. */
  cells: React.ReactNode[];
  /** A question or a form about this line, right below it. */
  below?: React.ReactNode;
}

interface LineProps { line: SwitchLine; columns: SwitchColumn[]; all: boolean; first: React.ReactNode }

function Cells({ line, columns, all, first }: LineProps) {
  return (
    <tr className={line.off ? 'switch-line switch-line--off' : 'switch-line'}>
      {first}
      {columns.map((c, i) => {
        if (c.rare && !all) return null;
        return i === 0
          ? <th key={c.label} scope="row">{line.cells[i]}</th>
          : <td key={c.label}><span className="switch-label" aria-hidden="true">{c.label}</span><span>{line.cells[i]}</span></td>;
      })}
    </tr>
  );
}

function Switched({ control, span, ...rest }: Omit<LineProps, 'first'> & { control: SwitchProps; span: number }) {
  const { button, dialog, until } = useSwitchControl(control);
  return (
    <>
      <Cells {...rest} first={<td className="switch-cell">{button}{until && <span className="switch-until">bis {until} Uhr</span>}</td>} />
      {dialog && <tr className="switch-ask"><td colSpan={span}>{dialog}</td></tr>}
    </>
  );
}

/** On a big screen there is room for all of them. */
const wide = (): boolean => typeof window === 'undefined' || window.matchMedia('(min-width: 1500px)').matches;

export function SwitchTable({ label, columns, lines }: { label: string; columns: SwitchColumn[]; lines: SwitchLine[] }) {
  const [all, setAll] = useState(wide);
  const switches = lines.some(l => l.control || l.noControl);
  const shown = columns.filter(c => all || !c.rare);
  return (
    <>
      <div className="weekly-scroll" role="region" aria-label={label} tabIndex={0}>
        <table className="weekly-table switch-table">
          <thead>
            <tr>
              {switches && <th scope="col">Schalter</th>}
              {shown.map(c => <th key={c.label} scope="col"><TermLabel text={c.label} /></th>)}
            </tr>
          </thead>
          <tbody>
            {lines.map(line => {
              const rest = { line, columns, all };
              return (
                <React.Fragment key={line.key}>
                  {line.control
                    ? <Switched {...rest} control={line.control} span={shown.length + 1} />
                    : <Cells {...rest} first={switches && <td className="switch-cell">{line.noControl ?? '—'}</td>} />}
                  {line.below && <tr className="switch-ask"><td colSpan={shown.length + 1}>{line.below}</td></tr>}
                </React.Fragment>
              );
            })}
          </tbody>
        </table>
      </div>
      {columns.some(c => c.rare) && (
        <button type="button" className="simple-link switch-more" aria-expanded={all} onClick={() => setAll(a => !a)}>
          {all ? 'Weniger Spalten zeigen' : 'Alle Spalten zeigen'}
        </button>
      )}
    </>
  );
}
