// Unit tests for web/paper.js (the teacher's paste-a-paper parser). Run: node --test tests/
import test from 'node:test';
import assert from 'node:assert/strict';
import { parsePaper, splitMarks, parseDuration, toAsciiDigits, totalMarks, trailingNumber } from '../web/paper.js';

const texts = (p) => p.questions.map((q) => q.text);
const marks = (p) => p.questions.map((q) => q.marks);

test('a Hindi unit test: header, प्रश्न numbering, marks in every style', () => {
  const p = parsePaper(`विज्ञान — इकाई परीक्षा 2
कक्षा 10
समय: 1 घंटा 30 मिनट          पूर्णांक: 10
सामान्य निर्देश: सभी प्रश्न अनिवार्य हैं।

प्रश्न 1. प्रकाश संश्लेषण क्या है? (2 अंक)
प्रश्न 2. मानव हृदय में कितने कक्ष होते हैं? उनके नाम बताइए। [2]
प्रश्न 3. जल चक्र में वाष्पीकरण का क्या महत्व है?
          अपने उत्तर में एक उदाहरण दीजिए।   अंक: 3
प्रश्न ४. ६२५ का वर्गमूल ज्ञात कीजिए ६२५
प्र. 5 न्यूटन का तीसरा नियम लिखिए। (३ अंक)`);
  assert.equal(p.title, 'विज्ञान — इकाई परीक्षा 2');
  assert.equal(p.minutes, 90);
  assert.equal(p.maxMarks, 10);
  assert.match(p.instructions, /कक्षा 10/);
  assert.match(p.instructions, /सभी प्रश्न अनिवार्य/);
  assert.deepEqual(texts(p), [
    'प्रकाश संश्लेषण क्या है?',
    'मानव हृदय में कितने कक्ष होते हैं? उनके नाम बताइए।',
    'जल चक्र में वाष्पीकरण का क्या महत्व है?\nअपने उत्तर में एक उदाहरण दीजिए।',
    '६२५ का वर्गमूल ज्ञात कीजिए ६२५',          // a number at the end is part of the question, not marks
    'न्यूटन का तीसरा नियम लिखिए।',
  ]);
  assert.deepEqual(marks(p), [2, 2, 3, null, 3]);
  assert.deepEqual(p.warnings, [{ code: 'some_without_marks', count: 1 }]);
});

test('a CBSE-style English paper: numbered instructions, sections, MCQ options, Q numbering', () => {
  const p = parsePaper(`SAMPLE QUESTION PAPER
Class X  Science
Time Allowed: 3 hours                     Maximum Marks: 80
General Instructions:
1. This question paper consists of 3 sections.
2. All questions are compulsory.

SECTION A
Q1. Which gas do plants take in during photosynthesis?
(a) Oxygen   (b) Carbon dioxide
(c) Nitrogen (d) Hydrogen                      [1]
Q.2 Define the SI unit of current. (1 mark)

SECTION - B
Q3) A ray of light falls on a mirror at 30 degrees.
    (1) Draw the ray diagram.
    (2) Find the angle of reflection.        3 marks
Question 4: Explain the water cycle with a labelled diagram. [Marks 5]`);
  assert.equal(p.title, 'SAMPLE QUESTION PAPER');
  assert.equal(p.minutes, 180);
  assert.equal(p.maxMarks, 80);
  assert.match(p.instructions, /3 sections/);
  assert.match(p.instructions, /compulsory/);
  assert.equal(p.questions.length, 4, JSON.stringify(texts(p)));
  assert.match(p.questions[0].text, /^Which gas do plants take in during photosynthesis\?\n\(a\) Oxygen/);
  assert.match(p.questions[0].text, /\(d\) Hydrogen$/);
  assert.equal(p.questions[1].text, 'Define the SI unit of current.');
  assert.match(p.questions[2].text, /\(1\) Draw the ray diagram\.\n\(2\) Find the angle of reflection\.$/);  // sub-parts stay inside
  assert.equal(p.questions[3].text, 'Explain the water cycle with a labelled diagram.');
  assert.deepEqual(marks(p), [1, 1, 3, 5]);
  assert.deepEqual(p.warnings, [{ code: 'total_differs', total: 10, maxMarks: 80 }]);
});

