// Maths papers: spoken maths -> notation, and notation -> spoken words.
//
// She says "एक्स का वर्ग प्लस दो एक्स बराबर आठ"; the answer book gets "x² + 2x = 8"; Kalam
// reads back what was WRITTEN, in words ("एक्स का वर्ग प्लस 2 एक्स बराबर 8"), so a wrong
// conversion is heard and she can say "galat". Pure functions, no DOM (tests/math.test.mjs).
//
// Only maths changes form: operators, powers, roots, fractions, numbers next to them, and
// single letters used as variables. Every other word stays exactly as she said it.

const HI_ONES = ['शून्य', 'एक', 'दो', 'तीन', 'चार', 'पाँच', 'छह', 'सात', 'आठ', 'नौ', 'दस', 'ग्यारह', 'बारह', 'तेरह',
  'चौदह', 'पंद्रह', 'सोलह', 'सत्रह', 'अठारह', 'उन्नीस', 'बीस', 'इक्कीस', 'बाईस', 'तेईस', 'चौबीस', 'पच्चीस', 'छब्बीस',
  'सत्ताईस', 'अट्ठाईस', 'उनतीस', 'तीस', 'इकतीस', 'बत्तीस', 'तैंतीस', 'चौंतीस', 'पैंतीस', 'छत्तीस', 'सैंतीस', 'अड़तीस',
  'उनतालीस', 'चालीस', 'इकतालीस', 'बयालीस', 'तैंतालीस', 'चवालीस', 'पैंतालीस', 'छियालीस', 'सैंतालीस', 'अड़तालीस',
  'उनचास', 'पचास', 'इक्यावन', 'बावन', 'तिरपन', 'चौवन', 'पचपन', 'छप्पन', 'सत्तावन', 'अट्ठावन', 'उनसठ', 'साठ',
  'इकसठ', 'बासठ', 'तिरसठ', 'चौंसठ', 'पैंसठ', 'छियासठ', 'सड़सठ', 'अड़सठ', 'उनहत्तर', 'सत्तर', 'इकहत्तर', 'बहत्तर',
  'तिहत्तर', 'चौहत्तर', 'पचहत्तर', 'छिहत्तर', 'सतहत्तर', 'अठहत्तर', 'उन्यासी', 'अस्सी', 'इक्यासी', 'बयासी', 'तिरासी',
  'चौरासी', 'पचासी', 'छियासी', 'सत्तासी', 'अट्ठासी', 'नवासी', 'नब्बे', 'इक्यानवे', 'बानवे', 'तिरानवे', 'चौरानवे',
  'पचानवे', 'छियानवे', 'सत्तानवे', 'अट्ठानवे', 'निन्यानवे'];
const HI_NUM = new Map(HI_ONES.map((w, i) => [w, i]));
for (const [w, n] of [['पांच', 5], ['छः', 6], ['छे', 6], ['नो', 9], ['पन्द्रह', 15], ['चौबिस', 24], ['पचीस', 25],
  ['अट्ठारह', 18], ['उन्नीस', 19], ['सत्ताइस', 27], ['चौवालीस', 44], ['छियालिस', 46], ['पैतीस', 35], ['पैंतिस', 35],
  ['चौसठ', 64], ['पैसठ', 65], ['सौ', 100],
  // spellings Whisper writes for शून्य (zero) on real clips (server and in-browser ears, 2026-11-30)
  ['शूनिय', 0], ['शूनियक', 0], ['शुन्य', 0], ['शूनय', 0], ['शून्या', 0], ['शूने', 0]]) HI_NUM.set(w, n);
const HI_SCALE = new Map([['सौ', 100], ['हज़ार', 1000], ['हजार', 1000], ['लाख', 100000], ['करोड़', 10000000]]);
const EN_ONES = ['zero', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten', 'eleven', 'twelve',
  'thirteen', 'fourteen', 'fifteen', 'sixteen', 'seventeen', 'eighteen', 'nineteen'];
const EN_TENS = ['', '', 'twenty', 'thirty', 'forty', 'fifty', 'sixty', 'seventy', 'eighty', 'ninety'];
const EN_NUM = new Map([...EN_ONES.map((w, i) => [w, i]), ...EN_TENS.map((w, i) => [w, i * 10]).filter(([w]) => w)]);
const EN_SCALE = new Map([['hundred', 100], ['thousand', 1000], ['lakh', 100000], ['million', 1000000]]);
// Hinglish: English number words said in Devanagari
for (const [w, n] of [['ज़ीरो', 0], ['जीरो', 0], ['वन', 1], ['टू', 2], ['थ्री', 3], ['फोर', 4], ['फ़ोर', 4], ['फाइव', 5],
  ['फ़ाइव', 5], ['सिक्स', 6], ['सेवन', 7], ['एट', 8], ['नाइन', 9], ['टेन', 10]]) HI_NUM.set(w, n);

// Letters said as their names. Only treated as a variable next to other maths (see resolve()).
const LETTER = new Map([
  ['एक्स', 'x'], ['ऐक्स', 'x'], ['एक्श', 'x'], ['वाई', 'y'], ['बाई', 'y'], ['य', 'y'], ['ज़ेड', 'z'], ['जेड', 'z'],
  ['ए', 'a'], ['ऐ', 'a'], ['बी', 'b'], ['सी', 'c'], ['डी', 'd'], ['एफ', 'f'], ['एफ़', 'f'], ['एच', 'h'], ['एल', 'l'],
  ['एम', 'm'], ['एन', 'n'], ['पी', 'p'], ['क्यू', 'q'], ['आर', 'r'], ['एस', 's'], ['टी', 't'], ['वी', 'v'],
]);
const LETTER_NAME_HI = { x: 'एक्स', y: 'वाई', z: 'ज़ेड', a: 'ए', b: 'बी', c: 'सी', d: 'डी', e: 'ई', f: 'एफ', g: 'जी',
  h: 'एच', i: 'आई', j: 'जे', k: 'के', l: 'एल', m: 'एम', n: 'एन', o: 'ओ', p: 'पी', q: 'क्यू', r: 'आर', s: 'एस', t: 'टी',
  u: 'यू', v: 'वी', w: 'डब्ल्यू' };

