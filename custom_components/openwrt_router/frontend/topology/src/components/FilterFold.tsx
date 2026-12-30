/**
 * FilterFold — filters that fold behind one button on a narrow screen.
 *
 * Above 760 px only the children show, exactly as before (`display: contents`);
 * below, the button says how many filters are active.
 */

import React, { useId, useState } from 'react';

export function FilterFold({ active, children }: { active: number; children: React.ReactNode }) {
  const [open, setOpen] = useState(false);
  const id = useId();
  return (
    <>
      <button type="button" className="diag-btn filter-fold__toggle" aria-expanded={open} aria-controls={id} onClick={() => setOpen(o => !o)}>
        Filter{active > 0 ? ` · ${active} aktiv` : ''} {open ? '▴' : '▾'}
      </button>
      <div id={id} className={`filter-fold${open ? ' open' : ''}`}>{children}</div>
    </>
  );
}
