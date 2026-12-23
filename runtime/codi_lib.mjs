/** A failure that Codi code reported, or (with `stopped`) a mistake that it ran into, such as an overflow. */
export class CodiError extends Error {
  constructor(message, stopped = false) { super(message); this.name = 'CodiError'; this.stopped = stopped; }
}
const codiMin = -(2n ** 63n), codiMax = 2n ** 63n - 1n;
async function codiLibrary(url, source, { print = (text, error) => (error ? console.error : console.log)(text), input } = {}) {
  const { codi, dec, enc, use } = codiHost({ write: (fd, t) => print(t, fd === 2), input });
  let x, busy = false;
  codi.stop = (p, n) => { throw new CodiError(dec.decode(new Uint8Array(x.memory.buffer, p, n)), true); };
  source ??= url;
  if (typeof source === 'string') source = new URL(source, typeof location === 'undefined' ? url : location.href);
  if (source instanceof URL) source = source.protocol === 'file:' ? await (await import('node:fs/promises')).readFile(source) : await fetch(source);
  if (typeof Response !== 'undefined' && source instanceof Response) { if (!source.ok) throw new Error(`can't load ${source.url}: ${source.status}`); source = await source.arrayBuffer(); }
  const made = await WebAssembly.instantiate(source, { codi }); x = (made.instance ?? made).exports; use(x.memory);

  // Runs something inside Codi. If it is cut short, the stack goes back to where it was.
  const enter = (work) => {
    if (busy) throw new CodiError('Codi was called again before the first call was done', true);
    const top = x.__stack_pointer.value; busy = true;
    try { return work(); } catch (e) {
      x.__stack_pointer.value = top; x.codi_reset();
      throw !(e instanceof CodiError) && codiTooDeep(e) ? new CodiError('stopped: the calls went too deep', true) : e;
    } finally { busy = false; }
  };
  const wrong = (label, want, v) => { throw new TypeError(`${label} has to be ${want}, not ${v === null ? 'null' : typeof v}`); };
  const check = {
    int(v, label) {
      if (typeof v === 'number') { if (!Number.isSafeInteger(v)) throw new RangeError(`${label} has to be a whole number; use a bigint for large ones`); return BigInt(v); }
      if (typeof v !== 'bigint') wrong(label, 'a bigint or a whole number', v);
      if (v < codiMin || v > codiMax) throw new RangeError(`${label} does not fit in 64 bits`);
      return v;
    },
    float: (v, label) => typeof v === 'number' ? v : wrong(label, 'a number', v),
    bool: (v, label) => typeof v === 'boolean' ? +v : wrong(label, 'true or false', v),
    text: (v, label) => typeof v === 'string' ? enc.encode(v) : wrong(label, 'a string', v),
  };
  /** The JavaScript side of a Codi struct or enum. The value itself stays in Codi's memory. */
  const type = (name, free) => {
    const key = {}, gone = new FinalizationRegistry((p) => enter(() => x[free](p))); let look;
    const Handle = class {
      #at;
      static { look = (v, label) => { if (typeof v !== 'object' || v === null || !(#at in v)) wrong(label, `a ${name} from this library`, v); if (!v.#at) throw new CodiError(`this ${name} was already released`); return v.#at; }; }
      constructor(k, at) { if (k !== key) throw new TypeError(`a ${name} is made by the library's own functions`); this.#at = at; gone.register(this, at, this); }
      free() { if (!this.#at) return; const p = this.#at; enter(() => x[free](p)); this.#at = 0; gone.unregister(this); }
    };
    Object.defineProperty(Handle, 'name', { value: name });
    return { look, make: (at) => new Handle(key, at), methods(all) { for (const [n, f] of Object.entries(all)) Object.defineProperty(Handle.prototype, n, { value(...a) { return f(this, ...a); }, configurable: true, writable: true }); } };
  };
  /** A JavaScript function for an exported one. `params` are [name, kind], where a kind is a word above or a type. */
  const fn = (name, params, result) => (...args) => {
    const texts = []; let size = 48; // room for the result and the error
    const vals = params.map(([label, kind], i) => {
      if (typeof kind !== 'string') return kind.look(args[i], label);
      const v = check[kind](args[i], label); if (kind !== 'text') return v;
      const t = { at: size, bytes: v }; size += 24; texts.push(t); return t;
    });
    for (const t of texts) { t.data = size; size += (t.bytes.length + 7) & ~7; }
    return enter(() => {
      const base = x.codi_alloc(size);
      try {
        let view = new DataView(x.memory.buffer); new Uint8Array(x.memory.buffer, base, 48).fill(0);
        for (const t of texts) {
          view.setUint32(base + t.at, base + t.data, true); view.setBigInt64(base + t.at + 8, BigInt(t.bytes.length), true); view.setUint32(base + t.at + 16, 0, true);
          new Uint8Array(x.memory.buffer, base + t.data, t.bytes.length).set(t.bytes);
        }
        const code = x[name](...vals.map((v) => v?.bytes ? base + v.at : v), ...(result ? [base] : []), base + 24);
        view = new DataView(x.memory.buffer);
        const text = (p) => { const s = dec.decode(new Uint8Array(x.memory.buffer, view.getUint32(p, true), Number(view.getBigInt64(p + 8, true)))); x.codi_text_free(p); return s; };
        if (code) throw new CodiError(text(base + 24), code === 2);
        switch (result) {
          case null: return undefined;
          case 'int': return view.getBigInt64(base, true);
          case 'float': return view.getFloat64(base, true);
          case 'bool': return view.getUint8(base) !== 0;
          case 'text': return text(base);
          default: return result.make(view.getUint32(base, true));
        }
      } finally { x.codi_free(base); }
    });
  };
  return { type, fn, x };
}
