// Tests for web/core.js (state machine) and web/lang.js (lines + parsers).
// Run: node --test tests/
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createMachine, STATES, resumeFromLog } from '../web/core.js';
import {
  LINES, t, fmtTime, normalize, tokens, editDistance, isWakeWord,
  parseReply, parseCommand, markUnsure, spokenWithMarks, TURN_COMMANDS, commandFromAlt, commandOverGlitch, resolveCommand, digitsOfPress, mayBeFix, swapWord, unsureTextIdx, commandHead } from '../web/lang.js';

const Q = ['Photosynthesis kya hai?', 'पानी का फ़ॉर्मूला क्या है?', 'Name two gases.'];
const DEVANAGARI = /[ऀ-ॿ]/;

// ---------------------------------------------------------------------------
// A tiny fake app: feeds events, plays every speech instantly (tts_done),
// keeps a clock, and records every effect for later checks.
// ---------------------------------------------------------------------------
const ALL_SAYS = []; // every speech effect from every test, checked at the end

function words(text, low = []) {
  return text.split(/\s+/).map((w, i) => ({ w: ' ' + w, p: low.includes(i) ? 0.3 : 0.95, start: i, end: i + 0.5 }));
}

function exam(cfg = {}) {
  const m = createMachine({ questions: Q, minutes: 20, extra: 0, ...cfg });
  let now = 1_700_000_000_000;
  let clip = 0;
  const all = [];
  const h = {
    m,
    get s() { return m.state; },
    all,
    step(ev) {
      const fx = m.step(ev);
      all.push(...fx);
      ALL_SAYS.push(...fx.filter((e) => e.type === 'say' || e.type === 'say_text'));
      return fx;
    },
    // Send an event, then finish any speech the way the app would.
    send(ev) {
      const out = [...h.step(ev)];
      let guard = 0;
      while (m.state.name === STATES.SPEAKING && guard++ < 10) out.push(...h.step({ type: 'tts_done' }));
      return out;
    },
    say(text, low = []) {
      return h.send({ type: 'utterance', text, words: words(text, low), clipId: 'c' + ++clip });
    },
    silence(ms) { return h.send({ type: 'silence', ms }); },
    advance(ms, stepMs = 1000) {
      const out = [];
      const end = now + ms;
      while (now < end) {
        now = Math.min(end, now + stepMs);
        out.push(...h.step({ type: 'tick', now }));
      }
      return out;
    },
    logs(name) { return all.filter((e) => e.type === 'log' && e.event === name).map((e) => e.data); },
  };
  h.step({ type: 'tick', now });
  return h;
}

// Start -> calibrate -> (practice done quickly) -> listening on question 1.
function boot(cfg = {}) {
  const h = exam(cfg);
  h.send({ type: 'start' });
  h.step({ type: 'tts_done' });
  h.send({ type: 'calibrated', floorDb: -52 });
  if (cfg.practice !== false) {
    h.say('Priya Sharma');
    h.say('सही है');
    h.say('कलम, मदद');
  }
  assert.equal(h.s.name, STATES.LISTENING);
  return h;
}

const spoken = (fx) => fx.filter((e) => e.type === 'say' || e.type === 'say_text').map((e) => e.text).join(' | ');
const keys = (fx) => fx.flatMap((e) => (e.type === 'say' ? [e.key] : e.type === 'say_text' ? e.keys : []));
const listens = (fx) => fx.filter((e) => e.type === 'listen').map((e) => e.mode);

// ===========================================================================
// lang.js
// ===========================================================================

test('LINES: same keys in Hindi and English, Hindi in Devanagari', () => {
  const hi = Object.keys(LINES.hi).sort();
  const en = Object.keys(LINES.en).sort();
  assert.deepEqual(hi, en);
  for (const k of hi) {
    if (k === 'repeat' || k === 'skip_text') continue; // pure placeholders
    assert.match(LINES.hi[k], DEVANAGARI, `hi.${k} should be Devanagari`);
    assert.doesNotMatch(LINES.en[k], DEVANAGARI, `en.${k} should be English`);
  }
});

test('LINES: the spoken lines from the spec are present', () => {
  assert.equal(t('calibrate', 'hi'), 'तीन सेकंड चुप रहिए।');
  assert.equal(t('rejected', 'hi'), 'हटा दिया। दोबारा बोलिए।');
  assert.equal(t('ask_reply', 'hi'), 'सही है या गलत?');
  assert.equal(t('gave_up', 'hi'), 'यह लाइन नहीं लिखी। दोबारा बोलिए।');
  assert.equal(t('confirm_first', 'hi'), 'पहले बताइए, पिछली लाइन सही है या गलत?');
  assert.equal(t('time_up', 'hi'), 'समय ख़त्म। आंसर सेव हो गया।');
  assert.equal(t('nothing_changed', 'hi'), 'ठीक है, कुछ नहीं बदला।');
  assert.equal(t('confirm_finish', 'hi'), 'एग्ज़ाम ख़त्म करें?');
  assert.equal(t('unknown_command', 'hi', { text: 'चलो' }),
    'मैंने सुना: कलम, चलो। यह कोई कमांड नहीं है, कुछ नहीं लिखा। आंसर "कलम" कहे बिना बोलिए। सारे कमांड: कलम, मदद।');
  assert.equal(t('confirm_delete', 'hi', { line: 'पौधे हरे हैं' }), 'आख़िरी लाइन: पौधे हरे हैं। हटा दूँ?');
  assert.equal(t('time_left_extra', 'hi', { n: 15 }), '15 मिनट बचे हैं, एक्स्ट्रा टाइम मिलाकर।');
  assert.match(t('offer_unsure', 'hi'), /^धीरे और माइक के पास बोलिए।/);
  assert.equal(t('resumed', 'hi'), 'फिर से सुन रहा हूँ।');
  assert.equal(t('mic_missing', 'hi'), 'माइक नहीं मिल रहा, इनविजिलेटर को बुलाइए।');
});

test('t(): fills vars, falls back to Hindi, then to the key', () => {
  assert.equal(t('question', 'en', { n: 2, total: 3, q: 'Why?' }), 'Question 2 of 3: Why?');
  assert.equal(t('question', 'hi', { n: 1, total: 3, q: 'क्यों?' }), 'सवाल 1, 3 में से: क्यों?');
  assert.equal(t('readback', 'xx', { text: 'a' }), 'मैंने लिखा: a। सही है?');
  assert.equal(t('no_such_key', 'en'), 'no_such_key');
  assert.equal(t('time_left', 'en', {}), ' minutes left.');
});

test('fmtTime, normalize, tokens, editDistance', () => {
  assert.equal(fmtTime(0), '00:00');
  assert.equal(fmtTime(75.9), '01:15');
  assert.equal(fmtTime(3725), '62:05');
  assert.equal(normalize('क़लम'), normalize('कलम'));
  assert.equal(normalize('हाँ'), normalize('हां'));
  assert.equal(normalize('ग़लत'), normalize('गलत'));
  assert.equal(normalize('सवाल ३'), 'सवाल 3');
  assert.equal(normalize('Sahī'), 'sahi');
  assert.deepEqual(tokens('Kalam, agla sawaal!'), ['kalam', 'agla', 'sawaal']);
  assert.deepEqual(tokens('सही है।'), ['सही', 'है']);
  assert.deepEqual(tokens("It's right."), ['its', 'right']);
  assert.deepEqual(tokens('sawal3'), ['sawal', '3']);
  assert.equal(editDistance('kalam', 'kalam'), 0);
  assert.equal(editDistance('kalam', 'qalam'), 1);
  assert.equal(editDistance('kalam', 'kalm'), 1);
  assert.equal(editDistance('कलम', 'कलाम'), 1);
  assert.equal(editDistance('', 'abc'), 3);
});

test('parseReply: yes in both scripts and Whisper spellings', () => {
  for (const s of ['सही है', 'सही', 'सही है।', 'sahi hai', 'Sahi hai.', 'sahi he', 'Sahi', 'haan', 'Haan ji', 'हाँ',
    'हां', 'हाँ जी', 'yes', 'Yes.', 'yeah', 'ok', 'Okay.', 'theek hai', 'Thik hai', 'ठीक है', 'bilkul sahi',
    'correct', "That's right.", 'हाँ जी सही है', 'haan haan sahi hai', 'Sahi hai. Sahi hai.', 'sahi hai na', 'likh do']) {
    assert.equal(parseReply(s), 'yes', s);
  }
});

test('parseReply: no in both scripts; a reject word always wins', () => {
  for (const s of ['गलत', 'ग़लत', 'गलत है', 'galat', 'Galat hai.', 'ghalat', 'नहीं', 'नही', 'nahi', 'nahin',
    'no', 'No.', 'wrong', 'Wrong.', 'nope', 'sahi nahi hai', 'सही नहीं है', 'not right', 'haan galat hai',
    'nahi yeh galat hai', 'नहीं, गलत है', 'mat likho', "No, it's wrong."]) {
    assert.equal(parseReply(s), 'no', s);
  }
});

// 5 Dec e2e d_ (noisy room): "गलत है" came back "गलते", "गलते है।", "अगलत है।" 9 times across runs,
// each left her line waiting. A G-L-T word is a no; never fuzzy the other way.
test('parseReply: "galat" as the ear mishears it in noise is still a no; nothing sounds its way to a yes', () => {
  for (const s of ['गलते', 'गलते।', 'गलते है।', 'अगलत है।', 'अगलत। नहीं', 'गलती है', 'galati', 'Galti hai', 'गलथ है']) {
    assert.equal(parseReply(s), 'no', s);
  }
  for (const s of ['गोल्ड', 'गले', 'कलत', 'ग्लूटेन', 'गल']) assert.equal(parseReply(s), 'unclear', s);
  for (const s of ['सही है', 'sahi hai', 'सहि है', 'ठीक है', 'हाँ जी']) assert.equal(parseReply(s), 'yes', s);
  assert.equal(parseReply('गलते। गलते।'), 'unclear');     // the ear's own prompt echo, as with "गलत। गलत।"
  assert.equal(parseReply('पौधे गलती से धूप में खाना बनाते हैं'), 'long');
});

test('parseReply: unclear and long', () => {
  for (const s of ['', '   ', 'hmm', 'kya?', 'ji', 'हम्म', 'Ha ha ha', 'हा हा', 'haha', 'na']) assert.equal(parseReply(s), 'unclear', JSON.stringify(s));
  assert.equal(parseReply('paudhe dhoop se khana banate hain'), 'long');
  assert.equal(parseReply('पौधे धूप से खाना बनाते हैं'), 'long');
  assert.equal(parseReply('Photosynthesis is a process'), 'long');
  // A long new sentence that happens to contain "nahi" is still long.
  assert.equal(parseReply('paudhe raat mein khana nahi banate hain'), 'long');
});

test('isWakeWord: Kalam variants in both scripts, but not ordinary words', () => {
  for (const w of ['kalam', 'Kalam,', 'KALAM', 'qalam', 'calm', 'Calm.', 'column', 'kalm', 'kalaam', 'callum',
    'khalam', 'कलम', 'क़लम', 'कलम।', 'कलाम', 'कॉलम']) {
    assert.ok(isWakeWord(w), w);
  }
  for (const w of ['कल', 'कमल', 'photosynthesis', 'paani', 'kal', 'the', 'पानी', 'sahi', 'close',
    'कैल्शियम', 'कैल्सियम', 'calcium']) {
    assert.ok(!isWakeWord(w), w);
  }
});

// Regression (strict e2e, real FLEURS voice, 2026-11-30): "कैल्शियम और पोटैशियम जैसे तत्वों…" was an
// unknown Kalam command ("मैंने सुना: … आंसर में लिखूँ?"), so her "galat" left it unwritten every time.
test('parseCommand: an answer about calcium is dictation, not a command', () => {
  assert.equal(parseCommand('कैल्शियम और पोटेशियम जैसे तत्वों को धातु माना जाता है'), null);
  assert.equal(parseCommand('कैल्शियम हड्डियों के लिए जरूरी है'), null);
  assert.equal(parseCommand('Calcium is needed for strong bones'), null);
  assert.deepEqual(parseCommand('कलमें अगला सवाल'), { cmd: 'next', arg: null });   // a K-L-M-… hearing still wakes
});

test('parseCommand: not a command unless the first word is Kalam', () => {
  assert.equal(parseCommand('Photosynthesis mein paudhe dhoop se khana banate hain'), null);
  assert.equal(parseCommand('agla sawaal'), null); // no wake word
  assert.equal(parseCommand('paudhe kalam se likhte hain'), null); // Kalam not first
  assert.equal(parseCommand('कल बारिश हुई'), null);
  assert.equal(parseCommand(''), null);
  assert.deepEqual(parseCommand('Okay, Kalam, agla sawaal'), { cmd: 'next', arg: null }); // leading filler
});

test('parseCommand: every command in Devanagari, Latin and English', () => {
  const cases = [
    ['help', ['कलम, मदद', 'Kalam madad', 'Calm, help.', 'qalam madad karo', 'कलम हेल्प']],
    ['repeat', ['कलम, फिर से बोलो', 'Kalam phir se bolo', 'Kalam, fir se bolo', 'Kalam, say again', 'Kalam repeat', 'कलम दोबारा बोलो']],
    ['where', ['कलम, कहाँ हूँ', 'कलम कहां हूं', 'Kalam kahan hoon', 'Kalam, where am I?', 'kalam main kahaan hun']],
    ['read', ['कलम, पढ़ के सुनाओ', 'कलम पढ़कर सुनाओ', 'Kalam padh ke sunao', 'Kalam, parh ke sunao', 'Kalam, read answer', 'Column, padho']],
    ['delete', ['कलम, लास्ट लाइन हटाओ', 'कलम आख़िरी लाइन हटाओ', 'Kalam last line hatao', 'Kalam, hata do', 'Kalam, delete last line', 'Kalam remove']],
    ['next', ['कलम, अगला सवाल', 'कलम अगले सवाल', 'Kalam agla sawaal', 'Kalam agla sawal', 'Kalam, aglaa saval', 'Kalam, next question', 'कलम नेक्स्ट क्वेश्चन', 'Kalam, agla sawwal', 'कलम, नेक्स सवाल।', 'Kalam, nex question']],
    ['prev', ['कलम, पिछला सवाल', 'Kalam pichhla sawaal', 'Kalam pichla sawal', 'Kalam, previous question', 'कलम प्रीवियस क्वेश्चन']],
    ['repeat_question', ['कलम, सवाल दोबारा', 'कलम सवाल दो बारा', 'Kalam sawaal dobara', 'Kalam, sawal dubara', 'Kalam, repeat question', 'Kalam, question again', 'Kalam, sawaal padh ke sunao', 'Kalam sawaal']],
    ['time', ['कलम, कितना टाइम बचा', 'कलम कितना समय बचा है', 'Kalam kitna time bacha', 'Kalam, kitna time bacha hai?', 'Kalam, how much time left', 'Kalam time']],
    ['finish', ['कलम, एग्ज़ाम ख़त्म', 'कलम एग्जाम खत्म करो', 'Kalam exam khatam', 'Kalam, exam khatm karo', 'Kalam, finish exam', 'Kalam submit', 'Kalam, khatam', 'कलम परीक्षा समाप्त']],
    ['skip', ['कलम, छोड़ दो', 'Kalam chhod do', 'Kalam, chod do', 'Kalam skip']],
    ['slower', ['कलम, धीरे बोलो', 'Kalam dheere bolo', 'Kalam, slower']],
    ['faster', ['कलम, तेज़ बोलो', 'कलम तेज बोलो', 'Kalam tez bolo', 'Kalam, faster']],
  ];
  for (const [cmd, list] of cases) {
    for (const s of list) assert.equal(parseCommand(s)?.cmd, cmd, s);
  }
  assert.deepEqual(parseCommand('कलम, इंग्लिश में'), { cmd: 'lang', arg: 'en' });
  assert.deepEqual(parseCommand('Kalam, English mein'), { cmd: 'lang', arg: 'en' });
  assert.deepEqual(parseCommand('Kalam, Hindi mein'), { cmd: 'lang', arg: 'hi' });
  assert.deepEqual(parseCommand('कलम, हिंदी में'), { cmd: 'lang', arg: 'hi' });
});

test('parseCommand: question numbers in every form', () => {
  const cases = [
    ['कलम, सवाल 3', 3], ['कलम सवाल ३', 3], ['कलम, सवाल तीन', 3], ['Kalam sawaal teen', 3], ['Kalam, sawaal 2', 2],
    ['Kalam, question three', 3], ['Kalam, question number 2', 2], ['Kalam teesra sawaal', 3], ['कलम दूसरा सवाल', 2],
    ['Kalam, pehla sawaal', 1], ['Kalam sawaal do', 2], ['Kalam, 3', 3], ['Kalam sawal3', 3], ['Kalam, sawaal 12', 12],
  ];
  for (const [s, n] of cases) assert.deepEqual(parseCommand(s), { cmd: 'goto', arg: n }, s);
  // "do" after a verb is not a number.
  assert.equal(parseCommand('Kalam, sawaal padh do').cmd, 'repeat_question');
});

test('parseCommand: help line phrases all parse as real commands', () => {
  for (const lang of ['hi', 'en']) {
    const list = t('help', lang).split(/:\s*/)[1].split(/[।.]/).map((s) => s.trim()).filter(Boolean);
    assert.ok(list.length >= 12, lang);
    for (const phrase of list) {
      const c = parseCommand('Kalam ' + phrase);
      assert.ok(c && c.cmd !== 'unknown', `${lang}: "${phrase}" -> ${JSON.stringify(c)}`);
    }
  }
});

test('parseCommand: unknown commands and long dictation after Kalam', () => {
  assert.deepEqual(parseCommand('Kalam'), { cmd: 'unknown', arg: '' });
  assert.deepEqual(parseCommand('Kalam, chai lao'), { cmd: 'unknown', arg: 'chai lao' });
  assert.equal(parseCommand('Column mein chromatography hoti hai').cmd, 'unknown');
  // More than 6 words after the wake word = dictation, even with a command word.
  assert.equal(parseCommand('Column ka matlab hai ek line jo agla step batati hai').cmd, 'unknown');
  assert.equal(parseCommand('Kalam, time khatam?').cmd, 'time'); // "time khatam" is not "exam khatam"
});

test('markUnsure / spokenWithMarks', () => {
  const text = 'Photosynthesis mein paudhe dhoop se khana banate hain';
  const ws = words(text, [3]);
  const r = markUnsure(text, ws);
  assert.deepEqual(r.unsureIdx, [3]);
  assert.equal(r.spoken, 'Photosynthesis mein paudhe शायद dhoop se khana banate hain');
  // Threshold is configurable; p exactly at threshold is sure.
  assert.deepEqual(markUnsure(text, ws, 0.3).unsureIdx, []);
  // One marker per run of unsure words.
  assert.equal(markUnsure(text, words(text, [1, 2, 5])).spoken, 'Photosynthesis शायद mein paudhe dhoop se शायद khana banate hain');
  assert.equal(spokenWithMarks(text, ws, [0, 7]), 'शायद Photosynthesis mein paudhe dhoop se khana banate शायद hain');
  // No words: nothing marked; indices then refer to the text's words.
  assert.deepEqual(markUnsure('hello there', null), { spoken: 'hello there', unsureIdx: [] });
  assert.equal(spokenWithMarks('a b c', [], [1], 'maybe'), 'a maybe b c');
  assert.equal(spokenWithMarks(' a b ', ws, []), 'a b');
});

// ===========================================================================
// core.js
// ===========================================================================

test('core.js is pure: no DOM, audio, fetch or timers', () => {
  const src = readFileSync(new URL('../web/core.js', import.meta.url), 'utf8').replace(/\/\/.*$/gm, '');
  for (const bad of ['document', 'window', 'fetch(', 'setTimeout', 'setInterval', 'Date.now', 'new Date', 'Audio', 'navigator', 'localStorage']) {
    assert.ok(!src.includes(bad), `core.js must not use ${bad}`);
  }
});

