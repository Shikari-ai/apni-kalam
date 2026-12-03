// The loud-room command guess (lang.js mayBeCommand / commandPhrases / pickCommandGuess), with the
// numbers measured on the 30 Nov 5 dB babble clips (turbo, mean log P per token).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { mayBeCommand, endsLikeCommand, commandPhrases, pickCommandGuess } from '../web/lang.js';

test('only a short clip that could be a command gets a second look', () => {
  for (const t of ['कलम और ग्लास दबाएं', 'पलम सवार थे', 'कलम योजना सभा', 'प्रधानमंत्री ने एक सवाल', 'कलम सवार', 'प्रधानमंत्री']) {
    assert.equal(mayBeCommand(t), true, t);
  }
  for (const t of ['मानव हृदय में चार कक्ष होते हैं', 'मेरा नाम मीना है', 'प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना भोजन बनाते हैं', '']) {
    assert.equal(mayBeCommand(t), false, t);
  }
});

test('the phrase list: Hindi on Hindi papers, Hindi and English on English papers', () => {
  const hi = commandPhrases('hi'), en = commandPhrases('en');
  assert.ok(hi.every((p) => p.lang === 'hi') && hi.some((p) => p.cmd === 'next'));
  assert.ok(en.some((p) => p.lang === 'en') && en.some((p) => p.lang === 'hi'));
  assert.equal(hi.find((p) => p.cmd === 'delete').arg, 'last');
});

// scores for a phrase list: per-token logP by command (others far worse)
function scored(perByCmd, other = -3.6) {
  const phrases = commandPhrases('hi');
  return [phrases, phrases.map((p, i) => [i, 0, perByCmd[p.cmd] ?? other])];
}

test('a clear command that fits nearly as well as the free decode is guessed', () => {
  const [ph, sc] = scored({ next: -2.47, skip: -3.1 });          // "कलम और ग्लास दबाएं": next, free -1.60
  const g = pickCommandGuess(ph, sc, -1.60);
  assert.equal(g.cmd, 'next');
  assert.ok(g.p >= 0.9 && g.gap > -1.0, JSON.stringify(g));
});

test('her answer is not a command: the commands fit far worse than her own words', () => {
  const [ph, sc] = scored({ next: -3.29, delete: -3.4 });       // a long answer, free -0.42
  assert.equal(pickCommandGuess(ph, sc, -0.42), null);
  const [ph2, sc2] = scored({ next: -3.28, delete: -3.33 });    // her name: no clear winner
  assert.equal(pickCommandGuess(ph2, sc2, -1.81), null);
});

test('go-to phrases for the paper\'s questions are scored too (up to 10)', () => {
  const ph = commandPhrases('hi', 3);
  assert.deepEqual(ph.filter((p) => p.cmd === 'goto').map((p) => [p.arg, p.phrase]), [[1, 'कलम, सवाल एक'], [2, 'कलम, सवाल दो'], [3, 'कलम, सवाल तीन']]);
  assert.equal(commandPhrases('hi', 40).filter((p) => p.cmd === 'goto').length, 10);
  assert.equal(commandPhrases('hi').filter((p) => p.cmd === 'goto').length, 0);
});

test('the 11-run check: a real "next" at p 0.91, gap -1.85 is now guessed; noisy forms of सवाल open the gate', () => {
  const phrases = commandPhrases('hi', 3);
  const sc = phrases.map((p, i) => [i, 0, p.cmd === 'next' ? -3.2 : p.cmd === 'prev' ? -3.5 : -3.9]);
  const g = pickCommandGuess(phrases, sc, -1.35);
  assert.equal(g?.cmd, 'next');
  for (const t of ['अवधिनाथ सभा', 'कलम सवार थे', 'वालं सबाइबू']) assert.equal(mayBeCommand(t), true, t);
});

test('a short clip ending like a command gets a second look, even without a Kalam-like first word', () => {
  // "कलम, मदद" heard as "वाला मूमादद" (e2e r_maths_paper, 3 Dec)
  for (const t of ['वाला मूमादद', 'फरम मदद', 'कलम सबाल', 'Callum help']) {
    assert.equal(endsLikeCommand(t), true, t);
    assert.equal(mayBeCommand(t), true, t);
  }
  for (const t of ['मानव हृदय में चार कक्ष होते हैं', 'मेरा नाम मीना है', 'पानी', '', 'यह सरकार की बड़ी मदद है']) {
    assert.equal(endsLikeCommand(t), false, t);
  }
});