// Phrases, longest first. [words..., kind, value]
const PHRASES = [
  // whole-expression powers ("a plus b ka poora varg")
  [['का', 'पूरा', 'वर्ग'], 'whole', '2'], [['पूरा', 'वर्ग'], 'whole', '2'], [['का', 'पूरा', 'घन'], 'whole', '3'],
  [['whole', 'squared'], 'whole', '2'], [['whole', 'square'], 'whole', '2'], [['whole', 'cubed'], 'whole', '3'],
  [['होल', 'स्क्वेयर'], 'whole', '2'], [['होल', 'स्क्वेर'], 'whole', '2'], [['होल', 'स्क्वायर'], 'whole', '2'], [['होल', 'क्यूब'], 'whole', '3'],
  // roots
  [['का', 'वर्गमूल'], 'rootpost', '√'], [['का', 'स्क्वेयर', 'रूट'], 'rootpost', '√'], [['का', 'घनमूल'], 'rootpost', '∛'],
  [['the', 'square', 'root', 'of'], 'rootpre', '√'], [['square', 'root', 'of'], 'rootpre', '√'], [['square', 'root'], 'rootpre', '√'],
  [['स्क्वेयर', 'रूट', 'ऑफ'], 'rootpre', '√'], [['स्क्वेयर', 'रूट'], 'rootpre', '√'], [['स्क्वायर', 'रूट'], 'rootpre', '√'],
  [['the', 'cube', 'root', 'of'], 'rootpre', '∛'], [['cube', 'root', 'of'], 'rootpre', '∛'], [['वर्गमूल'], 'rootany', '√'],
  [['घनमूल'], 'rootany', '∛'], [['रूट'], 'rootpre', '√'],
  // powers
  [['का', 'वर्ग'], 'post', '²'], [['का', 'घन'], 'post', '³'], [['का', 'स्क्वेयर'], 'post', '²'],
  [['की', 'घात'], 'pow'], [['घात'], 'pow'], [['to', 'the', 'power', 'of'], 'pow'], [['to', 'the', 'power'], 'pow'],
  [['raised', 'to'], 'pow'], [['टू', 'द', 'पावर', 'ऑफ'], 'pow'], [['टू', 'द', 'पावर'], 'pow'], [['की', 'पावर'], 'pow'],
  [['squared'], 'post', '²'], [['cubed'], 'post', '³'], [['स्क्वेयर'], 'post', '²'], [['स्क्वेर'], 'post', '²'],
  [['स्क्वायर'], 'post', '²'], [['क्यूब'], 'post', '³'], [['वर्ग'], 'postonly', '²'], [['घन'], 'postonly', '³'],
  [['घंड'], 'postonly', '³'], [['square'], 'postonly', '²'], [['cube'], 'postonly', '³'],
  // brackets
  [['कोष्ठक', 'खोलो'], 'lp'], [['कोष्ठक', 'खुला'], 'lp'], [['कोष्ठक', 'शुरू'], 'lp'], [['ब्रैकेट', 'खोलो'], 'lp'],
  [['ब्रैकेट', 'ओपन'], 'lp'], [['open', 'bracket'], 'lp'], [['bracket', 'open'], 'lp'],
  [['कोष्ठक', 'बंद'], 'rp'], [['ब्रैकेट', 'बंद'], 'rp'], [['ब्रैकेट', 'क्लोज़'], 'rp'], [['ब्रैकेट', 'क्लोज'], 'rp'],
  [['close', 'bracket'], 'rp'], [['bracket', 'close'], 'rp'],
  // relations
  [['बराबर', 'नहीं'], 'op', '≠'], [['not', 'equal', 'to'], 'op', '≠'], [['is', 'equal', 'to'], 'op', '='],
  [['इज़', 'इक्वल', 'टू'], 'op', '='], [['इज', 'इक्वल', 'टू'], 'op', '='], [['इक्वल', 'टू'], 'op', '='],
  [['equal', 'to'], 'op', '='], [['equals'], 'op', '='], [['equal'], 'op', '='], [['बराबर'], 'op', '='],
  [['इक्वल्स'], 'op', '='], [['इक्वल'], 'op', '='], [['greater', 'than'], 'op', '>'], [['less', 'than'], 'op', '<'],
  [['ग्रेटर', 'दैन'], 'op', '>'], [['लेस', 'दैन'], 'op', '<'],
  [['is', 'less', 'than'], 'op', '<'], [['is', 'greater', 'than'], 'op', '>'],
  [['less', 'than', 'or', 'equal', 'to'], 'op', '≤'], [['less', 'than', 'or', 'equal'], 'op', '≤'],
  [['is', 'less', 'than', 'or', 'equal', 'to'], 'op', '≤'], [['greater', 'than', 'or', 'equal', 'to'], 'op', '≥'],
  [['greater', 'than', 'or', 'equal'], 'op', '≥'], [['is', 'greater', 'than', 'or', 'equal', 'to'], 'op', '≥'],
  [['लेस', 'दैन', 'ऑर', 'इक्वल', 'टू'], 'op', '≤'], [['ग्रेटर', 'दैन', 'ऑर', 'इक्वल', 'टू'], 'op', '≥'],
  [['इज़', 'लेस', 'दैन'], 'op', '<'], [['इज', 'लेस', 'दैन'], 'op', '<'], [['इज़', 'ग्रेटर', 'दैन'], 'op', '>'],
  [['इज', 'ग्रेटर', 'दैन'], 'op', '>'],
  // arithmetic
  [['प्लस', 'माइनस'], 'op', '±'], [['plus', 'minus'], 'op', '±'], [['plus', 'or', 'minus'], 'op', '±'],
  [['प्लस'], 'op', '+'], [['plus'], 'op', '+'], [['धन'], 'opweak', '+'], [['जोड़'], 'opweak', '+'],
  [['माइनस'], 'op', '−'], [['minus'], 'op', '−'], [['ऋण'], 'op', '−'], [['घटा'], 'opweak', '−'],
  [['गुणा'], 'op', '×'], [['गुणे'], 'op', '×'], [['गुना'], 'opweak', '×'], [['इंटू'], 'op', '×'], [['टाइम्स'], 'op', '×'],
  [['times'], 'op', '×'], [['into'], 'opweak', '×'], [['multiplied', 'by'], 'op', '×'], [['मल्टीप्लाइड', 'बाय'], 'op', '×'],
  [['divided', 'by'], 'op', '÷'], [['डिवाइडेड', 'बाय'], 'op', '÷'], [['भाग'], 'opweak', '÷'],
  [['बटा'], 'frac'], [['बता'], 'fracweak'], [['over'], 'frac'], [['ओवर'], 'frac'], [['upon'], 'frac'],
  [['अपॉन'], 'frac'], [['by'], 'fracweak'], [['बाय'], 'fracweak'],
  [['दशमलव'], 'dot'], [['point'], 'dot'], [['पॉइंट'], 'dot'], [['प्वाइंट'], 'dot'],
  // constants, units, functions
  [['पाई'], 'sym', 'π'], [['pi'], 'sym', 'π'], [['थीटा'], 'sym', 'θ'], [['theta'], 'sym', 'θ'],
  [['अल्फा'], 'sym', 'α'], [['alpha'], 'sym', 'α'], [['बीटा'], 'sym', 'β'], [['beta'], 'sym', 'β'],
  [['डिग्री'], 'unit', '°'], [['दिग्री'], 'unit', '°'], [['degrees'], 'unit', '°'], [['degree'], 'unit', '°'],
  [['प्रतिशत'], 'unit', '%'], [['परसेंट'], 'unit', '%'], [['percent'], 'unit', '%'],
  [['साइन'], 'fn', 'sin'], [['साइम'], 'fn', 'sin'], [['साइं'], 'fn', 'sin'], [['sin'], 'fn', 'sin'], [['sine'], 'fn', 'sin'],
  [['कॉस'], 'fn', 'cos'], [['कोस'], 'fn', 'cos'], [['cos'], 'fn', 'cos'], [['cosine'], 'fn', 'cos'],
  [['टैन'], 'fn', 'tan'], [['tan'], 'fn', 'tan'],
];
// Spellings the speech model really produces (math_bench, 2026-11-30)
for (const k of ['कोष्ठक', 'कोश्ठक', 'कोष्टक', 'कोस्ठक', 'कोस्टक']) {
  for (const o of ['खोलो', 'खुला', 'शुरू', 'ओपन']) PHRASES.push([[k, o], 'lp']);
  for (const c of ['बंद', 'बन्द', 'क्लोज़', 'क्लोज']) PHRASES.push([[k, c], 'rp']);
}
for (const e of ['वराबर', 'बरावर', 'बराबर्']) PHRASES.push([[e], 'op', '=']);
for (const [w, v] of [['बर्ग', '²'], ['बर्ब', '²'], ['वर्ब', '²'], ['वर्ग', '²'], ['घंड', '³'], ['स्क्वेर', '²'], ['स्क्वायर', '²'], ['क्यूब', '³']]) {
  PHRASES.push([['का', w], 'post', v]);
}
for (const w of ['बर्ग', 'बर्ब', 'वर्ब', 'स्क्वेयर']) PHRASES.push([['का', 'पूरा', w], 'whole', '2'], [['पूरा', w], 'whole', '2']);
// Hindi says a comparison after its second side: "एक्स पाँच से कम है" is x < 5, "एक्स पाँच के बराबर है"
// is x = 5 (relpost: resolve() checks both sides are maths, build() puts the sign between them).
for (const [ws, v, ve] of [[['कम', 'छोटा', 'छोटी', 'छोटे'], '<', '≤'],
  [['ज़्यादा', 'ज्यादा', 'अधिक', 'बड़ा', 'बड़ी', 'बड़े', 'बडा', 'बडी', 'बडे'], '>', '≥']]) {
  for (const w of ws) {
    PHRASES.push([['से', w], 'relpost', v], [['से', w, 'या', 'बराबर'], 'relpost', ve], [['से', w, 'या', 'उसके', 'बराबर'], 'relpost', ve]);
  }
}
PHRASES.push([['के', 'बराबर'], 'relpost', '='], [['के', 'बराबर', 'नहीं'], 'relpost', '≠']);
// Whisper writes ज़ / ड़ either as one character or with a separate nukta: compare both the same way
for (const p of PHRASES) p[0] = p[0].map((w) => w.normalize('NFC'));
for (const w of ['स्क्वायर', 'स्क्वेर']) {             // "स्क्वायर रूट ऑफ 144", "144 का स्क्वायर रूट"
  PHRASES.push([[w, 'रूट', 'ऑफ'], 'rootpre', '√'], [[w, 'रूट'], 'rootpre', '√'], [['का', w, 'रूट'], 'rootpost', '√']);
}

