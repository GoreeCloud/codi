// Renders every case with the web build and prints what differs.
import { readFileSync } from 'node:fs';
const { load, CodiError } = await import(process.argv[2]); const g = await load(); let n = 0, bad = 0;
for (const c of JSON.parse(readFileSync(process.argv[3], 'utf8'))) {
  let got; try { const d = g.Document.read(c.source); got = d.page(); for (let i = 0; i < d.parts(); i++) got += `${d.partName(i)} ${d.partFrom(i)}..${d.partTo(i)}\n`; if (!got.includes(d.body())) got = 'the body is not in the page'; d.free(); } catch (e) { if (!(e instanceof CodiError) || e.stopped) throw e; got = `error: ${e.message}`; }
  n++; if (got !== c.want) { bad++; console.log(`DIFFERENT ${JSON.stringify(c.source)}\n${got}`); }
}
console.log(`${n} documents in JavaScript, ${bad} different`);
