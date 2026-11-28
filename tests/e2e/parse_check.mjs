// parse_check.mjs: run the app's own parsers (web/lang.js) over transcripts.
// Used by run_all.py to tell, for each thing the ear heard, whether the app would have
// understood it as the reply / command the student meant.
//   node tests/e2e/parse_check.mjs <in.json> <out.json>
// in.json: [{text}] -> out.json: [{text, reply, command, first, wake}]
import { readFileSync, writeFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const lang = await import(pathToFileURL(resolve(here, '../../web/lang.js')).href);
const items = JSON.parse(readFileSync(process.argv[2], 'utf8'));
const out = items.map(({ text }) => {
  const toks = lang.tokens(text || '');
  return {
    text,
    reply: lang.parseReply(text || ''),
    command: lang.parseCommand(text || ''),
    first: toks[0] ?? null,
    wake: toks.length ? lang.isWakeWord(toks[0]) : false,
    // a first word one edit away from कलम/kalam that the app still did not accept
    near_wake: toks.length ? ['कलम', 'kalam', 'qalam', 'calm', 'column'].some((k) => lang.editDistance(lang.normalize(toks[0]), lang.normalize(k)) <= 1) : false,
  };
});
writeFileSync(process.argv[3], JSON.stringify(out, null, 1));