test('FULL EXAM: practice, 2 questions, galat, sahi hai, hatao with confirm, warnings, khatam', () => {
  const h = exam({ minutes: 20, extra: 0 });
  assert.equal(h.s.name, STATES.SETUP);

  // Invigilator clicks Start: quiet-room line, then calibration.
  let fx = h.send({ type: 'start' });
  assert.deepEqual(keys(fx), ['calibrate']);
  assert.equal(h.s.name, STATES.CALIBRATING);
  h.step({ type: 'tts_done' });
  assert.equal(h.s.waitingFor, 'calibrate');

  // Practice round: the timer does not move.
  fx = h.send({ type: 'calibrated', floorDb: -50 });
  assert.deepEqual(keys(fx), ['practice_intro']);
  assert.equal(h.s.name, STATES.PRACTICE);
  assert.deepEqual(listens(fx), ['answer']);
  h.advance(20000);
  assert.equal(h.s.remainingMs, 20 * 60000);

  fx = h.say('Priya Sharma');
  assert.equal(h.s.name, STATES.CONFIRMING);
  assert.match(spoken(fx), /Priya Sharma/);
  assert.deepEqual(keys(fx), ['practice_readback']);
  fx = h.say('सही है');
  assert.deepEqual(keys(fx), ['practice_good', 'practice_try_command']);
  assert.equal(h.s.name, STATES.PRACTICE);
  assert.equal(h.s.lines.length, 0, 'the practice name is never written');

  fx = h.say('कलम, मदद');
  assert.deepEqual(keys(fx), ['help', 'exam_start', 'question']);
  assert.match(spoken(fx), /सवाल 1, 3 में से: Photosynthesis kya hai\?/);
  assert.equal(h.s.name, STATES.LISTENING);
  assert.ok(h.s.timer.running);
  assert.equal(h.logs('started').length, 1);

  // Question 1: an answer with one unsure word, read back with "shayad".
  fx = h.say('Photosynthesis mein paudhe dhoop se khana banate hain', [3]);
  assert.equal(h.s.name, STATES.CONFIRMING);
  assert.equal(spoken(fx), 'मैंने लिखा: Photosynthesis mein paudhe dhoop se khana banate hain। सही है?');   // unsure: underlined only
  assert.deepEqual(listens(fx), ['reply']);
  assert.equal(h.s.lines.length, 0, 'nothing is saved before sahi hai');
  assert.equal(h.s.pending.text, 'Photosynthesis mein paudhe dhoop se khana banate hain');

  // Galat: discarded, she says it again.
  fx = h.say('galat');
  assert.deepEqual(keys(fx), ['rejected']);
  assert.equal(h.s.name, STATES.LISTENING);
  assert.equal(h.s.pending, null);
  assert.equal(h.logs('line_rejected').length, 1);

  h.advance(30000);
  h.say('Photosynthesis mein paudhe dhoop se khana banate hain');
  fx = h.say('सही है');
  assert.deepEqual(fx.filter((e) => e.type === 'beep').map((e) => e.kind), ['saved', 'listen']);
  assert.equal(h.s.lines.length, 1);
  const first = h.s.lines[0];
  assert.equal(first.q, 1);
  assert.equal(first.text, 'Photosynthesis mein paudhe dhoop se khana banate hain');
  assert.equal(first.clip_id, 'c6');
  assert.equal(first.reply_clip_id, 'c7');
  assert.ok(first.t >= 30, 'saved with exam time');

  // A second line, then "last line hatao" with confirmation.
  h.say('Ismein chlorophyll ki zaroorat hoti hai');
  h.say('haan');
  assert.equal(h.s.lines.length, 2);
  fx = h.say('कलम, लास्ट लाइन हटाओ');
  assert.equal(h.s.name, STATES.CONFIRM_ACTION);
  assert.equal(spoken(fx), 'आख़िरी लाइन: Ismein chlorophyll ki zaroorat hoti hai। हटा दूँ?');
  assert.equal(h.s.lines.length, 2, 'hatao waits for confirmation');
  fx = h.say('सही है');
  assert.deepEqual(keys(fx), ['deleted']);
  assert.equal(h.s.lines.length, 1);
  assert.equal(h.logs('line_deleted')[0].text, 'Ismein chlorophyll ki zaroorat hoti hai');

  // Next question; 15-minute warning waits for her pause.
  fx = h.say('Kalam, agla sawaal');
  assert.deepEqual(keys(fx), ['question']);
  assert.equal(h.s.q, 2);
  assert.match(spoken(fx), /सवाल 2, 3 में से/);
  h.advance(5 * 60000);
  assert.equal(h.s.pendingWarning, 15);
  assert.equal(h.s.name, STATES.LISTENING, 'no interruption while she may be talking');
  fx = h.silence(1000);
  assert.deepEqual(keys(fx), [], 'a short pause is not enough');
  fx = h.silence(2000);
  assert.deepEqual(keys(fx), ['time_left']);
  assert.match(spoken(fx), /^1[45] मिनट बचे हैं।$/);
  assert.equal(h.s.name, STATES.LISTENING);

  h.say('H2O', []);
  h.say('sahi hai');
  assert.equal(h.s.lines.length, 2);
  assert.equal(h.s.lines[1].q, 2);

  // 5-minute warning rides along after the next saved line.
  h.advance(10 * 60000);
  assert.equal(h.s.pendingWarning, 5);
  h.say('Do hydrogen aur ek oxygen');
  fx = h.say('yes');
  assert.deepEqual(keys(fx), ['time_left']);
  assert.match(spoken(fx), /^5 मिनट बचे हैं।$/);

  // 1-minute warning (50 s left when her pause comes).
  h.advance(3 * 60000 + 40000);
  assert.equal(h.s.pendingWarning, 1);
  fx = h.silence(5000);
  assert.deepEqual(keys(fx), ['time_left_one']);
  assert.deepEqual(h.logs('warning').map((w) => w.minutes), [15, 5, 1]);

  // Exam khatam asks first.
  fx = h.say('Kalam, exam khatam');
  assert.deepEqual(keys(fx), ['confirm_finish']);
  assert.equal(h.s.name, STATES.CONFIRM_ACTION);
  fx = h.say('हाँ');
  assert.equal(h.s.name, STATES.FINISHED);
  assert.deepEqual(keys(fx), ['finished']);
  assert.ok(fx.some((e) => e.type === 'finish'));
  assert.equal(h.logs('finished')[0].reason, 'student');
  assert.deepEqual(h.s.lines.map((l) => [l.q, l.text]), [
    [1, 'Photosynthesis mein paudhe dhoop se khana banate hain'],
    [2, 'H2O'],
    [2, 'Do hydrogen aur ek oxygen'],
  ]);
  // Every saved line is in the log; commands were never written.
  assert.equal(h.logs('line_saved').length, 4);
  assert.ok(h.s.lines.every((l) => !/kalam|कलम/i.test(l.text)));

  // After the end nothing more is written, late speech is only audited.
  h.say('aur ek line');
  assert.equal(h.s.lines.length, 3);
  assert.equal(h.logs('heard').at(-1).kind, 'late');
});

test('saved line keeps the words and unsure indices for the sheet', () => {
  const h = boot();
  h.say('Paudhe oxygen chhodte hain', [1]);
  h.say('sahi hai');
  const [l] = h.s.lines;
  assert.deepEqual(l.unsure, [1]);
  assert.equal(l.words.length, 4);
  const saved = h.logs('line_saved').at(-1);
  for (const k of ['q', 'text', 'words', 'unsure', 'clip_id', 'reply_clip_id', 't']) assert.ok(k in saved, k);
});

test('unsure words are underlined, not spoken (default since 11 Dec)', () => {
  let h = boot();
  let fx = h.send({ type: 'utterance', text: 'a b c', words: words('a b c'), unsure: [2], clipId: 'x' });
  assert.equal(spoken(fx), 'मैंने लिखा: a b c। सही है?');
  assert.doesNotMatch(spoken(fx), /शायद/);
  assert.deepEqual(h.s.pending.unsure, [2]);
  h.say('sahi hai');
  assert.deepEqual(h.s.lines.at(-1).unsure, [2], 'still underlined on the sheet');
  fx = h.say('Kalam, padh ke sunao');
  assert.doesNotMatch(spoken(fx), /शायद/);
  h = exam({ lang: 'en', minutes: 30 });
  h.send({ type: 'start' }); h.step({ type: 'tts_done' }); h.send({ type: 'calibrated' });
  h.say('Asha'); h.say('yes'); h.say('Kalam, help');
  fx = h.say('Plants need sunlight', [2]);
  assert.equal(spoken(fx), 'I wrote: Plants need sunlight. Is it right?');
});

test('unsure indices passed in the utterance are used as given', () => {
  const h = boot({ speakUnsure: true });
  const fx = h.send({ type: 'utterance', text: 'a b c', words: words('a b c'), unsure: [2], clipId: 'x' });
  assert.match(spoken(fx), /a b शायद c/);
  assert.deepEqual(h.s.pending.unsure, [2]);
});

test('unclear ladder: two re-asks, the third gives up the line', () => {
  const h = boot();
  h.say('Paudhe hare hote hain');
  let fx = h.say('hmm');
  assert.deepEqual(keys(fx), ['ask_reply_key']);
  assert.ok(fx.some((e) => e.type === 'beep' && e.kind === 'error'));
  fx = h.say('kya');
  assert.deepEqual(keys(fx), ['ask_reply_key']);
  assert.equal(h.s.name, STATES.CONFIRMING);
  fx = h.say('umm');
  assert.deepEqual(keys(fx), ['gave_up']);
  assert.equal(h.s.name, STATES.LISTENING);
  assert.equal(h.s.lines.length, 0);
  assert.equal(h.logs('line_rejected').at(-1).reason, 'unclear');
});

test('8 s of silence while confirming counts as unclear; thinking pauses never prompt', () => {
  const h = boot();
  // Long thinking pause while answering: no prompt at all.
  assert.deepEqual(keys(h.silence(60000)), []);
  assert.equal(h.s.name, STATES.LISTENING);

  h.say('Paudhe hare hote hain');
  assert.deepEqual(keys(h.silence(7000)), []);
  assert.deepEqual(keys(h.silence(8000)), ['ask_reply_key']);
  assert.deepEqual(keys(h.silence(8000)), ['ask_reply_key']);
  assert.deepEqual(keys(h.silence(8000)), ['gave_up']);
  assert.equal(h.s.pending, null);
});

test('one silence reaction per listen even if the app repeats silence events', () => {
  const h = boot();
  h.say('Paudhe hare hote hain');
  h.step({ type: 'silence', ms: 8000 }); // -> SPEAKING, ask again
  assert.equal(h.s.name, STATES.SPEAKING);
  assert.deepEqual(h.step({ type: 'silence', ms: 9000 }), []); // ignored while speaking
  h.step({ type: 'tts_done' });
  assert.equal(h.s.pending.tries, 1);
});

test('a long sentence while confirming: "Pehle batayein..." and the line stays pending', () => {
  const h = boot();
  h.say('Paudhe hare hote hain');
  const fx = h.say('Unmein chlorophyll hota hai jo dhoop sokhta hai');
  assert.deepEqual(keys(fx), ['confirm_first']);
  assert.equal(h.s.name, STATES.CONFIRMING);
  assert.equal(h.s.pending.text, 'Paudhe hare hote hain');
  h.say('sahi hai');
  assert.equal(h.s.lines[0].text, 'Paudhe hare hote hain');
});

test('third galat in a row offers to write it marked unsure; sahi hai writes it fully underlined', () => {
  const h = boot();
  h.say('Mitochondria cell ka powerhouse hai');
  assert.deepEqual(keys(h.say('galat')), ['rejected']);
  h.say('Mitochondria cell ka powerhouse hai');
  assert.deepEqual(keys(h.say('nahi')), ['rejected']);
  h.say('Mitochondria cell ka powerhouse hai');
  const fx = h.say('गलत');
  assert.deepEqual(keys(fx), ['offer_unsure']);
  assert.equal(spoken(fx), 'धीरे और माइक के पास बोलिए। इसे शायद मार्क करके लिख दूँ?');
  assert.equal(h.s.name, STATES.CONFIRM_ACTION);
  h.say('sahi hai');
  const [l] = h.s.lines;
  assert.equal(l.text, 'Mitochondria cell ka powerhouse hai');
  assert.equal(l.all_unsure, true);
  assert.deepEqual(l.unsure, [0, 1, 2, 3, 4]);
  assert.equal(h.s.galatStreak, 0);
  assert.equal(h.logs('line_rejected').length, 2, 'the offered line was not rejected');
});

test('third galat offer: galat discards it and the streak restarts', () => {
  const h = boot();
  for (let i = 0; i < 3; i++) {
    h.say('Mitochondria cell ka powerhouse hai');
    h.say('galat');
  }
  const fx = h.say('nahi');
  assert.deepEqual(keys(fx), ['rejected']);
  assert.equal(h.s.lines.length, 0);
  assert.equal(h.s.galatStreak, 0);
  h.say('Mitochondria');
  assert.deepEqual(keys(h.say('galat')), ['rejected'], 'a fresh streak');
});

test('a saved line resets the galat streak', () => {
  const h = boot();
  h.say('a'); h.say('galat');
  h.say('b'); h.say('galat');
  h.say('c'); h.say('sahi hai');
  h.say('d'); assert.deepEqual(keys(h.say('galat')), ['rejected']);
});

test('commands outrank replies while confirming; info answers, then "Sahi hai?" again', () => {
  const h = boot();
  h.say('Paudhe hare hote hain');
  let fx = h.say('Kalam, kitna time bacha');
  assert.deepEqual(keys(fx), ['time_left', 'readback']);
  assert.equal(h.s.name, STATES.CONFIRMING);
  fx = h.say('Kalam, phir se bolo');
  assert.deepEqual(keys(fx), ['readback']);
  // Navigation, hatao and khatam get the longer-speech line.
  for (const c of ['Kalam, agla sawaal', 'Kalam, last line hatao', 'Kalam, exam khatam', 'Kalam, sawaal 3']) {
    fx = h.say(c);
    assert.deepEqual(keys(fx), ['confirm_first'], c);
    assert.equal(h.s.q, 1);
    assert.equal(h.s.name, STATES.CONFIRMING);
  }
  assert.equal(h.s.pending.tries, 0, 'commands do not use up the unclear ladder');
  // "Kalam, sahi hai" out of habit still confirms.
  h.say('Kalam, sahi hai');
  assert.equal(h.s.lines.length, 1);
});

test('after "Kalam" it is always a command: one Kalam does not know is said back, nothing written', () => {
  const h = boot();
  // The user's rule (2 Dec): words after "Kalam" are never her answer. "कितना" alone is not
  // "time", and a look-alike word ("स्क्वायर" ~ slower) does not make a question a command.
  for (const said of ['कलम, 2 गुना 3 कितना होता है', 'कलम दो गुना तीन कितना होता है', 'kalam 2 guna 3 kitna hota hai',
    'कलम, 2 × 3 कितना होता है?', 'कलम, 25 का स्क्वायर रूट क्या है', 'कलम, सूरज एक तारा है',
    'Column chromatography se rang alag hote hain', 'Kalam, chai lao',
    'कलम, आज मौसम बहुत अच्छा है और धूप भी निकली है']) {
    const fx = h.say(said);
    assert.deepEqual(keys(fx), ['unknown_command'], said);
    assert.equal(h.s.name, STATES.LISTENING, said);
    assert.equal(h.s.pending, null, said);
    assert.equal(h.s.action, null, said);
  }
  assert.equal(h.s.lines.length, 0);
  assert.equal(spoken(h.say('कलम, 2 गुना 3 कितना होता है')),
    'मैंने सुना: कलम, 2 गुना 3 कितना होता है। यह कोई कमांड नहीं है, कुछ नहीं लिखा। आंसर "कलम" कहे बिना बोलिए। सारे कमांड: कलम, मदद।');
  const heard = h.logs('heard').filter((e) => e.kind === 'unknown_command');
  assert.equal(heard.length, 10);
  assert.ok(heard.every((e) => e.written === false));
  // Real commands are unchanged.
  assert.notDeepEqual(keys(h.say('कलम, कितना टाइम बचा')), ['unknown_command']);
  assert.equal(h.logs('command').at(-1).cmd, 'time');
  assert.equal(h.s.lines.length, 0);
});

test('without "Kalam" a question is her answer: read back, then written', () => {
  const h = boot();
  for (const said of ['2 गुना 3 कितना होता है', '25 का स्क्वायर रूट क्या है']) {
    h.say(said);
    assert.equal(h.s.name, STATES.CONFIRMING, said);
    assert.equal(h.s.pending.text, said);
    h.say('sahi hai');
  }
  assert.deepEqual(h.s.lines.map((l) => l.text), ['2 गुना 3 कितना होता है', '25 का स्क्वायर रूट क्या है']);
});

test('hatao: nothing to delete, galat keeps it, 16 s silence keeps it', () => {
  const h = boot();
  assert.deepEqual(keys(h.say('Kalam, last line hatao')), ['no_line_to_delete']);
  h.say('Paudhe hare hote hain');
  h.say('sahi hai');
  h.say('Kalam, last line hatao');
  assert.deepEqual(keys(h.say('galat')), ['nothing_changed']);
  assert.equal(h.s.lines.length, 1);
  h.say('Kalam, last line hatao');
  assert.deepEqual(keys(h.silence(15000)), []);
  assert.deepEqual(keys(h.silence(16000)), ['nothing_changed']);
  assert.equal(h.s.lines.length, 1);
  assert.equal(h.logs('line_deleted').length, 0);
  // Three unclear replies to "Hata doon?" also change nothing.
  h.say('Kalam, last line hatao');
  h.say('hmm'); h.say('kya'); assert.deepEqual(keys(h.say('umm')), ['nothing_changed']);
  assert.equal(h.s.lines.length, 1);
});

test('hatao removes only the current question\'s last line', () => {
  const h = boot();
  h.say('one'); h.say('sahi hai');
  h.say('Kalam, agla sawaal');
  assert.deepEqual(keys(h.say('Kalam, last line hatao')), ['no_line_to_delete']);
  h.say('two'); h.say('sahi hai');
  h.say('three'); h.say('sahi hai');
  h.say('Kalam, last line hatao'); h.say('haan');
  assert.deepEqual(h.s.lines.map((l) => l.text), ['one', 'two']);
});

test('khatam: galat keeps the exam going', () => {
  const h = boot();
  h.say('Kalam, exam khatam');
  assert.deepEqual(keys(h.say('nahi')), ['nothing_changed']);
  assert.equal(h.s.name, STATES.LISTENING);
  assert.ok(h.s.timer.running);
});

test('time runs out: "Samay khatam", finish, the pending line is audited not written', () => {
  const h = boot({ minutes: 2, extra: 1 });
  h.say('Paudhe hare hote hain');
  assert.equal(h.s.name, STATES.CONFIRMING);
  const fx = h.advance(3 * 60000 + 2000);
  assert.equal(h.s.name, STATES.FINISHED);
  assert.deepEqual(keys(fx), ['time_up']);
  assert.equal(spoken(fx), 'समय ख़त्म। आंसर सेव हो गया।');
  assert.ok(fx.some((e) => e.type === 'finish'));
  const fin = h.logs('finished')[0];
  assert.equal(fin.reason, 'time');
  assert.equal(fin.unconfirmed.text, 'Paudhe hare hote hain');
  assert.equal(h.s.lines.length, 0);
  // Late "sahi hai" after the end writes nothing.
  h.say('sahi hai');
  assert.equal(h.s.lines.length, 0);
  assert.equal(h.s.remainingMs, 0);
});

test('timer counts minutes + extra from the end of practice', () => {
  const h = exam({ minutes: 10, extra: 5 });
  h.send({ type: 'start' }); h.step({ type: 'tts_done' });
  h.send({ type: 'calibrated' });
  h.advance(60000); // a slow practice round
  assert.equal(h.s.remainingMs, 15 * 60000);
  assert.deepEqual(keys(h.say('Kalam, kitna time bacha')), ['time_not_started', 'practice_say_name']);
  h.say('Ravi'); h.say('sahi hai'); h.say('Kalam madad');
  h.advance(60000);
  assert.equal(h.s.remainingMs, 14 * 60000);
  const fx = h.say('Kalam, kitna time bacha');
  assert.equal(spoken(fx), '14 मिनट बचे हैं, एक्स्ट्रा टाइम मिलाकर।');
  h.advance(13 * 60000 + 30000);
  assert.equal(spoken(h.say('Kalam time')), '30 सेकंड बचे हैं।');
});

test('warnings: none at or above the paper length; a jump queues only the smallest', () => {
  const h = boot({ minutes: 10 });
  assert.equal(h.s.timer.warned[15], true);
  h.advance(9 * 60000 + 20000, 60000 * 5); // big jumps (e.g. a sleeping laptop)
  assert.equal(h.s.pendingWarning, 1);
  assert.deepEqual(keys(h.silence(2000)), ['time_left_one']);
  assert.deepEqual(h.logs('warning').map((w) => w.minutes), [1]);
});

