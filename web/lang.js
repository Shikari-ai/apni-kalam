// lang.js: every line Apni Kalam speaks (Hindi in Devanagari, and English),
// plus the small parsers that turn Whisper text into replies and commands.
//
// Nothing here edits her answer text. The parsers only *classify* what she
// said (a "sahi hai", a Kalam command); the words she dictates are saved
// exactly as the recogniser returned them.

// ---------------------------------------------------------------------------
// Spoken lines. Keys are shared by both languages; {name} is filled by t().
// Romanised originals come from activity02-final.md and round2-plan.md.
// ---------------------------------------------------------------------------
export const LINES = Object.freeze({
  hi: Object.freeze({
    calibrate: 'तीन सेकंड चुप रहिए।', // "Teen second chup rahiye."

    // Practice round (timer stopped)
    practice_intro: 'पहले थोड़ा अभ्यास करते हैं। टाइमर अभी बंद है। हर बीप के बाद बोलिए। अपना नाम बोलिए।',
    practice_readback: 'मैंने लिखा: {text}। सही है तो बोलिए, सही है। नहीं तो बोलिए, गलत।',
    practice_say_name: 'बीप के बाद अपना नाम बोलिए।',
    practice_name_retry: 'ठीक है। दोबारा अपना नाम बोलिए।',
    practice_good: 'बहुत बढ़िया।',
    practice_try_command: 'अब एक कमांड आज़माइए। बोलिए: कलम, मदद।', // "Kalam, madad"
    practice_say_command: 'बीप के बाद बोलिए: कलम, मदद।',
    practice_command_retry: 'पहले कलम बोलिए, फिर मदद। जैसे: कलम, मदद।',
    practice_cmd_good: 'बहुत बढ़िया, कमांड चल गया।',
    practice_only_name: 'यह अभ्यास है। अभी अपना नाम बोलिए।',
    practice_skip: 'कोई बात नहीं।',

    // Exam start and questions
    // "Beep ke baad boliye. Commands se pehle Kalam boliye."
    exam_start: 'अभ्यास पूरा। अब एग्ज़ाम शुरू। टाइमर चालू है। बीप के बाद जवाब बोलिए। कमांड से पहले कलम बोलिए।',
    exam_start_direct: 'एग्ज़ाम शुरू। टाइमर चालू है। बीप के बाद जवाब बोलिए। कमांड से पहले कलम बोलिए।',
    question: 'सवाल {n}, {total} में से: {q}', // "Sawaal 1, teen mein se: <question>."

    // Read-back loop
    readback: 'मैंने लिखा: {text}। सही है?', // "Maine likha: ... Sahi hai?"
    rejected: 'हटा दिया। दोबारा बोलिए।', // "Hata diya. Dobara boliye."
    ask_reply: 'सही है या गलत?', // "Sahi hai ya galat?"
    gave_up: 'यह लाइन नहीं लिखी। दोबारा बोलिए।', // "Yeh line nahi likhi. Dobara boliye."
    confirm_first: 'पहले बताइए, पिछली लाइन सही है या गलत?', // "Pehle batayein, pichhli line sahi hai ya galat?"
    confirm_action_first: 'पहले बताइए, सही है या गलत?',
    // "Dheere aur mic ke paas boliye. Ise shayad mark karke likh doon?"
    offer_unsure: 'धीरे और माइक के पास बोलिए। इसे शायद मार्क करके लिख दूँ?',
    unknown_command: 'मैंने सुना: {text}। आंसर में लिखूँ?', // "Maine suna: ... Answer mein likhun?"
    nothing_changed: 'ठीक है, कुछ नहीं बदला।', // "Theek hai, kuch nahi badla."

    // Commands
    confirm_delete: 'आख़िरी लाइन: {line}। हटा दूँ?', // "Aakhri line: {line}. Hata doon?"
    deleted: 'हटा दिया। आगे बोलिए।',
    no_line_to_delete: 'इस सवाल में अभी कोई लाइन नहीं है।',
    confirm_finish: 'एग्ज़ाम ख़त्म करें?', // "Exam khatam karein?"
    finished: 'एग्ज़ाम ख़त्म। आंसर सेव हो गया।',
    time_up: 'समय ख़त्म। आंसर सेव हो गया।', // "Samay khatam. Answer save ho gaya."
    time_left: '{n} मिनट बचे हैं।',
    time_left_extra: '{n} मिनट बचे हैं, एक्स्ट्रा टाइम मिलाकर।', // "{n} minute bache hain, extra time milakar."
    time_left_one: 'एक मिनट बचा है।',
    time_left_one_extra: 'एक मिनट बचा है, एक्स्ट्रा टाइम मिलाकर।',
    time_left_sec: '{n} सेकंड बचे हैं।',
    time_not_started: 'टाइमर अभी बंद है। एग्ज़ाम में {n} मिनट मिलेंगे।',
    help: 'कमांड से पहले कलम बोलिए। कमांड हैं: पढ़ के सुनाओ। लास्ट लाइन हटाओ। अगला सवाल। पिछला सवाल। सवाल तीन। सवाल दोबारा। कितना टाइम बचा। कहाँ हूँ। फिर से बोलो। छोड़ दो। धीरे बोलो। तेज़ बोलो। इंग्लिश में। एग्ज़ाम ख़त्म।',
    where: 'आप सवाल {n} पर हैं, {total} में से।',
    count_none: 'इस सवाल में अभी कुछ नहीं लिखा।',
    count_one: 'इस सवाल में एक लाइन लिखी है।',
    count_many: 'इस सवाल में {count} लाइन लिखी हैं।',
    read_answer: 'सवाल {n} का जवाब: {lines}',
    read_empty: 'सवाल {n} में अभी कुछ नहीं लिखा।',
    last_question: 'यह आख़िरी सवाल है। एग्ज़ाम ख़त्म करना हो तो बोलिए: कलम, एग्ज़ाम ख़त्म।',
    first_question: 'यह पहला सवाल है।',
    no_such_question: 'सवाल {n} नहीं है। कुल {total} सवाल हैं।',
    skipped: 'छोड़ दिया। रिकॉर्डिंग सेव है। आगे बोलिए।',
    skip_text: '[unclear at {time}, check recording]', // written on the sheet, same in both languages
    nothing_pending: 'अभी कोई लाइन बाकी नहीं है।',
    slower: 'ठीक है, धीरे बोलूँगा।',
    faster: 'ठीक है, तेज़ बोलूँगा।',
    rate_limit: 'इससे ज़्यादा नहीं हो सकता।',
    lang_hi: 'ठीक है, अब हिंदी में सुनूँगा।',
    lang_en: 'ठीक है, अब इंग्लिश में सुनूँगा।',
    repeat: '{text}', // "phir se bolo": the last thing said, again

    // Pause, errors, room (activity02 noise + error handling)
    paused: 'एग्ज़ाम रुका है। इनविजिलेटर आ रहे हैं।',
    resumed: 'फिर से सुन रहा हूँ।', // "Phir se sun raha hoon" (masculine: the Piper Hindi voice is male)
    resume_at: 'आप सवाल {n} पर हैं।', // "Aap sawaal {n} par hain"
    net_paused: 'कनेक्शन रुका है, जवाब सेफ़ है।', // "Connection ruka hai, jawab safe hai"
    mic_missing: 'माइक नहीं मिल रहा, इनविजिलेटर को बुलाइए।', // "Mic nahi mil raha, invigilator ko bulaiye"
    noisy_room: 'कमरे में शोर है, माइक के पास बोलिए।', // "Kamre mein shor hai, mic ke paas boliye"

    // One-key turns (docs/ONE_KEY_SPEC.md): tap Space = think-pause / resume, hold = send
    think_paused: 'रुक गया। सोचिए।', // "Ruk gaya. Sochiye."
    think_resumed: 'सुन रहा हूँ।', // "Sun raha hoon."
    send_reminder: 'भेजना हो तो स्पेस दबाकर रखिए।', // "Bhejna ho to Space dabaa kar rakhiye."
    // One-key v2 (docs/ONE_KEY_V2.md). Double tap = review: saved lines, progress, time, then how to go on.
    review_lines: 'सवाल {n}, अब तक आपने लिखा: {lines}', // "Sawaal {q}, ab tak aapne likha: ..."
    review_empty: 'इस सवाल का अभी कुछ नहीं लिखा।', // "Is sawaal ka abhi kuch nahi likha."
    // "{total} mein se {done} sawaalon ke jawab likhe" (done of total; one and none read naturally)
    review_progress: '{total} में से {done} सवालों के जवाब लिखे।',
    review_progress_one: '{total} में से एक सवाल का जवाब लिखा।',
    review_progress_none: '{total} में से अभी किसी सवाल का जवाब नहीं लिखा।',
    review_go_on: 'आगे बोलने के लिए स्पेस दबाइए।', // "Aage bolne ke liye Space dabaiye."
    // The auto-send guard: she spoke, then stayed silent until the setup value. Masculine like
    // every other line (the Piper Hindi voice is male); the spec's romanisation says "Bhej rahi hoon".
    auto_sending: 'भेज रहा हूँ।', // "Bhej raha hoon."

    shayad: 'शायद', // spoken before a word the recogniser was unsure of
  }),

  en: Object.freeze({
    calibrate: 'Please stay quiet for three seconds.',

    practice_intro: 'First, a short practice. The timer is off. Speak after each beep. Please say your name.',
    practice_readback: 'I wrote: {text}. If it is right, say yes. If not, say no.',
    practice_say_name: 'After the beep, say your name.',
    practice_name_retry: 'Okay. Say your name again.',
    practice_good: 'Very good.',
    practice_try_command: 'Now try a command. Say: Kalam, help.',
    practice_say_command: 'After the beep, say: Kalam, help.',
    practice_command_retry: 'Say Kalam first, then help. Like this: Kalam, help.',
    practice_cmd_good: 'Very good, the command worked.',
    practice_only_name: 'This is practice. Please say your name now.',
    practice_skip: 'No problem.',

    exam_start: 'Practice done. The exam starts now. The timer is running. Speak your answer after the beep. Say Kalam before a command.',
    exam_start_direct: 'The exam starts now. The timer is running. Speak your answer after the beep. Say Kalam before a command.',
    question: 'Question {n} of {total}: {q}',

    readback: 'I wrote: {text}. Is it right?',
    rejected: 'Removed. Please say it again.',
    ask_reply: 'Is it right? Say yes or no.',
    gave_up: 'I did not write this line. Please say it again.',
    confirm_first: 'First tell me, is the last line right or wrong?',
    confirm_action_first: 'First tell me, yes or no?',
    offer_unsure: 'Speak slowly and close to the mic. Shall I write it marked as unsure?',
    unknown_command: 'I heard: {text}. Shall I write it in the answer?',
    nothing_changed: 'Okay, nothing changed.',

    confirm_delete: 'Last line: {line}. Shall I remove it?',
    deleted: 'Removed. Go on.',
    no_line_to_delete: 'This question has no lines yet.',
    confirm_finish: 'Finish the exam?',
    finished: 'Exam finished. Your answers are saved.',
    time_up: 'Time is up. Your answers are saved.',
    time_left: '{n} minutes left.',
    time_left_extra: '{n} minutes left, including extra time.',
    time_left_one: 'One minute left.',
    time_left_one_extra: 'One minute left, including extra time.',
    time_left_sec: '{n} seconds left.',
    time_not_started: 'The timer has not started. The exam will have {n} minutes.',
    help: 'Say Kalam before a command. The commands are: read answer. Delete last line. Next question. Previous question. Question three. Repeat question. How much time left. Where am I. Say again. Skip. Slower. Faster. Hindi mein. Finish exam.',
    where: 'You are on question {n} of {total}.',
    count_none: 'Nothing is written for this question yet.',
    count_one: 'This question has one line written.',
    count_many: 'This question has {count} lines written.',
    read_answer: 'Answer to question {n}: {lines}',
    read_empty: 'Nothing is written for question {n} yet.',
    last_question: 'This is the last question. To finish, say: Kalam, finish exam.',
    first_question: 'This is the first question.',
    no_such_question: 'There is no question {n}. There are {total} questions.',
    skipped: 'Skipped. The recording is saved. Go on.',
    skip_text: '[unclear at {time}, check recording]',
    nothing_pending: 'There is no line waiting.',
    slower: 'Okay, I will speak slower.',
    faster: 'Okay, I will speak faster.',
    rate_limit: 'That is the limit.',
    lang_hi: 'Okay, I will listen in Hindi now.',
    lang_en: 'Okay, I will listen in English now.',
    repeat: '{text}',

    paused: 'The exam is paused. The invigilator is coming.',
    resumed: 'Listening again.',
    resume_at: 'You are on question {n}.',
    net_paused: 'The connection stopped. Your answers are safe.',
    mic_missing: 'The mic is not working. Please call the invigilator.',
    noisy_room: 'The room is noisy. Please speak close to the mic.',

    think_paused: 'Paused. Take your time.',
    think_resumed: 'Listening.',
    send_reminder: 'Hold Space to send.',
    review_lines: 'Question {n}, so far you wrote: {lines}',
    review_empty: 'Nothing written for this question yet.',
    review_progress: 'Answered {done} of {total} questions.',
    review_progress_one: 'Answered 1 of {total} questions.',
    review_progress_none: 'Answered 0 of {total} questions.',
    review_go_on: 'Tap Space to go on.',
    auto_sending: 'Sending it.',

    shayad: 'maybe',
  }),
});

