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

    // The paper, said once before practice so she knows it is the right one
    paper_intro: 'आज का प्रश्नपत्र: {title}। {n} सवाल{marks}। समय {minutes} मिनट{extra}।',
    paper_intro_marks: ', कुल {total} अंक',
    paper_intro_extra: ', और {extra} मिनट अतिरिक्त',

    // Student mode: she opens her paper by saying the 6-digit exam code, one digit per press
    join_intro: 'नमस्ते, मैं कलम हूँ। अपना छह अंकों का परीक्षा कोड बोलिए। बीप के बाद पूरा कोड एक साथ बोलिए। चाहें तो कीबोर्ड पर अंक दबा सकते हैं।',
    join_whole_failed: 'पूरा कोड समझ नहीं आया। अब एक-एक अंक बोलिए। बीप के बाद पहला अंक बोलिए।',
    join_some: '{digits}। बाकी अंक एक-एक करके बोलिए। अगला अंक।',
    join_silence_whole: 'कुछ सुनाई नहीं दिया। बीप के बाद पूरा कोड बोलिए।',
    join_next: 'अगला अंक।',
    join_digit: '{digit}।',
    join_unclear: 'समझ नहीं आया। बीप के बाद फिर से एक अंक बोलिए।',
    join_unclear_again: 'फिर समझ नहीं आया। यह अंक अंग्रेज़ी में बोलकर देखिए, जैसे फ़ोर, या कीबोर्ड पर अंक दबाइए।',
    join_silence: 'कुछ सुनाई नहीं दिया। बीप के बाद एक अंक बोलिए।',
    join_removed: 'आख़िरी अंक हटा दिया। अब तक: {digits}।',
    join_nothing_to_remove: 'अभी कोई अंक नहीं है। पहला अंक बोलिए।',
    join_checking: 'कोड {digits}। देख रहा हूँ।',
    join_found: 'कोड सही है।',
    join_wrong: 'यह कोड किसी प्रश्नपत्र का नहीं है। आपने बोला: {digits}। फिर से पहला अंक बोलिए।',
    join_offline: 'प्रश्नपत्र नहीं मिल रहे। शिक्षक को बुलाइए।',
    join_mic: 'माइक काम नहीं कर रहा। शिक्षक को बुलाइए।',
    join_start_failed: 'एग्ज़ाम शुरू नहीं हो पाया। शिक्षक को बुलाइए।',
    join_fix: 'लगभग सही। आपने बोला: {digits}। अंक नंबर {n} फिर से बोलिए।',
    join_try_english: 'यह अंक बार-बार गलत सुनाई दे रहा है। इसे अंग्रेज़ी में बोलकर देखिए, जैसे फ़ोर या एट, या कीबोर्ड पर दबाइए।',
    join_wait: 'थोड़ा रुकिए, सुनने वाला सिस्टम तैयार हो रहा है।',

    // Practice round (timer stopped)
    practice_intro: 'पहले थोड़ा अभ्यास करते हैं। टाइमर अभी बंद है। हर बीप के बाद बोलिए। अपना नाम बोलिए।{send}',
    practice_send: ' फिर भेजने के लिए स्पेस दबाकर रखिए।', // key mode: "Phir bhejne ke liye Space dabaa kar rakhiye."
    practice_readback: 'मैंने लिखा: {text}। सही है तो बोलिए, सही है। नहीं तो बोलिए, गलत।',
    practice_say_name: 'बीप के बाद अपना नाम बोलिए।{send}',
    practice_name_retry: 'ठीक है। दोबारा अपना नाम बोलिए।{send}',
    practice_good: 'बहुत बढ़िया।',
    practice_try_command: 'अब एक कमांड आज़माइए। कंट्रोल बटन दबाकर रखिए, बोलिए मदद, फिर छोड़िए। या बोलिए: कलम, मदद।{send}', // "Kalam, madad"
    practice_say_command: 'बीप के बाद बोलिए: कलम, मदद।{send}',
    practice_command_retry: 'पहले कलम बोलिए, फिर मदद। जैसे: कलम, मदद।{send}',
    practice_cmd_good: 'बहुत बढ़िया, कमांड चल गया।',
    practice_only_name: 'यह अभ्यास है। अभी अपना नाम बोलिए।{send}',
    practice_skip: 'कोई बात नहीं।',

    // Exam start and questions
    // "Beep ke baad boliye. Commands se pehle Kalam boliye."
    exam_start: 'अभ्यास पूरा। अब एग्ज़ाम शुरू। टाइमर चालू है। बीप के बाद जवाब बोलिए। जवाब पूरा हो जाए तो बोलिए: कलम, अगला सवाल।',
    exam_start_direct: 'एग्ज़ाम शुरू। टाइमर चालू है। बीप के बाद जवाब बोलिए। जवाब पूरा हो जाए तो बोलिए: कलम, अगला सवाल।',
    exam_resumed: 'एग्ज़ाम फिर से शुरू। अब तक के जवाब सुरक्षित हैं। इस सवाल में {n} लाइनें लिखी हैं। {minutes} मिनट बचे हैं।',
    saved_hint: 'लिख लिया। और बोलना है तो बोलिए। अगले सवाल के लिए बोलिए: कलम, अगला सवाल।',
    saved_hint_last: 'लिख लिया। और बोलना है तो बोलिए। एग्ज़ाम ख़त्म करने के लिए बोलिए: कलम, एग्ज़ाम ख़त्म।',
    nav_send_first: 'पहले जो बोला है उसे भेजिए: स्पेस दबाकर रखिए। फिर तीर वाला बटन दबाइए।',
    // Ctrl held = a command (2 Dec): said apart from her sentence, never written.
    cmd_send_first: 'पहले जो बोला है उसे भेजिए: स्पेस दबाकर रखिए। फिर कमांड दीजिए।',
    cmd_key_unheard: 'कमांड सुनाई नहीं दी। कंट्रोल बटन दबाकर रखिए, कमांड बोलिए, फिर छोड़िए।',
    cmd_key_unknown: 'मैंने सुना: {text}। यह कोई कमांड नहीं है, कुछ नहीं लिखा। सारे कमांड: कलम, मदद।',
    volume_up: 'आवाज़ तेज़।',
    volume_down: 'आवाज़ धीमी।',
    volume_max: 'आवाज़ सबसे तेज़ है।',
    volume_min: 'आवाज़ सबसे धीमी है।',
    question: 'सवाल {n}, {total} में से: {q}', // "Sawaal 1, teen mein se: <question>."
    question_marks: 'सवाल {n}, {total} में से, {marks} अंक: {q}', // marks set by the teacher (teacher.html)

    // Read-back loop
    readback: 'मैंने लिखा: {text}। सही है?', // "Maine likha: ... Sahi hai?"
    rejected: 'हटा दिया। दोबारा बोलिए।', // "Hata diya. Dobara boliye."
    ask_reply: 'सही है या गलत?', // "Sahi hai ya galat?"
    ask_reply_key: 'सही है या गलत? सही हो तो स्पेस दबाकर रखिए।', // key mode: a hold is "sahi hai" (noisy rooms)
    gave_up: 'यह लाइन नहीं लिखी। दोबारा बोलिए।', // "Yeh line nahi likhi. Dobara boliye."
    confirm_first: 'पहले बताइए, पिछली लाइन सही है या गलत?', // "Pehle batayein, pichhli line sahi hai ya galat?"
    confirm_action_first: 'पहले बताइए, सही है या गलत?',
    // "Dheere aur mic ke paas boliye. Ise shayad mark karke likh doon?"
    offer_unsure: 'धीरे और माइक के पास बोलिए। इसे शायद मार्क करके लिख दूँ?',
    // Everything after "Kalam" is a command, never her answer (the user's rule, 2 Dec): a command
    // Kalam does not know is said back, and nothing is written.
    unknown_command: 'मैंने सुना: कलम, {text}। यह कोई कमांड नहीं है, कुछ नहीं लिखा। आंसर "कलम" कहे बिना बोलिए। सारे कमांड: कलम, मदद।',
    nothing_changed: 'ठीक है, कुछ नहीं बदला।', // "Theek hai, kuch nahi badla."
    question_read: 'यह तो सवाल था। अब अपना उत्तर बोलिए।', // "Yeh to sawaal tha. Ab apna uttar boliye."

    // Commands
    confirm_delete: 'आख़िरी लाइन: {line}। हटा दूँ?', // "Aakhri line: {line}. Hata doon?"
    confirm_delete_n: 'लाइन {n}: {line}। हटा दूँ?', // "Line 2: {line}. Hata doon?"
    no_such_line: 'इस सवाल में लाइन {n} नहीं है। लाइनें सुनने के लिए बोलिए: कलम, पढ़ के सुनाओ।',
    did_you_mean: 'शोर में ठीक से नहीं सुना। क्या आपने कहा: {phrase}?', // "Shor mein theek se nahi suna. Kya aapne kaha: ...?"
    word_fixed: 'ठीक है, {from} की जगह {to}।', // "Theek hai, ... ki jagah ..."
    fix_unclear: 'कौन सा शब्द बदलना है, ठीक से नहीं सुना। ऐसे बोलिए: गलत शब्द, नहीं, सही शब्द। या बोलिए: सही है, या गलत।',
    // a second word fix that did not work for this line: her way out (core.js fixMissed; the line is never dropped for it)
    fix_stuck: 'यह शब्द मैं आवाज़ से ठीक नहीं कर पा रहा। लाइन ऐसे ही रखनी हो तो बोलिए सही है। पूरी लाइन दोबारा बोलनी हो तो बोलिए गलत।',
    // galat right after a word fix: only that change is taken back (core.js undoFix)
    fix_undone: 'ठीक है, {to} हटाया, फिर से {from} लिखा। पूरी लाइन दोबारा बोलनी हो तो फिर से बोलिए गलत।',
    para_next: 'नया पैराग्राफ। अगली लाइन नए पैराग्राफ से शुरू होगी।',
    para_mark: 'नया पैराग्राफ।',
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
    help: 'कमांड के लिए कंट्रोल बटन दबाकर रखिए, कमांड बोलिए, फिर छोड़िए। या कमांड से पहले कलम बोलिए। लाइन सुनते समय एक शब्द बदलना हो तो बोलिए, भाव नहीं भाप। कमांड हैं: पढ़ के सुनाओ। लास्ट लाइन हटाओ। लाइन दो हटाओ। नया पैराग्राफ। अगला सवाल। पिछला सवाल। सवाल तीन। सवाल दोबारा। कितना टाइम बचा। कहाँ हूँ। फिर से बोलो। छोड़ दो। धीरे बोलो। तेज़ बोलो। इंग्लिश में। एग्ज़ाम ख़त्म।',
    where: 'आप सवाल {n} पर हैं, {total} में से।',
    count_none: 'इस सवाल में अभी कुछ नहीं लिखा।',
    count_one: 'इस सवाल में एक लाइन लिखी है।',
    count_many: 'इस सवाल में {count} लाइन लिखी हैं।',
    read_answer: 'सवाल {n} का जवाब: {lines}',
    read_line: 'लाइन {i}: {text}',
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
    mic_back: 'माइक एक पल के लिए रुक गया था। जो अभी बोला, वह फिर से बोलिए।', // the audio device came back (audio.js)
    mic_back_short: 'माइक एक पल के लिए रुक गया था।',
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

    paper_intro: "Today's paper: {title}. {n} questions{marks}. Time: {minutes} minutes{extra}.",
    paper_intro_marks: ', {total} marks in all',
    paper_intro_extra: ', plus {extra} minutes extra',

    join_intro: 'Hello, I am Kalam. Please say your six-digit exam code. After the beep, say all six digits together. You can also type the digits on the keyboard.',
    join_whole_failed: 'I could not catch the whole code. Let us go one digit at a time. After the beep, say the first digit.',
    join_some: '{digits}. Say the rest one digit at a time. Next digit.',
    join_silence_whole: 'I heard nothing. After the beep, say the whole code.',
    join_next: 'Next digit.',
    join_digit: '{digit}.',
    join_unclear: 'I did not get that. After the beep, say one digit again.',
    join_unclear_again: 'Still not clear. Try saying it slowly, or type the digit on the keyboard.',
    join_silence: 'I heard nothing. After the beep, say one digit.',
    join_removed: 'Removed the last digit. So far: {digits}.',
    join_nothing_to_remove: 'There are no digits yet. Say the first digit.',
    join_checking: 'Code {digits}. Checking.',
    join_found: 'The code is right.',
    join_wrong: 'No question paper has this code. You said: {digits}. Say the first digit again.',
    join_offline: 'I cannot find the question papers. Please call the teacher.',
    join_mic: 'The microphone is not working. Please call the teacher.',
    join_start_failed: 'The exam could not start. Please call the teacher.',
    join_fix: 'Almost. You said: {digits}. Say digit number {n} again.',
    join_try_english: 'This digit keeps coming out wrong. Try saying it slowly and clearly, or type it on the keyboard.',
    join_wait: 'Please wait, the listening system is getting ready.',

    practice_intro: 'First, a short practice. The timer is off. Speak after each beep. Please say your name.{send}',
    practice_send: ' Then hold Space to send.',
    practice_readback: 'I wrote: {text}. If it is right, say yes. If not, say no.',
    practice_say_name: 'After the beep, say your name.{send}',
    practice_name_retry: 'Okay. Say your name again.{send}',
    practice_good: 'Very good.',
    practice_try_command: 'Now try a command. Hold Control, say help, then let go. Or say: Kalam, help.{send}',
    practice_say_command: 'After the beep, say: Kalam, help.{send}',
    practice_command_retry: 'Say Kalam first, then help. Like this: Kalam, help.{send}',
    practice_cmd_good: 'Very good, the command worked.',
    practice_only_name: 'This is practice. Please say your name now.{send}',
    practice_skip: 'No problem.',

    exam_start: 'Practice done. The exam starts now. The timer is running. Speak your answer after the beep. When the answer is complete, say: Kalam, next question.',
    exam_start_direct: 'The exam starts now. The timer is running. Speak your answer after the beep. When the answer is complete, say: Kalam, next question.',
    exam_resumed: 'The exam is back. Your answers so far are safe: {n} lines in this question. {minutes} minutes left.',
    saved_hint: 'Written. Say more if you want. For the next question, say: Kalam, next question.',
    saved_hint_last: 'Written. Say more if you want. To finish, say: Kalam, finish exam.',
    nav_send_first: 'First send what you said: hold Space. Then press the arrow key.',
    cmd_send_first: 'First send what you said: hold Space. Then give the command.',
    cmd_key_unheard: 'I did not hear a command. Hold Control, say the command, then let go.',
    cmd_key_unknown: 'I heard: {text}. That is not a command, nothing was written. All commands: Kalam, help.',
    volume_up: 'Louder.',
    volume_down: 'Softer.',
    volume_max: 'This is the loudest.',
    volume_min: 'This is the softest.',
    question: 'Question {n} of {total}: {q}',
    question_marks: 'Question {n} of {total}, {marks} {markWord}: {q}',

    readback: 'I wrote: {text}. Is it right?',
    rejected: 'Removed. Please say it again.',
    ask_reply: 'Is it right? Say yes or no.',
    ask_reply_key: 'Is it right? Say yes or no. If it is right, you can also hold Space.',
    gave_up: 'I did not write this line. Please say it again.',
    confirm_first: 'First tell me, is the last line right or wrong?',
    confirm_action_first: 'First tell me, yes or no?',
    offer_unsure: 'Speak slowly and close to the mic. Shall I write it marked as unsure?',
    unknown_command: 'I heard: Kalam, {text}. That is not a command, nothing was written. Say your answer without "Kalam". All commands: Kalam, help.',
    nothing_changed: 'Okay, nothing changed.',
    question_read: 'That was the question. Now say your answer.',

    confirm_delete: 'Last line: {line}. Shall I remove it?',
    confirm_delete_n: 'Line {n}: {line}. Shall I remove it?',
    no_such_line: 'There is no line {n} in this question. To hear the lines, say: Kalam, read answer.',
    did_you_mean: 'I could not hear that clearly in the noise. Did you say: {phrase}?',
    word_fixed: 'Okay, {to} instead of {from}.',
    fix_unclear: 'I did not catch which word to change. Say the wrong word, then nahi, then the right word. Or say: correct, or wrong.',
    fix_stuck: 'I cannot fix this word by voice. To keep the line as it is, say correct. To say the whole line again, say wrong.',
    fix_undone: 'Okay, I took out {to} and put back {from}. To say the whole line again, say wrong again.',
    para_next: 'New paragraph. Your next line starts it.',
    para_mark: 'New paragraph.',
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
    help: 'For a command, hold Control, say the command, then let go. Or say Kalam before a command. To change one word while a line is read back, say the wrong word, nahi, then the right word. The commands are: read answer. Delete last line. Delete line two. New paragraph. Next question. Previous question. Question three. Repeat question. How much time left. Where am I. Say again. Skip. Slower. Faster. Hindi mein. Finish exam.',
    where: 'You are on question {n} of {total}.',
    count_none: 'Nothing is written for this question yet.',
    count_one: 'This question has one line written.',
    count_many: 'This question has {count} lines written.',
    read_answer: 'Answer to question {n}: {lines}',
    read_line: 'Line {i}: {text}',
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
    mic_back: 'The microphone stopped for a moment. Please say that again.',
    mic_back_short: 'The microphone stopped for a moment.',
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