const BY_FIRST = new Map();
for (const p of PHRASES) {
  const k = p[0][0];
  if (!BY_FIRST.has(k)) BY_FIRST.set(k, []);
  BY_FIRST.get(k).push(p);
}
for (const list of BY_FIRST.values()) list.sort((a, b) => b[0].length - a[0].length);

const SUP = { 0: '⁰', 1: '¹', 2: '²', 3: '³', 4: '⁴', 5: '⁵', 6: '⁶', 7: '⁷', 8: '⁸', 9: '⁹', n: 'ⁿ', x: 'ˣ', y: 'ʸ',
  m: 'ᵐ', a: 'ᵃ', b: 'ᵇ', k: 'ᵏ', '−': '⁻', '-': '⁻', '+': '⁺' };
const UNSUP = Object.fromEntries(Object.entries(SUP).map(([k, v]) => [v, k === '-' ? '−' : k]));
const SUP_RE = /[⁰¹²³⁴⁵⁶⁷⁸⁹ⁿˣʸᵐᵃᵇᵏ⁻⁺]+/;

function sup(s) {
  const t0 = String(s).replace(/\s+/g, '');
  const t = /^\(.*\)$/.test(t0) && balancedInside(t0) ? t0.slice(1, -1) : t0;      // x^(n+1) -> xⁿ⁺¹
  return [...t].every((c) => SUP[c]) ? [...t].map((c) => SUP[c]).join('') : `^(${t})`;
}