// t('readback', 'hi', {text}) -> the line with {placeholders} filled.
// Falls back to Hindi, then to the key itself, so a typo never throws mid-exam.
export function t(key, lang = 'hi', vars = {}) {
  const table = LINES[lang] || LINES.hi;
  const line = table[key] ?? LINES.hi[key];
  if (line == null) return String(key);
  return line.replace(/\{(\w+)\}/g, (_, k) => (vars && vars[k] != null ? String(vars[k]) : ''));
}

// [mm:ss] for the answer sheet and the skip placeholder.
export function fmtTime(sec) {
  const s = Math.max(0, Math.floor(Number(sec) || 0));
  return String(Math.floor(s / 60)).padStart(2, '0') + ':' + String(s % 60).padStart(2, '0');
}

// ---------------------------------------------------------------------------
// Text normalising (for matching only; never applied to saved answers)
// ---------------------------------------------------------------------------

// Lower-case, strip accents, drop the Devanagari nukta (क़ -> क, ज़ -> ज,
// ढ़ -> ढ), fold chandrabindu into anusvara (हाँ -> हां) and turn Devanagari
// digits into ASCII, so both spellings Whisper produces compare equal.
export function normalize(s) {
  return String(s ?? '')
    .normalize('NFD')
    .replace(/[​-‍﻿]/g, '') // zero-width joiners
    .replace(/़/g, '') // nukta
    .replace(/ँ/g, 'ं') // chandrabindu -> anusvara
    .replace(/[̀-ͯ]/g, '') // Latin accents (ā -> a)
    .replace(/[०-९]/g, (d) => String(d.charCodeAt(0) - 0x0966)) // ३ -> 3
    .toLowerCase();
}

