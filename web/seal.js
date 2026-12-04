// The seal code on the answer sheet (server/store.py seal_code): the first 16 hex characters of the
// hash of the exam's "finished" log entry, shown as XXXX-XXXX-XXXX-XXXX. The invigilator writes it on
// the attendance sheet when the exam ends; typing that code back later tells whether the exam's
// record on this laptop is still the one that was sealed.

const HEX = /[^0-9a-f]/g;

/** Only the hex characters, lower case: "3f9a-12C4 …" -> "3f9a12c4…". */
export function sealDigits(s) {
  return String(s ?? '').toLowerCase().replace(HEX, '');
}

/**
 * Compare the code written at the exam with this sheet's seal.
 * @returns {'match'|'mismatch'|'short'} 'short' when fewer than 16 hex characters were typed
 * (a longer paste, such as the whole 64-character fingerprint of that entry, is fine).
 */
export function checkSeal(seal, typed) {
  const want = sealDigits(seal);
  const got = sealDigits(typed);
  if (!want || got.length < want.length) return 'short';
  return got.slice(0, want.length) === want ? 'match' : 'mismatch';
}