// ---------------------------------------------------------------------------
// Exam code digits (student mode): "चार", "char", "four", "4", "४" -> 4. Several in one go are
// fine ("चार आठ", "482"). Mishearings Whisper gives for single digits are listed too ("साथ" for
// सात, "फोर" for four). "गलत" / "मिटाओ" / "wrong" removes the last digit.
// ---------------------------------------------------------------------------
const DIGIT_WORDS = (() => {
  const m = new Map();
  const add = (d, ...ws) => ws.forEach((w) => m.set(normalize(w), d));
  // Each digit: the word, its spellings, then what the ear really wrote for it (measured on our
  // test voices, eval/code_digits.json). One short word alone is the hardest thing for Whisper.
  add(0, 'ज़ीरो', 'जीरो', 'ज़ेरो', 'शून्य', 'शुन्य', 'सुन्य', 'शून्या', 'सून्य', 'शुने', 'शूने', 'शुन', 'शून', 'शौनेर', 'शुन्ने', 'शुनेय', 'जीरो', 'ज़ीरो', 'zero', 'shunya', 'shunye', 'sunya', 'sifar', 'सिफ़र');
  add(1, 'एक', 'ek', 'one', 'वन', 'वान', 'वॉन', 'इक', 'ऐक', 'एत', 'एद', 'एथ', 'इत', 'ऐत', 'एक्क', 'ए', 'won');
  add(2, 'दो', 'डो', 'डॉ', 'डा', 'दोह', 'do', 'two', 'टू', 'टु', 'ट्यू', 'तू', 'too', 'to', 'doh');
  add(3, 'तीन', 'तिन', 'टीन', 'तीने', 'तीं', 'टिन', 'teen', 'tin', 'three', 'थ्री', 'थ्रि', 'फ्री', 'ट्री', 'tree', 'free');
  add(4, 'चार', 'चारो', 'char', 'chaar', 'chār', 'four', 'फोर', 'फ़ोर', 'फ़ॉर', 'for', 'फॉर', 'फोरे');
  add(5, 'पाँच', 'पांच', 'पाच', 'पंच', 'पंश', 'पंज', 'बच', 'बच्छ', 'panch', 'paanch', 'five', 'फाइव', 'फ़ाइव', 'फाईव', 'फाइभ', 'फ़ाइभ');
  add(6, 'छह', 'छः', 'छै', 'छे', 'छेह', 'छाह', 'छ', 'चै', 'चैट', 'चाय', 'छाया', 'चाहे', 'chhe', 'chhah', 'chah', 'che', 'six', 'सिक्स', 'सिक्स़', 'सिक्श');
  add(7, 'सात', 'साथ', 'सत', 'saat', 'sat', 'saath', 'seven', 'सेवन', 'सेवेन', 'सैवन', 'सेभन');
  add(8, 'आठ', 'आट', 'आंठ', 'आढ', 'आत', 'आथ', 'आद', 'आए', 'आई', 'आइ', 'aath', 'aat', 'aanth', 'eight', 'एट', 'ऐट', 'एइट', 'एईट', 'ate', 'a');
  add(9, 'नौ', 'नो', 'नव', 'नउ', 'नख', 'न्याय', 'न्यास', 'ना', 'nau', 'now', 'nine', 'नाइन', 'नाईन', 'नाईन', 'नायन', 'no');
  return m;
})();
const DIGIT_UNDO = new Set(['गलत', 'गलत है', 'galat', 'wrong', 'मिटाओ', 'मिटा', 'हटाओ', 'हटा', 'mitao', 'hatao', 'delete', 'back', 'undo'].map(normalize));

