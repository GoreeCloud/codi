
/** The way into lib@LIB@.so. Everything here runs while holding the lock on this object. */
private object @NATIVE@ {
    init {
        java.lang.System.loadLibrary("@LIB@")
        try { made_@STAMP@(@SAFETY_NEW@) } catch (e: java.lang.UnsatisfiedLinkError) { throw java.lang.UnsatisfiedLinkError("@MAIN@.kt and lib@LIB@.so come from different builds; copy both again") }
    }
    /** Where Codi leaves the reason when a call fails. The first byte says which kind it is. */
    @kotlin.jvm.JvmField val why: kotlin.Array<kotlin.ByteArray?> = kotlin.arrayOfNulls(1)
    private val gone = java.lang.ref.ReferenceQueue<kotlin.Any>()
    private val all = java.util.HashSet<Held>()

    /** A value that a call has just given back, on its way into an object. */
    class Made(val at: kotlin.Long)
    /** Outlives the object it belongs to, so that a forgotten one can still be released. */
    class Held(owner: kotlin.Any, @kotlin.jvm.JvmField var at: kotlin.Long, @kotlin.jvm.JvmField val kind: kotlin.Int) : java.lang.ref.PhantomReference<kotlin.Any>(owner, gone)

    fun hold(owner: kotlin.Any, made: kotlin.Any, kind: kotlin.Int): kotlin.Any {
        if (made !is Made) throw java.lang.IllegalArgumentException("a ${owner.javaClass.simpleName} is made by the library's own functions")
        while (true) release(gone.poll() ?: break)
        return Held(owner, made.at, kind).also { all.add(it) }
    }
    fun release(held: kotlin.Any) {
        val h = held as Held
        if (h.at == 0L) return
        when (h.kind) {
@FREE@
        }
        h.at = 0L
        h.clear()
        all.remove(h)
    }
    fun at(held: kotlin.Any, type: kotlin.String): kotlin.Long {
        val at = (held as Held).at
        if (at == 0L) throw java.lang.IllegalStateException("this $type was already closed")
        return at
    }
    fun <T> done(result: T): T {
        val w = why[0] ?: return result
        why[0] = null
        throw CodiException(kotlin.text.String(w, 1, w.size - 1, kotlin.text.Charsets.UTF_8), w[0].toInt() == 2)
    }
    fun text(b: kotlin.ByteArray?): kotlin.String = kotlin.text.String(b!!, kotlin.text.Charsets.UTF_8)
    /** Half of a character pair has no place in UTF-8, so it becomes the mark for something unreadable. */
    fun bytes(t: kotlin.String): kotlin.ByteArray {
        if (t.any { it.isSurrogate() }) {
            val whole = java.lang.StringBuilder(t)
            var i = 0
            while (i < t.length) {
                if (t[i].isHighSurrogate() && i + 1 < t.length && t[i + 1].isLowSurrogate()) i++ else if (t[i].isSurrogate()) whole.setCharAt(i, '\uFFFD')
                i++
            }
            return whole.toString().toByteArray(kotlin.text.Charsets.UTF_8)
        }
        return t.toByteArray(kotlin.text.Charsets.UTF_8)
    }
    @kotlin.jvm.JvmStatic external fun made_@STAMP@(safety: kotlin.Any?)
@OUTSIDE@
}