test('a late 1-minute warning says the seconds; an asked-for time replaces the warning', () => {
  const h = boot({ minutes: 6 });
  h.advance(5 * 60000 + 40000);
  assert.equal(h.s.pendingWarning, 1);
  assert.equal(spoken(h.silence(2000)), '20 सेकंड बचे हैं।');

  const g = boot({ minutes: 6 });
  g.advance(60000 + 1000);
  assert.equal(g.s.pendingWarning, 5);
  assert.equal(spoken(g.say('Kalam, kitna time bacha')), '5 मिनट बचे हैं।');
  assert.equal(g.s.pendingWarning, null);
  assert.deepEqual(g.logs('warning').map((w) => w.minutes), [5]);
});

test('warnings wait while a line is being confirmed', () => {
  const h = boot({ minutes: 16 });
  h.say('Paudhe hare hote hain');
  h.advance(60000 + 1000);
  assert.equal(h.s.pendingWarning, 15);
  assert.deepEqual(keys(h.silence(3000)), [], 'not while confirming');
  const fx = h.say('galat');
  assert.deepEqual(keys(fx), ['rejected', 'time_left']);
  assert.match(fx.find((e) => e.type === 'say_text').text, /^हटा दिया। दोबारा बोलिए। 15 मिनट बचे हैं।$/);
});

test('navigation: next/prev/goto/repeat, edges and existing lines', () => {
  const h = boot();
  assert.deepEqual(keys(h.say('Kalam, pichhla sawaal')), ['first_question']);
  h.say('one'); h.say('sahi hai');
  assert.deepEqual(keys(h.say('Kalam, sawaal 3')), ['question']);
  assert.equal(h.s.q, 3);
  assert.equal(h.s.question, 'Name two gases.');
  assert.deepEqual(keys(h.say('Kalam, agla sawaal')), ['last_question']);
  assert.deepEqual(keys(h.say('Kalam, sawaal 7')), ['no_such_question']);
  assert.equal(h.s.q, 3);
  let fx = h.say('Kalam, pehla sawaal');
  assert.deepEqual(keys(fx), ['question', 'count_one']);
  assert.match(spoken(fx), /इस सवाल में एक लाइन लिखी है/);
  fx = h.say('Kalam, sawaal dobara');
  assert.match(spoken(fx), /^सवाल 1, 3 में से: Photosynthesis kya hai\?$/);
  h.say('Kalam, agla sawaal');
  assert.equal(h.s.q, 2);
  assert.deepEqual(h.logs('question').map((e) => e.q), [1, 3, 1, 2]);
});

test('the tester loop (2026-11-29): after the first saved line Kalam says how to go on; bare "agla sawal" moves on', () => {
  const h = boot();
  h.say('Champak chicha');
  let fx = h.say('sahi hai');
  assert.deepEqual(keys(fx), ['saved_hint'], 'the first line of a question: how to go on');
  assert.match(spoken(fx), /कलम, अगला सवाल/);
  h.say('Doosri line');
  fx = h.say('sahi hai');
  assert.deepEqual(keys(fx), [], 'later lines: the beep only');
  // what she said, without "Kalam": it moves on instead of being written into the answer
  fx = h.say('अगला सवाल');
  assert.equal(h.s.q, 2);
  assert.ok(h.s.lines.every((l) => l.text !== 'अगला सवाल'), 'never written as answer text');
  assert.deepEqual(keys(h.say('next question')), ['question']);
  assert.equal(h.s.q, 3);
  h.say('Last answer');
  assert.deepEqual(keys(h.say('sahi hai')), ['saved_hint_last'], 'the last question: how to finish');
  // inside a sentence the words stay hers
  h.say('agla sawal mein photosynthesis aata hai');
  assert.equal(h.s.name, STATES.CONFIRMING);
  assert.match(h.s.pending.text, /agla sawal mein/);
});

test('resolveCommand rule 7: a misheard bare "agla sawal" moves on only when short and about a question', async () => {
  const { resolveCommand } = await import('../web/lang.js');
  assert.equal(resolveCommand('अब नौ सवाल', 'अगला सवाल').cmd?.cmd, 'next');
  assert.equal(resolveCommand('अब नौ सवाल', 'कलम, अगला सवाल').cmd?.cmd, 'next');
  assert.equal(resolveCommand('पिछ्ला सवाल', 'पिछला सवाल').cmd?.cmd, 'prev');
  assert.equal(resolveCommand('मानव हृदय में चार कक्ष होते हैं', 'कलम, अगला सवाल').cmd, null, 'a real answer stays');
  assert.equal(resolveCommand('चार कक्ष', 'कलम, अगला सवाल').cmd, null, 'no word for question: stays');
  assert.equal(resolveCommand('अब नौ सवाल', 'कलम, मदद').cmd, null, 'only next / previous');
  // what the server really heard for a synthetic "अगला सवाल" (2026-11-29)
  assert.equal(resolveCommand('अब सवाल', 'अबला सवाल।').cmd?.cmd, 'next');
  assert.equal(resolveCommand('अगला सवाल', 'अदला सवाल।').cmd?.cmd, 'next');
  assert.equal(resolveCommand('दो सवाल', 'दो सवाल').cmd, null, '"two questions" is not a command');
});

test('where, read back with shayad, help, repeat', () => {
  const h = boot({ speakUnsure: true });
  h.say('Paudhe oxygen chhodte hain', [1]); h.say('sahi hai');
  h.say('Raat mein nahi'); h.say('sahi hai');
  let fx = h.say('Kalam, kahan hoon');
  assert.equal(spoken(fx), 'आप सवाल 1 पर हैं, 3 में से। इस सवाल में 2 लाइन लिखी हैं।');
  fx = h.say('Kalam, padh ke sunao');
  assert.equal(spoken(fx), 'सवाल 1 का जवाब: लाइन 1: Paudhe शायद oxygen chhodte hain. लाइन 2: Raat mein nahi.');
  fx = h.say('Kalam, phir se bolo');
  assert.equal(spoken(fx), 'सवाल 1 का जवाब: लाइन 1: Paudhe शायद oxygen chhodte hain. लाइन 2: Raat mein nahi.');
  assert.deepEqual(keys(fx), ['repeat']);
  assert.deepEqual(keys(h.say('Kalam, madad')), ['help']);
  h.say('Kalam, agla sawaal');
  assert.deepEqual(keys(h.say('Kalam padh ke sunao')), ['read_empty']);
  assert.ok(h.s.lines.every((l) => !l.text.includes('शायद')), 'the marker is spoken, never written');
});

test('chhod do: placeholder written for the pending sentence, clip kept', () => {
  const h = boot();
  assert.deepEqual(keys(h.say('Kalam, chhod do')), ['nothing_pending']);
  h.advance(65000);
  h.say('kuch samajh nahi aaya');
  const fx = h.say('Kalam, chhod do');
  assert.deepEqual(keys(fx), ['skipped']);
  const [l] = h.s.lines;
  assert.match(l.text, /^\[unclear at 01:0\d, check recording\]$/);
  assert.equal(l.skipped, true);
  assert.equal(l.heard, 'kuch samajh nahi aaya');
  assert.ok(l.clip_id);
});

test('speech rate and language switch', () => {
  const h = boot();
  assert.deepEqual(keys(h.say('Kalam, dheere bolo')), ['slower']);
  assert.equal(h.s.rate, 0.8);
  assert.deepEqual(keys(h.say('Kalam, dheere bolo')), ['rate_limit']);
  assert.equal(h.s.rate, 0.8);
  for (let i = 0; i < 3; i++) h.say('Kalam, tez bolo');
  assert.equal(h.s.rate, 1.4);
  assert.deepEqual(keys(h.say('Kalam, tez bolo')), ['rate_limit']);
  let fx = h.say('Kalam, English mein');
  assert.equal(h.s.lang, 'en');
  assert.equal(spoken(fx), 'Okay, I will listen in English now.');
  assert.equal(fx.find((e) => e.type === 'say').lang, 'en');
  assert.equal(fx.find((e) => e.type === 'say').rate, 1.4);
  fx = h.say('Plants make food');
  assert.equal(spoken(fx), 'I wrote: Plants make food. Is it right?');
  h.say('yes');
  fx = h.say('Kalam, Hindi mein');
  assert.equal(h.s.lang, 'hi');
  assert.equal(spoken(fx), 'ठीक है, अब हिंदी में सुनूँगा।');
});

test('English exam: English lines, "maybe" marker, yes/no/wrong replies', () => {
  const h = exam({ lang: 'en', minutes: 30, speakUnsure: true });
  h.send({ type: 'start' }); h.step({ type: 'tts_done' });
  let fx = h.send({ type: 'calibrated' });
  assert.match(spoken(fx), /^First, a short practice/);
  h.say('Asha'); h.say('yes');
  fx = h.say('Kalam, help');
  assert.match(spoken(fx), /Question 1 of 3: Photosynthesis kya hai\?$/);
  fx = h.say('Plants need sunlight', [2]);
  assert.equal(spoken(fx), 'I wrote: Plants need maybe sunlight. Is it right?');
  assert.deepEqual(keys(h.say('wrong')), ['rejected']);
  h.say('Plants need sunlight');
  assert.deepEqual(keys(h.say('hmm')), ['ask_reply_key']);
  assert.equal(spoken(h.say('Kalam, how much time left')), '30 minutes left. I wrote: Plants need sunlight. Is it right?');
  h.say('Yes, it is right.');
  assert.equal(h.s.lines[0].text, 'Plants need sunlight');
  h.say('Kalam, finish exam');
  fx = h.say('yes');
  assert.equal(spoken(fx), 'Exam finished. Your answers are saved.');
});

test('practice: silence nudges then moves on; galat retries the name', () => {
  const h = exam();
  h.send({ type: 'start' }); h.step({ type: 'tts_done' });
  h.send({ type: 'calibrated' });
  assert.deepEqual(keys(h.silence(5000)), []);
  assert.deepEqual(keys(h.silence(10000)), ['practice_say_name']);
  let fx = h.silence(10000);
  assert.deepEqual(keys(fx), ['practice_skip', 'practice_try_command']);
  assert.equal(h.s.practice.step, 'command');
  // A non-command in the command step: one retry, then the exam starts anyway.
  assert.deepEqual(keys(h.say('madad')), ['practice_command_retry']);
  fx = h.say('help');
  assert.deepEqual(keys(fx), ['practice_skip', 'exam_start', 'question']);
  assert.ok(h.s.timer.running);

  const g = exam();
  g.send({ type: 'start' }); g.step({ type: 'tts_done' }); g.send({ type: 'calibrated' });
  g.say('Prya');
  assert.deepEqual(keys(g.say('galat')), ['practice_name_retry']);
  g.say('Priya');
  assert.deepEqual(keys(g.say('sahi hai')), ['practice_good', 'practice_try_command']);
  // Any real command passes the command step.
  assert.deepEqual(keys(g.say('Kalam, kitna time bacha')), ['time_not_started', 'practice_cmd_good', 'exam_start', 'question']);
});

test('practice: a command before the name counts; then only the name is asked', () => {
  const h = exam();
  h.send({ type: 'start' }); h.step({ type: 'tts_done' }); h.send({ type: 'calibrated' });
  assert.deepEqual(keys(h.say('Kalam madad')), ['help', 'practice_say_name']);
  assert.deepEqual(keys(h.say('Kalam agla sawaal')), ['practice_only_name']);
  h.say('Priya');
  assert.deepEqual(keys(h.say('haan')), ['practice_good', 'exam_start', 'question']);
});

test('practice can be switched off', () => {
  const h = boot({ practice: false });
  assert.equal(h.logs('started')[0].practice, false);
  assert.equal(h.s.q, 1);
  assert.ok(h.all.some((e) => e.type === 'say_text' && e.keys[0] === 'exam_start_direct'));
});

test('echo gate: speech while SPEAKING is ignored; empty text restarts listening silently', () => {
  const h = boot();
  h.step({ type: 'utterance', text: 'Kalam, agla sawaal', clipId: 'z' });
  h.step({ type: 'tts_done' });
  assert.equal(h.s.q, 2);
  // Now speak something and feed an utterance before tts_done.
  h.step({ type: 'utterance', text: 'Paudhe', words: words('Paudhe'), clipId: 'y' });
  assert.equal(h.s.name, STATES.SPEAKING);
  assert.deepEqual(h.step({ type: 'utterance', text: 'मैंने लिखा', clipId: 'echo' }), []);
  h.step({ type: 'tts_done' });
  assert.equal(h.s.name, STATES.CONFIRMING);
  const fx = h.step({ type: 'utterance', text: '', words: [], clipId: 'drop' });
  assert.deepEqual(fx.filter((e) => e.type !== 'render'), [{ type: 'listen', mode: 'reply' }]);
  assert.equal(h.s.pending.tries, 0, 'a dropped clip is not an unclear reply');
});

test('every listen is preceded by the listen beep, and tts_done is ignored when not speaking', () => {
  const h = boot();
  assert.deepEqual(h.step({ type: 'tts_done' }), []);
  const fx = h.say('Paudhe hare hote hain');
  const i = fx.findIndex((e) => e.type === 'listen');
  assert.deepEqual(fx[i - 1], { type: 'beep', kind: 'listen' });
  assert.equal(h.s.waitingFor, 'reply');
});

test('pause and resume: the exam clock stops, the waiting line is read again', () => {
  const h = boot({ minutes: 20 });
  h.say('Paudhe hare hote hain');
  h.advance(60000);
  const before = h.s.remainingMs;
  let fx = h.send({ type: 'pause' });
  assert.equal(h.s.name, STATES.PAUSED);
  assert.deepEqual(keys(fx), ['paused']);
  h.advance(5 * 60000);
  assert.equal(h.s.remainingMs, before);
  assert.deepEqual(h.step({ type: 'utterance', text: 'sahi hai', clipId: 'p' }).filter((e) => e.type !== 'render'), []);
  fx = h.send({ type: 'resume' });
  assert.deepEqual(keys(fx), ['resumed', 'readback']);
  assert.equal(h.s.name, STATES.CONFIRMING);
  h.say('sahi hai');
  assert.equal(h.s.lines.length, 1);
  assert.deepEqual(h.logs('paused').length, 1);
  assert.deepEqual(h.logs('resumed').length, 1);
  assert.deepEqual(keys(h.send({ type: 'pause', reason: 'mic' })), ['mic_missing']);
  assert.deepEqual(keys(h.send({ type: 'resume' })), ['resumed', 'resume_at']);
});

test('events before start or with bad shapes do nothing', () => {
  const m = createMachine({ questions: Q });
  assert.deepEqual(m.step(null), []);
  assert.deepEqual(m.step({}), []);
  assert.deepEqual(m.step({ type: 'utterance', text: 'sahi hai' }), []);
  assert.deepEqual(m.step({ type: 'calibrated' }), []);
  assert.deepEqual(m.step({ type: 'nonsense' }), []);
  assert.equal(m.state.name, STATES.SETUP);
  assert.equal(m.state.total, 3);
  const m2 = createMachine({ paper: { questions: [{ text: 'Q one' }] } });
  assert.equal(m2.state.question, 'Q one');
});

// ===========================================================================
// One-key turns (docs/ONE_KEY_SPEC.md)
// ===========================================================================

const caps = (fx) => fx.filter((e) => e.type === 'capture').map((e) => e.op);
const beeps = (fx) => fx.filter((e) => e.type === 'beep').map((e) => e.kind);
const lastListen = (fx) => fx.filter((e) => e.type === 'listen').at(-1);
const keyListen = (keep, paused = false) => ({ type: 'listen', mode: 'answer', end: 'key', keep, paused });
const quiet = (fx) => fx.filter((e) => e.type !== 'render');

test('parseCommand: one-key turn commands "Kalam, ruko / likho / suno", strict', () => {
  assert.deepEqual(TURN_COMMANDS, ['think_pause', 'send', 'think_resume']);
  for (const s of ['Kalam, ruko', 'कलम, रुको', 'कलम रुकिए', 'Kalam ruk jao', 'Kalam, ek minute ruko', 'Calm, wait.', 'Kalam pause', 'क़लम, रुको।']) {
    assert.equal(parseCommand(s)?.cmd, 'think_pause', s);
  }
  for (const s of ['Kalam, likho', 'कलम, लिखो', 'Kalam likh do', 'कलम लिख दो', 'Kalam, bhej do', 'Kalam send', 'Kalam, ab likho', 'Qalam, likhiye']) {
    assert.equal(parseCommand(s)?.cmd, 'send', s);
  }
  for (const s of ['Kalam, suno', 'कलम, सुनो', 'Kalam chalo', 'कलम चलो', 'Kalam, resume']) {
    assert.equal(parseCommand(s)?.cmd, 'think_resume', s);
  }
  assert.deepEqual(parseCommand('Kalam, likho'), { cmd: 'send', arg: 'likho' });
  // "Do not write" is never "send"; two turn words are no clear command.
  assert.equal(parseCommand('Kalam, likho mat').cmd, 'unknown');
  assert.equal(parseCommand('Kalam, mat likho').cmd, 'unknown');
  assert.equal(parseCommand('Kalam ruko likho').cmd, 'unknown');
  // Without the wake word it is her answer.
  assert.equal(parseCommand('likho'), null);
  assert.equal(parseCommand('ruko aur socho'), null);
  // The old commands are unchanged.
  assert.equal(parseCommand('Kalam, padh ke sunao').cmd, 'read');
  assert.equal(parseCommand('Kalam, phir se bolo').cmd, 'repeat');
});

test('key mode is the default: answers and practice are key turns; replies stay plain', () => {
  const m = createMachine({ questions: Q });
  assert.equal(m.state.turnMode, 'key');
  assert.equal(m.state.holdMs, 1000);
  assert.equal(createMachine({ questions: Q, holdMs: 5000 }).state.holdMs, 1500, 'hold time clamped to 0.6-1.5 s');
  assert.equal(createMachine({ questions: Q, holdMs: 100 }).state.holdMs, 600);
  const h = exam();
  h.send({ type: 'start' }); h.step({ type: 'tts_done' });
  let fx = h.send({ type: 'calibrated' });
  // Practice is a key turn too: a tester's GPU fan never went quiet, the practice mic ran 30 s (30 Nov).
  assert.deepEqual(lastListen(fx), keyListen(false), 'practice: hold Space to send');
  assert.match(spoken(fx), /स्पेस दबाकर रखिए/, 'the practice prompt says how to send');
  h.say('Priya'); h.say('sahi hai');
  fx = h.say('कलम, मदद');
  assert.deepEqual(lastListen(fx), keyListen(false));
  assert.deepEqual(beeps(fx).at(-1), 'listen');
  assert.equal(h.s.turn.paused, false);
  assert.equal(h.logs('started')[0].turn_mode, 'key');
  assert.equal(h.logs('started')[0].hold_ms, 1000);
  fx = h.say('Paudhe hare hote hain');
  assert.deepEqual(lastListen(fx), { type: 'listen', mode: 'reply' }, 'sahi hai / galat auto-end');
  assert.equal(h.s.turn, null);
});

test('tap pauses (partial kept, soft line, no prompts); tap again resumes into the same sentence', () => {
  const h = boot();
  let fx = h.send({ type: 'key_tap', now: 1 });
  assert.deepEqual(caps(fx), ['pause'], 'recording stops; nothing is sent or thrown away');
  assert.equal(spoken(fx), 'रुक गया। सोचिए।');
  assert.deepEqual(lastListen(fx), keyListen(true, true), 'the same sentence, paused');
  assert.ok(!beeps(fx).includes('listen'), 'no "speak now" beep while she thinks');
  assert.equal(h.s.name, STATES.LISTENING);
  assert.equal(h.s.turn.paused, true);
  assert.equal(h.s.pending, null, 'nothing read back, nothing written');
  // Thinking: no silence prompts, no timeouts, however long.
  for (const ms of [8000, 15000, 60000, 600000]) assert.deepEqual(h.step({ type: 'silence', ms, heard: true }), []);
  fx = h.send({ type: 'key_tap' });
  assert.equal(spoken(fx), 'सुन रहा हूँ।');
  assert.deepEqual(beeps(fx), ['listen']);
  assert.deepEqual(lastListen(fx), keyListen(true, false), 'new speech appends to the same sentence');
  assert.equal(h.s.turn.paused, false);
  assert.deepEqual(h.logs('think_paused').map((d) => d.via), ['key']);
  assert.equal(h.logs('think_resumed').length, 1);
  assert.equal(h.s.lines.length, 0);
});

