// Reads [{id, kind, ref, hyp}] JSON on stdin, prints [{id, ok, want, got}] using the
// app's own parsers (web/lang.js), so the model comparison judges replies and commands
// exactly the way the app would.
import { parseReply, parseCommand } from '../web/lang.js';

const rows = JSON.parse(await new Promise((res) => {
  let s = '';
  process.stdin.on('data', (d) => { s += d; });
  process.stdin.on('end', () => res(s));
}));

const out = rows.map((r) => {
  if (r.kind === 'reply') {
    const want = parseReply(r.ref), got = parseReply(r.hyp);
    return { id: r.id, want, got, ok: want === got };
  }
  const w = parseCommand(r.ref), g = parseCommand(r.hyp);
  const want = w ? w.cmd : null, got = g ? g.cmd : null;
  return { id: r.id, want, got, ok: want === got };
});
process.stdout.write(JSON.stringify(out));