/** Digits in one spoken burst: {digits: [4, 8], undo: bool}. Unknown words are ignored. */
export function parseDigits(text) {
  const out = { digits: [], undo: false };
  for (const tok of tokens(text)) {
    if (/^\d+$/.test(tok)) { out.digits.push(...[...tok].map(Number)); continue; }
    if (DIGIT_WORDS.has(tok)) { out.digits.push(DIGIT_WORDS.get(tok)); continue; }
    if (DIGIT_UNDO.has(tok)) out.undo = true;
  }
  return out;
}

/** The digits one press gives. A short burst (under ~1.6 s of speech) is ONE digit: the first one
 *  heard, because a single word often comes back looped ("दो। दो। दो।") or with a stray second word.
 *  A long burst may really be several digits said together ("चार आठ दो"): all of them count. */
// The digits an exam code may use (server/papers.py CODE_DIGITS): never 6 or 8, the two most
// often misheard when said alone ("छह" as "चार", "आठ" as "एक").
export const CODE_DIGITS = Object.freeze([0, 1, 2, 3, 4, 5, 7, 9]);

export function digitsOfPress(text, speechMs = 0) {
  const { digits, undo } = parseDigits(text);
  const press = speechMs >= 1600 ? digits : digits.slice(0, 1);
  // A 6 or 8 is never in a code: that press was misheard, so she is asked again.
  return { digits: press.every((d) => CODE_DIGITS.includes(d)) ? press : [], undo };
}