test('hold sends: "sent" chime, ONE combined sentence read back, saved as one line', () => {
  const h = boot();
  h.send({ type: 'key_tap' });
  h.send({ type: 'key_tap' });
  let fx = h.send({ type: 'key_hold' });
  assert.deepEqual(beeps(fx), ['sent']);
  assert.deepEqual(caps(fx), ['send']);
  assert.equal(h.s.name, STATES.LISTENING);
  assert.equal(h.s.turn.sending, true);
  assert.equal(h.s.waitingFor, 'transcript');
  // While the ear works the key, voice commands and silence do nothing.
  assert.deepEqual(h.step({ type: 'key_tap' }), []);
  assert.deepEqual(h.step({ type: 'key_hold' }), []);
  assert.deepEqual(h.step({ type: 'segment', text: 'Kalam, ruko', seg: 9 }), []);
  assert.deepEqual(h.step({ type: 'silence', ms: 20000, heard: true }), []);
  const both = 'Paudhe dhoop se khana banate hain aur oxygen chhodte hain';
  fx = h.say(both);
  assert.equal(h.s.name, STATES.CONFIRMING);
  assert.equal(spoken(fx), `मैंने लिखा: ${both}। सही है?`);
  assert.equal(h.s.turn, null);
  assert.deepEqual(h.logs('heard').find((d) => d.kind === 'answer').turn, { via: 'key', pauses: 1 });
  fx = h.say('sahi hai');
  assert.deepEqual(h.s.lines.map((l) => l.text), [both]);
  assert.deepEqual(lastListen(fx), keyListen(false), 'the next answer is a fresh sentence');
  assert.deepEqual(h.logs('turn_sent').map((d) => [d.via, d.pauses]), [['key', 1]]);
});

// With the auto-send guard OFF (setup "Auto-send after silence: Off") key mode keeps the v1
// behaviour: silence never sends. remindMs is set to v1's 15 s here (the v2 default is 8 s).
test('key mode, auto-send off: silence never ends or sends; one reminder once she has spoken', () => {
  const OFF = { autoSendMs: 0, remindMs: 15000 };
  const h = boot(OFF);
  assert.equal(h.s.autoSendMs, 0);
  assert.deepEqual(keys(h.silence(60000)), [], 'thinking before speaking: no prompt');
  assert.deepEqual(keys(h.send({ type: 'silence', ms: 30000, heard: false })), []);
  assert.deepEqual(keys(h.send({ type: 'silence', ms: 14000, heard: true })), []);
  let fx = h.send({ type: 'silence', ms: 15000, heard: true });
  assert.deepEqual(keys(fx), ['send_reminder']);
  assert.equal(spoken(fx), 'भेजना हो तो स्पेस दबाकर रखिए।');
  assert.deepEqual(lastListen(fx), keyListen(true), 'her sentence is kept');
  assert.deepEqual(caps(fx), [], 'never an auto-send');
  for (const ms of [15000, 30000, 120000, 600000]) assert.deepEqual(keys(h.send({ type: 'silence', ms, heard: true })), [], 'only once');
  assert.equal(h.s.name, STATES.LISTENING);
  assert.equal(h.s.pending, null);
  assert.ok(!h.all.some((e) => e.type === 'capture' && e.op === 'send'));
  assert.deepEqual(h.logs('turn_reminder').map((d) => d.reason), ['silence']);
  // Once per sentence: the next sentence may be reminded again.
  h.send({ type: 'key_hold' });
  h.say('Paudhe hare hote hain');
  h.say('sahi hai');
  assert.deepEqual(keys(h.send({ type: 'silence', ms: 15000, heard: true })), ['send_reminder']);
  // Never while she is paused.
  const g = boot(OFF);
  g.send({ type: 'key_tap' });
  assert.deepEqual(keys(g.send({ type: 'silence', ms: 60000, heard: true })), []);
  // The 5-minute recording cap asks too, never sends.
  const f = boot(OFF);
  assert.deepEqual(keys(f.send({ type: 'turn_full' })), ['send_reminder']);
  assert.ok(!f.all.some((e) => e.type === 'capture'));
});

test('key mode: a command said on its own goes at once, no hold (a tester waited after "Kalam, next", 2026-11-29)', () => {
  const h = boot();
  h.say('Jupiter'); h.say('sahi hai');                                  // a saved line, a fresh sentence opens
  let fx = h.send({ type: 'segment', text: 'Kalam, next question.', seg: 1, alone: true });
  assert.deepEqual(caps(fx), ['send'], 'sent as a hold would, the command audio kept');
  assert.equal(h.logs('turn_sent').at(-1).via, 'voice');
  h.say('Kalam, next question.');                                       // its transcript
  assert.equal(h.s.q, 2, 'on to question 2');
  // a plain "agla sawal" on its own too
  fx = h.send({ type: 'segment', text: 'अगला सवाल', seg: 1, alone: true });
  assert.deepEqual(caps(fx), ['send']);
  h.say('अगला सवाल');
  assert.equal(h.s.q, 3);
  // after some of her answer in the same sentence, a command waits for the hold, as before
  const g = boot();
  assert.deepEqual(g.step({ type: 'segment', text: 'Kalam, next question', seg: 2, alone: false }), []);
  // her answer words never start a send
  assert.deepEqual(g.step({ type: 'segment', text: 'Next question mein photosynthesis', seg: 1, alone: true }), []);
});

test('"Kalam, likho" while Kalam asks a yes/no question: the question again, not a wrong reply', () => {
  const h = boot();
  h.send({ type: 'segment', text: 'कलम, एग्ज़ाम ख़त्म', seg: 1, alone: true });
  h.say('कलम, एग्ज़ाम ख़त्म');
  assert.equal(h.s.name, STATES.CONFIRM_ACTION);
  const fx = h.say('कलम, लिखो');
  assert.equal(h.s.name, STATES.CONFIRM_ACTION, 'still asking');
  assert.ok(!beeps(fx).includes('error'), 'not counted as an unclear reply');
  h.say('हाँ');
  assert.equal(h.s.name, STATES.FINISHED);
});

test('her answer-book name: the frame around the name goes ("मेरा नाम प्रिया है" -> "प्रिया")', async () => {
  const { nameFromSpeech } = await import('../web/lang.js');
  assert.equal(nameFromSpeech('मेरा नाम प्रिया है'), 'प्रिया');
  assert.equal(nameFromSpeech('मेरा नाम प्रिया शर्मा है।'), 'प्रिया शर्मा');
  assert.equal(nameFromSpeech('मैं प्रिया हूँ'), 'प्रिया');
  assert.equal(nameFromSpeech('My name is Priya Sharma.'), 'Priya Sharma');
  assert.equal(nameFromSpeech('प्रिया शर्मा'), 'प्रिया शर्मा');
  assert.equal(nameFromSpeech('मेरा नाम है'), 'मेरा नाम है', 'nothing left: keep what she said');
});

test('arrow keys: right / left move between questions; unsent words or a waiting line come first', () => {
  const h = boot();
  let fx = h.send({ type: 'key_nav', dir: 'next', heard: false });
  assert.equal(h.s.q, 2, 'right arrow: next question');
  assert.deepEqual(caps(fx), ['discard'], 'the empty sentence is dropped');
  h.send({ type: 'key_nav', dir: 'prev', heard: false });
  assert.equal(h.s.q, 1, 'left arrow: previous question');
  fx = h.send({ type: 'key_nav', dir: 'next', heard: true });
  assert.equal(h.s.q, 1, 'words she said but did not send: never thrown away');
  assert.deepEqual(keys(fx), ['nav_send_first']);
  h.send({ type: 'key_hold' }); h.say('Jupiter');
  assert.equal(h.s.name, STATES.CONFIRMING);
  assert.deepEqual(keys(h.send({ type: 'key_nav', dir: 'next' })), ['confirm_first'], 'a waiting line is answered first');
  assert.equal(h.s.q, 1);
  h.say('sahi hai');
  h.send({ type: 'key_nav', dir: 'next', heard: false });
  assert.equal(h.s.q, 2);
  assert.equal(h.logs('command').at(-1).cmd, 'next');
});

test('voice: "Kalam, ruko" pauses, "Kalam, suno" resumes, "Kalam, likho" sends; the command audio is dropped', () => {
  const h = boot();
  assert.deepEqual(h.step({ type: 'segment', text: 'Paudhe hare hote hain', seg: 1 }), [], 'her answer stays in the sentence');
  assert.deepEqual(h.step({ type: 'segment', text: 'Kalam, agla sawaal', seg: 2 }), [], 'other commands go with the sentence');
  let fx = h.send({ type: 'segment', text: 'Kalam, ruko', seg: 3, clipId: 'k1' });
  assert.deepEqual(fx.filter((e) => e.type === 'capture'), [{ type: 'capture', op: 'drop', seg: 3 }, { type: 'capture', op: 'pause' }]);
  assert.equal(spoken(fx), 'रुक गया। सोचिए।');
  assert.equal(h.s.turn.paused, true);
  assert.equal(h.logs('command').at(-1).cmd, 'think_pause');
  assert.equal(h.logs('command').at(-1).clip_id, 'k1');
  assert.equal(h.logs('think_paused').at(-1).via, 'voice');
  fx = h.send({ type: 'segment', text: 'कलम, सुनो', seg: null });
  assert.equal(spoken(fx), 'सुन रहा हूँ।');
  assert.equal(h.s.turn.paused, false);
  fx = h.send({ type: 'segment', text: 'कलम, लिखो।', seg: 5 });
  assert.deepEqual(caps(fx), ['drop', 'send']);
  assert.deepEqual(beeps(fx), ['sent']);
  assert.equal(h.s.turn.sending, true);
  assert.equal(h.logs('turn_sent').at(-1).via, 'voice');
  h.say('Paudhe hare hote hain');
  assert.equal(h.s.name, STATES.CONFIRMING);
  assert.ok(h.s.lines.every((l) => !/likho|ruko|लिखो/i.test(l.text)));

  // While paused, "Kalam, likho" sends too.
  const g = boot();
  g.send({ type: 'key_tap' });
  assert.deepEqual(caps(g.send({ type: 'segment', text: 'Kalam likho', seg: null })), ['drop', 'send']);

  // Heard as a whole utterance (no early check, e.g. the browser ear): same, nothing written.
  const k = boot();
  assert.deepEqual(keys(k.say('Kalam, ruko')), ['think_paused']);
  assert.equal(k.s.turn.paused, true);
  assert.deepEqual(caps(k.say('Kalam, likho')), ['send']);
  assert.equal(k.s.lines.length, 0);
  assert.equal(k.logs('command').length, 3); // practice "madad" + ruko + likho
});

test('Koyal hears "कलम" as फलम / फरम / परम: Kalam before a known command only', () => {
  // the exact practice clips of the 2 Dec GPU exams (the command listen heard "वाल मुमदद", "कलम, पिखो")
  assert.equal(parseCommand('फरम मदद')?.cmd, 'help');
  assert.equal(parseCommand('परम मदद')?.cmd, 'help');
  assert.equal(parseCommand('फलम मदद करो।')?.cmd, 'help');
  assert.equal(resolveCommand('फलम मदद करो।', 'कलम, पिखो।').cmd?.cmd, 'help');
  assert.equal(parseCommand('परम बदल'), null);                 // बदल is no command: not guessed
  assert.equal(parseCommand('परम सत्य एक है'), null);          // her answer stays her answer
  assert.equal(parseCommand('फलम'), null);
  const h = boot();
  h.say('फलम, कितना टाइम बचा');
  assert.equal(h.logs('command').at(-1).cmd, 'time');
  h.say('परम सत्य एक है');
  assert.equal(h.s.name, STATES.CONFIRMING);                   // read back as her answer
});

// ---- Ctrl held = a command (the user's idea, 2 Dec 2026) ---------------------------------
let ctrlClip = 0;
const ctrl = (h, text, extra = {}) => h.send({ type: 'cmd_key', text, clipId: 'k' + ++ctrlClip, ...extra });

test('Ctrl command: "Kalam" optional, always a command, never written', () => {
  const h = boot();
  ctrl(h, 'अगला सवाल');
  assert.equal(h.s.q, 2);
  ctrl(h, 'कलम, पिछला सवाल');                                       // "Kalam" said anyway: fine
  assert.equal(h.s.q, 1);
  ctrl(h, 'कितना टाइम बचा');
  assert.equal(h.logs('command').at(-1).cmd, 'time');
  let fx = ctrl(h, '2 गुना 3 कितना होता है');                         // not a command: said back
  assert.deepEqual(keys(fx), ['cmd_key_unknown']);
  assert.equal(spoken(fx), 'मैंने सुना: 2 गुना 3 कितना होता है। यह कोई कमांड नहीं है, कुछ नहीं लिखा। सारे कमांड: कलम, मदद।');
  assert.equal(h.logs('heard').at(-1).via, 'ctrl');
  fx = ctrl(h, 'प्रकाश संश्लेषण में पौधे भोजन बनाते हैं');                 // an answer said with Ctrl: still not written
  assert.deepEqual(keys(fx), ['cmd_key_unknown']);
  fx = ctrl(h, '');                                                   // nothing heard
  assert.deepEqual(keys(fx), ['cmd_key_unheard']);
  assert.ok(fx.some((e) => e.type === 'beep' && e.kind === 'error'));
  assert.equal(h.s.name, STATES.LISTENING);
  assert.equal(h.s.lines.length, 0);
  assert.equal(h.s.pending, null);
});

test('Ctrl command while a line waits: info answered, "सही है" still a yes, moving on asks first', () => {
  const h = boot();
  h.say('Paudhe hare hote hain');
  assert.equal(h.s.name, STATES.CONFIRMING);
  ctrl(h, 'कितना टाइम बचा');
  assert.equal(h.s.name, STATES.CONFIRMING);
  assert.deepEqual(keys(ctrl(h, 'अगला सवाल')), ['confirm_first']);
  ctrl(h, 'सही है');
  assert.deepEqual(h.s.lines.map((l) => l.text), ['Paudhe hare hote hain']);
});

// 5 Dec e2e: the audio device died, no sound reached the app, and Kalam said "command not heard" for
// 7 minutes. audio.js now rebuilds it; when it is back the app sends 'mic_back'.
test('mic_back: the audio device came back, so Kalam says what was lost and listens on where she was', () => {
  const h = boot();
  let fx = h.send({ type: 'mic_back' });
  assert.deepEqual(keys(fx), ['mic_back']);
  assert.match(spoken(fx), /माइक एक पल के लिए रुक गया था। जो अभी बोला, वह फिर से बोलिए।/);
  assert.equal(h.s.name, STATES.LISTENING);
  assert.deepEqual(listens(fx), ['answer']);
  assert.equal(h.logs('mic_back').at(-1).state, STATES.LISTENING);
  // A line waiting for "sahi hai": still waiting, she is asked again (reply mode), nothing lost.
  h.say('पौधे हरे होते हैं');
  assert.equal(h.s.name, STATES.CONFIRMING);
  fx = h.send({ type: 'mic_back' });
  assert.deepEqual(keys(fx), ['mic_back']);
  assert.equal(h.s.name, STATES.CONFIRMING);
  assert.deepEqual(listens(fx), ['reply']);
  h.say('सही है');
  assert.deepEqual(h.s.lines.map((l) => l.text), ['पौधे हरे होते हैं']);
  // Key mode: her sentence so far is kept (the listen appends to it).
  const k = boot({ turnMode: 'key' });
  fx = k.send({ type: 'mic_back' });
  assert.deepEqual(keys(fx), ['mic_back']);
  assert.ok(k.s.turn);
  assert.ok(fx.some((e) => e.type === 'listen' && e.keep === true));
  // Think-paused: nothing was being recorded, so nothing to say.
  k.send({ type: 'key_tap' });
  assert.equal(k.s.turn.paused, true);
  assert.deepEqual(keys(k.send({ type: 'mic_back' })), []);
  // Kalam was talking: its line was cut, so it is said again when it ends.
  const s = boot();
  s.step({ type: 'utterance', text: 'कलम, कितना टाइम बचा', words: words('कलम, कितना टाइम बचा'), clipId: 'x1' });
  assert.equal(s.s.name, STATES.SPEAKING);
  const cut = s.s.lastSpeech;
  assert.deepEqual(s.step({ type: 'mic_back' }).filter((e) => e.type === 'say' || e.type === 'say_text'), []);
  fx = s.step({ type: 'tts_done' });
  assert.deepEqual(keys(fx), ['mic_back_short', 'repeat']);
  assert.ok(spoken(fx).includes(cut));
  s.step({ type: 'tts_done' });
  assert.equal(s.s.name, STATES.LISTENING);
});

test('Ctrl command in key mode: her unsent sentence stays; moving on asks her to send it first', () => {
  const h = boot({ turnMode: 'key' });
  assert.ok(h.s.turn);
  let fx = ctrl(h, 'अगला सवाल', { heard: true });                     // words not sent yet
  assert.deepEqual(keys(fx), ['cmd_send_first']);
  assert.equal(h.s.q, 1);
  assert.ok(h.s.turn && !caps(fx).includes('discard'));
  fx = ctrl(h, 'कितना टाइम बचा', { heard: true });                    // info: her sentence goes on
  assert.equal(h.logs('command').at(-1).cmd, 'time');
  assert.ok(h.s.turn && !caps(fx).includes('discard'));
  fx = ctrl(h, 'रुको', { heard: true });                              // ruko / likho steer her sentence
  assert.equal(h.s.turn.paused, true);
  fx = ctrl(h, 'अगला सवाल', { heard: false });                        // nothing said: the empty sentence goes
  assert.ok(caps(fx).includes('discard'));
  assert.equal(h.s.q, 2);
  assert.equal(h.s.lines.length, 0);
});

test('Ctrl command misheard ("अबला सवाल"): the scored command is asked about, never acted on blind', () => {
  const guess = { cmd: 'next', arg: null, phrase: 'अगला सवाल', p: 0.9, gap: 0.5 };
  const h = boot();
  let fx = ctrl(h, 'अबला सवाल', { guess });                    // heard "abla sawaal" = repeat question
  assert.equal(h.s.name, STATES.CONFIRM_ACTION);
  assert.equal(h.s.q, 1);
  fx = h.say('हाँ');
  assert.equal(h.s.q, 2);
  // Key mode, words not sent yet: the scored "next" says "send first" (no yes/no: it would drop them).
  const k = boot({ turnMode: 'key' });
  fx = ctrl(k, 'अबला सवाल', { guess, heard: true });
  assert.deepEqual(keys(fx), ['cmd_send_first']);
  assert.equal(k.s.q, 1);
  assert.ok(k.s.turn);
});

test('Ctrl command in practice: a command passes, other words never become her name', () => {
  const h = exam();
  h.send({ type: 'start' });
  h.step({ type: 'tts_done' });
  h.send({ type: 'calibrated', floorDb: -52 });
  assert.equal(h.s.name, STATES.PRACTICE);
  assert.deepEqual(keys(ctrl(h, 'प्रिया शर्मा')), ['cmd_key_unknown']);   // her name said with Ctrl
  assert.equal(h.s.pending, null);
  assert.deepEqual(keys(ctrl(h, 'मदद')), ['help', 'practice_say_name']);
  h.say('Priya Sharma');
  h.say('सही है');
  ctrl(h, 'मदद');                                                     // the command round: passes
  assert.equal(h.s.name, STATES.LISTENING);
  assert.equal(h.s.practice.commandDone, true);
});

test('turn commands outside a key-mode answer mean what they always did', () => {
  const h = boot();
  h.say('Paudhe hare hote hain');
  h.say('Kalam, likho');
  assert.equal(h.s.lines.length, 1, '"Kalam, likho" while a line waits is still a yes');
  h.say('Paudhe hare hote hain');
  assert.deepEqual(keys(h.say('Kalam, ruko')), ['ask_reply_key']);
  assert.deepEqual(keys(h.say('Kalam, likho mat')), ['rejected'], '"likho mat" = galat');
  // Auto mode: no turn to pause, so not a command Kalam knows: said back, nothing written.
  const a = boot({ turnMode: 'auto' });
  assert.deepEqual(keys(a.say('Kalam, ruko')), ['unknown_command']);
  assert.equal(a.s.name, STATES.LISTENING);
  assert.equal(a.s.lines.length, 0);
  // Practice in key mode: "Kalam, likho" sends, as it does for an answer (a hold works too).
  const p = exam();
  p.send({ type: 'start' }); p.step({ type: 'tts_done' }); p.send({ type: 'calibrated' });
  assert.deepEqual(caps(p.say('Kalam, likho')), ['send']);
  assert.equal(p.s.name, STATES.PRACTICE);
  // Auto mode practice: plain text, as before.
  const ap = exam({ turnMode: 'auto' });
  ap.send({ type: 'start' }); ap.step({ type: 'tts_done' }); ap.send({ type: 'calibrated' });
  assert.deepEqual(keys(ap.say('Kalam, likho')), ['practice_readback']);
});

