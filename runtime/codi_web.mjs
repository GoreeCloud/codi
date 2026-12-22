// Runs a Codi web build in a browser or in Node. Usage in Node: node app.mjs
export async function runCodi(source, { write = (fd, text) => console.log(text) } = {}) {
  let mem;
  const line = { 1: '', 2: '' }, dec = new TextDecoder(), enc = new TextEncoder();
  const flush = (fd) => { if (line[fd]) { write(fd, line[fd]); line[fd] = ''; } };
  const codi = {
    write(fd, p, n) {
      const parts = (line[fd] + dec.decode(new Uint8Array(mem.buffer, p, n))).split('\n');
      line[fd] = parts.pop();
      for (const t of parts) write(fd, t);
    },
    exit(code) { flush(1); flush(2); throw Object.assign(new Error(`exit ${code}`), { codiExit: code }); },
    clock_ms: () => performance.now(),
    number: (p, n) => Number(dec.decode(new Uint8Array(mem.buffer, p, n))),
    seed: () => { const r = crypto.getRandomValues(new Uint32Array(2)); return r[0] * 2 ** 20 + (r[1] >>> 12); },
    ftoa(v, p) {
      let s = String(v);
      if (/^-?\d+$/.test(s)) s += '.0';
      if (Object.is(v, -0)) s = '-0.0';
      const b = enc.encode(s);
      new Uint8Array(mem.buffer).set(b, p);
      return b.length;
    },
  };
  const { instance } = await WebAssembly.instantiate(source, { codi });
  mem = instance.exports.memory;
  try { const code = instance.exports.codi_main() ?? 0; flush(1); flush(2); return code; } catch (e) { if ('codiExit' in e) return e.codiExit; throw e; }
}
if (typeof process !== 'undefined' && process.argv?.[1] && import.meta.url === new URL(`file://${process.argv[1]}`).href) {
  const fs = await import('node:fs');
  process.exitCode = await runCodi(fs.readFileSync(process.argv[1].replace(/\.mjs$/, '.wasm')), { write: (fd, t) => (fd === 2 ? process.stderr : process.stdout).write(t + '\n') });
}
