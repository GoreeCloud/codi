// The same plans in Node, where tasks run one after another.
import { readFileSync } from 'node:fs';
const { load, CodiError } = await import(process.argv[2]); const lib = await load();
for (const plan of readFileSync(0, 'utf8').split('\n').filter(Boolean)) {
  try { console.log(`0 ${lib.run(plan)}`); } catch (e) { if (!(e instanceof CodiError)) throw e; console.log(`${e.stopped ? 2 : 1} ${e.message}`); }
}