test('a sent sentence with nothing in it: two low buzzes, then a fresh sentence', () => {
  const h = boot();
  h.send({ type: 'key_hold' });
  let fx = h.step({ type: 'utterance', text: '', words: [], clipId: null });
  assert.deepEqual(beeps(fx), ['error', 'listen']);
  assert.deepEqual(lastListen(fx), keyListen(false));
  h.send({ type: 'key_hold' });
  fx = h.say('Kalam, likho'); // the ear heard only the command
  assert.deepEqual(beeps(fx), ['error', 'listen']);
  assert.equal(h.s.lines.length, 0);
  assert.equal(h.s.name, STATES.LISTENING);
  // A dropped clip that was not sent restarts the same sentence silently.
  fx = h.step({ type: 'utterance', text: '', clipId: 'drop' });
  assert.deepEqual(quiet(fx), [keyListen(true)]);
});

test('the think-pause does not stop the exam clock; the invigilator pause (Esc) still does', () => {
  const h = boot({ minutes: 20 });
  const start = h.s.remainingMs;
  h.send({ type: 'key_tap' });
  h.advance(60000);
  assert.equal(h.s.remainingMs, start - 60000, 'thinking time is exam time');
  assert.equal(h.s.name, STATES.LISTENING);
  assert.deepEqual(keys(h.send({ type: 'pause' })), ['paused']);
  h.advance(60000);
  assert.equal(h.s.remainingMs, start - 60000, 'the invigilator pause is not');
  const fx = h.send({ type: 'resume' });
  assert.deepEqual(keys(fx), ['resumed', 'resume_at']);
  assert.equal(h.s.turn.paused, false, 'after the invigilator she records again');
  assert.deepEqual(lastListen(fx), keyListen(true), 'into the same sentence');
});

test('time warnings in key mode: at her pause, during a think-pause, or with "Ruk gaya"', () => {
  const h = boot({ minutes: 16 });
  h.send({ type: 'key_tap' });
  h.advance(61000);
  assert.equal(h.s.pendingWarning, 15);
  let fx = h.send({ type: 'silence', ms: 2000, heard: true });
  assert.deepEqual(keys(fx), ['time_left']);
  assert.equal(h.s.turn.paused, true, 'still paused');
  assert.deepEqual(lastListen(fx), keyListen(true, true));

  const g = boot({ minutes: 16 });
  g.advance(61000);
  assert.deepEqual(keys(g.send({ type: 'key_tap' })), ['think_paused', 'time_left']);

  const k = boot({ minutes: 16 });
  k.advance(61000);
  fx = k.send({ type: 'silence', ms: 2000, heard: true });
  assert.deepEqual(keys(fx), ['time_left']);
  assert.deepEqual(lastListen(fx), keyListen(true), 'her sentence survives the warning');
});

test('Esc while her sent sentence is with the ear: it is read back after resume, not lost', () => {
  const h = boot();
  h.send({ type: 'key_hold' });
  h.send({ type: 'pause' });
  assert.equal(h.s.name, STATES.PAUSED);
  assert.deepEqual(h.step({ type: 'utterance', text: 'Paudhe hare hote hain', words: words('Paudhe hare hote hain'), clipId: 'late' }), []);
  const fx = h.send({ type: 'resume' });
  assert.deepEqual(keys(fx), ['resumed', 'readback']);
  assert.equal(h.s.name, STATES.CONFIRMING);
  assert.equal(h.s.pending.clipId, 'late');
  h.say('sahi hai');
  assert.deepEqual(h.s.lines.map((l) => l.text), ['Paudhe hare hote hain']);
});

test('auto mode keeps the old behaviour: plain listens, keys ignored, pauses never prompt', () => {
  const h = boot({ turnMode: 'auto' });
  assert.equal(h.s.turnMode, 'auto');
  assert.deepEqual(lastListen(h.all), { type: 'listen', mode: 'answer' });
  assert.equal(h.s.turn, null);
  for (const type of ['key_tap', 'key_hold', 'turn_full']) assert.deepEqual(h.step({ type }), [], type);
  assert.deepEqual(h.step({ type: 'segment', text: 'Kalam, likho', seg: 1 }), []);
  assert.deepEqual(keys(h.send({ type: 'silence', ms: 60000, heard: true })), []);
  h.say('Paudhe hare hote hain');
  assert.equal(h.s.name, STATES.CONFIRMING);
  const fx = h.say('sahi hai');
  assert.deepEqual(lastListen(fx), { type: 'listen', mode: 'answer' });
  assert.equal(h.s.lines.length, 1);
  assert.equal(h.logs('started')[0].turn_mode, 'auto');
  assert.ok(!h.all.some((e) => e.type === 'capture'));
});

test('virtual student: part 1, tap, 20 s quiet, tap, part 2, hold -> one saved line; confirmed by voice', () => {
  const h = boot();
  const part1 = 'Prakash sanshleshan mein paudhe';
  const part2 = 'dhoop se apna khana banate hain';
  // Part 1: the app records; a pause in her speech is not the end.
  assert.deepEqual(h.step({ type: 'segment', text: part1, seg: 1 }), []);
  assert.deepEqual(keys(h.send({ type: 'silence', ms: 3000, heard: true })), []);
  h.send({ type: 'key_tap' });
  for (let ms = 500; ms <= 20000; ms += 500) assert.deepEqual(h.step({ type: 'silence', ms, heard: true }), []);
  h.advance(20000);
  h.send({ type: 'key_tap' });
  assert.deepEqual(h.step({ type: 'segment', text: part2, seg: 2 }), []);
  const fx = h.send({ type: 'key_hold' });
  assert.deepEqual(caps(fx), ['send']);
  // The app transcribes the ONE combined clip: both parts in one text.
  h.send({ type: 'utterance', text: `${part1} ${part2}`, words: words(`${part1} ${part2}`), clipId: 'turn1' });
  assert.equal(h.s.name, STATES.CONFIRMING);
  h.say('सही है');
  assert.equal(h.s.lines.length, 1);
  assert.equal(h.s.lines[0].text, `${part1} ${part2}`);
  assert.equal(h.s.lines[0].clip_id, 'turn1', 'the sealed clip is the one that was transcribed');
  assert.equal(h.logs('line_saved').length, 1);
});

// ===========================================================================
// One-key v2 (docs/ONE_KEY_V2.md): double tap = review, cut at press, auto-send guard
// ===========================================================================

const captures = (fx) => fx.filter((e) => e.type === 'capture');
// A silence event as audio.js sends it in key mode: she spoke `speechMs`, has been quiet `quietMs`.
const quietFor = (quietMs, speechMs = 2000, ms = quietMs) => ({ type: 'silence', ms, heard: speechMs > 0, speechMs, quietMs });

// Save one answer line on the current question (key mode).
function answer(h, text) {
  h.send({ type: 'key_hold' });
  h.say(text);
  h.say('sahi hai');
}

test('v2 lines: review, progress and auto-send in both languages, Hindi in Devanagari', () => {
  assert.equal(t('review_lines', 'hi', { n: 2, lines: 'क. ख.' }), 'सवाल 2, अब तक आपने लिखा: क. ख.');
  assert.equal(t('review_empty', 'hi'), 'इस सवाल का अभी कुछ नहीं लिखा।');
  assert.equal(t('review_progress', 'hi', { done: 2, total: 5 }), '5 में से 2 सवालों के जवाब लिखे।');
  assert.equal(t('review_progress_one', 'hi', { total: 5 }), '5 में से एक सवाल का जवाब लिखा।');
  assert.equal(t('review_go_on', 'hi'), 'आगे बोलने के लिए स्पेस दबाइए।');
  assert.equal(t('auto_sending', 'hi'), 'भेज रहा हूँ।');
  assert.equal(t('review_lines', 'en', { n: 2, lines: 'A. B.' }), 'Question 2, so far you wrote: A. B.');
  assert.equal(t('review_empty', 'en'), 'Nothing written for this question yet.');
  assert.equal(t('review_progress', 'en', { done: 2, total: 5 }), 'Answered 2 of 5 questions.');
  assert.equal(t('review_go_on', 'en'), 'Tap Space to go on.');
  assert.equal(t('auto_sending', 'en'), 'Sending it.');
  assert.equal(t('send_reminder', 'hi'), 'भेजना हो तो स्पेस दबाकर रखिए।', 'the reminder line is unchanged');
});

test('double tap while answering: pause (partial kept), speak saved lines + progress + time, stay paused', () => {
  const h = boot();
  answer(h, 'Paudhe hare hote hain');
  answer(h, 'Unme chlorophyll hota hai');
  // She speaks part of a new sentence, then double taps.
  assert.deepEqual(h.step({ type: 'segment', text: 'Aur woh', seg: 1 }), []);
  let fx = h.send({ type: 'key_double' });
  assert.deepEqual(captures(fx), [{ type: 'capture', op: 'pause', end: 'press' }], 'paused exactly like a tap; cut where the key went down');
  assert.ok(!fx.some((e) => e.type === 'capture' && e.op === 'send'), 'nothing is sent');
  assert.deepEqual(keys(fx), ['review_lines', 'review_progress_one', 'time_left', 'review_go_on']);
  assert.equal(spoken(fx), 'सवाल 1, अब तक आपने लिखा: Paudhe hare hote hain. Unme chlorophyll hota hai. '
    + '3 में से एक सवाल का जवाब लिखा। 20 मिनट बचे हैं। आगे बोलने के लिए स्पेस दबाइए।');
  assert.ok(!beeps(fx).includes('listen'), 'no "speak now" beep: she is paused');
  assert.deepEqual(lastListen(fx), keyListen(true, true), 'the same sentence, still paused');
  assert.equal(h.s.name, STATES.LISTENING);
  assert.equal(h.s.turn.paused, true);
  assert.equal(h.s.pending, null);
  assert.deepEqual(h.logs('turn_review').at(-1), { via: 'key', kind: 'answer', q: 1, lines: 2, was_paused: false, t: 0 });
  // Paused: no prompts, however long.
  assert.deepEqual(keys(h.send(quietFor(60000))), []);
  // A single tap goes on into the same sentence; new speech appends; hold sends both parts as one.
  fx = h.send({ type: 'key_tap' });
  assert.deepEqual(keys(fx), ['think_resumed']);
  assert.deepEqual(lastListen(fx), keyListen(true, false));
  fx = h.send({ type: 'key_hold' });
  assert.deepEqual(captures(fx), [{ type: 'capture', op: 'send', end: 'press' }]);
  h.say('Aur woh dhoop se khana banate hain');
  h.say('sahi hai');
  assert.deepEqual(h.s.lines.map((l) => l.text), ['Paudhe hare hote hain', 'Unme chlorophyll hota hai', 'Aur woh dhoop se khana banate hain']);
  assert.deepEqual(h.logs('turn_sent').at(-1), { via: 'key', pauses: 1, q: 1, t: 0 }, 'the review pause counts as a pause');
});

test('review: only this question, "shayad" before unsure words, progress counts questions, none / many', () => {
  const h = boot({ minutes: 30, extra: 10 });
  let fx = h.send({ type: 'key_double' });
  assert.deepEqual(keys(fx), ['review_empty', 'review_progress_none', 'time_left_extra', 'review_go_on']);
  assert.match(spoken(fx), /^इस सवाल का अभी कुछ नहीं लिखा। 3 में से अभी किसी सवाल का जवाब नहीं लिखा। 40 मिनट बचे हैं, एक्स्ट्रा टाइम मिलाकर।/);
  h.send({ type: 'key_tap' });
  h.send({ type: 'key_hold' });
  h.say('Paudhe hare hote hain', [1]); // "hare" unsure
  h.say('sahi hai');
  h.say('Kalam, agla sawaal');
  answer(h, 'H2O');
  h.say('Kalam, sawaal teen');
  answer(h, 'Oxygen aur nitrogen');
  h.say('Kalam, sawaal ek');
  fx = h.send({ type: 'key_double' });
  assert.deepEqual(keys(fx), ['review_lines', 'review_progress', 'time_left_extra', 'review_go_on']);
  assert.match(spoken(fx), /^सवाल 1, अब तक आपने लिखा: Paudhe hare hote hain\. 3 में से 3 सवालों के जवाब लिखे।/);
  assert.ok(!spoken(fx).includes('H2O'), 'other questions are not read');
});

test('review while already think-paused: no second pause, just the review; English exam in English', () => {
  const h = boot({ lang: 'en' });
  h.send({ type: 'key_tap' });
  const fx = h.send({ type: 'key_double' });
  assert.deepEqual(captures(fx), [], 'already paused');
  assert.equal(spoken(fx), 'Nothing written for this question yet. Answered 0 of 3 questions. 20 minutes left. Tap Space to go on.');
  assert.equal(h.s.turn.paused, true);
  assert.equal(h.logs('turn_review').at(-1).was_paused, true);
  assert.equal(h.s.turn.pauses, 1);
});

test('a time warning waiting at the review is covered by its time line', () => {
  const h = boot({ minutes: 16 });
  h.advance(61000);
  assert.equal(h.s.pendingWarning, 15);
  const fx = h.send({ type: 'key_double' });
  assert.equal(keys(fx).filter((k) => k.startsWith('time_left')).length, 1, 'said once');
  assert.equal(h.s.pendingWarning, null);
  assert.equal(h.logs('warning').length, 1);
});

test('double tap while confirming repeats the read-back; the line stays pending, tries untouched', () => {
  const h = boot();
  h.send({ type: 'key_hold' });
  h.say('Paudhe hare hote hain', [1]);
  assert.equal(h.s.name, STATES.CONFIRMING);
  h.silence(8000); // one unclear try
  assert.equal(h.s.pending.tries, 1);
  const fx = h.send({ type: 'key_double' });
  assert.deepEqual(keys(fx), ['readback']);
  assert.equal(spoken(fx), 'मैंने लिखा: Paudhe hare hote hain। सही है?');
  assert.deepEqual(listens(fx), ['reply']);
  assert.equal(h.s.name, STATES.CONFIRMING);
  assert.equal(h.s.pending.tries, 1);
  assert.ok(!fx.some((e) => e.type === 'capture'));
  assert.equal(h.logs('turn_review').at(-1).kind, 'readback');
  h.say('sahi hai');
  assert.equal(h.s.lines.length, 1);
});

test('double tap: practice = hear the instruction again; ignored at yes/no questions, while speaking or sending, auto mode', () => {
  const p = exam();
  p.send({ type: 'start' }); p.step({ type: 'tts_done' }); p.send({ type: 'calibrated' });
  assert.equal(p.s.name, STATES.PRACTICE);
  const pfx = p.step({ type: 'key_double' });
  assert.deepEqual(keys(pfx), ['practice_say_name']);
  assert.deepEqual(caps(pfx), ['discard'], 'what she said so far is dropped; she starts again');
  const h = boot();
  h.say('Kalam, exam khatam');
  assert.equal(h.s.name, STATES.CONFIRM_ACTION);
  assert.deepEqual(h.step({ type: 'key_double' }), []);
  h.say('galat');
  h.step({ type: 'key_tap' }); // "Ruk gaya" is being said
  assert.equal(h.s.name, STATES.SPEAKING);
  assert.deepEqual(h.step({ type: 'key_double' }), []);
  h.step({ type: 'tts_done' });
  h.send({ type: 'key_hold' });
  assert.deepEqual(h.step({ type: 'key_double' }), [], 'sent: the ear has it');
  const a = boot({ turnMode: 'auto' });
  assert.deepEqual(a.step({ type: 'key_double' }), []);
  a.say('Paudhe hare hote hain');
  assert.deepEqual(a.step({ type: 'key_double' }), [], 'auto mode: Space is push-to-talk');
});

test('capture effects say where the sentence ends: key = press, voice = as recorded', () => {
  const h = boot();
  assert.deepEqual(captures(h.send({ type: 'key_tap' })), [{ type: 'capture', op: 'pause', end: 'press' }]);
  h.send({ type: 'key_tap' });
  assert.deepEqual(captures(h.send({ type: 'key_hold' })), [{ type: 'capture', op: 'send', end: 'press' }]);
  const v = boot();
  assert.deepEqual(captures(v.send({ type: 'segment', text: 'Kalam, ruko', seg: 2 })), [{ type: 'capture', op: 'drop', seg: 2 }, { type: 'capture', op: 'pause' }]);
  assert.deepEqual(captures(v.send({ type: 'segment', text: 'Kalam, likho', seg: 3 })), [{ type: 'capture', op: 'drop', seg: 3 }, { type: 'capture', op: 'send' }]);
});

test('auto-send guard: reminder at 8 s, at 15 s "Bhej raha hoon" then sent like a hold, read back, saved', () => {
  const h = boot();
  assert.equal(h.s.autoSendMs, 15000, 'on by default, 15 s');
  assert.equal(h.logs('started')[0].auto_send_ms, 15000);
  assert.equal(h.logs('started')[0].remind_ms, 8000);
  assert.deepEqual(keys(h.send(quietFor(7500))), []);
  let fx = h.send(quietFor(8000));
  assert.deepEqual(keys(fx), ['send_reminder'], 'one gentle reminder at 8 s (the v1 line)');
  assert.deepEqual(lastListen(fx), keyListen(true), 'her sentence is kept');
  assert.deepEqual(h.logs('turn_reminder').at(-1), { reason: 'silence', ms: 8000, q: 1, t: 0 });
  // The reminder was our speech: audio.js reports her quiet running on (quietMs), ms restarts.
  assert.deepEqual(keys(h.send(quietFor(14500, 2000, 4000))), []);
  fx = h.step(quietFor(15000, 2000, 4500));
  assert.deepEqual(keys(fx), ['auto_sending']);
  assert.equal(spoken(fx), 'भेज रहा हूँ।');
  assert.equal(h.s.name, STATES.SPEAKING);
  assert.deepEqual(captures(fx), [], 'sent after the line is spoken');
  fx = h.step({ type: 'tts_done' });
  assert.deepEqual(beeps(fx), ['sent'], 'the "sent" chime, as for a hold');
  assert.deepEqual(captures(fx), [{ type: 'capture', op: 'send', end: 'speech' }], 'cut at her last speech + 0.5 s');
  assert.ok(!fx.some((e) => e.type === 'listen'));
  assert.equal(h.s.turn.sending, true);
  assert.equal(h.s.waitingFor, 'transcript');
  assert.deepEqual(h.logs('turn_auto_sent'), [{ silence_ms: 15000, q: 1, t: 0 }]);
  assert.deepEqual(h.logs('turn_sent').at(-1), { via: 'auto', pauses: 0, q: 1, t: 0 });
  // The normal read-back / "sahi hai" flow.
  fx = h.say('Paudhe hare hote hain');
  assert.deepEqual(keys(fx), ['readback']);
  assert.deepEqual(h.logs('heard').at(-1).turn, { via: 'auto', pauses: 0 });
  h.say('sahi hai');
  assert.deepEqual(h.s.lines.map((l) => l.text), ['Paudhe hare hote hain']);
  // The next sentence is guarded again from the start.
  assert.deepEqual(keys(h.send(quietFor(8000))), ['send_reminder']);
});

test('auto-send guard never acts while think-paused, before real speech, or when switched off', () => {
  const paused = boot();
  paused.send({ type: 'key_tap' });
  for (const q of [8000, 15000, 60000, 600000]) assert.deepEqual(keys(paused.send(quietFor(q))), [], 'a tap means she is thinking');
  assert.ok(!paused.all.some((e) => e.type === 'capture' && e.op === 'send'));

  const empty = boot();
  for (const q of [8000, 15000, 60000]) assert.deepEqual(keys(empty.send(quietFor(q, 0))), [], 'empty sentence');
  for (const q of [8000, 15000, 60000]) assert.deepEqual(keys(empty.send(quietFor(q, 590))), [], 'under 600 ms of speech (a cough, a "hmm")');
  assert.deepEqual(keys(empty.send(quietFor(15000, 600))), ['auto_sending'], '600 ms is enough');

  // Without speechMs (older callers) the heard flag decides, as for the v1 reminder.
  const v1 = boot();
  assert.deepEqual(keys(v1.send({ type: 'silence', ms: 15000, heard: false })), []);
  assert.deepEqual(keys(v1.send({ type: 'silence', ms: 15000, heard: true })), ['auto_sending']);

  const off = boot({ autoSendMs: 0 });
  assert.deepEqual(keys(off.send(quietFor(8000))), ['send_reminder'], 'off: the reminder still comes at 8 s');
  for (const q of [15000, 30000, 600000]) assert.deepEqual(keys(off.send(quietFor(q))), [], 'off: never sent');
  assert.ok(!off.all.some((e) => e.type === 'capture' && e.op === 'send'));
  assert.equal(off.logs('started')[0].auto_send_ms, 0);
});

