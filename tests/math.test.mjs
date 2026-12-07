// Maths papers: spoken maths -> notation -> words (web/math.js).
// The inputs are what the speech model really wrote in tests/e2e/math_bench.py (2026-11-30).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { toNotation, mathSpeech, hasMath, speakQuestion } from '../web/math.js';

const N = [
  ['एक्स का वर्ग प्लस 2 एक्स बराबर 8।', 'x² + 2x = 8'],
  ['एक्स का वर्ग प्लस दो एक्स बराबर आठ', 'x² + 2x = 8'],
  ['एक्स स्क्वेयर प्लस 2 एक्स इक्वल्स 8।', 'x² + 2x = 8'],
  ['x squared plus 2x equals 8.', 'x² + 2x = 8'],
  ['2 बटा 3 प्लस 1 बटा 3 बराबर 1।', '2/3 + 1/3 = 1'],
  ['A प्लस B का पूरा वर्ग बराबर A का वर्ग प्लस 2AB प्लस B का वर्ग।', '(a + b)² = a² + 2ab + b²'],
  ['ए प्लस बी का पूरा वर्ग वराबर एका वर्ग प्लस 2 ए बी प्लस बी का वर्ग।', '(a + b)² = a² + 2ab + b²'],
  ['A plus b whole squared equals a squared plus 2ab plus b squared.', '(a + b)² = a² + 2ab + b²'],
  ['एक्स बराबर 2 या एक्स बराबर माइनस 4।', 'x = 2 या x = −4'],
  ['3 एक्स माइनस 5 बराबर 10।', '3x − 5 = 10'],
  ['इसलिए एक्स बराबर 5।', 'इसलिए x = 5'],
  ['25 गुणा 4 बराबर 100।', '25 × 4 = 100'],
  ['2 की घात 5 बराबर 32।', '2⁵ = 32'],
  ['य बराबर 2 एक्स प्लस 3।', 'y = 2x + 3'],
  ['2 एक्स प्लस 3 बाई बराबर 12।', '2x + 3y = 12'],
  ['कोश्ठक खोलो एक्स प्लस एक कोश्ठक बंद गुणा कोश्ठक खोलो एक्स माइनस एक कोश्ठक बंद।', '(x + 1) × (x − 1)'],
  ['एक्स का घंड माइनस 8 बराबर 0।', 'x³ − 8 = 0'],
  ['साइन 30 डिग्री बराबर 1 बता दो।', 'sin 30° = 1/2'],
  ['त्रिभुज के तीनों कोणों का योग 180 डिग्री होता है।', 'त्रिभुज के तीनों कोणों का योग 180° होता है'],
  ['एक सौ अस्सी डिग्री', '180°'],
  ['144 का वर्गमूल 12 है।', '√144 12 है'],
  ['4 का वर्ग 16 होता है।', '4² 16 होता है'],
  ['वृत्त का क्षेत्रफल पाई आर का वर्ग होता है।', 'वृत्त का क्षेत्रफल πr² होता है'],
  ['50 का 20 प्रतिशत 10 होता है।', '50 का 20% 10 होता है'],
  ['दो दशमलव पाँच गुणा चार बराबर दस', '2.5 × 4 = 10'],
  ['कोष्ठक खोलो बी का वर्ग माइनस 4 ए सी कोष्ठक बंद का वर्गमूल', '√(b² − 4ac)'],
  ['The square root of 144 is 12.', '√144 is 12'],
  ['एक्स की घात एन', 'xⁿ'],
];

test('spoken maths becomes notation', () => {
  for (const [said, want] of N) assert.equal(toNotation(said), want, said);
});

test('plain sentences are left exactly as said', () => {
  for (const s of ['मुझे दो मिनट और चाहिए', 'प्रकाश संश्लेषण में पौधे भोजन बनाते हैं', 'मेरा नाम प्रिया शर्मा है',
    'Plants make food from sunlight', 'एक बार फिर से']) {
    assert.equal(toNotation(s), s);
    assert.equal(hasMath(toNotation(s)), false, s);
  }
});

test('Kalam reads back what was written, in words', () => {
  assert.equal(mathSpeech('x² + 2x = 8', 'hi'), 'एक्स का वर्ग प्लस 2 एक्स, बराबर 8');
  assert.equal(mathSpeech('(a + b)² = a² + 2ab + b²', 'hi'), 'ए प्लस बी, का पूरा वर्ग, बराबर ए का वर्ग प्लस 2 ए बी प्लस बी का वर्ग');
  assert.equal(mathSpeech('x = −4', 'hi'), 'एक्स बराबर माइनस 4');
  assert.equal(mathSpeech('√144 12 है', 'hi'), '144 का वर्गमूल 12 है');
  assert.equal(mathSpeech('√(b² − 4ac)', 'hi'), 'कोष्ठक बी का वर्ग माइनस 4 ए सी कोष्ठक बंद का वर्गमूल');
  assert.equal(mathSpeech('sin 30° = 1/2', 'hi'), 'साइन 30 डिग्री बराबर 1 बटा 2');
  assert.equal(mathSpeech('2⁵ = 32', 'hi'), '2 की घात 5, बराबर 32');
  assert.equal(mathSpeech('x² + 2x = 8', 'en'), 'x squared plus 2 x, equals 8');
  assert.equal(mathSpeech('√144 is 12', 'en'), 'square root of 144 is 12');
});

