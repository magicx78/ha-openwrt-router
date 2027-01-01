import { useCallback, useEffect, useRef, useState } from 'react';
import { useReadOrder } from '../brand/useLatestRead';
import type { Detail } from '../enterprise/selfhealing/shTypes';
import type { Automation, Choice, HealApi } from './healApi';
import { CHECKING, healError } from './healModel';

const REFRESH_MS = 60_000;
const FOLLOW_MS = 2_000;
/** The check may take a backup first; after this long the card stops asking (the record goes on). */
const FOLLOW_MAX_MS = 8 * 60_000;

export function useHeal(api: HealApi, initial: Automation | null = null) {
  const [data, setData] = useState<Automation | null>(initial);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const alive = useRef(true);
  // an answer asked before a change must not undo it
  const order = useReadOrder();

  const load = useCallback(async () => {
    const turn = order.ask();
    try {
      const next = await api.load();
      if (alive.current && turn.take()) { setData(next); setError(null); }
    } catch (err) {
      if (alive.current && !turn.overtaken()) setError(healError(err));
    }
  }, [api, order]);

  useEffect(() => {
    alive.current = true;
    void load();
    const timer = setInterval(() => { if (!document.hidden) void load(); }, REFRESH_MS);
    return () => { alive.current = false; clearInterval(timer); };
  }, [load]);

  /** True when the server took the choice. */
  const choose = useCallback(async (choice: Choice, consent = false, routerId?: string): Promise<boolean> => {
    setBusy(true);
    try {
      await api.choose(choice, consent, routerId).finally(() => order.written());
      await load();
      return true;
    } catch (err) {
      if (alive.current) setError(healError(err));
      return false;
    } finally {
      if (alive.current) setBusy(false);
    }
  }, [api, load, order]);

  return { data, error, busy, load, choose };
}

export interface RepairState {
  step: 'idle' | 'checking' | 'question' | 'sending' | 'message';
  detail: Detail | null;
  message: string | null;
}

/**
 * The guided repair of "Einfach": check (changes nothing on the router),
 * question, yes. The server decides at every step; the yes carries the
 * ticket of exactly the record shown in the question.
 */
export function useRepair(api: HealApi, onChanged: () => void) {
  const [state, setState] = useState<RepairState>({ step: 'idle', detail: null, message: null });
  const run = useRef(0);
  useEffect(() => () => { run.current += 1; }, []);

  const say = useCallback((message: string) => {
    setState({ step: 'message', detail: null, message });
    onChanged();
  }, [onChanged]);

  const ask = useCallback(async (actionId: string, mine: number) => {
    const until = Date.now() + FOLLOW_MAX_MS;
    while (run.current === mine) {
      const detail = await api.read.action(actionId);
      if (run.current !== mine) return;
      const now = detail.action.state ?? '';
      if (now === 'waiting_approval') return setState({ step: 'question', detail, message: null });
      if (!CHECKING.includes(now)) return say('Die Prüfung sagt: jetzt lieber nicht. Es wurde nichts geändert. Den Grund zeigt „Experte“.');
      if (Date.now() > until) return say('Die Prüfung dauert ungewöhnlich lange. Bitte später noch einmal hier nachsehen.');
      await new Promise(r => setTimeout(r, FOLLOW_MS));
    }
  }, [api, say]);

  const start = useCallback(async (actionId: string, waiting: boolean) => {
    const mine = ++run.current;
    setState({ step: 'checking', detail: null, message: null });
    try {
      const id = waiting ? actionId : (await api.write.preflight(actionId)).actionId;
      if (id) await ask(id, mine);
      else say('Die Prüfung konnte nicht starten. Es wurde nichts geändert.');
    } catch (err) {
      if (run.current === mine) say(healError(err));
    }
  }, [api, ask, say]);

  const approve = useCallback(async (ack: boolean, neighbours: string[]) => {
    const a = state.detail?.action;
    if (state.step !== 'question' || !a) return;
    setState(s => ({ ...s, step: 'sending' }));
    try {
      await api.write.approve(a.actionId, {
        bindingHash: a.approvalBindingHash ?? '', fingerprint: a.stateFingerprint ?? '',
        savedConfigIsRunning: ack, neighboursConfirmed: neighbours,
      });
      say('Die Reparatur läuft. Ob sie geholfen hat, steht in etwa einer Viertelstunde hier.');
    } catch (err) {
      const status = (err as { status?: number | null } | null)?.status;
      say(status ? healError(err) : 'Keine Antwort von Home Assistant. Ob die Reparatur läuft, zeigt diese Karte gleich.');
    }
  }, [api, say, state]);

  const close = useCallback(() => {
    run.current += 1;
    setState({ step: 'idle', detail: null, message: null });
  }, []);

  return { state, start, approve, close };
}