test('auto-send setting: 10 / 20 / 30 s, off, clamped; the reminder is skipped if the send comes first', () => {
  for (const [v, want] of [[10000, 10000], [20000, 20000], [30000, 30000], [0, 0], ['off', 0], [false, 0], [undefined, 15000], [null, 15000], [1000, 5000], [999999, 60000], ['x', 15000]]) {
    assert.equal(createMachine({ questions: Q, autoSendMs: v }).state.autoSendMs, want, String(v));
  }
  const h = boot({ autoSendMs: 30000 });
  assert.deepEqual(keys(h.send(quietFor(8000))), ['send_reminder']);
  assert.deepEqual(keys(h.send(quietFor(20000))), [], 'not yet');
  assert.deepEqual(keys(h.step(quietFor(30000))), ['auto_sending']);
  const g = boot({ autoSendMs: 10000, remindMs: 12000 });
  assert.deepEqual(keys(g.step(quietFor(10000))), ['auto_sending'], 'no reminder first');
  assert.equal(g.logs('turn_reminder').length, 0);
});

test('Esc during "Bhej raha hoon" calls the auto-send off; after resume she records on', () => {
  const h = boot({ minutes: 20 });
  h.step(quietFor(15000));
  assert.equal(h.s.name, STATES.SPEAKING);
  assert.ok(h.s.turn.autoSend);
  h.send({ type: 'pause' });
  assert.equal(h.s.turn.autoSend, null);
  const fx = h.send({ type: 'resume' });
  assert.deepEqual(keys(fx), ['resumed', 'resume_at']);
  assert.deepEqual(lastListen(fx), keyListen(true), 'the same sentence, recording again');
  assert.ok(!h.all.some((e) => e.type === 'capture' && e.op === 'send'));
  assert.equal(h.logs('turn_auto_sent').length, 0);
  // Her quiet starts again after resume (audio.js restarts quietMs): guarded again.
  assert.deepEqual(keys(h.step(quietFor(15000))), ['auto_sending']);
});

test('a press while "Bhej raha hoon" plays only stops the voice; the send still happens', () => {
  const h = boot();
  h.step(quietFor(15000));
  assert.deepEqual(h.step({ type: 'key_tap' }), [], 'speaking: keys mean nothing to the machine');
  const fx = h.step({ type: 'tts_done' }); // the app cut the line short
  assert.deepEqual(captures(fx), [{ type: 'capture', op: 'send', end: 'speech' }]);
});

// ---------------------------------------------------------------------------
// Crash resume (4 Dec): a new machine goes on from the exam's own log
// ---------------------------------------------------------------------------
// The machine's log effects as the server keeps them, and the sheet's lines the way
// server/store.py build_lines makes them (line_saved minus line_deleted, by question).
const serverLog = (h) => h.all.filter((e) => e.type === 'log').map((e, i) => ({ seq: i + 1, type: e.event, data: e.data }));
function serverLines(log) {
  const lines = [];
  for (const e of log) {
    if (e.type === 'line_saved') lines.push({ ...e.data, seq: e.seq, ts: 1, hash: 'h' + e.seq });
    if (e.type === 'line_deleted') {
      const k = lines.findLastIndex((l) => l.clip_id === e.data.clip_id);
      if (k >= 0) lines.splice(k, 1);
    }
  }
  return lines.sort((a, b) => a.q - b.q || a.seq - b.seq);
}
function restart(plan) {
  const r = exam({ resume: plan, practice: false, lang: plan.lang, minutes: plan.minutes || 20, extra: plan.extra || 0 });
  r.send({ type: 'start' });
  r.step({ type: 'tts_done' });
  const fx = r.send({ type: 'calibrated', floorDb: -50 });
  return { r, fx };
}

test('resumeFromLog: her question, saved lines, time used minus pauses, language and speed', () => {
  const log = [
    { type: 'session', data: {} },
    { type: 'started', data: { minutes: 30, extra: 10, lang: 'hi', turn_mode: 'key', hold_ms: 1200, auto_send_ms: 20000 } },
    { type: 'question', data: { q: 1, t: 0 } },
    { type: 'line_saved', data: { id: 'L1', q: 1, text: 'pehli line', t: 40 } },
    { type: 'paused', data: { reason: 'invigilator', q: 1, t: 100 } },
    { type: 'resumed', data: { q: 1, t: 160 } },
    { type: 'question', data: { q: 3, t: 200 } },
    { type: 'command', data: { cmd: 'lang', arg: 'en', t: 210 } },
    { type: 'command', data: { cmd: 'slower', t: 220 } },
    { type: 'heard', data: { q: 3, text: 'not confirmed yet', t: 300 } },
  ];
  const paper = { questions: Q };
  const r = resumeFromLog({ session: { student: 'Asha', paper }, lines: [{ id: 'L1', q: 1, text: 'pehli line', t: 40, seq: 4, ts: 9, hash: 'x' }], log });
  assert.equal(r.q, 3);
  assert.equal(r.tMs, 300000);
  assert.equal(r.elapsedMs, 240000, 'the 60 s paused do not count');
  assert.deepEqual(r.lines, [{ id: 'L1', q: 1, text: 'pehli line', t: 40 }], 'the server fields are dropped');
  assert.equal(r.lang, 'en', '"English mein bolo" before the crash still holds');
  assert.equal(r.rate, 0.8);
  assert.deepEqual([r.minutes, r.extra, r.turnMode, r.holdMs, r.autoSendMs, r.student], [30, 10, 'key', 1200, 20000, 'Asha']);
  assert.equal(r.paper, paper);
  // Paused when it crashed: the clock had stopped at the pause.
  const p = resumeFromLog({ session: { paper }, log: [...log, { type: 'paused', data: { t: 320 } }, { type: 'heard', data: { t: 380 } }] });
  assert.equal(p.elapsedMs, 260000);
  assert.equal(resumeFromLog({ log: [...log, { type: 'finished', data: { reason: 'invigilator' } }] }), null, 'finished: nothing to go back to');
  assert.equal(resumeFromLog({ log: [{ type: 'session', data: {} }, { type: 'student_name', data: { name: 'Asha' } }] }), null, 'still in practice');
  assert.equal(resumeFromLog(null), null);
});

test('crash resume: a new machine on the same log goes on at her question, with her lines and her time', () => {
  const h = boot({ practice: false });
  h.say('Photosynthesis mein paudhe dhoop se khana banate hain');
  h.say('सही है');
  h.advance(60000);
  h.say('Kalam, agla sawaal');
  h.advance(30000);
  h.say('Paani H2O hai');
  h.say('सही है');
  h.say('Yeh galat line hai');
  h.say('सही है');
  h.say('कलम, लास्ट लाइन हटाओ');
  h.say('सही है');
  h.advance(4 * 60000);   // she thinks; nothing is logged, then the browser dies
  assert.equal(h.s.q, 2);
  const kept = h.s.lines.map((l) => ({ id: l.id, q: l.q, text: l.text }));
  assert.equal(kept.length, 2);
  const log = serverLog(h);
  const plan = resumeFromLog({ session: { student: 'Student', paper: { questions: Q } }, lines: serverLines(log), log });
  assert.equal(plan.elapsedMs, plan.tMs, 'no pauses');
  assert.ok(plan.tMs >= 90000 && plan.tMs < 100000, 'the last logged t, not the silent minutes after it');

  const { r, fx } = restart(plan);
  assert.equal(r.s.name, STATES.LISTENING);
  assert.equal(r.s.q, 2);
  assert.deepEqual(r.s.lines.map((l) => ({ id: l.id, q: l.q, text: l.text })), kept);
  assert.equal(r.s.remainingMs, 20 * 60000 - plan.elapsedMs);
  assert.match(spoken(fx), /एग्ज़ाम फिर से शुरू। अब तक के जवाब सुरक्षित हैं। इस सवाल में 1 लाइनें लिखी हैं। 19 मिनट बचे हैं।/);
  assert.match(spoken(fx), /पानी का फ़ॉर्मूला क्या है\?/, 'and reads her question again');
  const re = r.logs('restarted')[0];
  assert.deepEqual([re.q, re.lines, re.t, re.elapsed_ms], [2, 2, plan.tMs / 1000, plan.elapsedMs]);
  assert.equal(r.logs('started').length, 0, 'the same exam, not a new start');

  // Her next line gets a new id and its t goes on from the exam time before the crash.
  r.advance(10000);
  r.say('Iska boiling point 100 degree hai');
  r.say('सही है');
  const last = r.s.lines.at(-1);
  assert.equal(last.id, 'L4', 'after L1-L3 (L3 was deleted)');
  assert.ok(last.t >= plan.tMs / 1000 + 10, `t ${last.t}`);
  r.advance(60000);
  assert.equal(r.s.remainingMs, 20 * 60000 - plan.elapsedMs - 70000);

  // A second crash: the restarted log (old + new) resumes the same way.
  const log2 = [...log, ...serverLog(r).map((e) => ({ ...e, seq: e.seq + log.length }))];
  const plan2 = resumeFromLog({ session: { paper: { questions: Q } }, lines: serverLines(log2), log: log2 });
  assert.equal(plan2.q, 2);
  assert.equal(plan2.lines.length, 3);
  assert.ok(plan2.tMs > plan.tMs);
});

test('crash resume: a warning already passed is not said again; no time left ends the exam', () => {
  const { r } = restart({ q: 3, lines: [], elapsedMs: 16 * 60000, tMs: 16 * 60000, minutes: 20 });
  assert.equal(r.s.timer.warned[15], true, '15 minutes left was already said before the crash');
  assert.equal(r.s.pendingWarning, null);
  const { r: done } = restart({ q: 2, lines: [], elapsedMs: 20 * 60000, tMs: 1300000, minutes: 20 });
  assert.equal(done.s.name, STATES.FINISHED);
  assert.equal(done.logs('finished')[0].reason, 'time');
});

// Last: every speech effect seen in all tests above is a real line in both
// languages, and its text is exactly what t() gives for its key.
test('every spoken key exists in both languages and matches t()', () => {
  assert.ok(ALL_SAYS.length > 100);
  const used = new Set();
  for (const e of ALL_SAYS) {
    const ks = e.type === 'say' ? [e.key] : e.keys;
    for (const k of ks) {
      used.add(k);
      assert.ok(k in LINES.hi && k in LINES.en, k);
    }
    if (e.type === 'say') assert.equal(e.text, t(e.key, e.lang, e.vars), e.key);
    assert.ok(e.text.trim().length > 0);
  }
  assert.ok(used.size >= 45, `only ${used.size} keys exercised`);
});

// Regression (virtual-student run, 2026-11-28): real Whisper mishearings of commands.
test('parseCommand: misheard commands from the e2e run are understood by sound', () => {
  assert.equal(parseCommand('कलम अगलां सबाल')?.cmd, 'next');
  assert.equal(parseCommand('कोलम लेक्स्ट्सबाल')?.cmd, 'next');
  assert.equal(parseCommand('कोलम नेक्स्ट सबाल')?.cmd, 'next');
  assert.equal(parseCommand('Kellem, read answer.')?.cmd, 'read');
  assert.equal(parseCommand('कलम, एग्ज़ाम ख़त्म')?.cmd, 'finish');
});

test('parseCommand: sound matching never turns ordinary words into dangerous commands', () => {
  assert.notEqual(parseCommand('खलम बड़द करो')?.cmd, 'finish'); // बड़द must not sound like बंद
  assert.notEqual(parseCommand('column of water rises')?.cmd, 'delete'); // rises is not erase
  assert.equal(parseCommand('कमल का फूल'), null);
  assert.equal(parseCommand('close the door'), null);
  assert.equal(parseCommand('चार कक्ष होते हैं'), null);
});

// Regression (GPU e2e d_ noisy room, 2026-11-28): the command double-check (alt = the
// command-vocabulary listen) must recover a damaged "Kalam", and never turn an answer into one.
test('commandFromAlt: a damaged wake word still counts, her answers never become commands', () => {
  const cmd = (text, alt) => commandFromAlt(text, alt)?.cmd ?? null;
  // the wake word lost in noise, merged into the next word, garbled, or K-L-M-like
  assert.equal(cmd('अगला सवाल', 'कलम, अगला सवाल'), 'next');
  assert.equal(cmd('एग्जाम खत्म', 'कलम, एग्जाम खत्म'), 'finish');
  assert.equal(cmd('कॉलम्बनेक्स सवाल', 'कलम, नेक्स्ट सवाल'), 'next');
  assert.equal(cmd('Tell them, next question', 'Kalam, next question'), 'next');
  assert.equal(cmd('Kanan, next question', 'Kalam, next question'), 'next');
  assert.equal(cmd('कोलम लेक्स्ट सबाल', 'कलम, नेक्स्ट सवाल'), 'next');
  // Since 2 Dec: when the first listen's words share nothing with alt's command, alt is not acted on
  // blind (the app scores the command phrases and asks "did you say ...?"). This one used to act.
  assert.equal(cmd('Column, a glass of water.', 'Column, next question.'), null);
  // The loud room (GPU e2e d_ at 5 dB, the exact clips): Koyal heard her words, the command listen
  // invented "कलम, पिछला सवाल" every time. Her words win; words that name no command: nothing blind.
  assert.equal(cmd('कल हम एग्जाम खत्म', 'कलम, पिछला सवाल।'), 'finish');
  assert.equal(cmd('कल हम एग्जाम खाते', 'कलम, पिछला सवाल।'), null);
  assert.equal(cmd('कल हम एग्जाम खत्म करो।', 'कलम, एग्ज़ाम ख़त्म।'), 'finish');
  // her answers stay answers, even when the second listen "heard" a command
  assert.equal(cmd('The next question is hard', 'Kalam, next question'), null);
  assert.equal(cmd('अगला सवाल कठिन है', 'कलम, अगला सवाल'), null);
  assert.equal(cmd('समय बचा है', 'कलम, कितना समय बचा है'), null);
  assert.equal(cmd('कलमकारी एक कला है', 'कलम, अगला सवाल'), null);
  assert.equal(cmd('क्लोरोफिल हरा होता है', 'कलम, फिर से बोलो'), null);
  assert.equal(cmd('मानव हृदय में चार कक्ष होते हैं', 'कलम, अगला सवाल'), null);
  // no command in the second listen, or an unknown one: nothing to act on
  assert.equal(cmd('चार कक्ष', 'कलम, चार कक्ष'), null);
  assert.equal(cmd('अगला सवाल', 'अगला सवाल'), null);
  assert.equal(cmd('अगला सवाल', ''), null);
});

// e2e q_command_no_key (GPU, 6 Dec): her English answer "Light travels faster than sound." came back
// from the command listen as "Kalam, light travels faster than sound." (faster = FAST, sound ~ सुना =
// READ), and Kalam read her answer back instead of saving the line. A sentence that only holds command
// words stays hers; a short command with "Kalam" lost or garbled still counts.
test('resolveCommand: an English answer with command words in it is not a command', () => {
  const r = (text, alt) => resolveCommand(text, alt).cmd?.cmd ?? null;
  assert.equal(r('Light travels faster than sound.', 'Kalam, light travels faster than sound.'), null);
  assert.equal(r('Time is money.', 'Kalam, time is money.'), null);
  assert.equal(r('Read books daily.', 'Kalam, read books daily.'), null);
  assert.equal(r('Cars go faster than bikes.', 'Kalam, cars go faster than bikes.'), null, 'Cars ~ Kalam: still an answer');
  assert.equal(r('Sound travels in waves.', 'Kalam, sound travels in waves.'), null);
  // "Kalam" lost or garbled before a real command: still that command
  assert.equal(r('go to question 3', 'Kalam, go to question 3'), 'goto');
  assert.equal(r('speak slower', 'Kalam, speak slower'), 'slower');
  assert.equal(r('read it back', 'Kalam, read it back'), 'read');
  assert.equal(r('delete the last line', 'Kalam, delete the last line'), 'delete');
  assert.equal(r('धीरे बोलो', 'कलम, धीरे बोलो'), 'slower');
  assert.equal(r('समय कितना बचा है', 'कलम, समय कितना बचा है'), 'time');
  assert.equal(r('पिछला उत्तर पढ़ो', 'कलम, पिछला उत्तर पढ़ो'), 'prev');
  assert.equal(r('लेक्स्ट सबाल', 'कलम, नेक्स्ट सवाल'), 'next');
  assert.equal(r('Kanan, faster', 'Kalam, faster'), 'faster');
  assert.equal(r('कल हम एग्जाम खत्म', 'कलम, पिछला सवाल।'), 'finish');
  // the loud room (GPU e2e d_, 5 dB): कलम split in two before a half-heard command, a bare number
  assert.equal(r('कल हम एग्जाम खाते', 'कलम, एग्ज़ाम ख़त्म।'), 'finish');
  assert.equal(r('कल हम एग्जाम पढ़ें।', 'कलम, एग्जाम ख़त्म।'), 'finish');
  assert.equal(r('कलम सवार दो', 'कलम, सवाल।'), 'goto');
});

// Teacher papers (teacher.html) carry marks per question: the student hears them with the question.
test('marks: each question is read with its marks; a question without marks reads as before', () => {
  const h = boot({ questions: ['Q one?', 'Q two?', 'Q three?'], marks: [2, 5, null] });
  assert.deepEqual(h.s.marks, [2, 5, null]);
  let fx = h.say('Kalam, agla sawaal');
  assert.match(spoken(fx), /सवाल 2, 3 में से, 5 अंक: Q two\?/);
  fx = h.say('Kalam, agla sawaal');
  assert.match(spoken(fx), /सवाल 3, 3 में से: Q three\?/);
  assert.ok(!/अंक/.test(spoken(fx)));
  const e = boot({ lang: 'en', questions: ['One?', 'Two?'], marks: [1, 4] });
  assert.match(spoken(e.say('Kalam, next question')), /Question 2 of 2, 4 marks: Two\?/);
  const one = boot({ lang: 'en', questions: undefined, paper: { questions: ['Only?'], marks: [1] } });
  assert.match(spoken(one.say('Kalam, repeat question')), /Question 1 of 1, 1 mark: Only\?/);
  // junk marks never reach the student
  assert.deepEqual(boot({ questions: ['A', 'B', 'C'], marks: [-1, 2.5, '3'] }).s.marks, [null, null, null]);
});

// Noisy room (e2e d_, 2026-11-28): at 5 dB "गलत है"/"सही है" came out as "अरुटे", "अजड़ के".
test('key mode: holding the key while a sentence waits is "sahi hai"; galat is still spoken', () => {
  const h = boot({ turnMode: 'key' });
  h.send({ type: 'key_hold' });                          // send her sentence
  h.say('Plants make food.');
  assert.equal(h.s.name, STATES.CONFIRMING);
  const fx = h.send({ type: 'key_hold' });               // the read-back is right: hold
  assert.deepEqual(h.s.lines.map((l) => l.text), ['Plants make food.']);
  assert.equal(h.s.pending, null);
  assert.ok(h.logs('heard').some((d) => d.via === 'key' && d.reply === 'yes'));
  assert.ok(fx.some((e) => e.type === 'log' && e.event === 'line_saved'));
  // a yes/no question (delete the last line?) is answered by a hold too
  h.send({ type: 'key_hold' });
  h.say('Kalam, last line hatao');
  assert.equal(h.s.name, STATES.CONFIRM_ACTION);
  h.send({ type: 'key_hold' });
  assert.equal(h.s.lines.length, 0);
  // galat is still spoken; an unclear reply in key mode tells her about the key
  h.send({ type: 'key_hold' });
  h.say('Second sentence.');
  assert.deepEqual(keys(h.say('hmm')), ['ask_reply_key']);
  h.say('galat');
  assert.equal(h.s.lines.length, 0);
  assert.match(t('ask_reply_key', 'hi'), /स्पेस दबाकर रखिए/);
  // automatic mode has no key: a hold means nothing, and the plain re-ask is used
  const a = boot({ turnMode: 'auto' });
  a.say('Plants make food.');
  assert.equal(a.s.name, STATES.CONFIRMING);
  a.send({ type: 'key_hold' });
  assert.equal(a.s.lines.length, 0);
  assert.deepEqual(keys(a.say('hmm')), ['ask_reply']);
});