test('a wrong conversion is heard in the read-back', () => {
  // "एक्स" heard as "एक" (one): the read-back says 1, so she can say galat
  assert.equal(mathSpeech(toNotation('एक का वर्ग प्लस दो एक बराबर आठ'), 'hi'), '1 का वर्ग प्लस 2 1, बराबर 8');
});

test('maths questions are read aloud in words', () => {
  assert.equal(speakQuestion('हल कीजिए: x² + 5x + 6 = 0', 'hi'), 'हल कीजिए: एक्स का वर्ग प्लस 5 एक्स प्लस 6, बराबर 0');
  assert.equal(speakQuestion('(a + b)² का विस्तार लिखिए।', 'hi'), 'ए प्लस बी, का पूरा वर्ग का विस्तार लिखिए।');
  assert.equal(speakQuestion('√196 का मान क्या है?', 'hi'), '196 का वर्गमूल का मान क्या है?');
  assert.equal(speakQuestion('प्रकाश संश्लेषण क्या है?', 'hi'), 'प्रकाश संश्लेषण क्या है?');
});

test('spellings the ears really produce (server without prompt, in-browser Whisper)', () => {
  assert.equal(toNotation('x का वर्ग प्लस दो x माइनस आठ वराबर शूनियक.'), 'x² + 2x − 8 = 0');
  assert.equal(toNotation('A plus B का पूरा बर्ब बराबर A का बर्ब प्लस 2AB plus B का बर्ब'), '(a + b)² = a² + 2ab + b²');
  assert.equal(toNotation('कोश्ठक खोलो x + 4 कोश्ठक बंद गुणा कोश्ठक खोलो x-2 कोश्ठक बंद बराबर 0'), '(x + 4) × (x − 2) = 0');
});

test('Hinglish and English maths forms (2026-11-30 check)', () => {
  for (const [said, want] of [
    ['x square plus 2x minus 8 equals 0', 'x² + 2x − 8 = 0'],
    ['p square minus q square equals zero', 'p² − q² = 0'],
    ['x cube plus y cube', 'x³ + y³'],
    ['ए बाय बी', 'a/b'],
    ['ए बता बी', 'a/b'],
    ['स्क्वायर रूट ऑफ 144 इज़ 12', '√144 इज़ 12'],
    ['एक्स स्क्वायर प्लस दो एक्स माइनस आठ बराबर शून्य', 'x² + 2x − 8 = 0'],
  ]) assert.equal(toNotation(said), want, said);
});

test('geometry sentences keep "equal" and "square" as words', () => {
  for (const s of ['दोनों कोण बराबर हैं', 'वर्ग की चारों भुजाएँ बराबर होती हैं', 'एक वर्ग की भुजा चार सेंटीमीटर है',
    'इसका क्षेत्रफल पांच वर्ग सेंटीमीटर है', 'a square has four equal sides', 'all four sides are equal',
    'area is 25 square cm', 'मुझे बता दो', 'side by side', 'multiply a by b']) {
    assert.equal(toNotation(s), s, s);
  }
  assert.equal(toNotation('दो बटा तीन बराबर चार बटा छह'), '2/3 = 4/6');
  assert.equal(toNotation('एक्स बराबर दो'), 'x = 2');
});

test('a bracket takes what comes before it as a whole (minus, over, power, root)', () => {
  for (const [said, want] of [
    ['माइनस कोष्ठक खोलो एक्स प्लस एक कोष्ठक बंद', '−(x + 1)'],
    ['एक्स की घात कोष्ठक खोलो एन प्लस एक कोष्ठक बंद', 'xⁿ⁺¹'],
    ['दो कोष्ठक खोलो एक्स प्लस एक कोष्ठक बंद', '2(x + 1)'],
    ['कोष्ठक खोलो ए प्लस बी कोष्ठक बंद का पूरा वर्ग बटा कोष्ठक खोलो सी माइनस डी कोष्ठक बंद', '(a + b)²/(c − d)'],
    ['कोष्ठक खोलो माइनस बी प्लस माइनस कोष्ठक खोलो बी का वर्ग माइनस चार ए सी कोष्ठक बंद का वर्गमूल कोष्ठक बंद बटा दो ए', '(−b ± √(b² − 4ac))/2a'],
    ['कोष्ठक खोलो कोष्ठक खोलो एक्स प्लस एक कोष्ठक बंद का वर्ग प्लस दो कोष्ठक बंद गुणा तीन', '((x + 1)² + 2) × 3'],
    ['कोष्ठक खोलो एक्स प्लस चार कोष्ठक बंद गुणा कोष्ठक खोलो एक्स माइनस दो कोष्ठक बंद बराबर शून्य', '(x + 4) × (x − 2) = 0'],
  ]) assert.equal(toNotation(said), want, said);
  for (const s of ['उत्तर दो', 'मुझे दो मिनट दो', 'यह एक चर राशि है']) assert.equal(toNotation(s), s, s);   // दो = "give", चर = variable
});

