// core.js: the exam as a pure state machine.
//
// No DOM, no audio, no fetch, no timers. The app feeds events in with
// step(event) and carries out the effects that come back, in order. Time only
// arrives inside events ({type:'tick', now}; any event may also carry `now`).
//
// Speaking protocol: whenever the machine wants to talk it emits exactly ONE
// speech effect ('say' or 'say_text') and enters SPEAKING. The app plays it
// and sends {type:'tts_done'} once; the machine then emits a listen beep and
// {type:'listen', mode} for the next state. So the mic is never open while
// the app speaks.
//
// Flow (round2-plan.md section 1): calibrate -> practice (timer stopped) ->
// questions -> answer -> read back with "shayad" -> sahi hai saves / galat
// discards -> Kalam commands -> warnings at 15/5/1 min -> finish.
//
// Turn ending (docs/ONE_KEY_SPEC.md), config turnMode:
//  'key' (default): an answer turn (LISTENING) never ends on silence. The app
//    records one sentence until she sends it. {type:'key_tap'} pauses to think
//    (the partial is kept) or resumes (new speech is appended to the same
//    sentence); {type:'key_hold'} sends it. Voice: "Kalam, ruko" pauses,
//    "Kalam, likho" sends, "Kalam, suno" resumes (heard as {type:'segment'}).
//    The answer listen effect is {type:'listen', mode:'answer', end:'key',
//    keep, paused}: keep = continue the same sentence buffer. Capture effects
//    {type:'capture', op:'pause'|'send'|'drop', seg?, end?} steer the recording.
//    The think-pause does not stop the exam clock.
//  One-key v2 (docs/ONE_KEY_V2.md, the app times the gestures):
//    {type:'key_double'} = review: pause like a tap (partial kept), then speak the
//    lines saved for this question, progress and time left; she stays paused and
//    a tap goes on. While confirming, a double tap reads the sentence back again.
//    Capture effects that come from a key carry end:'press' (the app cuts the
//    sentence where the key went down); an auto-send carries end:'speech' (cut at
//    her last speech + 0.5 s).
//    Auto-send guard: she spoke (>= 600 ms) and is silent, not paused: one
//    reminder at 8 s ("Hold Space to send"), at autoSendMs (15 s, 0 = off)
//    "Bhej raha hoon" and the sentence is sent as a hold would send it.
//  'auto': the old behaviour, 1.5 s of quiet ends a sentence.
// Replies (CONFIRMING, CONFIRM_ACTION) and the practice round auto-end in both modes.

import { t, parseReply, parseCommand, bareCommand, markUnsure, spokenWithMarks, fmtTime, TURN_COMMANDS, nameFromSpeech, swapWord } from './lang.js';
import { toNotation, mathSpeech, hasMath, speakQuestion } from './math.js';

export { fmtTime };

export const STATES = Object.freeze({
  SETUP: 'SETUP',
  CALIBRATING: 'CALIBRATING',
  PRACTICE: 'PRACTICE', // listening during the practice round
  SPEAKING: 'SPEAKING',
  LISTENING: 'LISTENING', // waiting for an answer sentence (or a command)
  CONFIRMING: 'CONFIRMING', // a sentence waits for "sahi hai" / "galat"
  CONFIRM_ACTION: 'CONFIRM_ACTION', // "Hata doon?", "Exam khatam karein?", ...
  PAUSED: 'PAUSED', // invigilator pause (Esc); extra to the contract list
  FINISHED: 'FINISHED',
});
const { SETUP, CALIBRATING, PRACTICE, SPEAKING, LISTENING, CONFIRMING, CONFIRM_ACTION, PAUSED, FINISHED } = STATES;

export const DEFAULTS = Object.freeze({
  lang: 'hi',
  minutes: 60,
  extra: 0,
  practice: true, // false skips the practice round
  math: false, // a maths paper: answers become notation (web/math.js), read back in words
  unsureThreshold: 0.6, // word probability below this is unsure: underlined on the sheet
  speakUnsure: false, // true: also say "shayad"/"maybe" before unsure words in the read-back (off since 11 Dec)
  replySilenceMs: 8000, // CONFIRMING: this much silence counts as an unclear reply
  actionSilenceMs: 16000, // CONFIRM_ACTION: this much silence = "kuch nahi badla"
  pauseMs: 1500, // LISTENING: a pause this long can carry a time warning
  practiceSilenceMs: 10000, // PRACTICE: nudge her after this much silence
  warnAt: [15, 5, 1], // minutes left that get a spoken warning
  maxTries: 3, // unclear replies (or galat in a row) before the ladder steps up
  turnMode: 'key', // 'key': tap = pause/resume, hold = send | 'auto': 1.5 s quiet ends a sentence
  holdMs: 1000, // key mode: a press at least this long is "send" (the app times the key; 600-1500)
  remindMs: 8000, // key mode: this much quiet after she spoke (not paused) -> one "Hold Space to send"
  autoSendMs: 15000, // key mode: this much quiet after she spoke (not paused) -> sent for her; 0 = off
  guardSpeechMs: 600, // key mode: the sentence needs this much speech before the reminder / auto-send
  practiceNameSendMs: 3000, // key mode, practice: her name is sent after this much quiet (a pause inside a name is shorter)
});

// The auto-send choices on the setup screen (seconds); anything else is clamped into 5-60 s.
export const AUTO_SEND_CHOICES = Object.freeze([0, 10, 15, 20, 30]);
function autoSendOf(v) {
  if (v === false || v === 'off') return 0;
  const n = Number(v ?? DEFAULTS.autoSendMs);
  if (!Number.isFinite(n)) return DEFAULTS.autoSendMs;
  return n <= 0 ? 0 : Math.min(60000, Math.max(5000, Math.round(n)));
}

// Commands that only tell her something. Allowed while a line or a question
// is waiting; the waiting question is asked again afterwards.
const INFO_CMDS = new Set(['help', 'repeat', 'where', 'read', 'time', 'repeat_question', 'slower', 'faster', 'lang']);
const LISTEN_STATES = new Set([PRACTICE, LISTENING, CONFIRMING, CONFIRM_ACTION]);
// Commands that leave her unsent sentence behind: a Ctrl command asks her to send it first.
const LEAVES_SENTENCE = new Set(['next', 'prev', 'goto', 'skip', 'delete', 'finish']);
// "Kalam, ruko / likho / suno" steer a key-mode answer turn and nothing else.
const TURN_CMDS = new Set(TURN_COMMANDS);

// Anywhere outside a key-mode answer turn a turn command is what it was before
// these commands existed: words after "Kalam" (so "Kalam, likho" while a line
// waits is still a "yes", and auto mode behaves exactly as it always did).
function plainCommand(cmd) {
  return cmd && TURN_CMDS.has(cmd.cmd) ? { cmd: 'unknown', arg: cmd.arg } : cmd;
}

const round1 = (x) => Math.round(x * 10) / 10;
// Strip end punctuation before a line adds its own ("...hain।। Sahi hai?").
const trimEnd = (s) => String(s ?? '').replace(/[\s.।॥!?,;:]+$/u, '');
// Make sure a line ends in a stop before another line follows it.
const withStop = (s) => (/[.?!।:\]]\s*$/u.test(s) ? s : s + '.');

// Crash resume (4 Dec): where an unfinished exam stands, read from its own log on the server
// (GET /api/sessions/{id}: {session, lines, log}). Gives config.resume plus the setup the exam
// ran with, or null when there is nothing to go back to: a 'finished' entry, or no 'started' yet
// (she was still in the practice round: the invigilator starts a new exam).
// Time used = the last t in the log minus the time spent paused (the clock stops while paused).
// The t of a later event keeps counting from where the last one was, so a second crash works too.
export function resumeFromLog(data) {
  const log = Array.isArray(data?.log) ? data.log : [];
  let started = null;
  let q = 1;
  let lastT = 0;
  let pausedAt = null;
  let pausedS = 0;
  let lang = null;
  let rate = 1;
  let lineNo = 0;   // the highest line id ever saved, deleted ones too: a new line never reuses one
  for (const e of log) {
    const d = e?.data && typeof e.data === 'object' ? e.data : {};
    if (e?.type === 'finished') return null;
    if (e?.type === 'started') started = d;
    if (!started) continue;
    const t = Number(d.t);
    if (Number.isFinite(t)) lastT = Math.max(lastT, t);
    if ((e.type === 'question' || e.type === 'restarted') && Number.isInteger(d.q)) q = d.q;
    if (e.type === 'line_saved') lineNo = Math.max(lineNo, Number(String(d.id ?? '').replace(/^L/, '')) || 0);
    if (e.type === 'paused' && pausedAt == null && Number.isFinite(t)) pausedAt = t;
    if (e.type === 'resumed' && pausedAt != null && Number.isFinite(t)) { pausedS += Math.max(0, t - pausedAt); pausedAt = null; }
    if (e.type === 'command' && d.cmd === 'lang') lang = d.arg === 'en' ? 'en' : 'hi';   // "Kalam, English mein bolo"
    if (e.type === 'command' && (d.cmd === 'slower' || d.cmd === 'faster')) {
      rate = Math.min(1.4, Math.max(0.8, round1(rate + (d.cmd === 'slower' ? -0.2 : 0.2))));
    }
  }
  if (!started) return null;
  if (pausedAt != null) pausedS += Math.max(0, lastT - pausedAt);
  const s = data?.session && typeof data.session === 'object' ? data.session : {};
  const lines = (Array.isArray(data?.lines) ? data.lines : []).map(({ seq, ts, hash, ...l }) => l);
  return {
    q,
    lines,
    elapsedMs: Math.round(Math.max(0, lastT - pausedS) * 1000),
    tMs: Math.round(lastT * 1000),
    student: String(s.student || ''),
    roll: String(s.roll || ''),
    paper: s.paper && Array.isArray(s.paper.questions) ? s.paper : null,
    lang: (lang || started.lang || s.lang) === 'en' ? 'en' : 'hi',
    rate,
    nextLineId: lineNo + 1,
    minutes: Number(started.minutes ?? s.minutes) || 0,
    extra: Number(started.extra ?? s.extra) || 0,
    turnMode: started.turn_mode === 'auto' ? 'auto' : 'key',
    holdMs: Number(started.hold_ms) || undefined,
    autoSendMs: started.auto_send_ms ?? undefined,
  };
}

