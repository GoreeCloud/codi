// Runs a Codi web build in a browser or in Node. Usage in Node: node app.mjs
// `input` is what the program reads as typed input: text, bytes, or a function that gives one of them.
export async function runCodi(source, { write = (fd, text) => console.log(text), input } = {}) {
  const { codi, flush, use } = codiHost({ write, input });
  codi.exit = (code) => { flush(); throw Object.assign(new Error(`exit ${code}`), { codiExit: code }); };
  const { instance } = await WebAssembly.instantiate(source, { codi });
  use(instance.exports.memory);
  try { const code = instance.exports.codi_main() ?? 0; flush(); return code; } catch (e) {
    if ('codiExit' in e) return e.codiExit;
    if (!codiTooDeep(e)) throw e;
    flush(); write(2, 'codi: stopped: the calls went too deep'); return 101;
  }
}
if (typeof process !== 'undefined' && process.argv?.[1] && import.meta.url === new URL(`file://${process.argv[1]}`).href) {
  const fs = await import('node:fs');
  const input = () => { try { return fs.readFileSync(0); } catch { return new Uint8Array(); } };
  process.exitCode = await runCodi(fs.readFileSync(process.argv[1].replace(/\.mjs$/, '.wasm')), { input, write: (fd, t) => (fd === 2 ? process.stderr : process.stdout).write(t + '\n') });
}