test('no numbering: blank lines separate questions, or one question per line', () => {
  const blocks = parsePaper(`What is photosynthesis?

Name the three states of matter.
Give one example of each. (3)

Why do we see lightning before thunder?`);
  assert.deepEqual(texts(blocks), ['What is photosynthesis?', 'Name the three states of matter.\nGive one example of each.',
    'Why do we see lightning before thunder?']);
  assert.deepEqual(marks(blocks), [null, 3, null]);
  const lines = parsePaper('पानी का सूत्र क्या है?\nसूर्य एक तारा है, समझाइए। 2 अंक\nCPU का काम लिखिए।');
  assert.deepEqual(texts(lines), ['पानी का सूत्र क्या है?', 'सूर्य एक तारा है, समझाइए।', 'CPU का काम लिखिए।']);
  assert.deepEqual(marks(lines), [null, 2, null]);
});

test('any length: 3, 18, 28 or 30 questions', () => {
  for (const n of [3, 18, 28, 30]) {
    const paste = Array.from({ length: n }, (_, i) => `${i + 1}. Question number ${i + 1} text? [${(i % 4) + 1}]`).join('\n');
    const p = parsePaper(paste);
    assert.equal(p.questions.length, n);
    assert.equal(p.questions[n - 1].text, `Question number ${n} text?`);
    assert.equal(totalMarks(marks(p)), Array.from({ length: n }, (_, i) => (i % 4) + 1).reduce((a, b) => a + b, 0));
  }
});

test('numbering styles: 1) (2) ३. Q 4 Que.5 प्रश्न संख्या 6, and a "2." inside a question never splits it', () => {
  const p = parsePaper(`1) First?
(2) Second?
३. तीसरा प्रश्न?
Q 4 Fourth?
Que.5 Fifth?
प्रश्न संख्या 6: छठा प्रश्न? Explain points 1. speed 2. velocity
7. Seventh, see figure 9. on page 3?`);
  assert.deepEqual(texts(p), ['First?', 'Second?', 'तीसरा प्रश्न?', 'Fourth?', 'Fifth?',
    'छठा प्रश्न? Explain points 1. speed 2. velocity', 'Seventh, see figure 9. on page 3?']);
  // a numbered line that does not follow on is part of the question before it
  const q = parsePaper('1. Name two gases.\n5. Carbon dioxide is one of them, name another.\n2. Next question?');
  assert.deepEqual(texts(q), ['Name two gases.\n5. Carbon dioxide is one of them, name another.', 'Next question?']);
});

test('splitMarks: only clear marks are taken', () => {
  assert.deepEqual(splitMarks('Define force. [5 marks]'), { text: 'Define force.', marks: 5 });
  assert.deepEqual(splitMarks('Define force. (5)'), { text: 'Define force.', marks: 5 });
  assert.deepEqual(splitMarks('Define force. - 2 marks'), { text: 'Define force.', marks: 2 });
  assert.deepEqual(splitMarks('बल की परिभाषा दीजिए। (५ अंक)'), { text: 'बल की परिभाषा दीजिए।', marks: 5 });
  assert.deepEqual(splitMarks('बल की परिभाषा दीजिए। अंक - 4'), { text: 'बल की परिभाषा दीजिए।', marks: 4 });
  assert.deepEqual(splitMarks('Find the square root of 625'), { text: 'Find the square root of 625', marks: null });
  assert.deepEqual(splitMarks('A train runs at 60 km/h for 2 hours.'), { text: 'A train runs at 60 km/h for 2 hours.', marks: null });
  assert.deepEqual(splitMarks('(5)'), { text: '(5)', marks: null });                  // nothing left: not marks
  assert.deepEqual(splitMarks('Define force. [500]'), { text: 'Define force. [500]', marks: null });   // not a plausible mark
});