/** How Kalam reads a code back: one word per digit, in the student's language. */
export function digitsSpoken(digits, lang = 'hi') {
  const hi = ['शून्य', 'एक', 'दो', 'तीन', 'चार', 'पाँच', 'छह', 'सात', 'आठ', 'नौ'];
  const en = ['zero', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine'];
  return digits.map((d) => (lang === 'en' ? en : hi)[d]).join(', ');
}

// Words of a transcript: split on spaces, punctuation (incl. danda ।) and
// symbols; apostrophes vanish (it's -> its); "sawal3" -> "sawal", "3".
// "अगला सवाल" / "next question" said ALONE, without "Kalam" (a tester stayed on question 1 for
// 9 minutes, 2026-11-29: her "अगला सवाल" went into the answer). A whole answer line is never just
// these words, so nothing she meant to write is lost; inside a sentence they stay answer text.
const BARE_NAV = {
  next: ['अगला सवाल', 'अगले सवाल', 'अगला प्रश्न', 'अगला क्वेश्चन', 'अगला', 'नेक्स्ट क्वेश्चन', 'नेक्स्ट सवाल', 'नेक्स्ट',
    'next question', 'next', 'agla sawal', 'agla sawaal', 'agla savaal', 'agle sawal'],
  prev: ['पिछला सवाल', 'पिछले सवाल', 'पिछला प्रश्न', 'previous question', 'pichhla sawal', 'pichla sawal'],
};
export function bareCommand(text) {
  const said = tokens(text).join(' ');
  if (!said) return null;
  for (const [cmd, phrases] of Object.entries(BARE_NAV)) {
    if (phrases.some((p) => tokens(p).join(' ') === said)) return { cmd, arg: null, bare: true };
  }
  return null;
}

// The name for her answer book from what she said in practice: "मेरा नाम प्रिया शर्मा है" -> "प्रिया शर्मा",
// "My name is Priya" -> "Priya". Only the frame around the name goes; anything else stays as said.
export function nameFromSpeech(text) {
  let s = String(text ?? '').trim().replace(/[।.!?,]+$/u, '').trim();
  const before = [/^(?:जी\s+)?(?:मेरा|मेरे)\s+नाम\s+(?:है\s+)?/u, /^(?:मैं|में)\s+/u, /^(?:my\s+name\s+is|my\s+name's|i\s+am|i'm|this\s+is)\s+/iu,
    /^(?:mera|mere)\s+naam\s+(?:hai\s+)?/iu];
  const after = [/\s+(?:है|हैं|हूँ|हूं|hai|hoon|hun)$/iu];
  for (const rx of before) s = s.replace(rx, '');
  for (const rx of after) s = s.replace(rx, '');
  s = s.trim();
  if (!s || /^(?:है|हैं|हूँ|हूं|hai|hoon|hun)$/iu.test(s)) return String(text ?? '').trim();   // no name in it: keep what she said
  return s;
}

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
// Exact word match, never fuzzy towards a yes. A reject word always wins. The one sound-alike:
// "galat" (isNoWord), and only towards a no, which costs her one more try, never a wrong line.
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

// "गलत" as the ear mishears it in a noisy room: "गलते", "गलते है।", "अगलत है।" (5 Dec e2e d_, 9 times
// across runs; each left her line waiting and Kalam asked again). Consonants G-L-T in either script
// (soundSkeleton: vowels dropped, ग/घ = G, त/थ/ट = T). No yes word sounds like it; "गलती" (a
// mistake) is a no too. Not edit distance: "sahi" is one letter from "nahi".
function soundsLikeGalat(w) {
  return soundSkeleton(w) === 'GLT';
}
const isNoWord = (w) => REJECT.has(w) || soundsLikeGalat(w);

// 'yes' | 'no' | 'unclear' | 'long'
export function parseReply(text, words) {
  const r = parseReplyText(text);
  if (r !== 'long') return r;
  // 13 Dec venue: "Yes." and then the room talking in the same clip. Her reply is the words before
  // the first pause (the ear's word times); a clear yes / no there is her answer.
  const head = headBeforePause(words, 0, 3);
  if (head) { const h = parseReplyText(head); if (h === 'yes' || h === 'no') return h; }
  // The Hindi ear gives no gaps between words ("सही है। मेरा नाम ..." back to back), but it ends her
  // reply with a sentence mark: a short first sentence that is a clear yes / no is her answer.
  const first = String(text ?? '').split(/[।॥.!?]+/u)[0];
  const n = tokens(first).length;
  if (n && n <= 3) { const h = parseReplyText(first); if (h === 'yes' || h === 'no') return h; }
  return r;
}

// The words before the first pause of at least HEAD_GAP_S after word `from` (at most `max` words
// counted from there), or null: no word times, no such pause, or too many words before it.
const HEAD_GAP_S = 0.5;
function headBeforePause(words, from, max) {
  if (!Array.isArray(words) || words.length < from + 2) return null;
  const ws = words.map((w) => ({ w: String(w?.w ?? w?.word ?? '').trim(), s: Number(w?.start), e: Number(w?.end) }));
  if (!ws.every((x) => Number.isFinite(x.s) && Number.isFinite(x.e))) return null;
  for (let i = from; i < ws.length - 1 && i - from < max; i++) {
    if (ws[i + 1].s - ws[i].e >= HEAD_GAP_S) return ws.slice(0, i + 1).map((x) => x.w).join(' ');
  }
  return null;
}

function parseReplyText(text) {
  // "गलत। गलत।" for a spoken "सही है" in 5 dB crowd noise (e2e d_, 30 Nov, twice): the ear repeating
  // its own reply prompt ("सही है। गलत है। ..."), not her answer. A rejection said as two or more
  // identical separate sentences is unclear, so Kalam asks again instead of throwing her line away.
  // ("गलत, गलत" is one sentence and stays a no; "Sahi hai. Sahi hai." stays a yes.)
  const sentences = String(text ?? '').split(/[।॥.!?]+/u).map((s) => tokens(s).join(' ')).filter(Boolean);
  if (sentences.length >= 2 && new Set(sentences).size === 1) {
    const one = tokens(sentences[0]);
    if (one.some(isNoWord) && !one.some((w) => ACCEPT.has(w))) return 'unclear';
  }
  const words = tokens(text);
  if (!words.length) return 'unclear';
  const no = words.some(isNoWord);
  const yes = words.some((w) => ACCEPT.has(w));
  const verdict = no ? 'no' : yes ? 'yes' : 'unclear';
  if (words.length <= 3) return verdict;
  // "haan ji sahi hai" or "nahi yeh galat hai": longer, but every word is
  // reply vocabulary, so it is still a reply and not a new sentence.
  if (words.length <= 6 && words.every((w) => ACCEPT.has(w) || isNoWord(w) || FILLER.has(w))) return verdict;
  return 'long';
}

// ---------------------------------------------------------------------------
// Kalam commands. Only the first word can wake (edit distance 1 to a wake
// form). Fillers like "okay" / "हम्म" in front of the wake word are skipped.
// ---------------------------------------------------------------------------
const WAKE = setOf(['kalam', 'qalam', 'calm', 'column', 'kalm', 'callum', 'कलम', 'क़लम']);
const LEAD_FILLERS = setOf(['um', 'umm', 'uh', 'hmm', 'hm', 'ok', 'okay', 'oh', 'acha', 'achha', 'accha', 'अच्छा', 'हम्म', 'ओके', 'उम']);
const MAX_COMMAND_WORDS = 6; // longer than this after "Kalam": not a command Kalam knows ('unknown')
const SOUND_MAX_WORDS = 3;   // sound-alike command words count in phrases up to this long (see parseCommand)
const LOOKALIKE_WAKE = /^[फपब][लर]म$/u;   // "कलम" as Koyal sometimes hears it: फलम फरम परम पलम बलम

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
  // must keep the M ("close" K-L-S is not Kalam) and not be "Kamal" (K-M-L). A four-sound word
  // must begin K-L-M: nothing squeezed in between, or "कैल्शियम" (K-L-S-M) / "calcium" (K-L-K-M)
  // woke Kalam and an answer about calcium became an unknown command (strict e2e, 2026-11-30).
  if (s.length === 4 && !s.startsWith('KLM')) return false;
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
  PARA: ['paragraph', 'paragraf', 'para', 'पैराग्राफ', 'पैराग्राफ़', 'पैरा', 'पेराग्राफ', 'पैराग्राफ्', 'पारा',
    'anuchchhed', 'anuched', 'अनुच्छेद'],
  LINE: ['line', 'lines', 'lain', 'लाइन', 'लाईन', 'लायन', 'लाइनें', 'pankti', 'पंक्ति', 'vakya', 'वाक्य',
    'sentence', 'सेंटेंस'],
  // नेक्स / nex: "next" with its final t lost in noise ("कलम, नेक्स सवाल", e2e d_ 15 dB, 30 Nov)
  NEXT: ['agla', 'aglaa', 'agle', 'agli', 'अगला', 'अगले', 'अगली', 'next', 'नेक्स्ट', 'नेक्स', 'नेक्सट', 'nex', 'aage', 'aagey', 'आगे'],
  PREV: ['pichhla', 'pichla', 'pichhle', 'pichle', 'pichhli', 'pichli', 'pichhala', 'पिछला', 'पिछले', 'पिछली',
    'previous', 'प्रीवियस', 'peeche', 'piche', 'पीछे'],
  QUESTION: ['sawaal', 'sawal', 'saval', 'savaal', 'swaal', 'swal', 'सवाल', 'question', 'questions',
    'क्वेश्चन', 'क्वेशन', 'क्वेस्चन', 'prashn', 'prashna', 'प्रश्न'],
  // Not "कितना" on its own: "कलम, 2 गुना 3 कितना होता है" is not "how much time is left" (2 Dec).
  TIME: ['time', 'taim', 'टाइम', 'टाईम', 'samay', 'समय', 'waqt', 'vakt', 'वक़्त', 'वक्त',
    'bacha', 'bache', 'bachi', 'bachaa', 'बचा', 'बचे', 'बची', 'baki',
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
  [1, 'ek एक one वन pehla pahla पहला first pehli pahli पहली'],          // पहली etc.: "पहली लाइन" (line is feminine)
  [2, 'do दो two टू doosra dusra dusara दूसरा second doosri dusri दूसरी'],
  [3, 'teen tin तीन three थ्री teesra tisra तीसरा third teesri tisri तीसरी'],
  [4, 'char chaar चार four फोर chautha चौथा fourth chauthi चौथी'],
  [5, 'paanch panch पांच पाँच five फाइव paanchva panchva पांचवा पांचवां fifth'],
  [6, 'chhe chhah chah che cheh छह छः छे six सिक्स chhatha छठा sixth chhathi छठी'],
  [7, 'saat sat सात seven सेवन saatva सातवां seventh'],
  [8, 'aath ath आठ eight एट aathva आठवां eighth'],
  [9, 'nau नौ nine नाइन nauva नौवां ninth'],
  [10, 'das दस ten टेन dasva दसवां tenth'],
  [11, 'gyarah gyara ग्यारह ग्यारा eleven'], [12, 'barah bara बारह बारा twelve'], [13, 'terah तेरह thirteen'],
  [14, 'chaudah chauda चौदह चौदा fourteen'], [15, 'pandrah pandra पंद्रह पन्द्रह पंदरह fifteen'],
  [16, 'solah sola सोलह सोला sixteen'], [17, 'satrah satra सत्रह सत्तरह सतरह seventeen'],
  [18, 'atharah athara attharah अठारह अट्ठारह अठ्ठारह अठारा eighteen'], [19, 'unnis unees उन्नीस उन्निस उन्नीसा nineteen'],
  [20, 'bees bis बीस twenty'],
  // Papers run to 28, 30 and more questions (teacher.html): every number word to 50, with the
  // spellings Whisper writes ("कलम सवाल अट्ठारह", GPU e2e o_, 2026-11-28).
  [21, 'ikkis इक्कीस इक्किस'], [22, 'bais बाईस बाइस'], [23, 'teis तेईस तेइस'], [24, 'chaubis चौबीस'],
  [25, 'pachchis pachis पच्चीस पचीस'], [26, 'chhabbis छब्बीस छब्बिस'], [27, 'sattais सत्ताईस सत्ताइस'],
  [28, 'atthais athais अट्ठाईस अठ्ठाईस अठाईस अट्ठाइस'], [29, 'untis उनतीस उन्तीस'], [30, 'tees tis तीस thirty'],
  [31, 'iktis इकतीस इकत्तीस'], [32, 'battis बत्तीस'], [33, 'taintis तैंतीस तेंतीस'], [34, 'chauntis चौंतीस चौतीस'],
  [35, 'paintis पैंतीस पैतीस'], [36, 'chhattis छत्तीस'], [37, 'saintis सैंतीस सैतीस'], [38, 'adtis अड़तीस अड़्तीस'],
  [39, 'untalis उनतालीस उनचालीस'], [40, 'chalis चालीस forty'], [41, 'iktalis इकतालीस'], [42, 'bayalis बयालीस बयालिस'],
  [43, 'taintalis तैंतालीस'], [44, 'chavalis चवालीस चौवालीस'], [45, 'paintalis पैंतालीस'], [46, 'chhiyalis छियालीस'],
  [47, 'saintalis सैंतालीस'], [48, 'adtalis अड़तालीस'], [49, 'unchas उनचास'], [50, 'pachas पचास fifty'],
].forEach(([n, words]) => words.split(' ').forEach((w) => NUMBER_WORDS.set(normalize(w), n)));
// Ordinals: "अठारहवां सवाल", "पच्चीसवाँ", "21वां" = the number before the ending.
const ORDINAL_END = /(?:वां|वाँ|वा|वीं|वी|वें|वे|va|vaan|wan|wa|th)$/u;
const NUMBER_LABEL = setOf(['number', 'nambar', 'numbar', 'no', 'नंबर', 'नम्बर', 'वां', 'वाँ', 'वीं', 'वें', 'th']);   // "21 वां सवाल"

function numberOf(word) {
  if (/^\d+$/.test(word)) return parseInt(word, 10);
  if (NUMBER_WORDS.has(word)) return NUMBER_WORDS.get(word);
  const base = word.replace(ORDINAL_END, '');
  if (base !== word && base) {
    if (/^\d+$/.test(base)) return parseInt(base, 10);
    if (NUMBER_WORDS.has(base)) return NUMBER_WORDS.get(base);
  }
  return null;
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

// "लाइन दो हटाओ", "दूसरी लाइन", "line 2", "लाइन नंबर दो": a number counts as a line number only
// next to the word for line (or "नंबर"), so in "कलम, हटा दो" the दो ("please") is not line 2.
function lineNumber(words, ideas) {
  for (let i = 0; i < words.length; i++) {
    const n = numberOf(words[i]);
    if (n == null) continue;
    const label = (j) => j >= 0 && j < words.length && (ideas[j].has('LINE') || NUMBER_LABEL.has(words[j]));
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

// "Kalam, <command>" and then the room talking in the same clip (13 Dec venue): too many words, so
// not a command Kalam knew. Her command is the words before the first pause after the wake word
// (the ear's word times); with no pause, the first few words. Only for the wake word itself (an
// answer that merely starts like it, "Column mein ...", stays hers), and only when the whole clip
// is not a command already. -> {text, words} of her command, or null.
// Every spelling Kalam wakes on ("Kellum", "कोलम"), but not a real word an answer may start with.
const REAL_WORD_WAKE = setOf(['column', 'calm', 'callum', 'कॉलम', 'कालम', 'कलाम']);
const strictWake = (w) => !!w && isWakeWord(w) && !REAL_WORD_WAKE.has(w);
const HEAD_NO_PAUSE_WORDS = 4;
export function commandHead(text, words) {
  const all = tokens(text);
  if (all.length < 3) return null;
  const lead = LEAD_FILLERS.has(all[0]) ? 1 : 0;
  if (!strictWake(all[lead])) return null;
  const full = parseCommand(text);
  if (full && full.cmd !== 'unknown') return null;
  if (!Array.isArray(words) || !words.length) return null;
  const firstWord = words.findIndex((w) => tokens(String(w?.w ?? w?.word ?? '')).length);
  if (firstWord < 0) return null;
  const from = firstWord + lead + 1;   // the first word after the wake word: a pause right after "Kalam," is normal
  const byPause = headBeforePause(words, from, MAX_COMMAND_WORDS);
  const cand = byPause ?? words.slice(0, from + HEAD_NO_PAUSE_WORDS).map((w) => String(w?.w ?? w?.word ?? '').trim()).join(' ');
  const c = parseCommand(cand);
  if (!c || c.cmd === 'unknown') return null;
  const n = tokens(cand).length;
  let kept = 0, k = 0;
  for (; k < words.length && kept < n; k++) kept += tokens(String(words[k]?.w ?? words[k]?.word ?? '')).length;
  return { text: cand, words: words.slice(0, k), cmd: c };
}

// -> null (not a command: it is answer text)
//  | {cmd, arg} with cmd one of: help, repeat, where, read, delete (arg 'last' or a line number n), para,
//    next, prev, goto (arg n), repeat_question, time, finish, skip, slower,
//    faster, lang (arg 'hi'|'en'), unknown (arg = the words after the wake word),
//    think_pause / send / think_resume (one-key turn commands; arg = the words after the wake word)
export function parseCommand(text) {
  let words = tokens(text);
  if (words.length > 1 && LEAD_FILLERS.has(words[0]) && isWakeWord(words[1])) words = words.slice(1);
  if (words.length > 1 && LOOKALIKE_WAKE.test(words[0])) {
    // Koyal (the Hindi ear) often hears "कलम" as फलम / फरम / परम (2 Dec GPU exams: practice
    // "कलम, मदद" understood 15 of 18; the command listen heard "वाल मुमदद"). As the first word
    // it counts as Kalam only before a command Kalam knows ("फलम मदद", "परम मदद करो"); anything
    // else stays her words ("परम सत्य एक है").
    const c = parseCommand('kalam ' + words.slice(1).join(' '));
    return c && c.cmd !== 'unknown' ? c : null;
  }
  if (!words.length || !isWakeWord(words[0])) return null;

  const rest = joinSplitWords(words.slice(1));
  const arg = rest.join(' ');
  const turn = turnCommandOf(rest);
  if (turn) return { cmd: turn, arg };
  if (rest.length > MAX_COMMAND_WORDS) return { cmd: 'unknown', arg };

  // Sound-alike matches ("लेक्स्ट" ~ next) are for short, noise-garbled commands, or alongside a
  // clear command word. A longer phrase with no command word in it is a question to Kalam, and one
  // look-alike word must not turn it into a command: "कलम, 25 का स्क्वायर रूट क्या है" was
  // "speak slower" (स्क्वायर ~ slower).
  const exact = rest.map(conceptsByExact);
  const ideas = rest.length <= SOUND_MAX_WORDS || exact.some((s) => s !== NONE) ? rest.map(conceptsOf) : exact;
  const has = (idea) => ideas.some((s) => s.has(idea));
  const n = questionNumber(rest, ideas);
  const cmd = (name, a = null) => ({ cmd: name, arg: a });

  // Order matters: the most specific / most consequential idea wins.
  if (has('END') && (has('EXAM') || !has('TIME'))) return cmd('finish');
  if (has('DELETE')) return cmd('delete', (has('LINE') && lineNumber(rest, ideas)) || 'last');
  if (has('SKIP')) return cmd('skip');
  if (has('PARA')) return cmd('para');          // before NEXT: "अगला पैराग्राफ" is a paragraph, not a question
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
// The command double-check. A short answer clip is heard twice: first as her words (text),
// then with the command vocabulary (alt). The app acts on alt's command only when the first
// listen already says that command with just the wake word damaged. Her words otherwise stay
// exactly as first heard.
// ---------------------------------------------------------------------------

// An ordinary sentence start is never a garbled "Kalam" ("The next question is hard").
const ORDINARY_FIRST = new Set(['the', 'a', 'an', 'this', 'that', 'these', 'those', 'it', 'its', 'is', 'my', 'our',
  'your', 'his', 'her', 'their', 'in', 'on', 'at', 'of', 'to', 'and', 'so', 'i', 'we', 'he', 'she', 'they', 'there',
  'what', 'when', 'where', 'why', 'how', 'yes', 'no', 'यह', 'ये', 'वह', 'वो', 'मेरा', 'मेरी', 'मेरे', 'मैं', 'हम',
  'इस', 'उस', 'और', 'तो', 'क्या', 'जब', 'अगर', 'पानी', 'पौधे'].map(normalize));

// Returns alt's command, or null. The four ways the wake word gets damaged:
//   1. garbled but still K-L-M-like ("Kanan", "कोलम")                 -> first word ~ KLM
//   2. merged into the next word ("कॉलम्बनेक्स सवाल" = कलम + नेक्स्ट)  -> first word starts K-L-M
//   3. garbled into one or two other words ("Tell them, next question")
//   4. lost in noise ("अगला सवाल" for "कलम, अगला सवाल")               -> same words as alt, minus "Kalam"
// 2-4 need the first listen to have exactly as many words as alt's command (after its wake
// word), allowing for the wake word itself (merged: 0 extra words, garbled: 1-2, lost: none),
// so a real answer that merely starts like a command ("कलमकारी एक कला है", "समय बचा है")
// stays hers. 3 and 4 also need the rest to say the very command alt heard, and never follow
// an ordinary sentence start.
export function commandFromAlt(text, alt) {
  const altCmd = alt ? parseCommand(alt) : null;
  if (!altCmd || altCmd.cmd === 'unknown') return null;
  const words = tokens(text);
  if (!words.length) return null;
  const altWords = tokens(alt);
  const lead = altWords.findIndex((w) => isWakeWord(w));
  const rest = lead >= 0 ? altWords.slice(lead + 1) : [];
  const s = soundSkeleton(words[0]);
  // 1 and 2 trust alt's command, unless the first listen's own words (its garbled wake word left
  // out) clearly name a DIFFERENT command: then those win. In a loud room (GPU e2e d_ at 5 dB,
  // 2 Dec) Koyal heard "कल हम एग्जाम खत्म" while the command listen invented "कलम, पिछला सवाल"
  // every time, and Kalam went back a question instead of asking to finish the exam.
  const own = () => {
    for (const skip of [1, 2]) {
      if (words.length - skip < 1) break;
      const c = parseCommand('kalam ' + words.slice(skip).join(' '));
      if (c && c.cmd !== 'unknown' && c.cmd !== 'repeat_question' && !TURN_COMMANDS.includes(c.cmd)
          && commandPhrase(words.slice(skip))) return c;
    }
    return null;
  };
  // ...and alt is trusted only when its words agree with something the first listen heard, or the
  // first listen heard little besides the garbled wake word. "कल हम एग्जाम खाते" against an
  // invented "कलम, पिछला सवाल" shares no word: no command is acted on blind (the app then scores
  // Kalam's command phrases against the clip and asks "did you say ...?").
  const agrees = () => {
    const mine = words.slice(1);
    if (mine.length <= 1) return true;
    const altSk = rest.map((w) => soundSkeleton(w)).filter((x) => x.length >= 2);
    return mine.some((w) => {
      const a = soundSkeleton(w);
      return a.length >= 2 && altSk.some((b) => editDistance(a, b) <= 1);
    });
  };
  const trustAlt = () => {
    const mine = own();
    if (mine && mine.cmd !== altCmd.cmd) return mine;
    // an answer that starts with a K-word ("Cars go faster than bikes": Cars ~ Kalam) stays hers:
    // after a garbled wake word comes a command phrase, or (nearly) nothing. A clear "कलम" before
    // noise-garbled words ("कलम और ग्लास सवाल") is still her command, and so is "कल हम" (कलम split
    // in two, GPU e2e d_ at 5 dB) before a half-heard command ("कल हम एग्जाम खाते" = एग्ज़ाम ख़त्म).
    const splitWake = words.length > 2 && editDistance(soundSkeleton(words[0] + words[1]), 'KLM') <= 1;
    if (words.length > 2 && !isWakeWord(words[0]) && !commandPhrase(words.slice(1))
        && !(splitWake && commandPhrase(words.slice(2), true))) return null;
    return agrees() ? altCmd : null;
  };
  if (s.length >= 2 && s.length <= 4 && s[0] === 'K' && editDistance(s, 'KLM') <= 2) return trustAlt();   // 1
  if (s.length > 3 && s.startsWith('KLM') && words.length === rest.length) return trustAlt();      // 2
  if (words.length > 5 || ORDINARY_FIRST.has(words[0])) return null;
  const same = (ws) => {
    if (!commandPhrase(ws)) return false;
    const c = parseCommand('kalam ' + ws.join(' '));
    return !!c && c.cmd === altCmd.cmd;
  };
  for (const skip of [1, 2]) {                                                                 // 3
    if (words.length - skip >= 1 && words.length - skip === rest.length && same(words.slice(skip))) return altCmd;
  }
  if (words.length === rest.length && same(words)) return altCmd;                              // 4
  // 5. alt heard "Kalam" + a command, the first listen heard the same number of words and a
  //    command of the same kind ("अगला सवाल" vs alt "कलम, पिछला सवाल"): the first listen (the
  //    Hindi specialist, beam 5) is the better ear for the words, so its command is used.
  const textCmd = parseCommand('kalam ' + words.join(' '));
  if (lead >= 0 && words.length === rest.length && textCmd && textCmd.cmd !== 'unknown' && commandPhrase(words)
      && cmdFamily(textCmd.cmd) && cmdFamily(textCmd.cmd) === cmdFamily(altCmd.cmd)) return textCmd;
  return null;
}

// Rules 3-5 need the first listen's words to BE a command phrase, not a sentence that happens to
// hold a command word. "Light travels faster than sound" (her answer, e2e q_, 6 Dec) has faster
// (FAST) and sound (~ सुना, READ), and three words no command uses; the command listen heard
// "Kalam, light travels faster than sound", and her answer was taken as "read it back". A command
// phrase has more command words than other words ("Time is money": one to one, an answer). The
// words of Kalam's own command phrases ("धीरे बोलो", "how much time left"), a few that go with them
// ("speak slower", "read it back", "go to question 3"), fillers and numbers count for neither.
const COMMAND_GLUE_EXTRA = ['speak', 'go', 'the', 'back', 'my', 'me', 'bolo', 'boliye', 'बोलिए', 'बोलिये', 'sunao',
  'jawab', 'जवाब', 'uttar', 'उत्तर', 'answer', 'mein', 'में', 'se', 'से', 'ke', 'के', 'kar', 'karke'];
let commandGlue = null;
// lenient: as many command words as others is enough (after a wake word split in two)
function commandPhrase(ws, lenient = false) {
  if (!commandGlue) {
    commandGlue = setOf(COMMAND_GLUE_EXTRA);
    for (const list of Object.values(GUESS_PHRASES)) for (const [, phrase] of list) for (const w of tokens(phrase)) commandGlue.add(w);
    for (const list of Object.values(GOTO_WORDS)) for (const w of list) commandGlue.add(normalize(w));
  }
  let mine = 0, other = 0;
  for (const w of ws) {
    if (conceptsByExact(w) !== NONE) { mine++; continue; }
    if (commandGlue.has(w) || FILLER.has(w) || TURN_FILLER.has(w) || NUMBER_LABEL.has(w) || numberOf(w) != null) continue;
    if (conceptsOf(w) !== NONE) mine++; else other++;
  }
  // nothing but command words, numbers and fillers ("दो" after a garbled "कलम, सवाल": question 2)
  return other === 0 || (lenient ? mine >= other : mine > other);
}

// Kinds of commands for rule 5: moving between questions, or asking for information.
const CMD_FAMILY = {
  next: 'nav', prev: 'nav', goto: 'nav', repeat_question: 'nav',
  time: 'info', where: 'info', count: 'info', read: 'info', help: 'info', repeat: 'info',
};
function cmdFamily(cmd) { return CMD_FAMILY[cmd] || null; }

// The whole decision for one short answer clip: her words, or a command? Returns
// {cmd, text}: cmd = the command to act on (null: it is an answer), text = what to log.
//   - the first listen is a clear command: that command;
//   - it is no command, an unknown one, or only the vague "repeat question" (a lone "सवाल" among
//     garbled words: "कलम और ग्लास सवाल" for "कलम, अगला सवाल", GPU e2e d_ at 15 dB): the command
//     double-check decides (commandFromAlt, then commandOverGlitch); a vague first listen only
//     gives way to a clearer move between questions.
// 7. "अगला सवाल" said WITHOUT "Kalam" and misheard: "अब नौ सवाल" twice for a synthetic student
// (2026-11-29, the case a tester hit). A short first listen (at most 3 words) that still has the
// word for "question", plus a command listen that heard a plain next / previous question (with
// or without "Kalam"), moves on. Longer sentences, or ones without that word, stay her answer.
const QUESTION_WORD = /सवाल|सवाला|क्वेश्चन|कुश्चन|क्वेस्चन|प्रश्न|question|sawal|sawaal|savaal/iu;
const NAV_TEXT = { next: 'कलम, अगला सवाल', prev: 'कलम, पिछला सवाल' };
// The word before "सवाल" one or two letters off "अगला" / "पिछला" ("अबला सवाल", "अदला सवाल",
// "अब सवाल" heard for "अगला सवाल"): next / previous, when the other is clearly farther.
const NAV_WORDS = { next: ['अगला', 'अगले', 'नेक्स्ट', 'next', 'agla', 'agle'], prev: ['पिछला', 'पिछले', 'previous', 'pichhla', 'pichla'] };
function fuzzyNav(s) {
  const ws = tokens(s).filter((w) => w !== 'कलम' && w !== 'kalam');
  const qi = ws.findIndex((w) => QUESTION_WORD.test(w));
  if (qi < 1 || ws.length > 3) return null;
  const head = ws.slice(0, qi).join('');
  const d = (cmd) => Math.min(...NAV_WORDS[cmd].map((w) => editDistance(head, w)));
  const dn = d('next'), dp = d('prev');
  if (dn <= 2 && dn < dp) return 'next';
  if (dp <= 2 && dp < dn) return 'prev';
  return null;
}
export function bareNavFromAlt(text, alt) {
  const ws = tokens(text);
  if (!ws.length || ws.length > 3 || !QUESTION_WORD.test(ws.join(' '))) return null;
  const altCmd = alt ? bareCommand(alt) || parseCommand(alt) : null;
  if (altCmd && (altCmd.cmd === 'next' || altCmd.cmd === 'prev')) return { cmd: altCmd.cmd, arg: null };
  const cmd = (alt && fuzzyNav(alt)) || fuzzyNav(text);
  return cmd ? { cmd, arg: null } : null;
}

export function resolveCommand(text, alt) {
  const r = resolveWithAlt(text, alt);
  if (r.cmd) return r;
  const bare = bareCommand(text);              // said plainly: core.js acts on it; her words are logged as said
  if (bare) return { cmd: bare, text };
  const nav = bareNavFromAlt(text, alt);       // misheard: passed on as the command it was
  return nav ? { cmd: nav, text: NAV_TEXT[nav.cmd] } : r;
}

function resolveWithAlt(text, alt) {
  const first = text ? parseCommand(text) : null;
  const vague = !first || first.cmd === 'unknown' || first.cmd === 'repeat_question';
  if (!vague || !alt) return { cmd: first, text };
  const altCmd = commandFromAlt(text, alt) || commandOverGlitch(text, alt);
  if (!altCmd) return { cmd: first, text };
  if (first && first.cmd === 'repeat_question' && !(cmdFamily(altCmd.cmd) === 'nav' && altCmd.cmd !== 'repeat_question')) {
    return { cmd: first, text };
  }
  // rule 5 acted on the first listen's command: log that, with the wake word alt confirmed
  const altOwn = parseCommand(alt);
  return { cmd: altCmd, text: altOwn && altOwn.cmd === altCmd.cmd ? alt : `कलम, ${text}` };
}

// 6. The Hindi specialist sometimes turns a short noisy clip into an All India Radio line
// ("प्रधानमंत्री नरेन्द्र मोदी ने कहा है कि ..." for "कलम, अगला सवाल" at 5 dB). Such text is the
// model's glitch, not her answer, when the command listen heard a clean "Kalam" command.
const NEWSREADER = /प्रधानमंत्री|मुख्यमंत्री|नरेन्द्र मोदी|नरेंद्र मोदी|आकाशवाणी|समाचार|बुलेटिन|भारतीय जनता पार्टी/u;
export function commandOverGlitch(text, alt) {
  const altCmd = alt ? parseCommand(alt) : null;
  if (!altCmd || altCmd.cmd === 'unknown' || !NEWSREADER.test(String(text || ''))) return null;
  const altWords = tokens(alt);
  return altWords.length && isWakeWord(altWords[0]) && altWords.length <= 6 ? altCmd : null;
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

/** Unsure word indices -> indices of the text's own space-separated words, or null when the word
 *  list does not line up with the text. The ear's word list can split one written word: "1,500" is
 *  "1" + ",500", so joining the list with spaces read "1 ,500" (13 Dec). */
export function unsureTextIdx(text, words, unsureIdx) {
  const plain = String(text ?? '').trim();
  const toks = [];
  for (const m of plain.matchAll(/\S+/g)) toks.push([m.index, m.index + m[0].length]);
  const unsure = new Set(unsureIdx || []);
  if (!Array.isArray(words) || !words.length) return new Set([...unsure].filter((i) => i >= 0 && i < toks.length));
  const out = new Set();
  let pos = 0;
  for (let i = 0; i < words.length; i++) {
    const w = String(words[i]?.w ?? words[i]?.word ?? '').trim();
    if (!w) continue;
    const at = plain.indexOf(w, pos);
    if (at < 0) return null;
    pos = at + w.length;
    if (unsure.has(i)) toks.forEach(([a, b], k) => { if (at < b && pos > a) out.add(k); });
  }
  return out;
}

// Read-back text for given unsure indices (also used for saved lines).
// With no word list the indices refer to the space-separated words of text.
export function spokenWithMarks(text, words, unsureIdx, marker = LINES.hi.shayad) {
  const unsure = new Set(unsureIdx || []);
  const plain = String(text ?? '').trim();
  if (!unsure.size) return plain;
  const tIdx = unsureTextIdx(plain, words, unsureIdx);
  if (tIdx) {   // the text as written ("1,500" stays one word), the marker before each unsure run
    const out = [];
    plain.split(/\s+/).forEach((w, k) => {
      if (!w) return;
      if (marker && tIdx.has(k) && !tIdx.has(k - 1)) out.push(marker);
      out.push(w);
    });
    return out.join(' ');
  }
  const parts = Array.isArray(words) && words.length
    ? words.map((w) => String(w?.w ?? w?.word ?? '').trim())
    : plain.split(/\s+/);
  const out = [];
  parts.forEach((w, i) => {
    if (!w) return;
    if (marker && unsure.has(i) && !unsure.has(i - 1)) out.push(marker);
    out.push(w);
  });
  return out.join(' ');
}

// ---------------------------------------------------------------------------
// A command lost in loud noise (5 dB crowd noise: "कलम, अगला सवाल" heard as "कलम और ग्लास दबाएं",
// "पलम सवार थे"). The app sends such a short clip once more, to score Kalam's command phrases
// against it (server: mode=cmd, closed vocabulary), and Kalam asks "did you say ...?" before acting.
// ---------------------------------------------------------------------------

/** The command phrases scored against a garbled clip: [{cmd, arg, phrase, lang}]. */
const GUESS_PHRASES = {
  hi: [['next', 'कलम, अगला सवाल'], ['next', 'कलम, नेक्स्ट सवाल'], ['prev', 'कलम, पिछला सवाल'],
    ['repeat_question', 'कलम, सवाल दोबारा'], ['read', 'कलम, पढ़ के सुनाओ'], ['delete', 'कलम, लास्ट लाइन हटाओ'],
    ['time', 'कलम, कितना टाइम बचा'], ['where', 'कलम, कहाँ हूँ'], ['repeat', 'कलम, फिर से बोलो'], ['help', 'कलम, मदद'],
    ['finish', 'कलम, एग्ज़ाम ख़त्म'], ['skip', 'कलम, छोड़ दो'], ['para', 'कलम, नया पैराग्राफ'],
    ['slower', 'कलम, धीरे बोलो'], ['faster', 'कलम, तेज़ बोलो']],
  en: [['next', 'Kalam, next question'], ['prev', 'Kalam, previous question'], ['repeat_question', 'Kalam, repeat question'],
    ['read', 'Kalam, read answer'], ['delete', 'Kalam, delete last line'], ['time', 'Kalam, how much time left'],
    ['where', 'Kalam, where am I'], ['repeat', 'Kalam, say again'], ['help', 'Kalam, help'], ['finish', 'Kalam, finish exam'],
    ['skip', 'Kalam, skip'], ['para', 'Kalam, new paragraph'], ['slower', 'Kalam, slower'], ['faster', 'Kalam, faster']],
};
const GOTO_WORDS = {
  hi: ['एक', 'दो', 'तीन', 'चार', 'पाँच', 'छह', 'सात', 'आठ', 'नौ', 'दस'],
  en: ['one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten'],
};
export function commandPhrases(lang = 'hi', total = 0) {
  // Hindi commands are said on English papers too ("Kalam, agla sawaal"), so those are scored as well.
  const sets = lang === 'en' ? ['en', 'hi'] : ['hi'];
  const out = sets.flatMap((l) => GUESS_PHRASES[l].map(([cmd, phrase]) => ({ cmd, arg: cmd === 'delete' ? 'last' : null, phrase, lang: l })));
  // "कलम, सवाल दो": go to a question of this paper (up to 10). Without these, a garbled "सवाल दो"
  // came out as its nearest phrase, "सवाल दोबारा" or "पढ़ के सुनाओ" (5 dB e2e, 30 Nov).
  for (const l of sets) {
    for (let n = 1; n <= Math.min(Number(total) || 0, 10); n++) {
      out.push({ cmd: 'goto', arg: n, phrase: l === 'hi' ? `कलम, सवाल ${GOTO_WORDS.hi[n - 1]}` : `Kalam, question ${GOTO_WORDS.en[n - 1]}`, lang: l });
    }
  }
  return out;
}

// The first word sounds like "Kalam" give or take one sound ("पलम", "कनम", "वालं"), or the words
// hold "सवाल": only such short clips are worth a second look.
function wakeish(word) {
  if (isWakeWord(word)) return true;
  return [soundSkeleton(word), soundSkeleton(word, true)].some((s) => s.length >= 2 && s.length <= 4 && editDistance(s, 'KLM') <= 1);
}
export function mayBeCommand(text) {
  const ws = tokens(text);
  if (!ws.length || ws.length > 6) return false;
  // a radio-news line out of a short noisy clip ("प्रधानमंत्री") is the model's glitch, not her words
  // "सवाल" as the noise leaves it: सवार, सभा, सबाल, सवाइ (5 dB e2e, 30 Nov)
  const s = ws.join(' ');
  return wakeish(ws[0]) || QUESTION_WORD.test(s) || /सवार|सभा|सबाल|सबाद|सवाइ|सबाइ/u.test(s) || NEWSREADER.test(s)
    || endsLikeCommand(text);
}

// A clip of 1-3 words whose last word sounds like the last word of a Kalam command: "वाला मूमादद" was
// "कलम, मदद" (e2e r_maths_paper, 3 Dec). Its first word did not sound like Kalam, so it was taken as
// an answer line. Such a clip gets its command phrases scored even in a quiet room (app.js
// guessCommand); Kalam still asks "did you say ...?" before acting on a guess.
const COMMAND_ENDINGS = ['मदद', 'सवाल', 'सबाल', 'हटाओ', 'सुनाओ', 'ख़त्म', 'दोबारा', 'बचा', 'पैराग्राफ',
  'help', 'question', 'exam', 'paragraph'];
let endingSkeletons = null;
export function endsLikeCommand(text) {
  const ws = tokens(text);
  if (!ws.length || ws.length > 3) return false;
  endingSkeletons ??= new Set(COMMAND_ENDINGS.map((w) => soundSkeleton(w)).filter((sk) => sk.length >= 2));
  return endingSkeletons.has(soundSkeleton(ws[ws.length - 1]));
}

// Thresholds from the 30 Nov 5 dB babble clips. First set (6 garbled "next question" clips): p 0.73-1.00
// at gap -0.58 to -1.56. The 11-run check then showed real "next" clips at p 0.63-0.91 and gap down to
// -1.85 that 0.7 / -1.6 turned away; her long answers sit at gap -2.6 to -2.9. Nothing moves without her
// yes, so a looser guess costs at most one extra question.
// ---------------------------------------------------------------------------
// Fix one word while a line is read back: "भाव नहीं भाप" ("not bhaav, bhaap"). The app sends
// such a reply to the server (mode=fix), which finds the wrong word in the line and scores
// dictionary sound-alikes against her clip and her original recording (server/wordfix.py).
// ---------------------------------------------------------------------------
const FIX_MARKERS = [['की', 'जगह'], ['के', 'जगह'], ['की', 'बजाय'], ['के', 'बजाय'], ['ki', 'jagah'], ['ke', 'jagah'],
  ['नहीं'], ['नही'], ['नहि'], ['nahi'], ['nahin'], ['nahee']];
const FIX_NOT_WORDS = setOf(['सही', 'गलत', 'ग़लत', 'हाँ', 'हां', 'हा', 'ठीक', 'है', 'हैं', 'हो', 'जी', 'नहीं', 'नही', 'ना',
  'sahi', 'galat', 'haan', 'han', 'theek', 'thik', 'hai', 'ji', 'nahi', 'nahin', 'na', 'no', 'yes',
  'ये', 'यह', 'वो', 'बिल्कुल', 'बिलकुल', 'कुछ', 'भी', 'तो', 'बस', 'अभी', 'फिर', 'एक', 'और']);

/** Does this reply look like "<wrong word> नहीं <right word>"? (Same rule as wordfix.parse_fix.) */
export function mayBeFix(text) {
  const w = tokens(text);
  for (const mk of FIX_MARKERS) {
    for (let i = 1; i + mk.length <= w.length; i++) {
      if (mk.every((m, k) => w[i + k] === normalize(m))) return !FIX_NOT_WORDS.has(w[i - 1]);
    }
  }
  return false;
}

const FIX_PUNCT = new Set(Array.from('.,;:!?।॥"\'“”‘’()[]-'));
/** Replace the word in a line token, keeping the punctuation around it ("भाव," -> "भाप,"). */
export function swapWord(token, word) {
  const s = String(token ?? '');
  let a = 0;
  let b = s.length;
  while (a < b && FIX_PUNCT.has(s[a])) a++;
  while (b > a && FIX_PUNCT.has(s[b - 1])) b--;
  return s.slice(0, a) + word + s.slice(b);
}

export const GUESS_MIN_P = 0.6;
export const GUESS_MIN_GAP = -1.9;

/** The server's phrase scores -> {cmd, arg, phrase, p, gap} when one command clearly wins, else null.
 *  scores = [[index, logP, logP per token]], freePerTok = the free decode's logP per token. */
export function pickCommandGuess(phrases, scores, freePerTok) {
  const best = new Map();                         // one class per command: its best-fitting phrase
  for (const [i, , per] of scores || []) {
    const ph = phrases[i];
    if (!ph || typeof per !== 'number') continue;
    const k = `${ph.cmd}:${ph.arg ?? ''}`;
    if (!best.has(k) || per > best.get(k).per) best.set(k, { ...ph, per });
  }
  const cls = [...best.values()].sort((a, b) => b.per - a.per);
  if (!cls.length) return null;
  const ex = cls.map((c) => Math.exp((c.per - cls[0].per) * 8));
  const p = ex[0] / ex.reduce((a, b) => a + b, 0);
  const gap = typeof freePerTok === 'number' ? cls[0].per - freePerTok : 0;
  if (p < GUESS_MIN_P || gap < GUESS_MIN_GAP) return null;
  return { cmd: cls[0].cmd, arg: cls[0].arg ?? null, phrase: cls[0].phrase, p: Math.round(p * 1000) / 1000, gap: Math.round(gap * 100) / 100 };
}
