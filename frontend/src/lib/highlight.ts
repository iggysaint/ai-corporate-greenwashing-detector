/** Finds the words a claim and a quoted passage have in common, so a reader can see why they were paired. */

const COMMON = new Set(
  "about above across after also although among annual been before being below between both company could does during each every from have having here into itself least less like made make many more most much must only other over same shall should since some such than that their them then there these they this those through towards under until upon very were what when where which while will with within without would year years".split(
    " ",
  ),
);

const TOKEN = /\d+(?:[.,]\d+)*%?|[\p{L}][\p{L}'’-]*/gu;

/** Crude singular/tense folding: "emissions" matches "emission", "reduced" matches "reduce". */
function key(token: string): string | null {
  const t = token.toLowerCase();
  if (/^\d/.test(t)) return t.replace(/%$/, "");
  if (t.length < 4 || COMMON.has(t)) return null;
  return t.replace(/(?:ing|ed|es|s|e)$/, "");
}

export interface Segment {
  text: string;
  shared: boolean;
}

export function highlightShared(claim: string, passage: string): Segment[] {
  const wanted = new Set<string>();
  for (const [t] of claim.matchAll(TOKEN)) {
    const k = key(t);
    if (k) wanted.add(k);
  }
  const out: Segment[] = [];
  const push = (text: string, shared: boolean) => {
    if (!text) return;
    const last = out[out.length - 1];
    if (last && last.shared === shared) last.text += text;
    else out.push({ text, shared });
  };
  let at = 0;
  for (const m of passage.matchAll(TOKEN)) {
    push(passage.slice(at, m.index), false);
    const k = key(m[0]);
    push(m[0], k !== null && wanted.has(k));
    at = m.index + m[0].length;
  }
  push(passage.slice(at), false);
  return out;
}