// GPU e2e d_ / n_ (2026-11-28, 5 dB): the two listens disagree on the words, or the Hindi
// specialist turned the command into a newsreader line.
test('commandFromAlt rule 5 and commandOverGlitch: same kind of command, or a newsreader glitch', () => {
  const cmd = (text, alt) => commandFromAlt(text, alt)?.cmd ?? null;
  assert.equal(cmd('अगला सवाल', 'कलम, पिछला सवाल।'), 'next', 'both navigation: the Hindi listen decides');
  assert.equal(cmd('कितना टाइम बचा', 'कलम, कितना समय बचा।'), 'time');
  assert.equal(cmd('अगला सवाल', 'कलम, एग्ज़ाम ख़त्म।'), null, 'navigation vs finish: never mixed');
  assert.equal(cmd('दो पौधे', 'कलम, दो सवाल।'), null, 'not a command in the first listen');
  const g = (text, alt) => commandOverGlitch(text, alt)?.cmd ?? null;
  assert.equal(g('प्रधानमंत्री नरेन्द्र मोदी ने कहा है कि भारतीय जनता पार्टी के नेतृत्व वाली पार्टी', 'कलम, अगला सवाल।'), 'next');
  assert.equal(g('प्रादेशिक समाचार आप आकाशवाणी से सुन रहे हैं', 'कलम, एग्ज़ाम ख़त्म।'), 'finish');
  // her real answers stay hers
  assert.equal(g('भारत के प्रधानमंत्री नरेन्द्र मोदी हैं', 'प्रधानमंत्री नरेन्द्र मोदी हैं।'), null, 'no Kalam in the command listen');
  assert.equal(g('पौधे भोजन बनाते हैं', 'कलम, अगला सवाल।'), null, 'no newsreader text: rule 6 does not apply');
  assert.equal(g('प्रधानमंत्री का चुनाव', 'कलम, प्रधानमंत्री का चुनाव।'), null, 'the command listen heard no command');
  assert.equal(g('प्रधानमंत्री', 'कलम, अगला सवाल, फिर से पढ़ो और समय बताओ और लिखो।'), null, 'a long command listen is not a clean command');
});

// The whole decision for a short clip (GPU e2e d_ / n_, 2026-11-28): every noisy "next question"
// we recorded, and real answers that must stay answers.
test('resolveCommand: the first listen, or the double-check when the first was missing or vague', () => {
  const r = (text, alt) => { const x = resolveCommand(text, alt); return [x.cmd?.cmd ?? null, x.text]; };
  assert.deepEqual(r('कलम और ग्लास सवाल', 'कलम, अगला सवाल।'), ['next', 'कलम, अगला सवाल।'], 'vague repeat gives way to next');
  assert.deepEqual(r('अगला सवाल', 'कलम, अगला सवाल।'), ['next', 'कलम, अगला सवाल।']);
  assert.deepEqual(r('अगला सवाल', 'कलम, पिछला सवाल।'), ['next', 'कलम, अगला सवाल'], 'rule 5: the Hindi listen decides, and is logged');
  assert.deepEqual(r('कलम, अगला सवाल', 'कलम, पिछला सवाल।'), ['next', 'कलम, अगला सवाल'], 'a clear first listen wins');
  assert.deepEqual(r('कलम, सवाल फिर से बोलो', 'कलम, सवाल फिर से बोलो।'), ['repeat_question', 'कलम, सवाल फिर से बोलो']);
  assert.deepEqual(r('कलम और ग्लास सवाल', 'कलम, कितना टाइम बचा।'), ['repeat_question', 'कलम और ग्लास सवाल'], 'vague repeat only gives way to a move');
  assert.deepEqual(r('कलम, मेग्ज़ाओ', 'कलम, मेग्ज़ाओ।'), ['unknown', 'कलम, मेग्ज़ाओ'], 'both garbled: unknown, she is asked');
  // answers stay answers
  assert.deepEqual(r('मानव हृदय में चार कक्ष होते हैं', 'कलम, अगला सवाल।'), [null, 'मानव हृदय में चार कक्ष होते हैं']);
  assert.deepEqual(r('पौधे भोजन बनाते हैं', ''), [null, 'पौधे भोजन बनाते हैं']);
  assert.deepEqual(r('', ''), [null, '']);
});

// Teacher papers run to 28, 30 and more questions; Whisper writes "अट्ठारह" (GPU e2e o_, 2026-11-28).
test('parseCommand: question numbers up to 50, with Whisper spellings and ordinals', () => {
  const goto = (t) => { const c = parseCommand(t); return c?.cmd === 'goto' ? c.arg : c?.cmd ?? null; };
  assert.equal(goto('कलम सवाल अट्ठारह'), 18);
  assert.equal(goto('कलम सवाल नंबर अट्ठारह'), 18);
  assert.equal(goto('कलम, अठारहवां सवाल'), 18);
  assert.equal(goto('कलम, सवाल पच्चीस'), 25);
  assert.equal(goto('कलम, सवाल अट्ठाईस'), 28);
  assert.equal(goto('कलम, सवाल अठाईस'), 28);
  assert.equal(goto('कलम सवाल तीस'), 30);
  assert.equal(goto('कलम, सवाल पचास'), 50);
  assert.equal(goto('कलम, 21वां सवाल'), 21);
  assert.equal(goto('Kalam, question 28'), 28);
  assert.equal(goto('कलम, सवाल दो'), 2);
  // nothing changed for the old commands
  assert.equal(goto('कलम, सवाल पढ़ दो'), 'repeat_question');
  assert.equal(goto('कलम, दोबारा बोलो'), 'repeat');
  assert.equal(goto('कलम, अगला सवाल'), 'next');
  assert.equal(parseCommand('तीस साल पहले'), null, 'no Kalam: an answer');
});

test('marks: a 30-question paper, and jumping to question 28 reads its marks', () => {
  const qs = Array.from({ length: 30 }, (_, i) => `Question ${i + 1}?`);
  const marks = Array.from({ length: 30 }, (_, i) => (i % 5) + 1);
  const h = boot({ questions: qs, marks });
  assert.match(spoken(h.say('कलम, सवाल अट्ठाईस')), /सवाल 28, 30 में से, 3 अंक: Question 28\?/);
});

// ---------------------------------------------------------------------------
// Exam code (student mode) and the paper said before practice
// ---------------------------------------------------------------------------
test('exam code digits: Hindi, English, Hinglish, numerals and common mishearings', async () => {
  const { parseDigits, digitsSpoken } = await import('../web/lang.js');
  const d = (s) => parseDigits(s).digits.join('');
  assert.equal(d('चार'), '4');
  assert.equal(d('चार।'), '4');
  assert.equal(d('आठ'), '8');
  assert.equal(d('दो'), '2');
  assert.equal(d('नौ'), '9');
  assert.equal(d('एक'), '1');
  assert.equal(d('तीन'), '3');
  assert.equal(d('पाँच'), '5');
  assert.equal(d('पांच'), '5');
  assert.equal(d('छह'), '6');
  assert.equal(d('छः'), '6');
  assert.equal(d('सात'), '7');
  assert.equal(d('साथ'), '7', 'सात is often heard as साथ');
  assert.equal(d('शून्य'), '0');
  assert.equal(d('Four.'), '4');
  assert.equal(d('char'), '4');
  assert.equal(d('फोर'), '4');
  assert.equal(d('4'), '4');
  assert.equal(d('४'), '4');
  assert.equal(d('चार आठ दो'), '482', 'several digits in one press are fine');
  assert.equal(d('482913'), '482913');
  assert.equal(d('४८२ ९१३'), '482913');
  assert.equal(d('हम्म'), '', 'no digit: nothing');
  assert.equal(parseDigits('गलत').undo, true);
  assert.equal(parseDigits('galat').undo, true);
  assert.equal(parseDigits('मिटाओ').undo, true);
  assert.equal(parseDigits('चार').undo, false);
  assert.equal(digitsSpoken([4, 8, 2, 9, 1, 3]), 'चार, आठ, दो, नौ, एक, तीन');
  // codes never use 6 or 8, so a press heard as one of them is asked again, not typed in
  assert.deepEqual(digitsOfPress('आठ').digits, []);
  assert.deepEqual(digitsOfPress('छह', 2000).digits, []);
  assert.deepEqual(digitsOfPress('चार सात', 2000).digits, [4, 7]);
  assert.deepEqual(digitsOfPress('चार आठ', 2000).digits, [], 'one unsayable digit voids the press');
  assert.equal(digitsSpoken([4, 8, 2], 'en'), 'four, eight, two');
});