function questionList(qs) {
  const list = Array.isArray(qs) ? qs : [];
  const out = list.map((q) => (typeof q === 'string' ? q : String(q?.text ?? q?.q ?? '')));
  return out.length ? out : [''];
}

export function createMachine(config = {}) {
  const cfg = { ...DEFAULTS, ...config };
  const questions = questionList(config.questions ?? config.paper?.questions);
  // marks per question (teacher papers), same order; null = not set
  const marks = questions.map((_, i) => {
    const m = (config.marks ?? config.paper?.marks ?? [])[i];
    return Number.isInteger(m) && m >= 0 ? m : null;
  });
  const totalMs = Math.max(0, (Number(cfg.minutes) || 0) + (Number(cfg.extra) || 0)) * 60000;
  const warnAt = [...cfg.warnAt].sort((a, b) => b - a); // 15, 5, 1

  // Everything the app needs to render lives here. The object is mutated in
  // place, so `machine.state` always shows the latest values.
  const S = {
    name: SETUP,
    after: null, // state to enter when the current speech ends
    waitingFor: 'start', // start | tts | calibrate | answer | reply | resume | nothing
    listenMode: null, // 'answer' | 'reply' while the mic should be open
    lang: cfg.lang === 'en' ? 'en' : 'hi', // "English mein" / "Hindi mein" change it
    rate: 1, // speech rate 0.8-1.4 ("dheere bolo" / "tez bolo")
    student: cfg.student || '',
    questions,
    marks, // [int|null] per question
    total: questions.length,
    q: 1, // current question, 1-based (also 1-based in every log)
    question: questions[0],
    lines: [], // saved lines, deleted ones removed: {id,q,text,words,unsure,clip_id,reply_clip_id,t,...}
    pending: null, // sentence waiting for sahi hai: {q,text,words,unsure,clipId,tries,practice,t}
    action: null, // yes/no question waiting: {kind:'delete'|'finish'|'guess'|'write_unsure', line?, tries}
    galatStreak: 0, // galat replies in a row (3rd -> offer to write it marked unsure)
    practice: null, // {step:'name'|'command', tries, nudges, commandDone, done}
    timer: { totalMs, elapsedMs: 0, started: false, running: false, startedAt: null, lastTick: null, warned: {}, shownSec: null },
    remainingMs: totalMs,
    pendingWarning: null, // minutes value waiting for her next pause
    lastNow: null, // latest ms epoch seen in any event
    lastSpeech: null, // text of the last thing said ("phir se bolo")
    micBack: null, // the audio device came back while Kalam spoke: this line is said again after it
    pausedFrom: null,
    silenceActed: false, // one silence reaction per listen
    nextLineId: 1,
    paraQ: null, // "Kalam, naya paragraph": the next line saved in this question starts a paragraph
    noiseFloor: null,
    finishedReason: null, // 'student' | 'time'
    turnMode: cfg.turnMode === 'auto' ? 'auto' : 'key',
    holdMs: Math.min(1500, Math.max(600, Number(cfg.holdMs) || DEFAULTS.holdMs)),
    autoSendMs: autoSendOf(config.autoSendMs), // key mode: quiet that sends for her (0 = off)
    // Key mode, while an answer turn is open (LISTENING and the speech in
    // between): {paused, sending, reminded, pauses, via, held, autoSend}. null otherwise.
    // autoSend = {silence_ms} while "Bhej raha hoon" plays before an auto-send.
    turn: null,
  };
  const keyMode = () => S.turnMode === 'key';

  let fx = []; // effects collected during one step()
  const out = (e) => fx.push(e);
  const log = (event, data) => out({ type: 'log', event, data });

  // ---- small helpers ------------------------------------------------------

  // Practice prompts end with "{send}": in key mode, how to send ("फिर स्पेस दबाकर रखिए").
  const PRACTICE_SEND = new Set(['practice_intro', 'practice_say_name', 'practice_name_retry', 'practice_try_command',
    'practice_say_command', 'practice_command_retry', 'practice_only_name']);
  const line = (key, vars) => {
    const v = PRACTICE_SEND.has(key) && keyMode() ? { ...(vars || {}), send: t('practice_send', S.lang) } : vars;
    return { key, vars: v, text: t(key, S.lang, v) };
  };
  // Unsure words are only underlined (user, 11 Dec); the spoken "shayad" comes back with speakUnsure.
  const marker = () => (cfg.speakUnsure ? t('shayad', S.lang) : '');
  const examT = () => (S.timer.startedAt != null && S.lastNow != null ? round1(Math.max(0, S.lastNow - S.timer.startedAt) / 1000) : 0);
  const linesOf = (q) => S.lines.filter((l) => l.q === q);

  function spokenOf(l) {
    const m = marker();
    if (l.math) return `${m && (l.all_unsure || l.unsure?.length) ? `${m} ` : ''}${mathSpeech(l.math, S.lang)}`;   // what is written, in words
    // A line written "marked unsure" as a whole gets one marker in front.
    if (l.all_unsure) return m ? `${m} ${l.text}` : l.text;
    return spokenWithMarks(l.text, l.words, l.unsure, marker());
  }

  // Speak one or more lines (merged into one effect), then enter `after`.
  // Going back to LISTENING is "her next pause", so a waiting time warning
  // rides along at the end.
  function speak(lines, after) {
    lines = lines.filter(Boolean);
    if (after === LISTENING) {
      // A time line she asked for already covers a waiting warning.
      if (lines.some((l) => l.key.startsWith('time_left'))) dropWarning();
      else lines.push(...takeWarning());
    }
    if (!lines.length) return enter(after);
    S.name = SPEAKING;
    S.after = after;
    S.waitingFor = 'tts';
    S.listenMode = null;
    if (lines.length === 1) {
      const [l] = lines;
      S.lastSpeech = l.text;
      out({ type: 'say', key: l.key, vars: l.vars, text: l.text, lang: S.lang, rate: S.rate });
    } else {
      const text = lines.map((l) => withStop(l.text)).join(' ');
      S.lastSpeech = text;
      out({ type: 'say_text', text, keys: lines.map((l) => l.key), lang: S.lang, rate: S.rate });
    }
  }

  // The audio device stopped for a moment and came back (audio.js rebuilt it; app 'mic_back'):
  // what she said in that moment is lost. Listening: tell her, then listen on where she was (her
  // sentence so far is kept). Kalam was talking: its line was cut, so it is said again when it ends.
  // Think-paused: nothing was being recorded, nothing to say.
  function onMicBack() {
    log('mic_back', { state: S.name, q: S.q, t: examT() });
    if (S.name === SPEAKING) { S.micBack = S.lastSpeech || ''; return; }
    if (!LISTEN_STATES.has(S.name)) return;
    if (keyMode() && S.turn && S.turn.paused) return;
    speak([line('mic_back')], S.name);
  }

  // Open the mic for a listening state.
  function enter(name) {
    S.name = name;
    S.after = null;
    S.silenceActed = false;
    const mode = name === CONFIRMING || name === CONFIRM_ACTION ? 'reply' : 'answer';
    S.listenMode = mode;
    S.waitingFor = mode;
    if ((name === LISTENING || name === PRACTICE) && keyMode()) {
      // Practice too (a tester's GPU fan never went quiet, so the practice mic ran 30 s, twice,
      // 30 Nov): in key mode her name and "Kalam, madad" are sent with a hold, like answers.
      // One answer turn spans every listen until she sends: keep = append to
      // the sentence recorded so far (after a think-pause, a reminder, a time
      // warning or an invigilator pause). Paused: no beep, nothing recorded.
      const keep = !!S.turn;
      if (!S.turn) S.turn = { paused: false, sending: false, reminded: false, pauses: 0, via: null, held: null, autoSend: null };
      const T = S.turn;
      // "Bhej raha hoon" has been said: send now instead of listening on.
      if (T.autoSend) return sendTurn('auto');
      T.sending = false;
      if (!T.paused) out({ type: 'beep', kind: 'listen' });
      out({ type: 'listen', mode, end: 'key', keep, paused: T.paused });
      return;
    }
    out({ type: 'beep', kind: 'listen' });
    out({ type: 'listen', mode });
  }

  // ---- one-key turns (key mode) ---------------------------------------------

  // A key-mode answer turn she can still pause or send.
  const turnOpen = () => keyMode() && (S.name === LISTENING || S.name === PRACTICE) && !!S.turn && !S.turn.sending;
  // Where a key gesture returns to: the practice round or the exam.
  const turnState = () => (S.name === PRACTICE ? PRACTICE : LISTENING);

  // The capture effect for a pause or a send. A key gesture ends the sentence where
  // the key went down (end:'press', the app knows that moment); an auto-send ends it
  // at her last speech + 0.5 s (end:'speech'); a voice command keeps it whole (its
  // own audio is dropped separately).
  function capture(op, via) {
    const end = via === 'key' ? 'press' : via === 'auto' ? 'speech' : null;
    out(end ? { type: 'capture', op, end } : { type: 'capture', op });
  }

  // Tap / "Kalam, ruko": stop recording now (the partial is kept), say so softly.
  // A waiting time warning rides along: this is her pause. The clock keeps running.
  function pauseThink(via) {
    const T = S.turn;
    T.paused = true;
    T.pauses++;
    capture('pause', via);
    log('think_paused', { via, q: S.q, t: examT() });
    speak([line('think_paused')], turnState());
  }

  // Double tap while answering: pause exactly like a think-pause (the partial is
  // kept), then tell her what is written for this question, how far she is and the
  // time left. She stays paused; a tap goes on into the same sentence.
  function review(via) {
    const T = S.turn;
    const wasPaused = T.paused;
    if (!wasPaused) {
      T.paused = true;
      T.pauses++;
      capture('pause', via);
    }
    const saved = linesOf(S.q);
    log('turn_review', { via, kind: 'answer', q: S.q, lines: saved.length, was_paused: wasPaused, t: examT() });
    speak([reviewLine(S.q), progressLine(), timeLine(), line('review_go_on')], LISTENING);
  }

  // "Sawaal 2, ab tak aapne likha: ..." (with "shayad" before unsure words, like "Kalam, padh ke sunao").
  function reviewLine(q) {
    const ls = linesOf(q);
    if (!ls.length) return line('review_empty');
    return line('review_lines', { n: q, lines: ls.map((l) => withStop(trimEnd(spokenOf(l)))).join(' ') });
  }

  // "{total} mein se {done} sawaalon ke jawab likhe": questions with at least one saved line.
  function progressLine() {
    const done = new Set(S.lines.map((l) => l.q)).size;
    const key = done === 0 ? 'review_progress_none' : done === 1 ? 'review_progress_one' : 'review_progress';
    return line(key, { done, total: S.total });
  }

  // Tap again / "Kalam, suno": "Sun raha hoon", beep, record on into the same sentence.
  function resumeThink(via) {
    S.turn.paused = false;
    log('think_resumed', { via, q: S.q, t: examT() });
    speak([line('think_resumed')], turnState());
  }

  // Hold / "Kalam, likho": the "sent" chime, then the app closes the ONE combined
  // recording and transcribes it; its {type:'utterance'} goes on as today.
  // via: 'key' (hold) | 'voice' ("Kalam, likho") | 'auto' (the silence guard).
  function sendTurn(via) {
    const T = S.turn;
    if (via === 'auto') log('turn_auto_sent', { silence_ms: T.autoSend?.silence_ms ?? null, q: S.q, t: examT() });
    T.autoSend = null;
    T.sending = true;
    T.paused = false;
    T.via = via;
    S.waitingFor = 'transcript';
    log('turn_sent', { via, pauses: T.pauses, q: S.q, t: examT() });
    out({ type: 'beep', kind: 'sent' });
    capture('send', via);
  }

  // The guard: she spoke, then stayed silent (not paused) until the setup value.
  // Say "Bhej raha hoon", then send exactly as a hold would (enter() does the send
  // when the line has been spoken), then the normal read-back.
  function autoSend(quietMs) {
    S.silenceActed = true;
    S.turn.autoSend = { silence_ms: Math.round(quietMs) };
    speak([line('auto_sending')], turnState());
  }

  function turnCommand(cmd, via) {
    if (cmd.cmd === 'send') return sendTurn(via);
    if (cmd.cmd === 'think_pause') return pauseThink(via); // already paused: says it again
    if (S.turn.paused) return resumeThink(via);
    return speak([line('think_resumed')], turnState()); // "Kalam, suno" while recording: "I am listening"
  }

  // Arrow keys (a tester's idea, 2026-11-29): right = next question, left = previous. Words she
  // said but did not send are never thrown away: she is asked to send them first; a line that
  // waits for "sahi hai" is answered first, as with the spoken command.
  function onKeyNav(ev) {
    const cmd = { cmd: ev.dir === 'prev' ? 'prev' : 'next', arg: null };
    if (S.name === CONFIRMING) return speak([line('confirm_first')], CONFIRMING);
    if (S.name === CONFIRM_ACTION) return speak([line('confirm_action_first')], CONFIRM_ACTION);
    if (S.name !== LISTENING) return;
    if (S.turn && !S.turn.sending) {
      if (ev.heard) return speak([line('nav_send_first')], LISTENING);
      S.turn = null;                                   // nothing said yet: the empty sentence goes
      out({ type: 'capture', op: 'discard' });
    }
    return onCommand(cmd, { text: ev.dir === 'prev' ? '[key: left arrow]' : '[key: right arrow]', clipId: null });
  }

  // Ctrl held (the user's idea, 2 Dec 2026): she holds Ctrl, says a command, lets go. app.js
  // records that apart from her sentence and sends its transcript here as `cmd_key`. It is
  // always a command, never her answer, and "Kalam" is optional ("अगला सवाल" is enough). Her
  // unsent sentence stays as it is; a command that would leave it behind (next question,
  // delete, finish...) asks her to send it first, as the arrow keys do.
  function onCmdKey(ev) {
    if (!LISTEN_STATES.has(S.name)) return;                       // Kalam is talking or paused: nothing
    const raw = String(ev.text ?? '').trim();
    const text = raw && !parseCommand(raw) ? 'कलम ' + raw : raw;  // "Kalam" is optional with Ctrl
    const u = { text, words: [], unsure: [], clipId: ev.clipId ?? null, guess: ev.guess ?? null, cmdKey: true };
    if (!raw && !u.guess) {
      log('heard', { kind: 'command_key', q: S.q, text: '', clip_id: u.clipId, t: examT() });
      out({ type: 'beep', kind: 'error' });
      return speak([line('cmd_key_unheard')], S.name);
    }
    if (S.name === CONFIRMING) return onReply(u);                 // info answered; "सही है" still a yes
    if (S.name === CONFIRM_ACTION) return onActionReply(u);
    const turnCmd = parseCommand(text);
    if (turnCmd && TURN_CMDS.has(turnCmd.cmd) && turnOpen()) {   // ruko / likho / suno: her sentence
      logCommand(turnCmd, u);
      return turnCommand(turnCmd, 'voice');
    }
    const cmd = plainCommand(turnCmd);
    if (S.name === PRACTICE) {
      const known = cmd && cmd.cmd !== 'unknown';
      if (S.practice.step === 'name') {
        if (!known) return onCommand({ cmd: 'unknown', arg: cmd?.arg ?? raw }, u);   // never her name
        return onPractice(u);            // answered; she is asked for her name again (her sentence kept)
      }
      discardTurn();                     // the command round: what she said there is practice only
      return onPractice(u);
    }
    // LISTENING with an unsent sentence. Moving on (or deleting, or finishing) would lose her words:
    // she sends them first. A yes/no question ("did you mean ...?") would too (a reply listen drops
    // the sentence), so with words waiting the command is taken as heard.
    if (S.turn && !S.turn.sending) {
      if (ev.heard) {
        const g = u.guess;   // the scored command ("अबला सवाल" heard, "अगला सवाल" scored) counts here too
        if ((cmd && LEAVES_SENTENCE.has(cmd.cmd)) || (g && LEAVES_SENTENCE.has(g.cmd))) {
          return speak([line('cmd_send_first')], LISTENING);
        }
        u.guess = null;
      } else if ((cmd && LEAVES_SENTENCE.has(cmd.cmd)) || u.guess) discardTurn();
    }
    return onAnswer(u);   // its text starts with "Kalam": a command (or "did you mean...?"), never her words
  }

  // Throw the open key-mode sentence away (it holds nothing she needs).
  function discardTurn() {
    if (!S.turn || S.turn.sending) return;
    S.turn = null;
    out({ type: 'capture', op: 'discard' });
  }

  function onKeyTap() {
    if (!turnOpen()) return; // replies auto-end; keys only steer answers
    return S.turn.paused ? resumeThink('key') : pauseThink('key');
  }

  function onKeyHold() {
    if (turnOpen()) return sendTurn('key');
    // Key mode: while a sentence waits for "sahi hai" (or a yes/no question waits), a hold is
    // "yes", the one reply a noisy room can never garble. Speaking works exactly as before;
    // "galat" is still said aloud.
    if (!keyMode()) return;
    const key = { text: '', clipId: null };
    if (S.name === CONFIRMING && S.pending) {
      log('heard', { kind: 'reply', q: S.pending.q, text: '', reply: 'yes', via: 'key', clip_id: null });
      return applyReply('yes', key);
    }
    if (S.name === CONFIRM_ACTION && S.action) {
      log('heard', { kind: 'reply', q: S.q, text: '', reply: 'yes', via: 'key', clip_id: null });
      return act('yes', key);
    }
  }

  // Double tap: review while answering (paused or not); while a sentence waits for
  // "sahi hai", hear its read-back again. Ignored everywhere else.
  function onKeyDouble() {
    if (turnOpen() && S.name === PRACTICE) {
      S.turn = null;
      out({ type: 'capture', op: 'discard' });
      return speak([practicePrompt()], PRACTICE);
    }
    if (turnOpen()) return review('key');
    if (keyMode() && S.name === CONFIRMING && S.pending) {
      log('turn_review', { via: 'key', kind: 'readback', q: S.pending.q, t: examT() });
      return speak([readbackLine()], CONFIRMING);
    }
  }

  // A short stretch of speech inside the turn, transcribed early only to spot
  // "Kalam, ruko / likho / suno". Anything else is her answer: it stays in the
  // sentence and nothing happens. A command's audio is dropped from the
  // sentence (commands are never written).
  function onSegment(ev) {
    if (!turnOpen()) return;
    const text = String(ev.text ?? '').trim();
    const cmd = parseCommand(text);
    if (cmd && TURN_CMDS.has(cmd.cmd)) {
      logCommand(cmd, { text, clipId: ev.clipId ?? ev.clip_id ?? null });
      out({ type: 'capture', op: 'drop', seg: ev.seg ?? null });
      return turnCommand(cmd, 'voice');
    }
    // Any other Kalam command, or a plain "next question", said ON ITS OWN (nothing else in the
    // sentence yet): send it now, as a hold would, and its transcript acts as the command. A
    // tester said "Kalam, next" after a saved line and waited: nothing was sent (2026-11-29).
    const other = cmd && cmd.cmd !== 'unknown' ? cmd : bareCommand(text);
    if (other && ev.alone && !S.turn.paused) return sendTurn('voice');
  }

  // The 5-minute recording cap was reached: remind her to send (never auto-send).
  function onTurnFull() {
    if (!turnOpen() || S.turn.paused) return;
    S.turn.reminded = true;
    log('turn_reminder', { reason: 'full', q: S.q, t: examT() });
    speak([line('send_reminder')], LISTENING);
  }

  // An utterance while a key-mode answer turn is open: normally the transcript
  // of the sentence she sent (or debug / test text).
  function onKeyAnswer(u) {
    const T = S.turn;
    const cmd = parseCommand(u.text);
    const turnCmd = cmd && TURN_CMDS.has(cmd.cmd);
    if (turnCmd && T && !T.sending) { // a voice command on its own
      logCommand(cmd, u);
      return turnCommand(cmd, 'voice');
    }
    const meta = T ? { via: T.via, pauses: T.pauses } : null;
    S.turn = null; // the sentence is complete: the next answer listen starts a fresh one
    if (turnCmd) return emptySend(); // she sent only "Kalam, likho"
    onAnswer(u, [], meta);
  }

  // She sent, but nothing was heard: two low buzzes, then a fresh sentence.
  // The ear dropped her clip as the question itself ('prompt_echo'): she read the question out (13 Dec
  // venue: "How does Apni Kalam help a blind student..." twice, then silence, Kalam only ticked and
  // listened again). Tell her, instead of a silent restart. Only with real speech in the clip: a
  // prompt the ear invented out of a short noise is still dropped silently.
  const QUESTION_READ_MIN_SPEECH_MS = 1500;
  function readTheQuestion(u) {
    return u.dropReason === 'prompt_echo' && (u.speechMs == null || u.speechMs >= QUESTION_READ_MIN_SPEECH_MS);
  }
  function questionRead(u) {
    log('heard', { kind: 'question_read', q: S.q, clip_id: u.clipId });
    return speak([line('question_read')], LISTENING);
  }

  function emptySend() {
    S.turn = null;
    out({ type: 'beep', kind: 'error' });
    enter(LISTENING);
  }

  function questionLine() {
    const m = S.marks[S.q - 1];
    const q = cfg.math ? speakQuestion(S.questions[S.q - 1], S.lang) : S.questions[S.q - 1];   // "x²" said "एक्स का वर्ग"
    if (m != null) {
      return line('question_marks', { n: S.q, total: S.total, q, marks: m,
        markWord: m === 1 ? 'mark' : 'marks' });
    }
    return line('question', { n: S.q, total: S.total, q });
  }

  function countLine(q) {
    const c = linesOf(q).length;
    return c === 0 ? line('count_none') : c === 1 ? line('count_one') : line('count_many', { count: c });
  }

  // "{n} minute bache hain". Asked for: seconds under a minute. A warning
  // says whole minutes until the last 30 s (the 1-minute warning reaches her
  // at her next pause, which may be a few seconds after the mark).
  function timeLine(warning = false) {
    if (!S.timer.started) return line('time_not_started', { n: Math.round(totalMs / 60000) });
    const ms = S.remainingMs;
    if (ms < (warning ? 30000 : 60000)) return line('time_left_sec', { n: Math.max(1, Math.ceil(ms / 1000)) });
    const n = Math.max(1, Math.round(ms / 60000));
    const extra = Number(cfg.extra) > 0 ? '_extra' : '';
    return n === 1 ? line('time_left_one' + extra) : line('time_left' + extra, { n });
  }

  // The waiting time warning as a line (logged), or nothing.
  function takeWarning() {
    if (S.pendingWarning == null || !S.timer.running) return [];
    dropWarning();
    return [timeLine(true)];
  }

  function dropWarning() {
    if (S.pendingWarning == null) return;
    log('warning', { minutes: S.pendingWarning, remaining_ms: S.remainingMs, t: examT() });
    S.pendingWarning = null;
  }

  function readbackLine() {
    const p = S.pending;
    // A maths line is read back from what will be WRITTEN (the notation), so a wrong conversion is heard.
    const text = p.math ? trimEnd(spokenOf(p)) : trimEnd(spokenWithMarks(p.text, p.words, p.unsure, marker()));
    return line(p.practice ? 'practice_readback' : 'readback', { text });
  }

  function actionLine() {
    const a = S.action;
    if (a.kind === 'delete') return a.n ? line('confirm_delete_n', { n: a.n, line: trimEnd(spokenOf(a.line)) })
      : line('confirm_delete', { line: trimEnd(spokenOf(a.line)) });
    if (a.kind === 'finish') return line('confirm_finish');
    if (a.kind === 'guess') return line('did_you_mean', { phrase: a.phrase });
    return line('offer_unsure');
  }

  function readLine(q) {
    const ls = linesOf(q);
    if (!ls.length) return line('read_empty', { n: q });
    // Two or more lines are numbered ("लाइन 1: … लाइन 2: …"), so she can say "लाइन दो हटाओ".
    const said = (l) => withStop(trimEnd(spokenOf(l)));
    const mark = (l, i) => (l.para && i > 0 ? t('para_mark', S.lang) + ' ' : '');   // "नया पैराग्राफ।" before that line
    const lines = ls.length === 1 ? said(ls[0]) : ls.map((l, i) => mark(l, i) + t('read_line', S.lang, { i: i + 1, text: said(l) })).join(' ');
    return line('read_answer', { n: q, lines });
  }

  function practicePrompt() {
    return line(S.practice.step === 'name' ? 'practice_say_name' : 'practice_say_command');
  }

  function logCommand(cmd, u) {
    log('command', { cmd: cmd.cmd, arg: cmd.arg ?? null, text: u.text, clip_id: u.clipId, state: S.name, q: S.q, t: examT() });
  }

  function setPending(u, practice = false) {
    let unsure = u.unsure ?? markUnsure(u.text, u.words, cfg.unsureThreshold).unsureIdx;
    if (cfg.math && Array.isArray(u.words)) {
      // On maths papers a digit's low confidence is the model choosing between "2" and "दो", not
      // doubt about the number: she hears every digit in the read-back anyway. (A "?" on every
      // maths line in the r_maths_paper answer book, 2026-11-30.)
      unsure = unsure.filter((i) => !/^\d+(?:[.,]\d+)?[।.,?]?$/.test(String(u.words[i]?.w ?? u.words[i]?.word ?? '').trim()));
    }
    S.pending = { q: S.q, text: u.text, words: u.words, unsure, clipId: u.clipId, tries: 0, practice, t: examT() };
    if (cfg.math && !practice) {
      const m = toNotation(u.text);
      if (m && hasMath(m) && m !== u.text.trim()) S.pending.math = m;
    }
  }

  // ---- timer --------------------------------------------------------------

  function startTimer() {
    const T = S.timer;
    T.started = true;
    T.running = true;
    T.elapsedMs = 0;
    T.startedAt = S.lastNow; // null until the first tick if no time seen yet
    T.lastTick = S.lastNow;
    // A 10-minute paper gets no "15 minutes left" warning.
    for (const m of warnAt) if (m * 60000 >= T.totalMs) T.warned[m] = true;
    S.remainingMs = T.totalMs;
  }

  function onTick(ev) {
    const now = Number(ev.now);
    if (!Number.isFinite(now)) return;
    S.lastNow = now;
    const T = S.timer;
    if (!T.running) return;
    if (T.startedAt == null) T.startedAt = now - (T.resumeTMs || 0);   // a resumed exam goes on from its t
    if (T.lastTick == null) T.lastTick = now;
    if (S.name !== PAUSED) T.elapsedMs += Math.max(0, now - T.lastTick);
    T.lastTick = now;
    S.remainingMs = Math.max(0, T.totalMs - T.elapsedMs);
    if (S.remainingMs <= 0) return finishExam('time');
    // Queue the smallest threshold crossed; it is spoken at her next pause.
    for (const m of warnAt) {
      if (!T.warned[m] && S.remainingMs <= m * 60000) {
        T.warned[m] = true;
        S.pendingWarning = m;
      }
    }
    const sec = Math.ceil(S.remainingMs / 1000);
    if (sec !== T.shownSec) {
      T.shownSec = sec;
      out({ type: 'render' });
    }
  }

  function finishExam(reason, u = null) {
    S.timer.running = false;
    const p = S.pending;
    // Unconfirmed text is audited, never written.
    log('finished', {
      reason,
      t: examT(),
      lines: S.lines.length,
      unconfirmed: p ? { q: p.q, text: p.text, clip_id: p.clipId } : null,
      reply_clip_id: u?.clipId ?? null,
    });
    S.pending = null;
    S.action = null;
    S.after = null;
    S.listenMode = null;
    S.pendingWarning = null;
    S.turn = null;
    S.name = FINISHED;
    S.waitingFor = 'nothing';
    S.finishedReason = reason;
    const l = line(reason === 'time' ? 'time_up' : 'finished');
    S.lastSpeech = l.text;
    out({ type: 'say', key: l.key, text: l.text, lang: S.lang, rate: S.rate });
    out({ type: 'finish' });
  }

  // ---- exam start ---------------------------------------------------------

  function onStart() {
    if (S.name !== SETUP) return;
    S.name = CALIBRATING;
    S.waitingFor = 'tts';
    const l = line('calibrate');
    S.lastSpeech = l.text;
    out({ type: 'say', key: l.key, text: l.text, lang: S.lang, rate: S.rate });
  }

  // "Today's paper: <title>. 18 questions, 40 marks in all. Time: 90 minutes, plus 30 extra."
  // Only when the paper has a title (the setup gives it); she hears it once, before practice.
  function paperIntro() {
    const title = String(cfg.paperTitle || '').trim();
    if (!title) return null;
    const total = Array.isArray(cfg.marks) && cfg.marks.some((m) => Number.isInteger(m))
      ? cfg.marks.reduce((a, m) => a + (Number.isInteger(m) ? m : 0), 0) : null;
    const extra = Number(cfg.extra) || 0;
    return line('paper_intro', {
      title, n: S.questions.length, minutes: Number(cfg.minutes) || 0,
      marks: total != null ? t('paper_intro_marks', S.lang, { total }) : '',
      extra: extra > 0 ? t('paper_intro_extra', S.lang, { extra }) : '',
    });
  }

  function onCalibrated(ev) {
    if (S.name !== CALIBRATING) return;
    S.noiseFloor = ev.floorDb ?? ev.floor ?? null;
    if (cfg.resume) return resumeExam();
    if (cfg.practice) {
      S.practice = { step: 'name', tries: 0, nudges: 0, commandDone: false, done: false };
      speak([paperIntro(), line('practice_intro')], PRACTICE);
    } else {
      beginExam([line('exam_start_direct')]);
    }
  }

  // The timer starts here: minutes + extra, counted from the end of practice.
  function beginExam(prefix) {
    if (S.practice) S.practice.done = true;
    startTimer();
    S.q = 1;
    S.question = S.questions[0];
    S.galatStreak = 0;
    log('started', {
      minutes: Number(cfg.minutes) || 0,
      extra: Number(cfg.extra) || 0,
      total_ms: totalMs,
      lang: S.lang,
      questions: S.total,
      practice: !!S.practice,
      noise_floor: S.noiseFloor,
      turn_mode: S.turnMode,
      hold_ms: S.holdMs,
      remind_ms: cfg.remindMs,
      auto_send_ms: S.autoSendMs,
    });
    log('question', { q: 1, text: S.question, t: 0 });
    speak([...prefix, questionLine()], LISTENING);
  }

  // Back after a crash (the page reloaded, the browser or the laptop restarted), 4 Dec. The app
  // reads this exam's own log on the server: the question she was on, her saved lines, the exam
  // time used and the last t. The clock did not run while the page was gone, so she loses no time
  // to the crash. No practice and no paper intro: Kalam says where she is and reads the question.
  // config.resume = {q, lines, elapsedMs, tMs, rate?} (resumeFromLog makes it)
  function resumeExam() {
    const R = cfg.resume;
    if (S.practice) S.practice.done = true;
    startTimer();
    const T = S.timer;
    T.elapsedMs = Math.min(T.totalMs, Math.max(0, Number(R.elapsedMs) || 0));
    T.resumeTMs = Math.max(0, Number(R.tMs) || 0);
    T.startedAt = S.lastNow != null ? S.lastNow - T.resumeTMs : null;
    S.remainingMs = Math.max(0, T.totalMs - T.elapsedMs);
    for (const m of warnAt) if (S.remainingMs <= m * 60000) T.warned[m] = true;   // already passed
    S.lines = (Array.isArray(R.lines) ? R.lines : []).map((l) => ({ ...l }));
    const ids = S.lines.map((l) => Number(String(l.id ?? '').replace(/^L/, ''))).filter((n) => Number.isFinite(n));
    S.nextLineId = Math.max(1, Number(R.nextLineId) || 1, ...ids.map((n) => n + 1));
    S.q = Math.min(S.total, Math.max(1, Math.round(Number(R.q)) || 1));
    S.question = S.questions[S.q - 1];
    S.galatStreak = 0;
    const rate = Number(R.rate);
    if (Number.isFinite(rate)) S.rate = Math.min(1.4, Math.max(0.8, rate));
    if (S.remainingMs <= 0) return finishExam('time');
    log('restarted', { q: S.q, lines: S.lines.length, elapsed_ms: Math.round(T.elapsedMs), t: examT() });
    const minutes = Math.max(1, Math.ceil(S.remainingMs / 60000));
    speak([line('exam_resumed', { q: S.q, n: linesOf(S.q).length, minutes }), questionLine()], LISTENING);
  }

  function onTtsDone() {
    if (S.name === SPEAKING) {
      const again = S.micBack;
      S.micBack = null;
      if (again != null && LISTEN_STATES.has(S.after)) {
        return speak([line('mic_back_short'), again ? line('repeat', { text: again }) : null], S.after);
      }
      return enter(S.after);
    }
    if (S.name === CALIBRATING && S.waitingFor === 'tts') {
      S.waitingFor = 'calibrate'; // app: run audio.calibrate(3000), then send {type:'calibrated'}
      out({ type: 'render' });
    }
  }

  // ---- practice round -----------------------------------------------------

  // Move on from the current practice step (done, or skipped after tries).
  function practiceNext(prefix) {
    const P = S.practice;
    P.tries = 0;
    P.nudges = 0;
    if (P.step === 'name' && !P.commandDone) {
      P.step = 'command';
      return speak([...prefix, line('practice_try_command')], PRACTICE);
    }
    return beginExam([...prefix, line('exam_start')]);
  }

  function onPractice(u) {
    const P = S.practice;
    const cmd = plainCommand(parseCommand(u.text));
    const known = cmd && cmd.cmd !== 'unknown';

    if (P.step === 'name') {
      if (known) {
        // She tried a command early: answer it, count it, ask for the name.
        logCommand(cmd, u);
        P.commandDone = true;
        const lines = INFO_CMDS.has(cmd.cmd) ? [...infoLines(cmd), line('practice_say_name')] : [line('practice_only_name')];
        return speak(lines, PRACTICE);
      }
      setPending(u, true);
      log('heard', { kind: 'practice', text: u.text, unsure: S.pending.unsure, clip_id: u.clipId });
      return speak([readbackLine()], CONFIRMING);
    }

    // step 'command': any real Kalam command passes.
    if (known) {
      logCommand(cmd, u);
      P.commandDone = true;
      const lines = cmd.cmd === 'help' ? [line('help')] : [...(INFO_CMDS.has(cmd.cmd) ? infoLines(cmd) : []), line('practice_cmd_good')];
      return beginExam([...lines, line('exam_start')]);
    }
    log('heard', { kind: 'practice', text: u.text, clip_id: u.clipId });
    P.tries++;
    if (P.tries >= 2) return beginExam([line('practice_skip'), line('exam_start')]);
    return speak([line('practice_command_retry')], PRACTICE);
  }

  function practiceReply(r) {
    const P = S.practice;
    const said = S.pending?.text;
    S.pending = null;
    if (r === 'yes') {
      // The name she confirmed is the name on her answer book (student mode starts without one).
      if (P.step === 'name' && said) log('student_name', { name: nameFromSpeech(said) });
      return practiceNext([line('practice_good')]);
    }
    P.tries++;
    if (P.tries >= 2) return practiceNext([line('practice_skip')]);
    return speak([line('practice_name_retry')], PRACTICE);
  }

  // ---- answers and replies ------------------------------------------------

  // `prefix`: lines said before the read-back; `meta`: how a key-mode turn ended ({via, pauses}).
  function onAnswer(u, prefix = [], meta = null) {
    const cmd = plainCommand(parseCommand(u.text)) || bareCommand(u.text);
    // A command lost in loud noise, scored back by the app: ask before acting. Yes runs it; no (or
    // galat) treats the clip exactly as it would have been without the guess.
    // A weak parse (no command, a garbled "Kalam ...", the vague "repeat question", or a question that
    // does not exist, "सवाल उन्नीस" on a 3-question paper) gives way to a different scored command.
    const weak = !cmd || cmd.cmd === 'unknown' || cmd.cmd === 'repeat_question'
      || (cmd.cmd === 'goto' && (!(cmd.arg >= 1 && cmd.arg <= S.total) || cmd.arg === S.q));
    if (u.guess && weak && !(cmd && cmd.cmd === u.guess.cmd && (cmd.arg ?? null) === (u.guess.arg ?? null))) {
      S.action = { kind: 'guess', cmd: { cmd: u.guess.cmd, arg: u.guess.arg ?? null }, phrase: u.guess.phrase, u: { ...u, guess: null }, prefix, meta, tries: 0 };
      log('heard', { kind: 'command_guess', q: S.q, text: u.text, guess: u.guess.cmd, arg: u.guess.arg ?? null, p: u.guess.p ?? null, gap: u.guess.gap ?? null, clip_id: u.clipId, t: examT() });
      return speak([actionLine()], CONFIRM_ACTION);
    }
    if (cmd) return onCommand(cmd, u);
    setPending(u);
    log('heard', { kind: 'answer', q: S.q, text: u.text, unsure: S.pending.unsure, clip_id: u.clipId, t: examT(), ...(meta ? { turn: meta } : {}) });
    speak([...prefix, readbackLine()], CONFIRMING);
  }

  // Write the line (the only place answer text is saved), beep, listen on.
  function saveLine(p, replyClipId, extra = {}, then = []) {
    const saved = {
      id: 'L' + S.nextLineId++,
      q: p.q,
      text: p.text,
      words: p.words,
      unsure: p.unsure,
      clip_id: p.clipId ?? null,
      reply_clip_id: replyClipId ?? null,
      t: examT(),
      said_t: p.t,
      ...(p.math ? { math: p.math } : {}),   // the notation; `text` stays her exact words
      ...(p.fixes ? { fixes: p.fixes } : {}),   // words she fixed by voice ("भाव नहीं भाप"), with their clips
      ...(S.paraQ === p.q && !extra.skipped ? { para: true } : {}),   // starts a new paragraph
      ...extra,
    };
    if (saved.para) S.paraQ = null;
    S.lines.push(saved);
    log('line_saved', { ...saved });
    S.pending = null;
    S.galatStreak = 0;
    out({ type: 'beep', kind: 'saved' });
    // The first line of a question: say how to go on (more lines, or the next question).
    // A beep alone left a tester answering question 1 for 9 minutes (2026-11-29).
    const first = !extra.skipped && S.lines.filter((l) => l.q === p.q).length === 1;   // a skip says its own line
    const hint = first ? [line(S.q >= S.total ? 'saved_hint_last' : 'saved_hint')] : [];
    speak([...then, ...hint], LISTENING);
  }

  function rejectLine(u) {
    const p = S.pending;
    S.galatStreak++;
    if (S.galatStreak >= cfg.maxTries) {
      // Third galat in a row: maybe it is the mic, offer to keep it marked.
      S.action = { kind: 'write_unsure', tries: 0 };
      return speak([line('offer_unsure')], CONFIRM_ACTION);
    }
    log('line_rejected', { q: p.q, text: p.text, clip_id: p.clipId, reply_clip_id: u.clipId, reason: 'galat', t: examT() });
    S.pending = null;
    speak([line('rejected')], LISTENING);
  }

  // Unclear reply, 8 s of silence or a long sentence while a line waits.
  // In key mode an unclear reply is answered with the hint that a hold is "sahi hai".
  const replyKey = (key) => (key === 'ask_reply' && keyMode() ? 'ask_reply_key' : key);

  function replyUnclear(key) {
    key = replyKey(key);
    const p = S.pending;
    p.tries++;
    out({ type: 'beep', kind: 'error' });
    if (p.tries >= cfg.maxTries) {
      if (p.practice) {
        S.pending = null;
        return practiceNext([line('practice_skip')]);
      }
      log('line_rejected', { q: p.q, text: p.text, clip_id: p.clipId, reason: 'unclear', t: examT() });
      S.pending = null;
      return speak([line('gave_up')], LISTENING);
    }
    speak([line(key)], CONFIRMING);
  }

  function applyReply(r, u) {
    const p = S.pending;
    if (r === 'yes') return p.practice ? practiceReply('yes') : saveLine(p, u.clipId);
    if (r === 'no' && p.undo && !p.practice) return undoFix(u);
    if (r === 'no') return p.practice ? practiceReply('no') : rejectLine(u);
    return replyUnclear(r === 'long' ? 'confirm_first' : 'ask_reply');
  }

  // Galat right after "ठीक है, X की जगह Y": she is turning down that change, not her whole line
  // (she chose to fix one word of it). Y goes back to X, Y is never offered for it again, and a
  // second galat asks for the whole line as before.
  function undoFix(u) {
    const p = S.pending;
    const d = p.undo;
    log('word_fix_undone', { q: p.q, i: d.i, from: d.to, to: d.from, clip_id: p.clipId, reply_clip_id: u.clipId, t: examT() });
    S.pending = { ...p, text: d.text, words: d.words, unsure: d.unsure, undo: null, tries: 0,
      fixes: (p.fixes || []).length > 1 ? p.fixes.slice(0, -1) : undefined,   // the saved line lists only fixes she kept
      rejected: [...(p.rejected || []), d.to] };
    return speak([line('fix_undone', { from: d.from, to: d.to }), readbackLine()], CONFIRMING);
  }

  // A word fix that did not work (the word not found in her line, or no clear right word): she
  // says it again. It never counts towards dropping her line; from the second miss on Kalam also
  // tells her the way out (keep the line as it is, or say it again).
  function fixMissed(u) {
    const p = S.pending;
    p.fixMiss = (p.fixMiss || 0) + 1;
    out({ type: 'beep', kind: 'error' });
    return speak([line(p.fixMiss >= 2 ? 'fix_stuck' : 'fix_unclear')], CONFIRMING);
  }

  // "Kalam, chhod do" on a waiting line: write a placeholder, keep the clip.
  function skipPending(u) {
    const p = S.pending;
    const text = t('skip_text', S.lang, { time: fmtTime(examT()) });
    saveLine({ ...p, text, words: [], unsure: [], math: undefined }, u.clipId, { skipped: true, heard: p.text }, [line('skipped')]);
  }

  // "भाव नहीं भाप" while her line waits: swap that one word, then read the line back again.
  // Her own words decide: she named the wrong word and said the right one (server: mode=fix).
  function applyFix(u) {
    const p = S.pending;
    const f = u.fix;
    const toks = String(p.text ?? '').split(/\s+/).filter(Boolean);
    if (!(f.i >= 0 && f.i < toks.length)) return replyUnclear('fix_unclear');
    const before = toks[f.i];
    toks[f.i] = swapWord(before, f.to);
    const words = Array.isArray(p.words) && p.words.length === String(p.text ?? '').split(/\s+/).filter(Boolean).length
      ? p.words.map((w, k) => (k === f.i ? { ...w, w: swapWord(String(w?.w ?? w?.word ?? ''), f.to), p: 1, fixed: true } : w))
      : p.words;
    const from = before.replace(/^[\p{P}]+|[\p{P}]+$/gu, '') || before;   // the word without its comma or danda
    log('word_fixed', { q: p.q, i: f.i, from: before, to: f.to, p: f.p ?? null, clip_id: p.clipId, reply_clip_id: u.clipId, t: examT() });
    S.pending = { ...p, text: toks.join(' '), words, unsure: (p.unsure || []).filter((k) => k !== f.i), tries: 0,
      fixes: [...(p.fixes || []), { i: f.i, from: before, to: f.to, clip_id: u.clipId }],
      undo: { i: f.i, from: from || before, to: f.to, text: p.text, words: p.words, unsure: p.unsure } };
    return speak([line('word_fixed', { from: from || before, to: f.to }), readbackLine()], CONFIRMING);
  }

  function onReply(u) {
    const p = S.pending;
    if (u.fix && !p.practice && !p.math) return applyFix(u);
    if (u.fixTried && !p.practice) {
      log('heard', { kind: 'reply', q: p.q, text: u.text, reply: 'fix_unclear', clip_id: u.clipId });
      return fixMissed(u);
    }
    const cmd = plainCommand(parseCommand(u.text));
    if (cmd) {
      // Commands outrank replies; the sentence stays pending.
      if (cmd.cmd === 'unknown') {
        const r = parseReply(cmd.arg); // "Kalam, sahi hai" out of habit
        log('heard', { kind: 'reply', q: p.q, text: u.text, reply: r, clip_id: u.clipId });
        if (r === 'yes' || r === 'no') return applyReply(r, u);
        return replyUnclear(r === 'unclear' ? 'ask_reply' : 'confirm_first');
      }
      logCommand(cmd, u);
      if (INFO_CMDS.has(cmd.cmd)) return speak([...infoLines(cmd, true), readbackLine()], CONFIRMING);
      if (cmd.cmd === 'skip' && !p.practice) return skipPending(u);
      // Navigation, hatao, khatam: answer the waiting line first.
      return speak([line('confirm_first')], CONFIRMING);
    }
    const r = parseReply(u.text, u.words);
    log('heard', { kind: 'reply', q: p.q, text: u.text, reply: r, clip_id: u.clipId });
    applyReply(r, u);
  }

  // ---- yes/no questions (CONFIRM_ACTION) -----------------------------------

  function act(r, u) {
    const a = S.action;
    S.action = null;
    if (a.kind === 'delete') {
      if (r !== 'yes') return speak([line('nothing_changed')], LISTENING);
      S.lines = S.lines.filter((l) => l.id !== a.line.id);
      log('line_deleted', { id: a.line.id, q: a.line.q, n: a.n ?? null, text: a.line.text, clip_id: a.line.clip_id, reply_clip_id: u.clipId, t: examT() });
      return speak([line('deleted')], LISTENING);
    }
    if (a.kind === 'finish') {
      if (r !== 'yes') return speak([line('nothing_changed')], LISTENING);
      return finishExam('student', u);
    }
    if (a.kind === 'guess') {
      log('heard', { kind: 'command_guess_reply', q: S.q, guess: a.cmd.cmd, reply: r, clip_id: u.clipId, t: examT() });
      if (r === 'yes') return onCommand(a.cmd, a.u);
      return onAnswer(a.u, a.prefix, a.meta);       // not a command: what it would have been
    }
    const p = S.pending;
    // write_unsure: sahi hai writes it fully underlined, galat discards it.
    S.galatStreak = 0;
    if (r === 'yes') return saveLine({ ...p, unsure: p.words.map((_, i) => i) }, u.clipId, { all_unsure: true });
    log('line_rejected', { q: p.q, text: p.text, clip_id: p.clipId, reply_clip_id: u.clipId, reason: 'galat', t: examT() });
    S.pending = null;
    return speak([line('rejected')], LISTENING);
  }

  // Galat / 16 s of silence / 3 unclear replies: drop the question.
  function cancelAction(reason) {
    const a = S.action;
    S.action = null;
    if (a.kind === 'write_unsure') {
      const p = S.pending;
      log('line_rejected', { q: p.q, text: p.text, clip_id: p.clipId, reason, t: examT() });
      S.pending = null;
      S.galatStreak = 0;
      return speak([line('gave_up')], LISTENING);
    }
    speak([line('nothing_changed')], LISTENING);
  }

  function actionUnclear(key) {
    key = replyKey(key);
    const a = S.action;
    a.tries++;
    out({ type: 'beep', kind: 'error' });
    if (a.tries >= cfg.maxTries) return cancelAction('unclear');
    speak([line(key)], CONFIRM_ACTION);
  }

  function onActionReply(u) {
    const cmd = plainCommand(parseCommand(u.text));
    if (cmd) {
      if (cmd.cmd === 'unknown') {
        const r = parseReply(cmd.arg);
        log('heard', { kind: 'reply', q: S.q, text: u.text, reply: r, clip_id: u.clipId });
        if (r === 'yes' || r === 'no') return act(r, u);
        return actionUnclear(r === 'unclear' ? 'ask_reply' : 'confirm_action_first');
      }
      logCommand(cmd, u);
      if (INFO_CMDS.has(cmd.cmd)) return speak([...infoLines(cmd, true), actionLine()], CONFIRM_ACTION);
      return speak([line('confirm_action_first')], CONFIRM_ACTION);
    }
    const r = parseReply(u.text, u.words);
    log('heard', { kind: 'reply', q: S.q, text: u.text, reply: r, clip_id: u.clipId });
    if (r === 'yes' || r === 'no') return act(r, u);
    actionUnclear(r === 'long' ? 'confirm_action_first' : 'ask_reply');
  }

  // ---- Kalam commands -----------------------------------------------------

  // Lines for the commands that only inform. `reask` = a waiting question
  // will be asked right after, so "phir se bolo" needs nothing extra.
  function infoLines(cmd, reask = false) {
    switch (cmd.cmd) {
      case 'help':
        return [line('help')];
      case 'repeat':
        if (reask) return [];
        return [S.lastSpeech ? line('repeat', { text: S.lastSpeech }) : questionLine()];
      case 'where':
        return [line('where', { n: S.q, total: S.total }), countLine(S.q)];
      case 'read':
        return [readLine(S.q)];
      case 'time':
        return [timeLine()];
      case 'repeat_question':
        return [questionLine()];
      case 'slower':
      case 'faster': {
        const next = round1(S.rate + (cmd.cmd === 'slower' ? -0.2 : 0.2));
        if (next < 0.8 - 1e-9 || next > 1.4 + 1e-9) return [line('rate_limit')];
        S.rate = next;
        return [line(cmd.cmd)];
      }
      case 'lang':
        S.lang = cmd.arg === 'en' ? 'en' : 'hi';
        return [line(S.lang === 'en' ? 'lang_en' : 'lang_hi')];
      default:
        return [];
    }
  }

  function goQuestion(n) {
    S.q = n;
    S.question = S.questions[n - 1];
    S.galatStreak = 0;
    S.paraQ = null;
    log('question', { q: n, text: S.question, t: examT() });
    const lines = [questionLine()];
    if (linesOf(n).length) lines.push(countLine(n));
    speak(lines, LISTENING);
  }

  function onCommand(cmd, u) {
    if (cmd.cmd === 'unknown') {
      // Everything after "Kalam" is a command, never her answer (the user's rule, 2 Dec 2026): one
      // Kalam does not know ("कलम, 2 गुना 3 कितना होता है") is said back and nothing is written.
      // Her answers are what she says WITHOUT "Kalam", questions included. (Before: "मैंने सुना: ...
      // आंसर में लिखूँ?", and yes wrote it.)
      log('heard', { kind: 'unknown_command', q: S.q, text: u.text, written: false, clip_id: u.clipId,
        ...(u.cmdKey ? { via: 'ctrl' } : {}), t: examT() });
      return speak([line(u.cmdKey ? 'cmd_key_unknown' : 'unknown_command', { text: trimEnd(cmd.arg || '') })],
        S.name === PRACTICE ? PRACTICE : LISTENING);
    }
    logCommand(cmd, u);
    switch (cmd.cmd) {
      case 'delete': {
        const ls = linesOf(S.q);
        if (!ls.length) return speak([line('no_line_to_delete')], LISTENING);
        if (Number.isInteger(cmd.arg)) {             // "लाइन दो हटाओ": that line of this question
          if (cmd.arg < 1 || cmd.arg > ls.length) return speak([line('no_such_line', { n: cmd.arg })], LISTENING);
          S.action = { kind: 'delete', line: ls[cmd.arg - 1], n: cmd.arg, tries: 0 };
        } else S.action = { kind: 'delete', line: ls[ls.length - 1], tries: 0 };
        return speak([actionLine()], CONFIRM_ACTION);
      }
      case 'para':                                 // the next line she saves here starts a paragraph
        S.paraQ = S.q;
        return speak([line('para_next')], LISTENING);
      case 'finish':
        S.action = { kind: 'finish', tries: 0 };
        return speak([actionLine()], CONFIRM_ACTION);
      case 'next':
        return S.q >= S.total ? speak([line('last_question')], LISTENING) : goQuestion(S.q + 1);
      case 'prev':
        return S.q <= 1 ? speak([line('first_question')], LISTENING) : goQuestion(S.q - 1);
      case 'goto':
        if (Number.isInteger(cmd.arg) && cmd.arg >= 1 && cmd.arg <= S.total) return goQuestion(cmd.arg);
        return speak([line('no_such_question', { n: cmd.arg, total: S.total })], LISTENING);
      case 'skip':
        return speak([line('nothing_pending')], LISTENING);
      default:
        return speak(infoLines(cmd), LISTENING);
    }
  }

  // ---- events -------------------------------------------------------------

  function onUtterance(ev) {
    const u = {
      text: String(ev.text ?? '').trim(),
      words: Array.isArray(ev.words) ? ev.words : [],
      unsure: Array.isArray(ev.unsure) ? ev.unsure : null,
      clipId: ev.clipId ?? ev.clip_id ?? null,
      guess: ev.guess && ev.guess.cmd ? ev.guess : null,   // app.js: a command scored out of loud noise
      // app.js: "भाव नहीं भाप" during a read-back -> {i, from, to, p}; fixTried = asked, nothing found
      fix: ev.fix && Number.isInteger(ev.fix.i) && ev.fix.to ? ev.fix : null,
      fixTried: !!ev.fixTried,
      dropReason: typeof ev.dropReason === 'string' ? ev.dropReason : null,
      speechMs: Number.isFinite(ev.speechMs) ? ev.speechMs : null,
    };
    if (S.name === FINISHED) {
      if (u.text) log('heard', { kind: 'late', text: u.text, clip_id: u.clipId });
      return;
    }
    // Key mode: the sentence she sent came back from the ear while the
    // invigilator paused. Keep it; it is read back on resume.
    if (S.name === PAUSED && S.pausedFrom === LISTENING && S.turn?.sending) {
      S.turn.held = u;
      return;
    }
    if (!LISTEN_STATES.has(S.name)) return; // speaking, paused, setup: ignore
    S.silenceActed = false;
    if (S.name === LISTENING && keyMode() && S.turn) {
      if (!u.text) {
        if (S.turn.sending && readTheQuestion(u)) { S.turn = null; return questionRead(u); }
        if (S.turn.sending) return emptySend(); // she sent, the ear heard nothing
        return out({ type: 'listen', mode: 'answer', end: 'key', keep: true, paused: S.turn.paused });
      }
      return onKeyAnswer(u);
    }
    if (S.name === PRACTICE && keyMode() && S.turn) {
      if (!u.text) {
        if (S.turn.sending) { // she sent, the ear heard nothing: two low buzzes, try again
          S.turn = null;
          out({ type: 'beep', kind: 'error' });
          return enter(PRACTICE);
        }
        return out({ type: 'listen', mode: 'answer', end: 'key', keep: true, paused: S.turn.paused });
      }
      const pc = parseCommand(u.text);
      if (pc && TURN_CMDS.has(pc.cmd) && !S.turn.sending) { // "Kalam, ruko / likho" on its own
        logCommand(pc, u);
        return turnCommand(pc, 'voice');
      }
      S.turn = null;
      return onPractice(u);
    }
    if (!u.text && S.name === LISTENING && readTheQuestion(u)) return questionRead(u);
    if (!u.text) return out({ type: 'listen', mode: S.listenMode }); // dropped audio: silent restart
    if (S.name === PRACTICE) return onPractice(u);
    if (S.name === LISTENING) return onAnswer(u);
    // "Kalam, likho / ruko / suno" while Kalam asks a yes/no question ("Exam khatam karein?"):
    // nothing to send or pause, and never a yes (it could end the exam). A hands-free student used
    // to sending every command this way says it right after "Kalam, exam khatam", whose question
    // now comes at once: the question again, not a wrong reply. (While a SENTENCE waits,
    // "Kalam, likho" stays "write it", a yes.)
    const turnCmd = parseCommand(u.text);
    if (turnCmd && TURN_CMDS.has(turnCmd.cmd) && S.name === CONFIRM_ACTION) return speak([actionLine()], CONFIRM_ACTION);
    if (S.name === CONFIRMING) return onReply(u);
    return onActionReply(u);
  }

  // `ms` = how long she has been quiet since this listen began or her last
  // speech ended. Thinking pauses while answering never prompt her.
  // Key mode: `heard` = the current sentence already holds some speech,
  // `speechMs` = how much, `quietMs` = her quiet since her last speech in this
  // sentence, which runs on through our own lines (a reminder, a warning) and
  // starts again when a think-pause ends (falls back to `ms`).
  function onSilence(ev) {
    const ms = Number(ev.ms) || 0;
    if (S.silenceActed) return;
    if ((S.name === LISTENING || S.name === PRACTICE) && keyMode() && S.turn) {
      const T = S.turn;
      if (T.sending) return;
      // Practice, and she has not said anything yet: the practice nudge (prompt again, then skip).
      const heardAny = ev.speechMs != null ? Number(ev.speechMs) >= cfg.guardSpeechMs : ev.heard === true;
      if (S.name === PRACTICE && !heardAny && !T.paused) return practiceSilence(ms);
      // A waiting time warning is exam information, not a prompt: it may come
      // while she thinks (she is paused, nothing is cut off) or at a pause.
      if (ms >= cfg.pauseMs && S.pendingWarning != null && S.timer.running) {
        S.silenceActed = true;
        return speak([], LISTENING);
      }
      // The guard (she forgot to press): never while she is thinking (a tap is
      // deliberate), never before she has really spoken.
      if (T.paused) return;
      const spoke = ev.speechMs != null ? Number(ev.speechMs) >= cfg.guardSpeechMs : ev.heard === true;
      if (!spoke) return;
      const quiet = Number(ev.quietMs ?? ms) || 0;
      // Practice, her name: one short stretch, so it goes ~3 s after she stops instead of after the
      // exam's auto-send time (13 Dec venue: people talking nearby never left 15 s of quiet, and the
      // practice round seemed to hang).
      if (S.name === PRACTICE && S.practice?.step === 'name' && S.autoSendMs > 0 && quiet >= cfg.practiceNameSendMs) return autoSend(quiet);
      if (S.autoSendMs > 0 && quiet >= S.autoSendMs) return autoSend(quiet);
      // One gentle reminder per sentence first.
      if (!T.reminded && quiet >= cfg.remindMs) {
        S.silenceActed = true;
        T.reminded = true;
        log('turn_reminder', { reason: 'silence', ms: Math.round(quiet), q: S.q, t: examT() });
        speak([line('send_reminder')], turnState());
      }
      return;
    }
    if (S.name === LISTENING) {
      if (ms >= cfg.pauseMs && S.pendingWarning != null && S.timer.running) {
        S.silenceActed = true;
        speak([], LISTENING); // speaks the waiting warning
      }
    } else if (S.name === CONFIRMING) {
      if (ms >= cfg.replySilenceMs) {
        S.silenceActed = true;
        log('heard', { kind: 'reply', q: S.pending.q, text: '', reply: 'silence', clip_id: null });
        replyUnclear('ask_reply');
      }
    } else if (S.name === CONFIRM_ACTION) {
      if (ms >= cfg.actionSilenceMs) {
        S.silenceActed = true;
        cancelAction('silence');
      }
    } else if (S.name === PRACTICE) {
      practiceSilence(ms);
    }
  }

  // Practice and she says nothing: say the prompt again; the second time, skip this step.
  function practiceSilence(ms) {
    if (ms < cfg.practiceSilenceMs) return;
    S.silenceActed = true;
    if (S.turn) { // key mode: drop the empty recording, a fresh one starts after the prompt
      S.turn = null;
      out({ type: 'capture', op: 'discard' });
    }
    S.practice.nudges++;
    if (S.practice.nudges >= 2) {
      if (S.practice.step === 'command') return beginExam([line('practice_skip'), line('exam_start')]);
      return practiceNext([line('practice_skip')]);
    }
    speak([practicePrompt()], PRACTICE);
  }

  // Invigilator pause (Esc). reason 'mic' | 'network' picks the matching line.
  function onPause(ev) {
    if (!(LISTEN_STATES.has(S.name) || S.name === SPEAKING)) return;
    S.pausedFrom = S.name === SPEAKING ? S.after : S.name;
    // An auto-send that was about to happen is called off: after the invigilator
    // she may want to go on. Her quiet starts again at resume.
    if (S.turn) S.turn.autoSend = null;
    S.name = PAUSED;
    S.after = null;
    S.listenMode = null;
    S.waitingFor = 'resume';
    log('paused', { reason: ev.reason || 'invigilator', q: S.q, t: examT() });
    const key = ev.reason === 'mic' ? 'mic_missing' : ev.reason === 'network' ? 'net_paused' : 'paused';
    const l = line(key);
    out({ type: 'say', key, text: l.text, lang: S.lang, rate: S.rate });
  }

  function onResume() {
    if (S.name !== PAUSED) return;
    const to = S.pausedFrom || LISTENING;
    S.pausedFrom = null;
    if (S.lastNow != null) S.timer.lastTick = S.lastNow; // the pause is not exam time
    log('resumed', { q: S.q, t: examT() });
    if (to === LISTENING && S.turn) {
      const held = S.turn.held;
      if (held) {
        // Her sent sentence arrived during the pause: "Phir se sun raha hoon. Maine likha: ..."
        S.name = LISTENING;
        const meta = { via: S.turn.via, pauses: S.turn.pauses };
        S.turn = null;
        if (!held.text) return emptySend();
        const cmd = plainCommand(parseCommand(held.text));
        if (cmd) return onCommand(cmd, held);
        return onAnswer(held, [line('resumed')], meta);
      }
      // "Phir se sun raha hoon": she records again, into the same sentence.
      S.turn.paused = false;
      S.turn.sending = false;
    }
    const lines = [line('resumed')];
    if (to === CONFIRMING) lines.push(readbackLine());
    else if (to === CONFIRM_ACTION) lines.push(actionLine());
    else if (to === PRACTICE) lines.push(practicePrompt());
    else lines.push(line('resume_at', { n: S.q }));
    speak(lines, to);
  }

  function step(ev) {
    fx = [];
    if (!ev || typeof ev.type !== 'string') return fx;
    if (ev.type !== 'tick' && typeof ev.now === 'number') S.lastNow = ev.now;
    switch (ev.type) {
      case 'start': onStart(ev); break;
      case 'calibrated': onCalibrated(ev); break;
      case 'tts_done': onTtsDone(ev); break;
      case 'utterance': onUtterance(ev); break;
      case 'silence': onSilence(ev); break;
      case 'tick': onTick(ev); break;
      case 'pause': onPause(ev); break;
      case 'resume': onResume(ev); break;
      case 'key_tap': onKeyTap(ev); break;
      case 'key_hold': onKeyHold(ev); break;
      case 'key_double': onKeyDouble(ev); break;
      case 'segment': onSegment(ev); break;
      case 'key_nav': onKeyNav(ev); break;
      case 'cmd_key': onCmdKey(ev); break;
      case 'turn_full': onTurnFull(ev); break;
      case 'mic_back': onMicBack(ev); break;
      default: break;
    }
    if (fx.length && !fx.some((e) => e.type === 'render')) fx.push({ type: 'render' });
    return fx;
  }

  return {
    get state() {
      return S;
    },
    step,
  };
}