const PUNCT = /[।॥,;:!?"'“”‘’]/g;

// Split "2x", "2AB", "x²", "3.5", "x+y" into tokens; lower-case Latin.
function rawTokens(text) {
  let s = String(text || '').replace(PUNCT, ' ');
  s = s.replace(/(\d)\.(?!\d)/g, '$1 ').replace(/(^|[^\d])\.(?!\d)/g, '$1 ');          // a full stop is not a decimal point
  s = s.replace(/([+\-−×÷=*/()<>≤≥±√%°])/g, ' $1 ');
  s = s.replace(/(^|\s)एका(?=\s|$)/g, '$1ए का');                                        // "एका वर्ग" = "ए का वर्ग"
  const out = [];
  for (const w of s.split(/\s+/).filter(Boolean)) {
    const m = w.match(/^(\d+(?:\.\d+)?)([a-zA-Z]+)$/);                                    // 2x, 2AB
    if (m) { out.push(m[1], ...splitLetters(m[2])); continue; }
    if (/^[a-zA-Z]{2,3}$/.test(w) && !isEnglishWord(w.toLowerCase())) { out.push(...splitLetters(w)); continue; }   // "ab", "AB"
    out.push(/^[a-zA-Z]+$/.test(w) ? w.toLowerCase() : w);
  }
  return out;
}
const splitLetters = (w) => [...w.toLowerCase()];
const EN_WORDS = new Set(['the', 'is', 'of', 'and', 'or', 'to', 'by', 'sin', 'cos', 'tan', 'pi', 'so', 'if', 'it', 'as',
  'an', 'at', 'be', 'we', 'in', 'on', 'are', 'its', 'has', 'not', 'two', 'one', 'six', 'ten', 'two', 'few', 'off', 'per',
  'can', 'all', 'get', 'put', 'let', 'add', 'sum', 'for', 'but', 'was', 'our', 'any']);
const isEnglishWord = (w) => EN_WORDS.has(w) || EN_NUM.has(w);

// Words -> typed tokens. kind: num var? letter word op opweak frac fracweak post postonly whole
// pow rootpre rootpost rootany lp rp dot sym unit fn
function typed(words) {
  const out = [];
  const nw = words.map((w) => w.normalize('NFC'));
  let i = 0;
  while (i < words.length) {
    const w = words[i];
    // numbers: digits, or a run of number words ("एक सौ अस्सी", "one hundred and forty four")
    const n = numberAt(words, i);
    if (n) { out.push({ k: 'num', v: n.v, src: words.slice(i, i + n.len).join(' ') }); i += n.len; continue; }
    const cands = BY_FIRST.get(nw[i]) || [];
    const hit = cands.find((p) => p[0].every((x, j) => nw[i + j] === x));
    if (hit) { out.push({ k: hit[1], v: hit[2], src: words.slice(i, i + hit[0].length).join(' ') }); i += hit[0].length; continue; }
    if ('+−-×÷=<>≤≥±*/'.includes(w) && w.length === 1) {
      const v = { '-': '−', '*': '×' }[w] || w;
      out.push(v === '/' ? { k: 'frac', src: w } : { k: 'op', v, src: w }); i++; continue;
    }
    if (w === '(') { out.push({ k: 'lp', src: w }); i++; continue; }
    if (w === ')') { out.push({ k: 'rp', src: w }); i++; continue; }
    if (w === '√') { out.push({ k: 'rootpre', v: '√', src: w }); i++; continue; }
    if (w === '°' || w === '%') { out.push({ k: 'unit', v: w, src: w }); i++; continue; }
    if (w === 'π') { out.push({ k: 'sym', v: 'π', src: w }); i++; continue; }
    if (/^[a-z]$/.test(w) && w !== 'i') { out.push({ k: 'letter', v: w, src: w }); i++; continue; }
    if (LETTER.has(w)) { out.push({ k: 'letter', v: LETTER.get(w), src: w }); i++; continue; }
    out.push({ k: 'word', src: w }); i++;
  }
  return out;
}

function numberAt(words, i) {
  const w = words[i];
  if (/^\d+(\.\d+)?$/.test(w)) return { v: w, len: 1 };
  // Hindi: [n] [सौ|हज़ार|लाख] [n] ...
  if (HI_NUM.has(w) || HI_SCALE.has(w)) {
    let total = 0, cur = 0, j = i, any = false;
    while (j < words.length) {
      const x = words[j];
      if (HI_SCALE.has(x) && (any || x === 'सौ')) { cur = (cur || 1) * HI_SCALE.get(x); if (HI_SCALE.get(x) >= 1000) { total += cur; cur = 0; } j++; any = true; continue; }
      if (HI_NUM.has(x) && x !== 'सौ' && (!any || cur % 100 === 0 || cur === 0)) {
        if (any && cur === 0 && total === 0) break;
        if (any && HI_NUM.get(x) >= 100) break;
        if (any && cur % 100 !== 0) break;
        cur += HI_NUM.get(x); any = true; j++;
        if (!HI_SCALE.has(words[j] || '')) break;
        continue;
      }
      break;
    }
    if (any) return { v: String(total + cur), len: j - i };
  }
  // English
  if (EN_NUM.has(w) || (EN_SCALE.has(w) && w === 'hundred')) {
    let total = 0, cur = 0, j = i, any = false;
    while (j < words.length) {
      const x = words[j];
      if (EN_NUM.has(x)) {
        const v = EN_NUM.get(x);
        if (any && cur % 10 !== 0 && v < 10) break;                   // "two three" = two numbers
        if (any && cur % 100 !== 0 && v >= 10 && cur % 100 >= 10) break;
        cur += v; any = true; j++; continue;
      }
      if (EN_SCALE.has(x) && any) {
        const s = EN_SCALE.get(x);
        if (s === 100) cur *= 100; else { total += cur * s; cur = 0; }
        j++; continue;
      }
      if (x === 'and' && any && EN_NUM.has(words[j + 1] || '') && cur % 100 === 0 && cur > 0) { j++; continue; }
      break;
    }
    if (any) return { v: String(total + cur), len: j - i };
  }
  return null;
}

const MATHY = new Set(['num', 'var', 'op', 'frac', 'post', 'whole', 'pow', 'rootpre', 'rootpost', 'lp', 'rp', 'dot', 'sym', 'unit', 'fn', 'relpost']);

// A relation word ("बराबर", "equal") is "=" only with maths beside it. In a sentence it stays a
// word: "दोनों कोण बराबर हैं" (the two angles are equal), "a square has four equal sides".
const REL = new Set(['=', '≠', '<', '>', '≤', '≥']);
const isDigits = (t) => t && t.k === 'num' && /^\d/.test(t.src);
const isNumWord = (t) => t && t.k === 'num' && !/^\d/.test(t.src);
function relationInSentence(toks, i) {
  const prev = toks[i - 1], next = toks[i + 1];
  const termL = (x) => x && (['letter', 'var', 'sym', 'rp', 'post', 'postonly', 'whole', 'unit', 'rootpost'].includes(x.k) || isDigits(x));
  const termR = (x) => x && (['letter', 'var', 'sym', 'lp', 'fn', 'rootpre', 'rootany'].includes(x.k) || isDigits(x));
  if (termL(prev) || termR(next) || (isNumWord(prev) && isNumWord(next))) return false;
  const opNear = (x) => x && (['frac', 'pow', 'dot'].includes(x.k) || (x.k === 'op' && !REL.has(x.v)));
  return ![toks[i - 2], prev, next, toks[i + 2]].some(opNear);
}

// Letters and weak words count as maths only next to other maths.
// "एक्स पाँच से कम है": a comparison said after its second side is maths only when both sides
// are maths (letter, number, bracket ...) and not "मेरी उम्र दस से कम है" / "पाँच मिनट से कम" /
// "दस से कम संख्याएँ"; two number words alone ("दो पाँच से कम") and "से कम नहीं" stay words.
const SIDE = new Set(['letter', 'var', 'sym', 'rp', 'post', 'whole', 'unit', 'rootpost', 'num']);
function relpostIsMaths(toks, i) {
  const a = toks[i - 2], b = toks[i - 1], next = toks[i + 1];
  if (!a || !b || !SIDE.has(a.k) || !SIDE.has(b.k) || (isNumWord(a) && isNumWord(b))) return false;
  return !(toks[i].v !== '≠' && next && next.src === 'नहीं');
}

function resolve(toks) {
  for (let i = 0; i < toks.length; i++) {
    if (toks[i].k === 'op' && REL.has(toks[i].v) && relationInSentence(toks, i)) toks[i].k = 'word';
    if (toks[i].k === 'relpost' && !relpostIsMaths(toks, i)) toks[i].k = 'word';
  }
  const strong = (t) => t && MATHY.has(t.k);
  for (let pass = 0; pass < 3; pass++) {
    for (let i = 0; i < toks.length; i++) {
      const t = toks[i];
      const prev = toks[i - 1], next = toks[i + 1];
      const near = [prev, next];
      // a letter is a variable next to maths, or before "square"/"cube" that maths follows ("x square plus 2x")
      if (t.k === 'letter' && (near.some((x) => strong(x) && x.k !== 'unit') || (next?.k === 'postonly' && strong(toks[i + 2])))) t.k = 'var';
      else if ((t.k === 'opweak' || t.k === 'fracweak') && strong(prev) && strong(next)
        && ['num', 'var', 'sym', 'rp'].includes(prev.k) && ['num', 'var', 'sym', 'lp', 'fn', 'rootpre'].includes(next.k)) {
        t.k = t.k === 'opweak' ? 'op' : 'frac';
      } else if (t.k === 'fracweak' && /^[ऀ-ॿ]+$/.test(t.src) && prev?.k === 'letter' && next?.k === 'letter') {
        t.k = 'frac';                    // "ए बाय बी" = a/b (the English "multiply a by b" stays words)
      } else if (t.k === 'postonly' && prev && ['num', 'var', 'sym', 'rp'].includes(prev.k)
        // "x वर्ग प्लस …" is x²; "एक वर्ग की भुजा" (a square's side), "पांच वर्ग सेंटीमीटर", "25 square cm" stay words
        && (next ? strong(next) : !isNumWord(prev))) t.k = 'post';
      else if (t.k === 'rootany') t.k = prev && ['num', 'var', 'sym', 'rp'].includes(prev.k) ? 'rootpost' : 'rootpre';
    }
  }
  for (const t of toks) {
    if (['letter', 'opweak', 'fracweak', 'postonly'].includes(t.k)) t.k = 'word';
  }
  // a number word alone among words stays a word ("एक बार", "दो मिनट"); digits stay digits
  for (let i = 0; i < toks.length; i++) {
    const t = toks[i];
    if (t.k === 'num' && !/^\d/.test(t.src) && ![toks[i - 1], toks[i + 1]].some((x) => x && MATHY.has(x.k) && x.k !== 'num')) t.k = 'word';
  }
  return toks;
}

// Build the notation. Items: {k:'term'|'op'|'word'|'open', s}
function build(toks) {
  const items = [];
  let pendRoot = null, pendFn = null, pendPow = false, pendFrac = false, pendDot = false, pendNeg = false;
  const lastTerm = () => (items.length && items[items.length - 1].k === 'term' ? items[items.length - 1] : null);
  const wrap = (s) => {
    const core = s.replace(/[²³⁰¹⁴⁵⁶⁷⁸⁹ⁿ⁺⁻ˣʸᵐᵃᵇᵏ]+$/u, '');      // "(a + b)²" is already one term
    return /^[\w\d.πθαβ²³⁰¹⁴⁵⁶⁷⁸⁹ⁿ√∛]+$/u.test(s) || /^\(.*\)$/.test(core) && balancedInside(core) ? s : `(${s})`;
  };

  function addTerm(s, joinable = true) {
    if (pendRoot) { s = pendRoot + wrap(s); pendRoot = null; }
    if (pendFn) { s = `${pendFn} ${s}`; pendFn = null; }
    if (pendNeg) { s = `−${s}`; pendNeg = false; }
    const last = lastTerm();
    if (last && pendPow) { last.s += sup(s); pendPow = false; return; }
    if (last && pendFrac) { last.s = `${wrap(last.s)}/${wrap(s)}`; last.den = !/\s/.test(s); pendFrac = false; return; }
    if (last && pendDot && /^\d+$/.test(last.s) && /^\d+$/.test(s)) { last.s += `.${s}`; pendDot = false; return; }
    pendPow = pendFrac = pendDot = false;
    // a letter right after a fraction's denominator joins it: "बटा दो ए" -> /2a
    if (last && joinable && last.den && /^[a-zπθαβ]/u.test(s) && !/\s/.test(s)) { last.s += s; return; }
    // juxtaposition: 2 x -> 2x, a b -> ab, π r -> πr (two plain numbers stay apart)
    if (last && joinable && last.join && !/^[\d−]/.test(s) && !/\s/.test(last.s)) { last.s += s; return; }
    items.push({ k: 'term', s, join: joinable });
  }

  // "एक्स वाई से कम" is x < y, not "xy": the term just before a relpost starts its own side
  // (a number in front of it still joins: "एक्स दो वाई से कम" is x < 2y)
  const ownSide = new Set();
  toks.forEach((t, r) => {
    if (t.k !== 'relpost') return;
    let b = r - 1;
    while (b > 0 && ['post', 'unit'].includes(toks[b].k)) b--;
    if (['var', 'sym'].includes(toks[b]?.k) && !(toks[b - 1]?.k === 'num' && SIDE.has(toks[b - 2]?.k))) ownSide.add(b);
  });

  for (let ti = 0; ti < toks.length; ti++) {
    const t = toks[ti];
    switch (t.k) {
      case 'num': addTerm(t.v); break;
      case 'var': addTerm(t.v, !ownSide.has(ti)); break;
      case 'sym': addTerm(t.v, !ownSide.has(ti)); break;
      case 'relpost': {
        // "x 5" + "से कम" -> "x < 5": the sign goes between the last two terms
        const n = items.length;
        if (n >= 2 && items[n - 1].k === 'term' && items[n - 2].k === 'term') items.splice(n - 1, 0, { k: 'op', s: t.v });
        else items.push({ k: 'word', s: t.src });
        pendPow = pendFrac = pendDot = false;
        break;
      }
      case 'post': { const l = lastTerm(); if (l) l.s += t.v; else items.push({ k: 'word', s: t.src }); break; }
      case 'unit': { const l = lastTerm(); if (l) { l.s += t.v; l.join = false; } else items.push({ k: 'word', s: t.src }); break; }
      case 'whole': {
        // back to the start of this side: the last '=' / word / open bracket
        let j = items.length - 1;
        while (j >= 0 && !(items[j].k === 'word' || items[j].k === 'open' || (items[j].k === 'op' && REL.has(items[j].s)))) j--;
        const span = items.splice(j + 1);
        if (!span.length) { items.push({ k: 'word', s: t.src }); break; }
        const inner = render(span);
        items.push({ k: 'term', s: (span.length === 1 ? wrap(inner) : `(${inner})`) + sup(t.v), join: false });
        break;
      }
      case 'pow': if (lastTerm()) pendPow = true; else items.push({ k: 'word', s: t.src }); break;
      case 'rootpost': { const l = lastTerm(); if (l) { l.s = t.v + wrap(l.s); l.join = false; } else pendRoot = t.v; break; }
      case 'rootpre': pendRoot = t.v; break;
      case 'fn': pendFn = t.v; break;
      case 'frac': if (lastTerm()) pendFrac = true; else items.push({ k: 'word', s: t.src }); break;
      case 'dot': if (lastTerm()) pendDot = true; else items.push({ k: 'word', s: t.src }); break;
      case 'op': {
        const prev = items[items.length - 1];
        if (t.v === '−' && (!prev || prev.k !== 'term')) { pendNeg = true; break; }          // "बराबर माइनस 4" -> = −4
        items.push({ k: 'op', s: t.v });
        break;
      }
      // A bracket keeps what came before it ("माइनस (x + 1)", "बटा (c − d)", "की घात (n + 1)",
      // "वर्गमूल …") for the whole bracket, not for the first term inside it.
      case 'lp':
        items.push({ k: 'open', pend: { pendRoot, pendFn, pendPow, pendFrac, pendNeg } });
        pendRoot = pendFn = null; pendPow = pendFrac = pendNeg = false;
        break;
      case 'rp': {
        let j = items.length - 1;
        while (j >= 0 && items[j].k !== 'open') j--;
        if (j < 0) { items.push({ k: 'word', s: t.src }); break; }
        const span = items.splice(j);
        const open = span.shift();
        ({ pendRoot, pendFn, pendPow, pendFrac, pendNeg } = open.pend);
        addTerm(`(${render(span)})`);
        break;
      }
      default: items.push({ k: 'word', s: t.src });
    }
  }
  // unclosed bracket: close it at the end
  while (items.some((x) => x.k === 'open')) {
    const j = items.map((x) => x.k).lastIndexOf('open');
    const span = items.splice(j); span.shift();
    items.push({ k: 'term', s: `(${render(span)})`, join: false });
  }
  return render(items);
}

// "(a + b)" is one bracket; "(a)(b)" is two
function balancedInside(s) {
  let d = 0;
  for (let i = 0; i < s.length; i++) {
    if (s[i] === '(') d++;
    else if (s[i] === ')') { d--; if (d === 0 && i < s.length - 1) return false; }
  }
  return d === 0;
}

function render(items) {
  return items.map((x) => (x.k === 'open' ? '(' : x.s)).join(' ').replace(/\s+/g, ' ').trim();
}

/** Spoken maths -> notation. Returns the same text (trimmed) when it holds no maths. */
export function toNotation(text) {
  const words = rawTokens(text);
  if (!words.length) return '';
  const toks = resolve(typed(words));
  if (!toks.some((t) => MATHY.has(t.k) && t.k !== 'num')) {
    // no operator, letter or symbol: her sentence as she said it (digits she said stay digits)
    return String(text || '').replace(/[।.]\s*$/, '').trim();
  }
  return build(toks);
}

/** True when the notation differs from plain words (something was converted). */
export function hasMath(notation) {
  return /[=+−×÷±√∛²³°%π/()<>≤≥≠θαβ⁰¹⁴⁵⁶⁷⁸⁹ⁿˣʸ^]|\d[a-z]|(^|\s)[a-z]($|\s)/.test(notation || '');
}

// ---- notation -> words (Kalam's read-back) -----------------------------------------------

const SPEAK = {
  hi: { '+': 'प्लस', '−': 'माइनस', '×': 'गुणा', '÷': 'भाग', '=': 'बराबर', '≠': 'बराबर नहीं', '±': 'प्लस माइनस',
    '<': 'से कम', '>': 'से ज़्यादा', '≤': 'से कम या बराबर', '≥': 'से ज़्यादा या बराबर',
    '/': 'बटा', '°': 'डिग्री', '%': 'प्रतिशत', π: 'पाई', θ: 'थीटा', α: 'अल्फा', β: 'बीटा',
    '(': 'कोष्ठक', ')': 'कोष्ठक बंद', sq: 'का वर्ग', cube: 'का घन', pow: 'की घात', wsq: 'का पूरा वर्ग', wcube: 'का पूरा घन',
    root: 'का वर्गमूल', croot: 'का घनमूल', sin: 'साइन', cos: 'कॉस', tan: 'टैन', dot: 'दशमलव', neg: 'माइनस' },
  en: { '+': 'plus', '−': 'minus', '×': 'times', '÷': 'divided by', '=': 'equals', '≠': 'is not equal to', '±': 'plus or minus',
    '<': 'is less than', '>': 'is greater than', '≤': 'is less than or equal to', '≥': 'is greater than or equal to',
    '/': 'by', '°': 'degrees', '%': 'percent', π: 'pi', θ: 'theta', α: 'alpha', β: 'beta',
    '(': 'bracket', ')': 'close bracket', sq: 'squared', cube: 'cubed', pow: 'to the power', wsq: 'whole squared', wcube: 'whole cubed',
    root: 'square root of', croot: 'cube root of', sin: 'sine', cos: 'cos', tan: 'tan', dot: 'point', neg: 'minus' },
};
const BINARY = new Set(['+', '−', '-', '±', '×', '÷']);
const HI_AFTER = new Set(['<', '>', '≤', '≥']);       // Hindi says these after the second side
const STARTS = new Set(['+', '−', '-', '±', '×', '÷', '=', '≠', '<', '>', '≤', '≥', '(', '/', '√', '∛']);

/** Notation -> words Kalam says ("x² + 2x = 8" -> "एक्स का वर्ग प्लस 2 एक्स, बराबर 8").
 * Pauses (commas) mark where a part ends, so similar lines sound different: "1/x + 2" is
 * "1 बटा एक्स, प्लस 2" and "1/(x + 2)" is "1 बटा कोष्ठक एक्स प्लस 2 कोष्ठक बंद"; a pause comes
 * after a fraction, a bracket, a root or a power (before the next + − × ÷ or =) and before an
 * "=" that ends a longer side. A power of more than one part is said in brackets ("xⁿ⁺¹": "एक्स की
 * घात कोष्ठक एन प्लस 1 कोष्ठक बंद", as she would say it). Hindi says < > ≤ ≥ after the second
 * side: "x < 5" is "एक्स, 5 से कम". */
export function mathSpeech(notation, lang = 'hi') {
  const W = SPEAK[lang] || SPEAK.hi;
  const L = (c) => (lang === 'hi' ? LETTER_NAME_HI[c] || c : c);
  const s = String(notation || '');
  // tokens: numbers, latin words (sin/cos/tan), single latin letters, superscript runs, symbols, other words
  const re = /(\d+(?:\.\d+)?)|(sin|cos|tan)(?![a-z])|([a-z]+)|([⁰¹²³⁴⁵⁶⁷⁸⁹ⁿˣʸᵐᵃᵇᵏ⁻⁺]+)|(\^\([^)]*\))|([+\-−×÷=≠±<>≤≥/°%πθαβ()√∛])|([^\s\da-z⁰¹²³⁴⁵⁶⁷⁸⁹ⁿˣʸᵐᵃᵇᵏ⁻⁺^+\-−×÷=≠±<>≤≥/°%πθαβ()√∛]+)/g;
  const toks = [];
  let m;
  while ((m = re.exec(s))) toks.push(m);
  // match brackets so "(a + b)²" can be said "a plus b, ka poora varg" without the bracket words
  const pair = new Map(), stack = [];
  toks.forEach((t, i) => { if (t[6] === '(') stack.push(i); else if (t[6] === ')' && stack.length) pair.set(stack.pop(), i); });
  const closeOf = new Map([...pair].map(([a, b]) => [b, a]));
  const supAfter = (i) => toks[i + 1] && (toks[i + 1][4] || toks[i + 1][5]);
  // the last token of the term starting at i: a bracket, or "4ac" / "x²" written together
  const termEnd = (i) => {
    let at = i;
    if (toks[at]?.[6] === '(' && pair.has(at)) { at = pair.get(at); return supAfter(at) ? at + 1 : at; }
    while (toks[at + 1] && toks[at + 1].index === toks[at].index + toks[at][0].length && !toks[at + 1][6]) at++;
    return at;
  };
  const out = [];
  const pause = () => { if (out.length && out[out.length - 1] !== ',') out.push(','); };
  const rootStack = [];                 // roots waiting for their term (Hindi says the root after it)
  const endsAt = new Set();             // where a fraction's bottom (or an English root's term) ends
  let ended = false;                    // a fraction, bracket, root or power just ended
  let sideOps = 0;                      // + − × ÷ on this side of the relation
  let afterRel = null;                  // Hindi "से कम", waiting for the second side
  const flushRel = () => { if (afterRel) { out.push(afterRel); afterRel = null; } };
  const powWords = (raw) => {
    const v = raw.startsWith('^') ? raw.slice(2, -1) : [...raw].map((c) => UNSUP[c] ?? c).join('');
    if (v === '2') return [W.sq];
    if (v === '3') return [W.cube];
    const parts = (v.match(/\d+(?:\.\d+)?|[a-z]|[^\s]/g) || []).map((c, k) => (/[a-z]/.test(c) ? L(c)
      : /^[−-]$/.test(c) ? (k === 0 ? W.neg : W['−']) : W[c] ?? c));
    const several = /[+−\-×÷/]/.test(v.replace(/^[−-]/, ''));
    return several ? [W.pow, W['('], ...parts, W[')']] : [W.pow, ...parts];
  };
  for (let i = 0; i < toks.length; i++) {
    const t = toks[i];
    const c = t[6];
    const prev = toks[i - 1];
    const unary = (c === '−' || c === '-') && (!prev || STARTS.has(prev[6]) || prev[7]);
    const binary = c && BINARY.has(c) && !unary;
    const rel = c && REL.has(c);
    if (afterRel && (rel || t[7] || (t[3] && (t[3].length > 3 || EN_WORDS.has(t[3]))))) flushRel();
    if ((binary || rel) && (ended || (rel && sideOps > 0))) pause();
    ended = false;
    if (binary) sideOps++;
    if (rel || t[7]) sideOps = 0;

    if (t[1]) out.push(t[1].replace('.', ` ${W.dot} `));
    else if (t[2]) out.push(W[t[2]]);
    else if (t[3]) out.push(...(t[3].length > 3 || EN_WORDS.has(t[3]) ? [t[3]] : [...t[3]].map(L)));
    else if (t[4] || t[5]) {
      const raw = t[4] || t[5];
      const whole = prev && prev[6] === ')' && closeOf.has(i - 1) && !(toks[closeOf.get(i - 1) - 1]?.[6] === '√');
      if (whole && (raw === '²' || raw === '³')) out.push(raw === '²' ? W.wsq : W.wcube);
      else out.push(...powWords(raw));
      ended = whole || !['²', '³'].includes(raw);
    } else if (c) {
      if (c === '√' || c === '∛') {
        const at = termEnd(i + 1);
        if (lang === 'hi') rootStack.push({ word: c === '√' ? W.root : W.croot, at });
        else { out.push(c === '√' ? W.root : W.croot); endsAt.add(at); }
        continue;
      }
      if (c === '(' && pair.has(i) && supAfter(pair.get(i)) && ['²', '³'].includes(toks[pair.get(i) + 1][0])) continue;
      if (c === ')' && closeOf.has(i) && supAfter(i) && ['²', '³'].includes(toks[i + 1][0])) { pause(); continue; }
      if (lang === 'hi' && HI_AFTER.has(c)) { pause(); afterRel = W[c]; continue; }
      if (c === '/') endsAt.add(termEnd(i + 1));
      out.push(unary ? W.neg : W[c] ?? c);
      if (c === ')') ended = true;
    } else if (t[7]) out.push(t[7]);
    if (endsAt.has(i)) ended = true;
    // a Hindi root goes after its term (and after the term's own power)
    while (rootStack.length && rootStack[rootStack.length - 1].at <= i && !(supAfter(i) && rootStack[rootStack.length - 1].at === i)) {
      out.push(rootStack.pop().word);
      ended = true;
    }
  }
  while (rootStack.length) out.push(rootStack.pop().word);
  flushRel();
  return out.join(' ').replace(/\s+,/g, ',').replace(/,+/g, ',').replace(/\s+/g, ' ').replace(/^,\s*|,\s*$/g, '').trim();
}

/** Text for reading a maths question aloud (symbols said as words; plain words untouched). */
export function speakQuestion(q, lang = 'hi') {
  return hasMath(q) ? mathSpeech(q, lang) : q;
}
