// Uses the web build of the notes library in Node or a browser. `test(notes, CodiError, load)` gives a list of problems.
export async function test({ load, CodiError }, open) {
  const bad = []; let done = 0;
  const is = (what, got, want) => { done++; if (!(Object.is(got, want))) bad.push(`${what}: got ${String(got)}, wanted ${String(want)}`); };
  const fails = (what, kind, stopped, message, f) => { done++; try { f(); bad.push(`${what}: nothing was thrown`); } catch (e) { if (e.constructor !== kind || (kind === CodiError && e.stopped !== stopped) || !e.message.includes(message)) bad.push(`${what}: got ${e.name} ${e.stopped}: ${e.message}`); } };
  const n = await open();
  is('add', n.add(2n, 3), 5n); is('large', n.add(2n ** 62n, 2n ** 62n - 1n), 2n ** 63n - 1n); is('negative', n.add(-(2n ** 63n), 0n), -(2n ** 63n));
  is('half', n.half(5), 2.5); is('NaN', n.half(NaN), NaN); is('both', n.both(true, true), true); is('both', n.both(true, false), false); is('nothing', n.nothing(), undefined);
  for (const s of ['', 'plain', 'grüße 名前 🙂', 'a\0b', '\ufeffmark', 'x'.repeat(300000)]) is(`echo ${s.slice(0, 9)}`, n.echo(s), s);
  is('half a character', n.echo('a\ud800b'), 'a\ufffdb'); is('shout', n.shout('hi'), 'hi!'); is('number', n.number('41'), 41n); is('reserved names', n.keep(7n, '', false), 7n);
  fails('fail', CodiError, false, "'x1' is not a whole number", () => n.number('x1')); fails('check', CodiError, false, '-1 is below zero', () => n.check(-1));
  fails('overflow', CodiError, true, 'line 7: integer overflow', () => n.add(2n ** 63n - 1n, 1n)); fails('deep', CodiError, true, 'division by zero', () => n.deep(5));
  for (let i = 0; i < 3; i++) fails('far too deep', CodiError, true, 'the calls went too deep', () => n.fall(1n << 40n, 'x'));
  is('still right afterwards', n.hello(), 'hello'); is('the data is untouched', n.shout('ok'), 'ok!');
  for (const [v, k] of [['1', TypeError], [1.5, RangeError], [2 ** 60, RangeError], [2n ** 63n, RangeError], [undefined, TypeError], [null, TypeError]]) fails(`Int from ${typeof v} ${v}`, k, 0, 'a has to be'.slice(0, 2), () => n.add(v, 1n));
  fails('a number for text', TypeError, 0, 'text has to be a string, not number', () => n.shout(5)); fails('text for a Bool', TypeError, 0, 'a has to be true or false', () => n.both('yes', true)); fails('a bigint for a Float', TypeError, 0, 'x has to be a number', () => n.half(1n));
  fails('no title', CodiError, false, 'the first line has to be a title', () => n.Book.parse(''));
  const b = n.Book.parse('Trip\nbread\nmap'); b.addLine('socks'); is('size', b.size(), 3n); is('line', b.line(2), 'socks'); is('title', b.title(), 'Trip');
  fails('line 9', CodiError, true, 'index outside the list', () => b.line(9)); const j = b.joined(b); is('joined', j.size(), 6n);
  is('take_all from itself', b.takeAll(b), 3n); is('line', b.line(5), "socks'"); b.swap(j); is('swapped', b.title(), 'TripTrip'); fails('swap with itself', CodiError, true, 'are the same value', () => b.swap(b));
  fails('break_off', CodiError, true, 'index outside the list', () => b.breakOff()); is('still usable', b.size(), 7n);
  const m = b.busy(4); b.free(); b.free(); is('a mood outlives its book', m.level(), 11n);
  fails('used after free', CodiError, false, 'this Book was already released', () => b.size()); fails('passed after free', CodiError, false, 'already released', () => j.joined(b));
  fails('a mood for a book', TypeError, 0, 'other has to be a Book from this library', () => j.joined(m)); fails('null for a book', TypeError, 0, 'not null', () => j.joined(null)); fails('made by hand', TypeError, 0, "made by the library's own functions", () => new j.constructor()); fails('borrowed method', TypeError, 0, 'has to be a Book', () => j.size.call({}));
  const other = await open(); const o = other.Book.new('elsewhere'); fails('a book from another copy', TypeError, 0, 'from this library', () => j.joined(o)); o.free();
  m.free(); j.free();
  // What it prints and reads goes through the options.
  const seen = []; const p = await open({ print: (t, e) => seen.push(`${e}:${t}`), input: 'first\nsecond\nrest\nof it' }); p.say('one\ntwo'); is('print', seen.join('|'), 'false:one|false:two|true:problem');
  is('read_line', p.ask(), 'first'); is('read_line', p.ask(), 'second'); is('read_input', p.askAll(), 'rest\nof it'); is('at the end', p.ask(), 'nothing'); is('read_input at the end', p.askAll(), '');
  const q = await open({ input: () => new Uint8Array([104, 195, 164, 10]) }); is('bytes', q.ask(), 'hä'); is('nothing left', q.ask(), 'nothing'); fails('no input', CodiError, false, 'this page gave the program no typed input', () => n.askAll()); is('no line', n.ask(), 'nothing');
  let inner; const r = await open({ print: () => { try { r.hello(); } catch (e) { inner = e; } } }); r.say('x'); is('called again from print', inner?.message, 'Codi was called again before the first call was done'); is('and it goes on', r.hello(), 'hello');
  const t = await open({ print: () => { throw new SyntaxError('mine'); } }); fails('an error in print comes through', SyntaxError, 0, 'mine', () => t.say('x')); is('and it goes on', t.hello(), 'hello');
  is('frozen', Object.isFrozen(n) && Object.isFrozen(n.Book), true);
  return { done, bad };
}
