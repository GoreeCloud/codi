// An app's side of far.codi, for `tests/android.py`. Argument: a folder.
import com.example.far.*

fun main(a: Array<String>) {
    fun check(good: Boolean, what: String) { println((if (good) "ok " else "FAIL ") + what) }
    fun why(work: () -> Unit) = try { work(); "it worked" } catch (e: CodiException) { e.message!! }
    println(Far.find("${a[0]}/kotlin.db", "milk and bread\nGrüße an Oma\nmore milk", "milk"))
    check(Far.find("${a[0]}/kotlin.db", "oat milk", "milk").lines().size == 4, "the notes are still there")
    check(Far.play("${a[0]}/lines.db", "set a int 7\nget a") == "1\nint 7 integer null\n", "values come back")
    check("No such file" in why { Far.play("${a[0]}/no/x.db", "all") }, "a folder that is not there")
    check(why { Far.find("${a[0]}/kotlin.db", "x", "\"") } != "it worked", "a wrong search is an error")
    // Several threads of the app at once.
    val t = List(4) { k -> kotlin.concurrent.thread { for (i in 1..10) Far.move("${a[0]}/threads.db", k * 100L + i) } }
    t.forEach { it.join() }
    check(Far.move("${a[0]}/threads.db", 1000), "the bank goes on")
    println("the end")
}