// Words of a transcript: split on spaces, punctuation (incl. danda ।) and
// symbols; apostrophes vanish (it's -> its); "sawal3" -> "sawal", "3".
export function tokens(s) {
  return normalize(s)
    .replace(/['’‘`´]/g, '')
    .replace(/(\d+)/g, ' $1 ')
    .split(/[\s\p{P}\p{S}]+/u)
    .filter(Boolean);
}

// Levenshtein distance over Unicode code points.
export function editDistance(a, b) {
  const s = Array.from(String(a));
  const u = Array.from(String(b));
  if (!s.length) return u.length;
  if (!u.length) return s.length;
  let prev = Array.from({ length: u.length + 1 }, (_, j) => j);
  for (let i = 1; i <= s.length; i++) {
    const cur = [i];
    for (let j = 1; j <= u.length; j++) {
      cur[j] = Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (s[i - 1] === u[j - 1] ? 0 : 1));
    }
    prev = cur;
  }
  return prev[u.length];
}

const setOf = (words) => new Set(words.map(normalize));

// ---------------------------------------------------------------------------
// Replies to "Sahi hai?" (and to "Hata doon?", "Exam khatam karein?", ...)
// Exact word match only, never fuzzy. A reject word always wins.
// ---------------------------------------------------------------------------
const ACCEPT = setOf([
  'sahi', 'sahee', 'sahii', 'sahih', 'saheeh', 'sahihai', 'sahihe', 'सही', 'सहि', 'सहीहै',
  // No bare "ha" / "हा": laughter ("ha ha", "हा हा") must never save a line.
  'haan', 'haa', 'han', 'haanji', 'hanji', 'हाँ', 'हां', 'हान', 'हांजी',
  'yes', 'yeah', 'yep', 'yup', 'ya', 'यस', 'yess',
  'right', 'correct', 'राइट', 'करेक्ट',
  'ok', 'okay', 'okey', 'ओके', 'ओकै',
  'theek', 'thik', 'theekh', 'teek', 'thek', 'ठीक',
  'bilkul', 'बिलकुल', 'बिल्कुल',
  'likho', 'likh', 'likhdo', 'लिखो', 'लिख', 'लिखदो',
]);
const REJECT = setOf([
  'galat', 'ghalat', 'galath', 'gallat', 'glat', 'galt', 'galet', 'गलत', 'ग़लत', 'गल्त',
  'nahi', 'nahin', 'nahee', 'nahii', 'naheen', 'nai', 'nhi', 'nehi', 'नहीं', 'नही', 'नहि', 'नहिं',
  'no', 'nope', 'nah', 'not', 'नो',
  'wrong', 'रॉन्ग', 'रोंग', 'राँग',
  'cancel', 'कैंसल', 'mat', 'मत',
]);
// Neutral words that may surround a reply ("haan ji sahi hai na").
const FILLER = setOf([
  'hai', 'he', 'hain', 'hay', 'hei', 'h', 'है', 'हैं', 'हे',
  'ji', 'जी', 'yeh', 'ye', 'ya', 'यह', 'ये', 'to', 'तो', 'na', 'ना',
  'ekdum', 'एकदम', 'bhai', 'madam', 'mam', 'maam', 'sir', 'मैडम', 'सर',
  'please', 'its', 'it', 'is', 'thats', 'that', 'this', 'was',
  'ho', 'हो', 'gaya', 'गया', 'do', 'दो', 'kar', 'karo', 'कर', 'करो', 'acha', 'achha', 'accha', 'अच्छा',
  'hmm', 'hm', 'um', 'umm', 'uh', 'हम्म',
]);

// 'yes' | 'no' | 'unclear' | 'long'
export function parseReply(text) {
  const words = tokens(text);
  if (!words.length) return 'unclear';
  const no = words.some((w) => REJECT.has(w));
  const yes = words.some((w) => ACCEPT.has(w));
  const verdict = no ? 'no' : yes ? 'yes' : 'unclear';
  if (words.length <= 3) return verdict;
  // "haan ji sahi hai" or "nahi yeh galat hai": longer, but every word is
  // reply vocabulary, so it is still a reply and not a new sentence.
  if (words.length <= 6 && words.every((w) => ACCEPT.has(w) || REJECT.has(w) || FILLER.has(w))) return verdict;
  return 'long';
}

// ---------------------------------------------------------------------------
// Kalam commands. Only the first word can wake (edit distance 1 to a wake
// form). Fillers like "okay" / "हम्म" in front of the wake word are skipped.
// ---------------------------------------------------------------------------
const WAKE = setOf(['kalam', 'qalam', 'calm', 'column', 'kalm', 'callum', 'कलम', 'क़लम']);
const LEAD_FILLERS = setOf(['um', 'umm', 'uh', 'hmm', 'hm', 'ok', 'okay', 'oh', 'acha', 'achha', 'accha', 'अच्छा', 'हम्म', 'ओके', 'उम']);
const MAX_COMMAND_WORDS = 6; // longer than this after "Kalam" = she is dictating

// ---------------------------------------------------------------------------
// Sound skeleton: the consonants of a word as sound classes, vowels dropped, in
// either script. Whisper spells the same sound many ways (कलम, कोलम, खलम, Callum,
// Kellem, Colum all -> "KLM"; सवाल, सबाल, sawaal -> "SBL"). Used ONLY for the wake
// word and command keywords, never for her answer words.
// ---------------------------------------------------------------------------
const DEV_SOUND = {
  'क': 'K', 'ख': 'K', 'ग': 'G', 'घ': 'G', 'च': 'C', 'छ': 'C', 'ज': 'J', 'झ': 'J', 'ट': 'T', 'ठ': 'T',
  'ड': 'D', 'ढ': 'D', 'ण': 'N', 'त': 'T', 'थ': 'T', 'द': 'D', 'ध': 'D', 'न': 'N', 'प': 'P', 'फ': 'P',
  'ब': 'B', 'भ': 'B', 'म': 'M', 'र': 'R', 'ल': 'L', 'ळ': 'L', 'व': 'B', 'श': 'S', 'ष': 'S', 'स': 'S',
};
const LAT_DIGRAPH = [['ch', 'C'], ['sh', 'S'], ['th', 'T'], ['dh', 'D'], ['kh', 'K'], ['gh', 'G'], ['ph', 'P'],
  ['bh', 'B'], ['ck', 'K'], ['qu', 'K'], ['x', 'KS']];
const LAT_SOUND = { k: 'K', c: 'K', q: 'K', g: 'G', j: 'J', z: 'J', t: 'T', d: 'D', n: 'N', p: 'P', f: 'P',
  b: 'B', v: 'B', w: 'B', m: 'M', r: 'R', l: 'L', s: 'S' };   // vowels, h and y carry no class

// keepNasal: the anusvara (ं) counts as N. Keywords are indexed WITH it (बंद = B-N-D, so
// "बड़द" B-D can never become "band"); a heard word is tried with and without it
// (Whisper adds a stray ं: "अगलां" -> G-L = agla).
export function soundSkeleton(word, keepNasal = false) {
  let w = normalize(word);
  let out = '';
  if (/[ऀ-ॿ]/.test(w)) {
    for (const ch of w) {
      if (DEV_SOUND[ch]) out += DEV_SOUND[ch];
      else if (keepNasal && ch === 'ं') out += 'N';
    }
  } else {
    for (const [d, c] of LAT_DIGRAPH) w = w.split(d).join(c);
    for (const ch of w) out += /[A-Z]/.test(ch) ? ch : (LAT_SOUND[ch] || '');
  }
  return out.replace(/(.)\1+/g, '$1'); // "maddad" -> MD, "sawwal" -> SBL
}

// Sounds like "Kalam": K-L-M (column: K-L-M-N), or one class off but still starting with K.
// "Kamal" (K-M-L) and "kal" (K-L) do not wake.
export function soundsLikeKalam(word) {
  const s = soundSkeleton(tokens(word)[0] ?? '');
  if (s === 'KLM' || s === 'KLMN') return true;
  // must keep the M ("close" K-L-S is not Kalam) and not be "Kamal" (K-M-L)
  return s.length >= 3 && s.length <= 4 && s[0] === 'K' && s.includes('M') && s !== 'KML'
    && editDistance(s, 'KLM') <= 1;
}

export function isWakeWord(word) {
  const w = tokens(word)[0] ?? ''; // "Kalam," -> "kalam"
  if (WAKE.has(w)) return true;
  const n = Array.from(w).length;
  if (n < 3) return false; // keeps "kal" / "कल" (yesterday, tomorrow) from waking
  if (n >= 4) {
    for (const k of WAKE) {
      if (Math.abs(Array.from(k).length - n) <= 1 && editDistance(w, k) <= 1) return true;
    }
  }
  return soundsLikeKalam(w);
}

// Word lists per idea, both scripts, incl. English words Whisper writes in
// Devanagari ("लास्ट लाइन", "नेक्स्ट").
const CONCEPT_WORDS = {
  HELP: ['madad', 'maddad', 'madat', 'मदद', 'help', 'हेल्प', 'sahayata', 'सहायता'],
  AGAIN: ['phir', 'fir', 'pher', 'phirse', 'firse', 'फिर', 'फ़िर', 'फिरसे', 'dobara', 'dubara', 'dobaara',
    'doobara', 'दोबारा', 'दुबारा', 'repeat', 'रिपीट', 'again', 'अगेन', 'dohrao', 'दोहराओ', 'दोहराइए'],
  WHERE: ['kahan', 'kahaan', 'kaha', 'kahaa', 'kidhar', 'कहाँ', 'कहां', 'कहा', 'किधर', 'where', 'वेयर'],
  READ: ['padh', 'padho', 'padhke', 'padhkar', 'padhiye', 'parh', 'parho', 'parhke', 'pad', 'pado', 'padke',
    'पढ़', 'पढ़ो', 'पढ़के', 'पढ़कर', 'पढ़िए', 'sunao', 'sunaao', 'sunado', 'sunaiye', 'suna', 'सुनाओ',
    'सुना', 'सुनाइए', 'सुनादो', 'read', 'रीड'],
  DELETE: ['hatao', 'hataao', 'hatado', 'hata', 'hatau', 'हटाओ', 'हटा', 'हटादो', 'हटाइए', 'mitao', 'mita',
    'मिटाओ', 'मिटा', 'delete', 'डिलीट', 'remove', 'रिमूव', 'erase', 'cut', 'कट', 'kaato', 'काटो'],
  NEXT: ['agla', 'aglaa', 'agle', 'agli', 'अगला', 'अगले', 'अगली', 'next', 'नेक्स्ट', 'aage', 'aagey', 'आगे'],
  PREV: ['pichhla', 'pichla', 'pichhle', 'pichle', 'pichhli', 'pichli', 'pichhala', 'पिछला', 'पिछले', 'पिछली',
    'previous', 'प्रीवियस', 'peeche', 'piche', 'पीछे'],
  QUESTION: ['sawaal', 'sawal', 'saval', 'savaal', 'swaal', 'swal', 'सवाल', 'question', 'questions',
    'क्वेश्चन', 'क्वेशन', 'क्वेस्चन', 'prashn', 'prashna', 'प्रश्न'],
  TIME: ['time', 'taim', 'टाइम', 'टाईम', 'samay', 'समय', 'waqt', 'vakt', 'वक़्त', 'वक्त', 'kitna', 'kitne',
    'kitni', 'कितना', 'कितने', 'कितनी', 'bacha', 'bache', 'bachi', 'bachaa', 'बचा', 'बचे', 'बची', 'baki',
    'baaki', 'बाकी', 'बाक़ी', 'left', 'remaining'],
  END: ['khatam', 'khatm', 'khattam', 'khatum', 'khtam', 'ख़त्म', 'खत्म', 'खतम', 'समाप्त', 'samapt',
    'finish', 'फिनिश', 'end', 'एंड', 'submit', 'सबमिट', 'band', 'बंद', 'over', 'ओवर'],
  EXAM: ['exam', 'exams', 'एग्ज़ाम', 'एग्जाम', 'इग्जाम', 'एक्जाम', 'pariksha', 'pareeksha', 'परीक्षा',
    'paper', 'पेपर', 'test', 'टेस्ट'],
  SKIP: ['chhod', 'chhodo', 'chod', 'chodo', 'chhoddo', 'छोड़', 'छोड़ो', 'छोड़दो', 'skip', 'स्किप'],
  SLOW: ['dheere', 'dhire', 'dheeme', 'dhime', 'dhere', 'धीरे', 'धीमे', 'धीमा', 'slow', 'slower', 'स्लो'],
  FAST: ['tez', 'tej', 'तेज़', 'तेज', 'fast', 'faster', 'फास्ट', 'jaldi', 'जल्दी', 'quick'],
  ENGLISH: ['english', 'inglish', 'angrezi', 'angreji', 'इंग्लिश', 'अंग्रेज़ी', 'अंग्रेजी'],
  HINDI: ['hindi', 'हिंदी', 'हिन्दी'],
};
const CONCEPTS = new Map(); // normalized word -> Set of ideas
for (const [idea, list] of Object.entries(CONCEPT_WORDS)) {
  for (const w of list) {
    const k = normalize(w);
    if (!CONCEPTS.has(k)) CONCEPTS.set(k, new Set());
    CONCEPTS.get(k).add(idea);
  }
}
// Long Latin spellings get a one-letter slack ("sawwal", "khatamm").
const FUZZY = [...CONCEPTS.entries()].filter(([k]) => /^[a-z]{5,}$/.test(k));
const NONE = new Set();

// Sound skeleton -> ideas, for keywords Whisper misspells ("अगलां", "सबाल", "लेक्स्ट").
// Skeletons shared by common non-command words are left out so they never fire.
// Only skeletons of 3+ sound classes match by sound (two-class ones collide with ordinary
// words: "rises" ~ erase), plus a short list of two-class keywords Whisper keeps mangling.
const SKEL_SHORT_OK = new Set(['GL']);   // agla / अगला / अगले
const SKEL_CONCEPTS = new Map();
for (const [k, ideas] of CONCEPTS) {
  const s = soundSkeleton(k, true);
  if (s.length < 3 && !SKEL_SHORT_OK.has(s)) continue;
  if (!SKEL_CONCEPTS.has(s)) SKEL_CONCEPTS.set(s, new Set());
  for (const i of ideas) SKEL_CONCEPTS.get(s).add(i);
}

function conceptsByExact(word) {
  const hit = CONCEPTS.get(word);
  if (hit) return hit;
  if (/^[a-z]{5,}$/.test(word) && !FILLER.has(word)) {
    for (const [k, ideas] of FUZZY) {
      if (Math.abs(k.length - word.length) <= 1 && editDistance(k, word) <= 1) return ideas;
    }
  }
  return NONE;
}

function conceptsBySound(word) {
  if (FILLER.has(word)) return NONE;
  for (const s of new Set([soundSkeleton(word, true), soundSkeleton(word, false)])) {
    if (s.length < 3 && !SKEL_SHORT_OK.has(s)) continue;
    const hit = SKEL_CONCEPTS.get(s);
    if (hit) return hit;
    if (s.length >= 4) {                     // one class off, long skeletons only ("लेक्स्ट" ~ next)
      for (const [k, ideas] of SKEL_CONCEPTS) {
        // never reach "finish" by a near miss: ending the exam needs a clear word
        if (k.length >= 4 && editDistance(k, s) <= 1 && !ideas.has('END')) return ideas;
      }
    }
  }
  return NONE;
}

function conceptsOf(word) {
  const exact = conceptsByExact(word);
  if (exact !== NONE) return exact;
  const bySound = conceptsBySound(word);
  if (bySound !== NONE) return bySound;
  // Two command words run together by Whisper ("लेक्स्टसबाल" = next + sawaal).
  const ch = Array.from(word);
  if (ch.length >= 6) {
    for (let i = 2; i <= ch.length - 2; i++) {
      const a = ch.slice(0, i).join(''), b = ch.slice(i).join('');
      const ia = conceptsByExact(a) !== NONE ? conceptsByExact(a) : conceptsBySound(a);
      const ib = conceptsByExact(b) !== NONE ? conceptsByExact(b) : conceptsBySound(b);
      if (ia !== NONE && ib !== NONE) return new Set([...ia, ...ib]);
    }
  }
  return NONE;
}

// Numbers for "sawaal 3": digits, Hindi and English words, ordinals.
const NUMBER_WORDS = new Map();
[
  [1, 'ek एक one वन pehla pahla पहला first'],
  [2, 'do दो two टू doosra dusra dusara दूसरा second'],
  [3, 'teen tin तीन three थ्री teesra tisra तीसरा third'],
  [4, 'char chaar चार four फोर chautha चौथा fourth'],
  [5, 'paanch panch पांच पाँच five फाइव paanchva panchva पांचवा पांचवां fifth'],
  [6, 'chhe chhah chah che cheh छह छः छे six सिक्स chhatha छठा sixth'],
  [7, 'saat sat सात seven सेवन saatva सातवां seventh'],
  [8, 'aath ath आठ eight एट aathva आठवां eighth'],
  [9, 'nau नौ nine नाइन nauva नौवां ninth'],
  [10, 'das दस ten टेन dasva दसवां tenth'],
  [11, 'gyarah ग्यारह eleven'], [12, 'barah बारह twelve'], [13, 'terah तेरह thirteen'],
  [14, 'chaudah चौदह fourteen'], [15, 'pandrah पंद्रह fifteen'], [16, 'solah सोलह sixteen'],
  [17, 'satrah सत्रह seventeen'], [18, 'atharah अठारह eighteen'], [19, 'unnis उन्नीस nineteen'],
  [20, 'bees बीस twenty'],
].forEach(([n, words]) => words.split(' ').forEach((w) => NUMBER_WORDS.set(normalize(w), n)));
const NUMBER_LABEL = setOf(['number', 'nambar', 'numbar', 'no', 'नंबर', 'नम्बर']);

function numberOf(word) {
  if (/^\d+$/.test(word)) return parseInt(word, 10);
  return NUMBER_WORDS.has(word) ? NUMBER_WORDS.get(word) : null;
}

// A number only counts as a question number next to "sawaal"/"number"
// ("sawaal teen", "teesra sawaal", "question number 3") or on its own, so
// "sawaal padh do" is not "question 2".
function questionNumber(words, ideas) {
  for (let i = 0; i < words.length; i++) {
    const n = numberOf(words[i]);
    if (n == null) continue;
    if (words.length === 1) return n;
    const label = (j) => j >= 0 && j < words.length && (ideas[j].has('QUESTION') || NUMBER_LABEL.has(words[j]));
    if (label(i - 1) || label(i + 1)) return n;
  }
  return null;
}

// Whisper sometimes splits दोबारा into "दो बारा".
function joinSplitWords(words) {
  const out = [];
  for (let i = 0; i < words.length; i++) {
    const next = words[i + 1];
    if ((words[i] === 'do' || words[i] === 'दो') && (next === 'bara' || next === 'baara' || next === 'बारा')) {
      out.push(words[i] === 'do' ? 'dobara' : 'दोबारा');
      i++;
    } else out.push(words[i]);
  }
  return out;
}

// One-key turn commands (docs/ONE_KEY_SPEC.md): "Kalam, ruko" = pause to think,
// "Kalam, likho" = send the sentence, "Kalam, suno" = listen again after a pause.
// Strict on purpose: every word after Kalam must be the turn word or a small
// filler, so "Kalam, likho mat" (do not write) is never "send".
const TURN_WORDS = {
  think_pause: ['ruko', 'rukho', 'ruk', 'rukiye', 'rukie', 'रुको', 'रूको', 'रुक', 'रुकिए', 'रुकिये',
    'wait', 'pause', 'वेट', 'पॉज़', 'पॉज'],
  send: ['likho', 'likh', 'likhdo', 'likhiye', 'likhie', 'लिखो', 'लिख', 'लिखदो', 'लिखिए', 'लिखिये',
    'bhejo', 'bhej', 'bhejdo', 'भेजो', 'भेज', 'भेजदो', 'send', 'सेंड', 'write'],
  think_resume: ['suno', 'chalo', 'shuru', 'resume', 'continue', 'सुनो', 'चलो', 'शुरू', 'रिज़्यूम', 'रिज्यूम'],
};
const TURN_OF = new Map();
for (const [cmd, list] of Object.entries(TURN_WORDS)) for (const w of list) TURN_OF.set(normalize(w), cmd);
const TURN_FILLER = setOf([
  'do', 'दो', 'jao', 'जाओ', 'ab', 'अब', 'please', 'plz', 'ji', 'जी', 'na', 'ना', 'zara', 'jara', 'ज़रा', 'जरा',
  'thoda', 'थोड़ा', 'ek', 'एक', 'minute', 'मिनट', 'second', 'सेकंड', 'now', 'karo', 'करो', 'kar', 'कर',
  'dijiye', 'दीजिए', 'दीजिये', 'lo', 'लो', 'it', 'hai', 'है', 'to', 'तो', 'yeh', 'ye', 'यह', 'ये',
]);
/** The turn commands parseCommand() can return (they only steer a key-mode answer turn). */
export const TURN_COMMANDS = Object.freeze(Object.keys(TURN_WORDS));

function turnCommandOf(rest) {
  if (!rest.length || rest.length > 4) return null;
  let found = null;
  for (const w of rest) {
    const k = TURN_OF.get(w);
    if (k) {
      if (found && found !== k) return null; // "ruko likho": not one clear command
      found = k;
    } else if (!TURN_FILLER.has(w)) return null;
  }
  return found;
}

// -> null (not a command: it is answer text)
//  | {cmd, arg} with cmd one of: help, repeat, where, read, delete (arg 'last'),
//    next, prev, goto (arg n), repeat_question, time, finish, skip, slower,
//    faster, lang (arg 'hi'|'en'), unknown (arg = the words after the wake word),
//    think_pause / send / think_resume (one-key turn commands; arg = the words after the wake word)
export function parseCommand(text) {
  let words = tokens(text);
  if (words.length > 1 && LEAD_FILLERS.has(words[0]) && isWakeWord(words[1])) words = words.slice(1);
  if (!words.length || !isWakeWord(words[0])) return null;

  const rest = joinSplitWords(words.slice(1));
  const arg = rest.join(' ');
  const turn = turnCommandOf(rest);
  if (turn) return { cmd: turn, arg };
  if (rest.length > MAX_COMMAND_WORDS) return { cmd: 'unknown', arg };

  const ideas = rest.map(conceptsOf);
  const has = (idea) => ideas.some((s) => s.has(idea));
  const n = questionNumber(rest, ideas);
  const cmd = (name, a = null) => ({ cmd: name, arg: a });

  // Order matters: the most specific / most consequential idea wins.
  if (has('END') && (has('EXAM') || !has('TIME'))) return cmd('finish');
  if (has('DELETE')) return cmd('delete', 'last');
  if (has('SKIP')) return cmd('skip');
  if (n != null) return cmd('goto', n);
  if (has('QUESTION') && has('AGAIN')) return cmd('repeat_question');
  if (has('NEXT')) return cmd('next');
  if (has('PREV')) return cmd('prev');
  if (has('READ')) return cmd(has('QUESTION') ? 'repeat_question' : 'read');
  if (has('AGAIN')) return cmd('repeat');
  if (has('WHERE')) return cmd('where');
  if (has('TIME')) return cmd('time');
  if (has('HELP')) return cmd('help');
  if (has('SLOW')) return cmd('slower');
  if (has('FAST')) return cmd('faster');
  if (has('ENGLISH')) return cmd('lang', 'en');
  if (has('HINDI')) return cmd('lang', 'hi');
  if (has('QUESTION')) return cmd('repeat_question');
  return cmd('unknown', arg);
}

// ---------------------------------------------------------------------------
// "Shayad" marks. words = [{w, p, start, end}] from faster-whisper.
// ---------------------------------------------------------------------------

// Indices of words with probability below threshold, plus the read-back text
// with the marker spoken once before each run of unsure words.
export function markUnsure(text, words, threshold = 0.6, marker = LINES.hi.shayad) {
  const unsureIdx = [];
  (Array.isArray(words) ? words : []).forEach((w, i) => {
    if (w && typeof w.p === 'number' && w.p < threshold) unsureIdx.push(i);
  });
  return { spoken: spokenWithMarks(text, words, unsureIdx, marker), unsureIdx };
}

// Read-back text for given unsure indices (also used for saved lines).
// With no word list the indices refer to the space-separated words of text.
export function spokenWithMarks(text, words, unsureIdx, marker = LINES.hi.shayad) {
  const unsure = new Set(unsureIdx || []);
  const plain = String(text ?? '').trim();
  if (!unsure.size) return plain;
  const parts = Array.isArray(words) && words.length
    ? words.map((w) => String(w?.w ?? w?.word ?? '').trim())
    : plain.split(/\s+/);
  const out = [];
  parts.forEach((w, i) => {
    if (!w) return;
    if (unsure.has(i) && !unsure.has(i - 1)) out.push(marker);
    out.push(w);
  });
  return out.join(' ');
}
