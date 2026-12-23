// Only checked, never run: what TypeScript has to accept, and what it has to refuse.
import { load, CodiError, type Notes, type Book, type Mood } from './notes.mjs';
const n: Notes = await load(); const page: Notes = await load('/notes.wasm', { print: (t, e) => { t.length; e === true; }, input: 'x' });
const sum: bigint = n.add(1n, 2); const half: number = n.half(1); const yes: boolean = n.both(true, false); const text: string = n.shout('a');
const c: Book = n.Book.new('t'); c.free(); const b: Book = n.Book.parse('t'); b.addLine('x'); const m: Mood = b.busy(3); const all: Book = b.joined(b); b.free(); page.nothing();
try { n.check(-1); } catch (e) { if (e instanceof CodiError) { const s: boolean = e.stopped; s; } }
// @ts-expect-error text is not a number
n.add('1', 2n);
// @ts-expect-error the result is a bigint
const wrong: number = n.add(1n, 2n);
// @ts-expect-error a parameter is missing
b.addLine();
// @ts-expect-error there is no such function
n.missing();
// @ts-expect-error a mood is not a book
b.joined(m);
// @ts-expect-error a method, not a function of the library
n.Book.size();
// @ts-expect-error it is a function, not a class
new n.Book('t');
// @ts-expect-error the library can't be changed
n.Book = n.Book;
export { sum, half, yes, text, all, wrong };
