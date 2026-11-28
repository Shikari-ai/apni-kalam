// Tests for web/core.js (state machine) and web/lang.js (lines + parsers).
// Run: node --test tests/
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createMachine, STATES } from '../web/core.js';
import {
  LINES, t, fmtTime, normalize, tokens, editDistance, isWakeWord,
  parseReply, parseCommand, markUnsure, spokenWithMarks,
} from '../web/lang.js';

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
  assert.equal(t('unknown_command', 'hi', { text: 'कलम चलो' }), 'मैंने सुना: कलम चलो। आंसर में लिखूँ?');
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
  for (const w of ['कल', 'कमल', 'photosynthesis', 'paani', 'kal', 'the', 'पानी', 'sahi', 'close']) {
    assert.ok(!isWakeWord(w), w);
  }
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
    ['next', ['कलम, अगला सवाल', 'कलम अगले सवाल', 'Kalam agla sawaal', 'Kalam agla sawal', 'Kalam, aglaa saval', 'Kalam, next question', 'कलम नेक्स्ट क्वेश्चन', 'Kalam, agla sawwal']],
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
  assert.equal(spoken(fx), 'मैंने लिखा: Photosynthesis mein paudhe शायद dhoop se khana banate hain। सही है?');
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

test('unsure indices passed in the utterance are used as given', () => {
  const h = boot();
  const fx = h.send({ type: 'utterance', text: 'a b c', words: words('a b c'), unsure: [2], clipId: 'x' });
  assert.match(spoken(fx), /a b शायद c/);
  assert.deepEqual(h.s.pending.unsure, [2]);
});

test('unclear ladder: two re-asks, the third gives up the line', () => {
  const h = boot();
  h.say('Paudhe hare hote hain');
  let fx = h.say('hmm');
  assert.deepEqual(keys(fx), ['ask_reply']);
  assert.ok(fx.some((e) => e.type === 'beep' && e.kind === 'error'));
  fx = h.say('kya');
  assert.deepEqual(keys(fx), ['ask_reply']);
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
  assert.deepEqual(keys(h.silence(8000)), ['ask_reply']);
  assert.deepEqual(keys(h.silence(8000)), ['ask_reply']);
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

test('unknown command: "Maine suna: ... Answer mein likhun?" and sahi hai writes it exactly', () => {
  const h = boot();
  const text = 'Column chromatography se rang alag hote hain';
  let fx = h.say(text);
  assert.equal(h.s.name, STATES.CONFIRM_ACTION);
  assert.equal(spoken(fx), `मैंने सुना: ${text}। आंसर में लिखूँ?`);
  fx = h.say('haan');
  assert.equal(h.s.lines[0].text, text);
  assert.equal(h.s.lines[0].via, 'unknown_command');
  assert.ok(fx.some((e) => e.type === 'beep' && e.kind === 'saved'));

  h.say('Kalam, chai lao');
  fx = h.say('galat');
  assert.deepEqual(keys(fx), ['nothing_changed']);
  assert.equal(h.s.lines.length, 1);
  assert.equal(h.logs('line_rejected').at(-1).reason, 'not_written');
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

test('where, read back with shayad, help, repeat', () => {
  const h = boot();
  h.say('Paudhe oxygen chhodte hain', [1]); h.say('sahi hai');
  h.say('Raat mein nahi'); h.say('sahi hai');
  let fx = h.say('Kalam, kahan hoon');
  assert.equal(spoken(fx), 'आप सवाल 1 पर हैं, 3 में से। इस सवाल में 2 लाइन लिखी हैं।');
  fx = h.say('Kalam, padh ke sunao');
  assert.equal(spoken(fx), 'सवाल 1 का जवाब: Paudhe शायद oxygen chhodte hain. Raat mein nahi.');
  fx = h.say('Kalam, phir se bolo');
  assert.equal(spoken(fx), 'सवाल 1 का जवाब: Paudhe शायद oxygen chhodte hain. Raat mein nahi.');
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
  const h = exam({ lang: 'en', minutes: 30 });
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
  assert.deepEqual(keys(h.say('hmm')), ['ask_reply']);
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
