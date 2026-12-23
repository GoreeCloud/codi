// Renders every case with the Kotlin side of the library, on a desktop Java machine or on Android. The argument is a folder
// with 0.in and 0.out, 1.in and 1.out, and so on.
import com.example.gmd.*
import java.io.File
import kotlin.concurrent.thread

fun answer(t: String): String = try {
    Document.read(t).use { d -> d.page() + (0 until d.parts()).joinToString("") { "${d.partName(it)} ${d.partFrom(it)}..${d.partTo(it)}\n" } }
} catch (e: CodiException) { if (e.stopped) throw e else "error: ${e.message}" }
fun main(args: Array<String>) {
    val all = generateSequence(0) { it + 1 }.map { File(args[0], "$it.in") to File(args[0], "$it.out") }.takeWhile { it.first.exists() }.map { it.first.readText() to it.second.readText() }.toList(); var bad = 0
    for ((t, want) in all) { val got = answer(t); if (got != want) { bad++; println("DIFFERENT ${t.take(200)}\n${got.take(600)}") } }
    val strange = java.util.concurrent.atomic.AtomicInteger(); List(4) { thread { for ((t, want) in all) if (answer(t) != want) strange.incrementAndGet() } }.forEach { it.join() }
    println("${all.size} documents in Kotlin, $bad different, and ${strange.get()} from four threads")
}
