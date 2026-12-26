// Uses the Kotlin side of the notes library, on a desktop Java machine or on Android. The first argument is a folder for files.
import com.example.my_notes.*
import java.io.File
import java.util.concurrent.atomic.AtomicInteger
import kotlin.concurrent.thread

object Probe { @JvmStatic external fun blocks(): Long }
var done = 0
val bad = ArrayList<String>()
fun <T> same(what: String, got: T, want: T) { done++; if (got != want) bad.add("$what: got $got, wanted $want") }
fun fails(what: String, message: String, stopped: Boolean, f: () -> Any?) {
    done++
    try { f(); bad.add("$what: nothing was thrown") } catch (e: CodiException) { if (e.stopped != stopped || message !in e.message!!) bad.add("$what: got ${e.stopped}: ${e.message}") }
}
inline fun <reified E : Throwable> refuses(what: String, message: String, f: () -> Any?) {
    done++
    try { f(); bad.add("$what: nothing was thrown") } catch (e: Throwable) { if (e !is E || message !in (e.message ?: "")) bad.add("$what: got $e") }
}

fun main(args: Array<String>) {
    Notes.nothing(); System.loadLibrary("probe")
    val android = System.getProperty("java.vendor.url")?.contains("android") == true
    same("add", Notes.add(2, 3), 5L); same("large", Notes.add(1L shl 62, (1L shl 62) - 1), Long.MAX_VALUE); same("negative", Notes.add(Long.MIN_VALUE, 0), Long.MIN_VALUE)
    same("half", Notes.half(5.0), 2.5); same("NaN", Notes.half(Double.NaN).isNaN(), true); same("both", Notes.both(true, true), true); same("both", Notes.both(true, false), false); same("nothing", Notes.nothing(), Unit)
    for (s in listOf("", "plain", "grüße 名前 🙂", "a\u0000b", "\ufeffmark", "x".repeat(300000), "🙂".repeat(5000))) same("echo ${s.take(9)}", Notes.echo(s), s)
    same("first half of a character", Notes.echo("a\ud800b🙂"), "a\ufffdb🙂"); same("second half", Notes.echo("🙂\udc00"), "🙂\ufffd"); same("at the end", Notes.echo("a\ud83d"), "a\ufffd")
    same("shout", Notes.shout("hi"), "hi!"); same("number", Notes.number("41"), 41L); same("reserved names", Notes.keep(7, "", false), 7L)
    same("hash", File(args[0], "abc").let { it.writeText("abc"); Notes.sha256(it.path) }, "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"); fails("no file", "nowhere", false) { Notes.sha256("nowhere") }
    fails("fail", "'x1' is not a whole number", false) { Notes.number("x1") }; fails("other letters", "'grün🙂' is not a whole number", false) { Notes.number("grün🙂") }; fails("check", "-1 is below zero", false) { Notes.check(-1) }; same("check", Notes.check(1), Unit)
    fails("overflow", "line 7: integer overflow", true) { Notes.add(Long.MAX_VALUE, 1) }; fails("deep", "division by zero", true) { Notes.deep(5) }; same("still right afterwards", Notes.hello(), "hello")
    fails("no title", "the first line has to be a title", false) { Book.parse("") }
    val b = Book.parse("Trip\nbread\nmap"); b.addLine("socks"); same("size", b.size(), 3L); same("line", b.line(2), "socks"); same("title", b.title(), "Trip")
    fails("line 9", "index outside the list", true) { b.line(9) }; val j = b.joined(b); same("joined", j.size(), 6L)
    same("take_all from itself", b.takeAll(b), 3L); same("line", b.line(5), "socks'"); b.swap(j); same("swapped", b.title(), "TripTrip"); fails("swap with itself", "are the same value", true) { b.swap(b) }
    fails("break_off", "index outside the list", true) { b.breakOff() }; same("still usable", b.size(), 7L)
    val m = b.busy(4); b.close(); b.close(); same("a mood outlives its book", m.level(), 11L)
    refuses<IllegalStateException>("used after close", "this Book was already closed") { b.size() }; refuses<IllegalStateException>("passed after close", "already closed") { j.joined(b) }; refuses<IllegalArgumentException>("made by hand", "a Book is made by the library's own functions") { Book(1L) }
    m.close(); j.close(); same("use", Book.new("t").use { it.title() }, "t")
    if (!android) refuses<NullPointerException>("null from Java", "text") { Notes::class.java.getMethod("shout", String::class.java).let { f -> try { f.invoke(Notes, null) } catch (e: java.lang.reflect.InvocationTargetException) { throw e.cause!! } } }
    Notes.say("one\ntwo ${"grün🙂".repeat(if (android) 600 else 1)}"); same("no typed input", Notes.ask(), "nothing"); same("no typed input", Notes.askAll(), "")

    // Memory. A stop leaves some behind on purpose, so counting starts here.
    val before = Probe.blocks()
    for (i in 0 until 20000) { Book.parse("t$i\nline").use { it.addLine("more"); it.line(0); try { Notes.number("x") } catch (e: CodiException) { } } }
    same("20,000 rounds give all memory back", Probe.blocks(), before)
    // The list holds on to them while they are counted. Otherwise some could be gone already.
    fun leave(): Long { val all = List(500) { Book.new("left") }; val n = Probe.blocks() - before; same("all are there", all.sumOf { it.size() }, 0L); return n }
    val left = leave()
    for (i in 0 until 100) { if (Probe.blocks() - before < 10) break; Runtime.getRuntime().gc(); System.runFinalization(); Thread.sleep(20); Book.new("sweeps up").close() }
    same("forgotten ones were there", left > 500, true); same("and are released", Probe.blocks() - before < 10, true)

    // Threads that share a value, and one that closes it under the others.
    val shared = Book.new("shared"); val strange = AtomicInteger(); val closed = AtomicInteger()
    List(6) { t -> thread { for (i in 0 until 2000) { shared.addLine("$t"); if (Notes.shout("$t.$i") != "$t.$i!") strange.incrementAndGet(); try { Notes.number("no") } catch (e: CodiException) { if ("'no'" !in e.message!!) strange.incrementAndGet() } } } }.forEach { it.join() }
    same("lines from six threads", shared.size(), 12000L)
    val work = List(4) { thread { try { while (true) shared.line(5) } catch (e: IllegalStateException) { closed.incrementAndGet() } catch (e: Throwable) { strange.incrementAndGet() } } }
    Thread.sleep(50); shared.close(); work.forEach { it.join() }; same("closed under four threads", closed.get(), 4); same("nothing strange", strange.get(), 0)
    println("$done checks in Kotlin, ${bad.size} failed"); bad.forEach { println("BAD $it") }
}