test('Hindi comparisons said after the second side (2026-12-07)', () => {
  for (const [said, want] of [
    ['एक्स पाँच से कम है', 'x < 5 है'],
    ['x 5 से कम है।', 'x < 5 है'],
    ['एक्स वाई से बड़ा है', 'x > y है'],          // not "xy"
    ['एक्स दो वाई से छोटा है', 'x < 2y है'],
    ['2 एक्स प्लस 3 9 से बड़ा या बराबर है', '2x + 3 ≥ 9 है'],
    ['एक्स 7 से कम या उसके बराबर है', 'x ≤ 7 है'],
    ['एक्स 5 के बराबर है', 'x = 5 है'],
    ['एक्स 5 के बराबर नहीं है', 'x ≠ 5 है'],
    ['एक्स 3 से ज्यादा है', 'x > 3 है'],
    ['x is less than or equal to seven', 'x ≤ 7'],
    ['x is greater than 5', 'x > 5'],
    ['एक्स लेस दैन ऑर इक्वल टू 4', 'x ≤ 4'],
    ['x ≥ 2', 'x ≥ 2'],
  ]) assert.equal(toNotation(said), want, said);
  // ड़ written with a separate nukta (U+0921 U+093C) is the same word
  assert.equal(toNotation('एक्स वाई से बड़ा है'), 'x > y है');
  // sentences keep their words: no maths on both sides, or "से कम नहीं"
  for (const s of ['मेरी उम्र दस से कम है', 'पाँच मिनट से कम समय', 'दस से कम संख्याएँ', 'x का मान 5 से कम है',
    'दो पाँच से कम है', 'यह उससे बड़ा है', 'दोनों कोण एक दूसरे के बराबर हैं']) assert.equal(toNotation(s), s, s);
  assert.equal(toNotation('एक्स 5 से कम नहीं है'), 'x 5 से कम नहीं है');
});

test('the read-back marks where a part ends, so similar lines sound different', () => {
  assert.equal(mathSpeech('1/x + 2', 'hi'), '1 बटा एक्स, प्लस 2');
  assert.equal(mathSpeech('1/(x + 2)', 'hi'), '1 बटा कोष्ठक एक्स प्लस 2 कोष्ठक बंद');
  assert.equal(mathSpeech('2/3 + 1/3 = 1', 'hi'), '2 बटा 3, प्लस 1 बटा 3, बराबर 1');
  assert.equal(mathSpeech('xⁿ⁺¹', 'hi'), 'एक्स की घात कोष्ठक एन प्लस 1 कोष्ठक बंद');
  assert.equal(mathSpeech('xⁿ + 1', 'hi'), 'एक्स की घात एन, प्लस 1');
  assert.equal(mathSpeech('x¹⁰', 'hi'), 'एक्स की घात 10');
  assert.equal(mathSpeech('√x + 1', 'hi'), 'एक्स का वर्गमूल, प्लस 1');
  assert.equal(mathSpeech('√(x + 1)', 'hi'), 'कोष्ठक एक्स प्लस 1 कोष्ठक बंद का वर्गमूल');
  assert.equal(mathSpeech('√x + 1', 'en'), 'square root of x, plus 1');
  assert.equal(mathSpeech('(x + 4) × (x − 2) = 0', 'hi'), 'कोष्ठक एक्स प्लस 4 कोष्ठक बंद, गुणा कोष्ठक एक्स माइनस 2 कोष्ठक बंद, बराबर 0');
  assert.equal(mathSpeech('x = 2 या x = −4', 'hi'), 'एक्स बराबर 2 या एक्स बराबर माइनस 4', 'a short side has no pause');
  // Hindi says < > ≤ ≥ after the second side
  assert.equal(mathSpeech('x < 5 है', 'hi'), 'एक्स, 5 से कम है');
  assert.equal(mathSpeech('2x + 3 ≥ 9', 'hi'), '2 एक्स प्लस 3, 9 से ज़्यादा या बराबर');
  assert.equal(mathSpeech('x ≤ 7', 'en'), 'x is less than or equal to 7');
  // what she says comes back as she said it
  assert.equal(mathSpeech(toNotation('एक्स पाँच से कम है'), 'hi'), 'एक्स, 5 से कम है');
});