test('parseDuration and digits', () => {
  assert.equal(parseDuration('3 hours'), 180);
  assert.equal(parseDuration('2 hrs 30 min'), 150);
  assert.equal(parseDuration('90 minutes'), 90);
  assert.equal(parseDuration('२ घंटे ३० मिनट'), 150);
  assert.equal(parseDuration('डेढ़ घंटा'), 90);
  assert.equal(parseDuration('all day'), null);
  assert.equal(toAsciiDigits('प्रश्न १२'), 'प्रश्न 12');
  assert.equal(totalMarks([1, null, 4]), 5);
  assert.equal(totalMarks([null, null]), null);
});

test('empty or junk paste never throws', () => {
  assert.deepEqual(parsePaper('').questions, []);
  assert.deepEqual(parsePaper('   \n\n  ').questions, []);
  assert.equal(parsePaper(null).questions.length, 0);
  assert.equal(parsePaper('SECTION A\nSECTION B').questions.length, 0);
});

test('trailingNumber: a bare number at the end is asked about, never taken silently', () => {
  // Word's right-hand marks column: the number lands in the text (teacher.html asks "Is that the marks?")
  assert.deepEqual(trailingNumber('मानव हृदय में कितने कक्ष होते हैं? 1'), { text: 'मानव हृदय में कितने कक्ष होते हैं?', n: 1 });
  assert.deepEqual(trailingNumber('What is a cell?   2'), { text: 'What is a cell?', n: 2 });
  assert.deepEqual(trailingNumber('पाचन की प्रक्रिया समझाइए। ४'), { text: 'पाचन की प्रक्रिया समझाइए।', n: 4 });
  // not marks: too big for one question, part of a word or year, no text, already bracketed
  assert.equal(trailingNumber('625 का वर्गमूल 625'), null);
  assert.equal(trailingNumber('Write about the year 1947'), null);
  assert.equal(trailingNumber('H2O'), null);
  assert.equal(trailingNumber('5'), null);
  assert.equal(trailingNumber(''), null);
  assert.equal(trailingNumber('Name two gases (2)'), null);
});

test('board-style papers: years in brackets, section headings, parts with marks on the question line', () => {
  const years = parsePaper(`इतिहास
1. जलियांवाला बाग हत्याकांड (1919) के मुख्य कारणों की व्याख्या कीजिए [5 अंक]
2. 1857 के विद्रोह के दो कारण लिखिए। (3 अंक)
3. गांधी जी ने दांडी यात्रा (1930) क्यों की? (2 अंक)`);
  assert.deepEqual(years.questions.map((q) => q.marks), [5, 3, 2]);
  assert.match(years.questions[0].text, /\(1919\)/);
  const parts = parsePaper(`विज्ञान
खंड क
1. प्रकाश संश्लेषण क्या है? (2 अंक)
2. निम्नलिखित के उत्तर दीजिए: (3 अंक)
(i) अम्ल क्या है?
(ii) क्षार क्या है?
खंड ख
3. मानव हृदय का वर्णन कीजिए। (5 अंक)`);
  assert.deepEqual(parts.questions.map((q) => q.marks), [2, 3, 5]);
  assert.equal(parts.questions[1].text, 'निम्नलिखित के उत्तर दीजिए\n(i) अम्ल क्या है?\n(ii) क्षार क्या है?');
  const letters = parsePaper(`हिंदी
प्रश्न 1. निम्नलिखित प्रश्नों के उत्तर दीजिए: (4 अंक)
(क) कवि का नाम लिखिए।
(ख) कविता का भाव लिखिए।
प्रश्न 2. पत्र लिखिए। (6 अंक)`);
  assert.deepEqual(letters.questions.map((q) => q.marks), [4, 6]);
  assert.equal(letters.warnings.length, 0);
});
