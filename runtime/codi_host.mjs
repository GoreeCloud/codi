// What Codi asks of the page or of Node. Part of every web build.
function codiHost({ write, input } = {}) {
  let mem, all, at = 0, taken;
  const line = { 1: '', 2: '' }, dec = new TextDecoder('utf-8', { ignoreBOM: true }), enc = new TextEncoder();
  const bytes = (p, n) => new Uint8Array(mem.buffer, p, n);
  const codi = {
    write(fd, p, n) {
      const parts = (line[fd] + dec.decode(bytes(p, n))).split('\n');
      line[fd] = parts.pop();
      for (const t of parts) write(fd, t);
    },
    clock_ms: () => performance.now(),
    number: (p, n) => Number(dec.decode(bytes(p, n))),
    seed: () => { const r = crypto.getRandomValues(new Uint32Array(2)); return r[0] * 2 ** 20 + (r[1] >>> 12); },
    ftoa(v, p) {
      let s = String(v);
      if (/^-?\d+$/.test(s)) s += '.0';
      if (Object.is(v, -0)) s = '-0.0';
      const b = enc.encode(s);
      bytes(p, b.length).set(b);
      return b.length;
    },
    // Typed input: the next line, or all that is left. Gives its size, -1 at the end, or -2 if there is no input at all.
    input_take(wantLine) {
      if (all === undefined) {
        const v = typeof input === 'function' ? input() : input;
        if (v === undefined || v === null) return -2;
        all = typeof v === 'string' ? enc.encode(v) : new Uint8Array(v.buffer ?? v, v.byteOffset ?? 0, v.byteLength);
      }
      if (wantLine && at >= all.length) return -1;
      let end = all.length, next = end;
      if (wantLine) { const i = all.indexOf(10, at); if (i >= 0) { end = i; next = i + 1; } }
      taken = all.subarray(at, end); at = next;
      return taken.length;
    },
    input_copy(p) { bytes(p, taken.length).set(taken); },
  };
  const flush = () => { for (const fd of [1, 2]) if (line[fd]) { write(fd, line[fd]); line[fd] = ''; } };
  return { codi, flush, dec, enc, use(m) { mem = m; } };
}
// The browser or Node ran out of stack, or the program reached outside its memory, which has the same cause.
const codiTooDeep = (e) => e instanceof RangeError || e instanceof WebAssembly.RuntimeError;
