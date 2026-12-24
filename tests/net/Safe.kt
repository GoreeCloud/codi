// Runs the library of safe.codi for `tests/safety.py`. Each line is a question: the name of a function and what it gets, in hexadecimal digits.
import com.example.safe.*

private fun hex(b: ByteArray) = b.joinToString("") { "%02x".format(it) }
private fun text(t: String) = String(ByteArray(t.length / 2) { t.substring(2 * it, 2 * it + 2).toInt(16).toByte() }, Charsets.UTF_8)

fun main() {
    while (true) {
        val a = (readLine() ?: return).split(" ").mapIndexed { i, x -> if (i == 0) x else text(x) }
        val answer = try {
            "ok " + hex(when (a[0]) {
                "ask" -> Safe.ask(a[1], a[2].toLong(), a[3], a[4].toLong(), a[5])
                "serve" -> Safe.serve(a[1].toLong(), a[2].toLong(), a[3], a[4])
                "talk" -> Safe.talk(a[1].toLong(), a[2], a[3], a[4])
                "total" -> Safe.total(a[1].toLong(), a[2], a[3], a[4], a[5].toLong())
                "secrets" -> Safe.secrets(a[1])
                "threads" -> java.io.File("/proc/self/task").list()!!.size.toString()
                "files" -> java.io.File("/proc/self/fd").list()!!.size.toString()
                "tidy" -> { repeat(3) { System.gc(); System.runFinalization() }; Runtime.getRuntime().let { it.totalMemory() - it.freeMemory() }.toString() }
                else -> "?"
            }.toByteArray())
        } catch (e: CodiException) { "no " + hex(e.message!!.toByteArray()) }
        println(answer)
    }
}
