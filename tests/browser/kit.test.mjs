// The waiting helper `until()` itself (docs/browser-tests.md). No panel, no
// answer of a server: only whether it really waits, and how it gives up.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { setTimeout as sleep } from 'node:timers/promises';
import { until } from './kit.mjs';

const LIMIT = { timeout: 15_000 };

/** Runs `steps` and returns the rejections nobody took care of, also those that come a moment later. */
async function unhandled(steps) {
  const left = [];
  const note = e => left.push(e);
  process.on('unhandledRejection', note);
  try {
    await steps();
    await sleep(150);
  } finally {
    process.off('unhandledRejection', note);
  }
  return left;
}

for (const [kind, answer] of [['sofort', v => v], ['als Promise', async v => { await sleep(5); return v; }]]) {
  test(`until: falsch, falsch, wahr (${kind}) sind genau drei Prüfungen`, LIMIT, async () => {
    const answers = [false, false, true];
    let asked = 0;
    await until(() => answer(answers[asked++]), 'the third answer');
    assert.equal(asked, 3);
    await sleep(150);
    assert.equal(asked, 3, 'nobody asks on afterwards');
  });

  test(`until: immer falsch (${kind}) endet nach der Frist und nennt, worauf gewartet wurde`, LIMIT, async () => {
    let asked = 0;
    await assert.rejects(until(() => { asked += 1; return answer(false); }, 'the button is free', { within: 300 }), /never happened: the button is free/);
    assert.ok(asked > 1, 'asked more than once');
    const then = asked;
    await sleep(150);
    assert.equal(asked, then, 'nobody asks on afterwards');
  });
}

test('until: ohne eigene Angabe gilt eine Frist von fünf Sekunden', LIMIT, async () => {
  const start = performance.now();
  await assert.rejects(until(async () => false, 'nothing'), /never happened: nothing/);
  const took = performance.now() - start;
  assert.ok(took >= 4_900 && took < 9_000, `${Math.round(took)} ms`);
});

test('until: eine abgelehnte Prüfung beendet das Warten sofort und nennt den Grund', LIMIT, async () => {
  for (const check of [async () => { throw new Error('page closed'); }, () => { throw new Error('page closed'); }]) {
    let asked = 0;
    const left = await unhandled(() => assert.rejects(
      until(() => { asked += 1; return check(); }, 'the button is free'),
      e => /the button is free/.test(e.message) && /page closed/.test(e.message) && e.cause?.message === 'page closed',
    ));
    assert.equal(asked, 1);
    assert.deepEqual(left, []);
  }
});

test('until: eine Prüfung ohne Antwort hält den Ablauf nicht auf, ihre späte Ablehnung geht nicht verloren', LIMIT, async () => {
  let asked = 0;
  const left = await unhandled(async () => {
    const start = performance.now();
    await assert.rejects(until(() => { asked += 1; return sleep(1_300).then(() => { throw new Error('too late'); }); }, 'an answer', { within: 200 }), /never happened: an answer/);
    assert.ok(performance.now() - start < 1_250, 'gave up before the answer');
    await sleep(1_300);
  });
  assert.equal(asked, 1);
  assert.deepEqual(left, []);
});

test('until: nie zwei Prüfungen zugleich', LIMIT, async () => {
  let open = 0;
  let most = 0;
  let asked = 0;
  await until(async () => {
    open += 1;
    most = Math.max(most, open);
    await sleep(120); // longer than the pause between two checks
    open -= 1;
    return ++asked === 4;
  }, 'the fourth answer');
  assert.equal(asked, 4);
  assert.equal(most, 1);
});