test('the student hears which paper it is before practice; her confirmed name is logged', () => {
  const h = exam({ minutes: 90, extra: 30, paperTitle: 'विज्ञान, कक्षा 10', marks: [2, 3, 5] });
  h.send({ type: 'start' });
  h.step({ type: 'tts_done' });
  const fx = h.send({ type: 'calibrated', floorDb: -50 });
  const said = fx.filter((e) => e.type === 'say' || e.type === 'say_text').map((e) => e.text).join(' ');
  assert.match(said, /आज का प्रश्नपत्र: विज्ञान, कक्षा 10। 3 सवाल, कुल 10 अंक। समय 90 मिनट, और 30 मिनट अतिरिक्त।/);
  assert.equal(h.s.name, STATES.PRACTICE);
  h.say('प्रिया शर्मा');
  h.say('सही है');
  assert.deepEqual(h.logs('student_name'), [{ name: 'प्रिया शर्मा' }]);
  // without a title (old callers) the start is unchanged
  const h2 = exam({});
  h2.send({ type: 'start' }); h2.step({ type: 'tts_done' });
  const fx2 = h2.send({ type: 'calibrated', floorDb: -50 });
  assert.ok(!fx2.some((e) => e.key === 'paper_intro'));
  // English paper, no marks, no extra time
  const h3 = exam({ lang: 'en', minutes: 45, extra: 0, paperTitle: 'Science' });
  h3.send({ type: 'start' }); h3.step({ type: 'tts_done' });
  const fx3 = h3.send({ type: 'calibrated', floorDb: -50 });
  assert.match(fx3.map((e) => e.text || '').join(' '), /Today's paper: Science\. 3 questions\. Time: 45 minutes\./);
});

// ===========================================================================
// Maths papers (web/math.js inside the machine)
// ===========================================================================
test('maths paper: the answer is written as notation and read back in words', () => {
  const h = boot({ questions: ['हल कीजिए: x² + 2x = 8', '(a + b)² का विस्तार लिखिए।'], math: true });
  let fx = h.say('एक्स का वर्ग प्लस 2 एक्स बराबर 8');
  assert.equal(h.s.pending.math, 'x² + 2x = 8');
  assert.equal(h.s.pending.text, 'एक्स का वर्ग प्लस 2 एक्स बराबर 8', 'her exact words are kept');
  assert.match(spoken(fx), /मैंने लिखा: एक्स का वर्ग प्लस 2 एक्स, बराबर 8। सही है\?/);
  h.say('सही है');
  const l = h.s.lines[0];
  assert.equal(l.math, 'x² + 2x = 8');
  assert.equal(l.text, 'एक्स का वर्ग प्लस 2 एक्स बराबर 8');
  assert.equal(h.logs('line_saved')[0].math, 'x² + 2x = 8', 'the notation is in the session log');
  fx = h.say('कलम, पढ़ के सुनाओ');
  assert.match(spoken(fx), /एक्स का वर्ग प्लस 2 एक्स, बराबर 8/, 'read-back of the answer says the notation in words');
});

test('maths paper: questions are read aloud in words, plain answers stay plain', () => {
  const h = boot({ questions: ['हल कीजिए: x² + 2x = 8', '(a + b)² का विस्तार लिखिए।'], math: true });
  let fx = h.say('कलम, सवाल दोबारा');
  assert.match(spoken(fx), /हल कीजिए: एक्स का वर्ग प्लस 2 एक्स, बराबर 8/);
  assert.doesNotMatch(spoken(fx), /x²/);
  h.say('दोनों तरफ़ से आठ घटाते हैं');
  assert.equal(h.s.pending.math, undefined, 'a sentence with no maths is not converted');
});

test('not a maths paper: nothing is converted', () => {
  const h = boot({ questions: Q });
  h.say('एक्स का वर्ग प्लस 2 एक्स बराबर 8');
  assert.equal(h.s.pending.math, undefined);
});

test('maths paper: a low-confidence digit is not marked unsure, a low-confidence word still is', () => {
  const h = boot({ questions: ['हल कीजिए: x² + 2x = 8'], math: true });
  // words: एक्स(0) का(1) वर्ग(2) प्लस(3) 2(4) एक्स(5) बराबर(6) 8(7); 2, 8 and बराबर heard with low confidence
  h.say('एक्स का वर्ग प्लस 2 एक्स बराबर 8', [4, 6, 7]);
  assert.deepEqual(h.s.pending.unsure, [6]);
  const plain = boot({ questions: Q });
  plain.say('पानी 100 डिग्री पर उबलता है', [1]);
  assert.deepEqual(plain.s.pending.unsure, [1], 'other papers keep every unsure mark');
});

test('parseCommand: delete a numbered line (line is feminine: पहली, दूसरी)', () => {
  for (const [said, n] of [['कलम, लाइन दो हटाओ', 2], ['कलम, दूसरी लाइन हटाओ', 2], ['कलम लाइन नंबर तीन हटा दो', 3],
    ['Kalam, line 2 hatao', 2], ['Kalam, delete line two', 2], ['Kalam, delete the second line', 2],
    ['कलम, पहली लाइन हटाओ', 1], ['कलम, लाइन 4 डिलीट करो', 4], ['Kalam, remove line three', 3]]) {
    assert.deepEqual(parseCommand(said), { cmd: 'delete', arg: n }, said);
  }
  // "दो" here means "please", not 2; "last line" stays the last line
  for (const said of ['कलम, हटा दो', 'कलम, लास्ट लाइन हटा दो', 'Kalam, delete last line', 'Kalam remove', 'कलम दो लाइन हटाओ']) {
    const c = parseCommand(said);
    assert.equal(c.cmd, 'delete', said);
    if (said !== 'कलम दो लाइन हटाओ') assert.equal(c.arg, 'last', said);
  }
});

test('delete line N: asks with the line number, removes exactly that line, numbers shift', () => {
  const h = boot();
  for (const s of ['Paudhe dhoop se khana banate hain', 'Raat mein bhi banate hain', 'Ismein oxygen nikalti hai']) { h.say(s); h.say('sahi hai'); }
  assert.equal(h.s.lines.length, 3);
  let fx = h.say('कलम, लाइन दो हटाओ');
  assert.equal(h.s.name, STATES.CONFIRM_ACTION);
  assert.equal(spoken(fx), 'लाइन 2: Raat mein bhi banate hain। हटा दूँ?');
  assert.equal(h.s.lines.length, 3, 'waits for her yes');
  fx = h.say('सही है');
  assert.deepEqual(keys(fx), ['deleted']);
  assert.deepEqual(h.s.lines.map((l) => l.text), ['Paudhe dhoop se khana banate hain', 'Ismein oxygen nikalti hai']);
  const del = h.logs('line_deleted')[0];
  assert.equal(del.text, 'Raat mein bhi banate hain');
  assert.equal(del.n, 2);
  fx = h.say('Kalam, padh ke sunao');
  assert.equal(spoken(fx), 'सवाल 1 का जवाब: लाइन 1: Paudhe dhoop se khana banate hain. लाइन 2: Ismein oxygen nikalti hai.');
  // a line that is not there; and "galat" keeps everything
  fx = h.say('कलम, लाइन पाँच हटाओ');
  assert.equal(h.s.name, STATES.LISTENING);
  assert.equal(spoken(fx), 'इस सवाल में लाइन 5 नहीं है। लाइनें सुनने के लिए बोलिए: कलम, पढ़ के सुनाओ।');
  h.say('कलम, पहली लाइन हटाओ');
  fx = h.say('गलत');
  assert.deepEqual(keys(fx), ['nothing_changed']);
  assert.equal(h.s.lines.length, 2);
});

test('parseCommand: new paragraph ("अगला पैराग्राफ" is not the next question)', () => {
  for (const said of ['कलम, नया पैराग्राफ', 'कलम नया पैरा', 'कलम, अगला पैराग्राफ', 'Kalam, naya paragraph', 'Kalam, new paragraph',
    'Kalam, next paragraph', 'कलम, नया अनुच्छेद']) {
    assert.deepEqual(parseCommand(said), { cmd: 'para', arg: null }, said);
  }
  assert.equal(parseCommand('कलम, अगला सवाल').cmd, 'next');
  assert.equal(parseCommand('कलम, पैराग्राफ हटाओ').cmd, 'delete');
});

test('new paragraph: the next saved line starts it; read-back says so; a new question forgets it', () => {
  const h = boot();
  for (const s of ['Paudhe dhoop se khana banate hain', 'Ismein oxygen nikalti hai']) { h.say(s); h.say('sahi hai'); }
  let fx = h.say('कलम, नया पैराग्राफ');
  assert.equal(h.s.name, STATES.LISTENING);
  assert.equal(spoken(fx), 'नया पैराग्राफ। अगली लाइन नए पैराग्राफ से शुरू होगी।');
  h.say('Raat mein paudhe oxygen nahi banate'); h.say('sahi hai');
  assert.deepEqual(h.s.lines.map((l) => !!l.para), [false, false, true]);
  assert.equal(h.logs('line_saved')[2].para, true);
  h.say('Doosri baat bhi hai'); h.say('sahi hai');
  assert.equal(!!h.s.lines[3].para, false, 'only the one next line');
  fx = h.say('Kalam, padh ke sunao');
  assert.equal(spoken(fx), 'सवाल 1 का जवाब: लाइन 1: Paudhe dhoop se khana banate hain. लाइन 2: Ismein oxygen nikalti hai. '
    + 'नया पैराग्राफ। लाइन 3: Raat mein paudhe oxygen nahi banate. लाइन 4: Doosri baat bhi hai.');
  // said while a read-back waits: answer that first; said and then a new question: forgotten
  h.say('Ek aur line');
  fx = h.say('कलम, नया पैराग्राफ');
  assert.deepEqual(keys(fx), ['confirm_first']);
  h.say('sahi hai');
  assert.equal(!!h.s.lines[4].para, false);
  h.say('कलम, नया पैराग्राफ');
  h.say('Kalam, agla sawaal');
  h.say('Sawaal do ka jawab'); h.say('sahi hai');
  assert.equal(!!h.s.lines.at(-1).para, false);
});

test('loud room: a command scored out of noise is asked about first; yes runs it, no keeps it as her words', () => {
  const h = boot();
  const guess = { cmd: 'next', arg: null, phrase: 'कलम, अगला सवाल', p: 0.95, gap: -0.87 };
  // "कलम और ग्लास दबाएं" = the 5 dB babble version of "कलम, अगला सवाल" (e2e n_ 30 Nov)
  let fx = h.send({ type: 'utterance', text: 'कलम और ग्लास दबाएं', words: words('कलम और ग्लास दबाएं'), clipId: 'g1', guess });
  assert.equal(h.s.name, STATES.CONFIRM_ACTION);
  assert.equal(spoken(fx), 'शोर में ठीक से नहीं सुना। क्या आपने कहा: कलम, अगला सवाल?');
  assert.equal(h.s.q, 1, 'nothing moves before her yes');
  fx = h.say('हाँ');
  assert.equal(h.s.q, 2);
  const guesses = () => h.logs('heard').filter((d) => d.kind === 'command_guess');
  assert.equal(guesses()[0]?.guess, 'next');
  // no: the clip is treated as her words (read back), exactly as without the guess
  fx = h.send({ type: 'utterance', text: 'पलम सवार थे', words: words('पलम सवार थे'), clipId: 'g2', guess });
  assert.equal(h.s.name, STATES.CONFIRM_ACTION);
  fx = h.say('नहीं');
  assert.equal(h.s.name, STATES.CONFIRMING);
  assert.equal(h.s.q, 2);
  assert.equal(h.s.pending.text, 'पलम सवार थे');
  // a clear command is never second-guessed
  h.say('गलत');
  fx = h.send({ type: 'utterance', text: 'कलम, कितना टाइम बचा', words: words('कलम, कितना टाइम बचा'), clipId: 'g3', guess });
  assert.equal(guesses().length, 2);
  assert.notEqual(h.s.action?.kind, 'guess');
});

test('loud room: a garbled text that parsed as a weak command (vague, or a question that does not exist) can be a guess', () => {
  const h = boot();
  const guess = { cmd: 'next', arg: null, phrase: 'कलम, अगला सवाल', p: 0.95, gap: -0.86 };
  // "कलम उन्नीस सवाल" = "go to question 19" on a 3-question paper (e2e n_ run 3, 30 Nov)
  let fx = h.send({ type: 'utterance', text: 'कलम उन्नीस सवाल', words: words('कलम उन्नीस सवाल'), clipId: 'w1', guess });
  assert.equal(h.s.name, STATES.CONFIRM_ACTION);
  h.say('हाँ');
  assert.equal(h.s.q, 2);
  // a real, existing question number is never second-guessed
  fx = h.send({ type: 'utterance', text: 'कलम, सवाल तीन', words: words('कलम, सवाल तीन'), clipId: 'w2', guess });
  assert.equal(h.s.q, 3);
  // "repeat question" said and scored as such: no question, it just runs
  const same = { cmd: 'repeat_question', arg: null, phrase: 'कलम, सवाल दोबारा', p: 0.9, gap: -0.5 };
  fx = h.send({ type: 'utterance', text: 'कलम, सवाल दोबारा', words: words('कलम, सवाल दोबारा'), clipId: 'w3', guess: same });
  assert.notEqual(h.s.name, STATES.CONFIRM_ACTION);
});

test('loud room: "go to the question she is already on" is weak, so a scored "next" is asked about', () => {
  const h = boot();
  const guess = { cmd: 'next', arg: null, phrase: 'कलम, अगला सवाल', p: 0.63, gap: -1.51 };
  const fx = h.send({ type: 'utterance', text: 'कलम एक सवाल', words: words('कलम एक सवाल'), clipId: 'c1x', guess });
  assert.equal(h.s.name, STATES.CONFIRM_ACTION);
  assert.match(spoken(fx), /कलम, अगला सवाल\?/);
  h.say('हाँ');
  assert.equal(h.s.q, 2);
});

test('parseReply: "गलत। गलत।" (the ear echoing its reply prompt in loud noise) is unclear, so Kalam asks again', () => {
  for (const s of ['गलत। गलत।', 'गलत। गलत। गलत।', 'Galat. Galat.']) assert.equal(parseReply(s), 'unclear', s);
  for (const [s, want] of [['गलत, गलत', 'no'], ['नहीं, नहीं, नहीं,', 'no'], ['गलत।', 'no'], ['सही है। सही है।', 'yes'], ['हाँ हाँ', 'yes']]) {
    assert.equal(parseReply(s), want, s);
  }
});

// Regression (a tester at his laptop, GPU fan on, 30 Nov): the practice mic waited for silence that
// never came, 30 s per try. In key mode practice is a key turn: speak, hold Space to send.
test('practice in key mode: hold sends the name, tap pauses, silence before speaking re-prompts', () => {
  const p = exam();
  p.send({ type: 'start' }); p.step({ type: 'tts_done' }); p.send({ type: 'calibrated' });
  assert.equal(p.s.name, STATES.PRACTICE);
  // tap: pause, and the state stays the practice round
  let fx = p.send({ type: 'key_tap' });
  assert.deepEqual(caps(fx), ['pause']);
  assert.equal(p.s.name, STATES.PRACTICE);
  p.send({ type: 'key_tap' });                                   // resume
  assert.equal(p.s.name, STATES.PRACTICE);
  fx = p.send({ type: 'key_hold' });                             // send
  assert.deepEqual(caps(fx), ['send']);
  assert.deepEqual(beeps(fx), ['sent']);
  fx = p.say('Harsh');
  assert.deepEqual(keys(fx), ['practice_readback']);
  assert.equal(p.s.name, STATES.CONFIRMING);
  fx = p.send({ type: 'key_hold' });                             // a hold is "sahi hai" here too
  assert.equal(p.logs('student_name')[0].name, 'Harsh');
  assert.deepEqual(keys(fx), ['practice_good', 'practice_try_command']);
  // sent, but the ear heard nothing: low buzz, a fresh try
  p.send({ type: 'key_hold' });
  fx = p.step({ type: 'utterance', text: '', words: [], clipId: null });
  assert.deepEqual(beeps(fx), ['error', 'listen']);
  assert.equal(p.s.name, STATES.PRACTICE);
  // nothing said at all for 10 s: the prompt again (the empty recording is dropped)
  fx = p.step({ type: 'silence', ms: 10000, speechMs: 0 });
  assert.deepEqual(keys(fx), ['practice_say_command']);
  assert.deepEqual(caps(fx), ['discard']);
  // "Kalam, madad" sent with a hold passes the command step and starts the exam
  p.step({ type: 'tts_done' });
  p.send({ type: 'key_hold' });
  fx = p.say('कलम, मदद');
  assert.ok(keys(fx).includes('exam_start'));
});

// Fix one word while a line is read back ("भाव नहीं भाप"): app.js asks the server (mode=fix) and
// hands the machine {i, from, to}; the machine swaps that word and reads the line back again.
test('word fix: swap one word of the waiting line, read it back, save it with the fix recorded', () => {
  const h = boot();
  h.say('वाष्पीकरण से पानी भाव बनकर ऊपर जाता है');
  assert.equal(h.s.name, STATES.CONFIRMING);
  let fx = h.step({ type: 'utterance', text: 'भाव नहीं भाप', words: [], clipId: 'c-fix',
    fix: { i: 3, from: 'भाव', to: 'भाप', p: 0.97 }, now: 1 });
  assert.deepEqual(keys(fx), ['word_fixed', 'readback']);
  assert.match(spoken(fx), /भाव की जगह भाप/);
  assert.match(spoken(fx), /पानी भाप बनकर/);
  h.step({ type: 'tts_done' });
  assert.equal(h.s.name, STATES.CONFIRMING, 'she still confirms the fixed line');
  assert.equal(h.logs('word_fixed')[0].to, 'भाप');
  h.say('sahi hai');
  const saved = h.s.lines.at(-1);
  assert.equal(saved.text, 'वाष्पीकरण से पानी भाप बनकर ऊपर जाता है');
  assert.deepEqual(saved.fixes.map((f) => [f.from, f.to]), [['भाव', 'भाप']]);
  // a correction the server could not place: "say it again" (not a galat, nothing thrown away)
  h.say('पौधे भाव बनाते हैं');
  fx = h.step({ type: 'utterance', text: 'भाव नहीं', words: [], clipId: 'c2', fixTried: true, now: 2 });
  assert.deepEqual(keys(fx), ['fix_unclear']);
  h.step({ type: 'tts_done' });
  assert.equal(h.s.name, STATES.CONFIRMING);
  assert.equal(h.s.pending.text, 'पौधे भाव बनाते हैं');
  // punctuation around the word stays
  h.say('galat');
  h.say('पानी, भाव, बादल');
  h.step({ type: 'utterance', text: 'भाव नहीं भाप', words: [], clipId: 'c3', fix: { i: 1, from: 'भाव', to: 'भाप' }, now: 3 });
  h.step({ type: 'tts_done' });
  assert.equal(h.s.pending.text, 'पानी, भाप, बादल');
});

// A wrong word fix costs one galat, not her whole line: galat right after "X की जगह Y" puts X back
// and Y is never offered again; only a second galat asks for the line again.
test('word fix: galat right after a fix takes back only that change', () => {
  const h = boot();
  h.say('वाष्पीकरण से पानी भाव बनकर ऊपर जाता है');
  h.step({ type: 'utterance', text: 'भाव नहीं भाप', words: [], clipId: 'c-fix', fix: { i: 3, from: 'भाव', to: 'भाग' }, now: 1 });
  h.step({ type: 'tts_done' });
  assert.equal(h.s.pending.text, 'वाष्पीकरण से पानी भाग बनकर ऊपर जाता है');
  let fx = h.say('galat');
  assert.deepEqual(keys(fx), ['fix_undone', 'readback']);
  assert.match(spoken(fx), /भाग हटाया, फिर से भाव लिखा/);
  assert.match(spoken(fx), /पानी भाव बनकर/);
  h.step({ type: 'tts_done' });
  assert.equal(h.s.name, STATES.CONFIRMING, 'her line still waits');
  assert.equal(h.s.pending.text, 'वाष्पीकरण से पानी भाव बनकर ऊपर जाता है');
  assert.deepEqual(h.s.pending.rejected, ['भाग'], 'never offered again (app.js avoid)');
  assert.equal(h.s.pending.fixes, undefined, 'the taken-back fix is not listed');
  assert.equal(h.logs('word_fix_undone')[0].from, 'भाग');
  assert.equal(h.logs('line_rejected').length, 0);
  // the right fix now lands; galat after it takes back that one only
  h.step({ type: 'utterance', text: 'भाव नहीं भाप', words: [], clipId: 'c-fix2', fix: { i: 3, from: 'भाव', to: 'भाप' }, now: 2 });
  h.step({ type: 'tts_done' });
  h.say('sahi hai');
  const saved = h.s.lines.at(-1);
  assert.equal(saved.text, 'वाष्पीकरण से पानी भाप बनकर ऊपर जाता है');
  assert.deepEqual(saved.fixes.map((f) => [f.from, f.to]), [['भाव', 'भाप']]);
  // a second galat in a row (no fix left to take back) asks for the whole line, as before
  h.say('पौधे भाव बनाते हैं');
  h.step({ type: 'utterance', text: 'भाव नहीं भाप', words: [], clipId: 'c-fix3', fix: { i: 1, from: 'भाव', to: 'भाग' }, now: 3 });
  h.step({ type: 'tts_done' });
  h.say('galat');
  fx = h.say('galat');
  assert.ok(keys(fx).includes('rejected'), keys(fx).join(','));
  assert.equal(h.s.pending, null);
});

// A word Kalam cannot fix by voice must never cost her the line (it used to be dropped after
// three tries: "यह लाइन नहीं लिखी"). From the second miss Kalam says the way out.
test('word fix: misses never drop her line; the second one says how to go on', () => {
  const h = boot();
  h.say('बांध बनने के बाद थलचट फैला देगी');
  const miss = (n) => h.step({ type: 'utterance', text: 'तर्चत नहीं तर्चत', words: [], clipId: `m${n}`, fixTried: true, now: n });
  let fx = miss(1);
  assert.deepEqual(keys(fx), ['fix_unclear']);
  h.step({ type: 'tts_done' });
  for (const n of [2, 3, 4]) {
    fx = miss(n);
    assert.deepEqual(keys(fx), ['fix_stuck'], `miss ${n}`);
    assert.match(spoken(fx), /ऐसे ही रखनी हो तो बोलिए सही है/);
    h.step({ type: 'tts_done' });
    assert.equal(h.s.name, STATES.CONFIRMING);
    assert.equal(h.s.pending.text, 'बांध बनने के बाद थलचट फैला देगी');
  }
  assert.equal(h.logs('line_rejected').length, 0);
  h.say('sahi hai');
  assert.equal(h.s.lines.at(-1).text, 'बांध बनने के बाद थलचट फैला देगी');
});

test('mayBeFix: a correction, not a reply', () => {
  for (const t of ['भाव नहीं भाप', 'भाव नहीं, भाप', 'आलन की जगह आलिंद', 'bhaav nahi bhaap', 'भाव नहीं']) assert.ok(mayBeFix(t), t);
  for (const t of ['गलत नहीं है', 'सही नहीं है', 'नहीं, गलत है', 'नहीं', 'गलत है', 'सही है', 'ये सही नहीं']) assert.ok(!mayBeFix(t), t);
  assert.equal(swapWord('भाव,', 'भाप'), 'भाप,');
  assert.equal(swapWord('"भाव"।', 'भाप'), '"भाप"।');
});

test('key mode practice: her name is sent ~3 s after she stops, not after the 15 s auto-send', () => {
  const h = exam({ turnMode: 'key' });
  h.send({ type: 'start' });
  h.step({ type: 'tts_done' });
  h.send({ type: 'calibrated', floorDb: -52 });
  assert.equal(h.s.name, STATES.PRACTICE);
  assert.equal(h.s.practice.step, 'name');
  assert.deepEqual(keys(h.step(quietFor(2500, 1200))), [], 'not yet: a pause inside a name ("mera naam ... Priya")');
  const fx = h.step(quietFor(3100, 1200));
  assert.deepEqual(keys(fx), ['auto_sending']);
  assert.deepEqual(captures(h.step({ type: 'tts_done' })), [{ type: 'capture', op: 'send', end: 'speech' }]);
});

// 13 Dec venue cases ---------------------------------------------------------------------------
const W = (list) => list.map(([w, s, e, p = 0.9]) => ({ w, start: s, end: e, p }));

test('read-back: "1,500" stays one word although the ear lists "1" + ",500" (13 Dec English paper)', () => {
  const text = '1,500 multiplied by 6 is equal to 9,000.';
  const words = ['1', ',500', 'multiplied', 'by', '6', 'is', 'equal', 'to', '9', ',000.'].map((w) => ({ w, p: 0.9 }));
  assert.equal(spokenWithMarks(text, words, [0], 'maybe'), 'maybe 1,500 multiplied by 6 is equal to 9,000.');
  assert.equal(spokenWithMarks(text, words, [8, 9], 'maybe'), '1,500 multiplied by 6 is equal to maybe 9,000.');
  assert.deepEqual([...unsureTextIdx(text, words, [0, 6])], [0, 5]);
  assert.equal(spokenWithMarks('Plants are green', [{ w: 'Plants' }, { w: 'are' }, { w: 'green' }], [1], 'maybe'), 'Plants maybe are green');
  assert.equal(spokenWithMarks('ab cd', [{ w: 'xx' }, { w: 'yy' }], [1], 'maybe'), 'xx maybe yy', 'a list that does not line up: as before');
});

test('a command, then the room talking: the command is kept, the rest is dropped (13 Dec venue)', () => {
  const en = W([['Kalam,', 0, 0.4], ['next', 0.7, 0.95], ['question.', 0.95, 1.4],
    ['I', 2.1, 2.2], ['was', 2.2, 2.4], ['telling', 2.4, 2.7], ['him', 2.7, 2.9], ['that', 2.9, 3.0], ['the', 3.0, 3.1], ['app', 3.1, 3.4], ['is', 3.4, 3.5], ['good', 3.5, 3.8]]);
  const enText = 'Kalam, next question. I was telling him that the app is good';
  assert.equal(parseCommand(enText).cmd, 'unknown', 'the whole clip is no command');
  const h = commandHead(enText, en);
  assert.equal(h.text, 'Kalam, next question.');
  assert.equal(h.cmd.cmd, 'next');
  assert.equal(h.words.length, 3);

  const hi = W([['कलम,', 0, 0.4], ['अगला', 0.5, 0.8], ['सवाल।', 0.8, 1.2], ['और', 1.9, 2.0], ['फिर', 2.0, 2.2], ['हम', 2.2, 2.3],
    ['खाना', 2.3, 2.6], ['खाने', 2.6, 2.9], ['चलेंगे', 2.9, 3.2], ['बाहर', 3.2, 3.5]]);
  assert.equal(commandHead('कलम, अगला सवाल। और फिर हम खाना खाने चलेंगे बाहर', hi).cmd.cmd, 'next');

  // no pause (talking over her): the first few words after Kalam
  const over = W([['Kalam,', 0, 0.4], ['how', 0.5, 0.6], ['much', 0.6, 0.8], ['time', 0.8, 1.0], ['left', 1.0, 1.2],
    ['yes', 1.2, 1.3], ['so', 1.3, 1.4], ['we', 1.4, 1.5], ['go', 1.5, 1.6], ['there', 1.6, 1.8]]);
  assert.equal(commandHead('Kalam, how much time left yes so we go there', over).cmd.cmd, 'time');

  // stays as before
  assert.equal(commandHead('Kalam, delete line 2', W([['Kalam,', 0, 0.3], ['delete', 0.4, 0.7], ['line', 0.7, 0.9], ['2', 0.9, 1.1]])), null, 'already a command');
  const col = 'Column mein agla step hai jo ki filtration ke baad aata hai';
  assert.equal(commandHead(col, W(col.split(' ').map((w, i) => [w, i * 0.3, i * 0.3 + 0.25]))), null, 'an answer starting like Kalam');
  const ask = 'Kalam, 25 का स्क्वायर रूट क्या है और कैसे निकालते हैं';
  assert.equal(commandHead(ask, W(ask.split(' ').map((w, i) => [w, i * 0.3, i * 0.3 + 0.25]))), null, 'a question to Kalam, no command in it');
  assert.equal(commandHead(enText, []), null, 'no word times: as before');
});

test('a yes / no, then the room talking: still her reply (13 Dec venue)', () => {
  const yes = W([['Yes.', 0, 0.4], ['I', 1.2, 1.3], ['told', 1.3, 1.5], ['you', 1.5, 1.6], ['about', 1.6, 1.9], ['the', 1.9, 2.0], ['paper', 2.0, 2.4]]);
  assert.equal(parseReply('Yes. I told you about the paper'), 'yes', 'its own sentence: a clear yes');
  assert.equal(parseReply('Yes. I told you about the paper', yes), 'yes');
  const no = W([['गलत।', 0, 0.5], ['वो', 1.3, 1.4], ['बोल', 1.4, 1.6], ['रहा', 1.6, 1.8], ['था', 1.8, 2.0], ['कि', 2.0, 2.1]]);
  assert.equal(parseReply('गलत। वो बोल रहा था कि', no), 'no');
  const run = W([['Yes', 0, 0.3], ['and', 0.35, 0.5], ['then', 0.5, 0.7], ['the', 0.7, 0.8], ['plants', 0.8, 1.1], ['grow', 1.1, 1.4]]);
  assert.equal(parseReply('Yes and then the plants grow', run), 'long', 'no pause: a new sentence, as before');
});

test('she reads the question out and the ear drops it as the question: Kalam says so (13 Dec venue)', () => {
  const a = boot({ turnMode: 'auto' });
  let fx = a.step({ type: 'utterance', text: '', words: [], clipId: '0013-answer', dropReason: 'prompt_echo', speechMs: 4200 });
  assert.deepEqual(keys(fx), ['question_read']);
  assert.equal(a.s.lines.length, 0, 'nothing written');
  a.step({ type: 'tts_done' });
  assert.equal(a.s.name, STATES.LISTENING);
  // a short noise the ear turned into the question: still a silent restart
  fx = a.step({ type: 'utterance', text: '', words: [], clipId: 'n', dropReason: 'prompt_echo', speechMs: 600 });
  assert.deepEqual(keys(fx), []);
  // no speech at all: silent, as before
  fx = a.step({ type: 'utterance', text: '', words: [], clipId: 'm', dropReason: 'no_speech', speechMs: 9000 });
  assert.deepEqual(keys(fx), []);
  // key mode: a sent sentence that was only the question
  const k = boot();
  k.send({ type: 'key_hold' });
  fx = k.step({ type: 'utterance', text: '', words: [], clipId: 'q', dropReason: 'prompt_echo', speechMs: 5000 });
  assert.deepEqual(keys(fx), ['question_read']);
  assert.ok(!beeps(fx).includes('error'));
  k.step({ type: 'tts_done' });
  assert.equal(k.s.name, STATES.LISTENING);
  assert.equal(k.s.lines.length, 0);
});

test('a Hindi yes / no, then the room talking with no gap in the word times: still her reply (13 Dec re-test)', () => {
  const back = (list) => list.map(([w, s, e]) => ({ w, start: s, end: e, p: 0.9 }));
  const yes = back([['सही', 0.2, 0.9], ['है।', 0.9, 1.68], ['मेरा', 1.68, 1.9], ['नाम', 1.9, 2.1], ['हर्षवर्धन', 2.1, 2.8], ['है।', 2.8, 3.0]]);
  assert.equal(parseReply('सही है। मेरा नाम हर्षवर्धन है।', yes), 'yes');
  assert.equal(parseReply('गलत। वो बोल रहा था कि पेपर आसान है', []), 'no');
  assert.equal(parseReply('नहीं। मेरा नाम हर्षवर्धन है।'), 'no');
  assert.equal(parseReply('गलत। गलत।'), 'unclear', 'the ear repeating its own prompt stays unclear');
  assert.equal(parseReply('पौधे सूर्य के प्रकाश से भोजन बनाते हैं। सही है।'), 'long', 'an answer first is not a reply');
  assert.equal(parseReply('Yes and then the plants grow'), 'long', 'one sentence, no mark: as before');
});
