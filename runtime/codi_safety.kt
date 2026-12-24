
/**
 * Encryption by this system itself, which keeps it up to date. Codi's side in C holds the connection and calls `invoke`, a function that
 * every shrinking tool leaves alone because it belongs to Java. The first byte says what to do. An answer starts with a status: 0 needs more
 * from the other side, 1 is done, 2 failed, 3 is the end, 4 is data and then the end. Then come four bytes with a length, that many bytes for
 * the other side, and the rest for this side.
 */
private class @SAFETY@ : java.lang.reflect.InvocationHandler {
    private val nothing = kotlin.ByteArray(0)

    override fun invoke(on: kotlin.Any?, how: java.lang.reflect.Method?, parts: kotlin.Array<out kotlin.Any?>?): kotlin.Any? {
        fun part(i: kotlin.Int): kotlin.ByteArray? = parts!![i] as kotlin.ByteArray?
        try {
            return when (part(0)!![0].toInt()) {
                'r'.code -> kotlin.ByteArray(part(1)!!.size).let { java.security.SecureRandom().nextBytes(it); answer(1, it) }
                's'.code -> answer(1, proofs(part(1)!!, part(2)!!, number(part(3)!!), part(4)!!))
                'o'.code -> open(kotlin.text.String(part(1)!!, kotlin.text.Charsets.UTF_8), part(2)!!, part(3))
                'k'.code -> serving(part(1)!!, part(2)!!)
                'a'.code -> Line(prepared(context((on as Keys).all, arrayOf()).createSSLEngine()).also { it.useClientMode = false }, null)
                'h'.code -> (on as Line).agree(part(1)!!)
                'd'.code -> (on as Line).decrypt(part(1)!!)
                'w'.code -> (on as Line).encrypt(part(1)!!)
                else -> (on as Line).end()
            }
        } catch (e: Refused) {
            return answer(2, bytes(e.message!!))
        } catch (e: kotlin.Throwable) {
            return answer(2, bytes("${e.javaClass.simpleName}: ${plainly(e)}"))
        } finally {
            // A password or a key is not left lying around longer than needed.
            parts?.forEach { (it as? kotlin.ByteArray)?.fill(0) }
        }
    }

    private class Refused(why: kotlin.String) : java.lang.Exception(why)
    private fun bytes(t: kotlin.String): kotlin.ByteArray = t.toByteArray(kotlin.text.Charsets.UTF_8)
    /** Android's messages have places in memory in them and take several lines, and only the part in capitals says something. */
    private fun plainly(e: kotlin.Throwable): kotlin.String {
        val t = e.message ?: return "it broke"
        val found = kotlin.text.Regex(":([A-Z][A-Z0-9_]{5,}) ").find(t)?.groupValues?.get(1) ?: return t.lineSequence().first().replace(kotlin.text.Regex(" ?ssl=0x[0-9a-f]+:?"), "")
        return found.lowercase(java.util.Locale.ROOT).replace('_', ' ')
    }
    private fun number(b: kotlin.ByteArray): kotlin.Int = b.fold(0) { n, x -> (n shl 8) or (x.toInt() and 255) }
    private fun answer(status: kotlin.Int, rest: kotlin.ByteArray, out: kotlin.ByteArray = nothing): kotlin.ByteArray {
        val all = kotlin.ByteArray(5 + out.size + rest.size)
        all[0] = status.toByte()
        for (i in 0..3) all[1 + i] = (out.size shr (24 - 8 * i)).toByte()
        out.copyInto(all, 5)
        rest.copyInto(all, 5 + out.size)
        return all
    }

    /** What SCRAM-SHA-256 (RFC 7677) needs of a password: the proof that this side knows it, and what the other side has to say. */
    private fun proofs(password: kotlin.ByteArray, salt: kotlin.ByteArray, rounds: kotlin.Int, said: kotlin.ByteArray): kotlin.ByteArray {
        val mac = javax.crypto.Mac.getInstance("HmacSHA256")
        // To HMAC, a missing key and a zero are the same, but Java takes only the second.
        fun key(k: kotlin.ByteArray) = mac.init(javax.crypto.spec.SecretKeySpec(if (k.isEmpty()) kotlin.ByteArray(1) else k, "HmacSHA256"))
        // PBKDF2 (RFC 8018) for one block. Android has it by name only from version 8 on.
        key(password)
        mac.update(salt)
        var step = mac.doFinal(byteArrayOf(0, 0, 0, 1))
        val salted = step.copyOf()
        for (i in 2..rounds) {
            step = mac.doFinal(step)
            for (k in salted.indices) salted[k] = (salted[k].toInt() xor step[k].toInt()).toByte()
        }
        key(salted)
        val client = mac.doFinal(bytes("Client Key"))
        val server = mac.doFinal(bytes("Server Key"))
        key(java.security.MessageDigest.getInstance("SHA-256").digest(client))
        val sign = mac.doFinal(said)
        key(server)
        return kotlin.ByteArray(32) { (client[it].toInt() xor sign[it].toInt()).toByte() } + mac.doFinal(said)
    }

    /** Nothing older than TLS 1.2, and only ways that keep old conversations closed when a key gets lost later. */
    private fun prepared(e: javax.net.ssl.SSLEngine): javax.net.ssl.SSLEngine {
        e.enabledProtocols = e.supportedProtocols.filter { it == "TLSv1.2" || it == "TLSv1.3" }.toTypedArray()
        e.enabledCipherSuites = e.supportedCipherSuites.filter { (it.startsWith("TLS_ECDHE_") || it.startsWith("TLS_AES_") || it.startsWith("TLS_CHACHA20_")) && (it.contains("_GCM_") || it.contains("CHACHA20_POLY1305")) }.toTypedArray()
        return e
    }
    private fun managers(trusted: java.security.KeyStore?): javax.net.ssl.X509TrustManager {
        val f = javax.net.ssl.TrustManagerFactory.getInstance(javax.net.ssl.TrustManagerFactory.getDefaultAlgorithm())
        f.init(trusted)
        return f.trustManagers.filterIsInstance<javax.net.ssl.X509TrustManager>().first()
    }
    private val system by kotlin.lazy { managers(null) }

    /** All certificates in a text. */
    private fun certificates(text: kotlin.ByteArray, none: kotlin.String, damaged: kotlin.String): kotlin.collections.List<java.security.cert.X509Certificate> {
        val begin = "-----BEGIN CERTIFICATE-----"
        val end = "-----END CERTIFICATE-----"
        val t = kotlin.text.String(text, kotlin.text.Charsets.ISO_8859_1)
        val all = java.util.ArrayList<java.security.cert.X509Certificate>()
        var at = t.indexOf(begin)
        if (at < 0) throw Refused(none)
        val factory = java.security.cert.CertificateFactory.getInstance("X.509")
        while (at >= 0) {
            val to = t.indexOf(end, at)
            if (to < 0) throw Refused(damaged)
            try { all.add(factory.generateCertificate(java.io.ByteArrayInputStream(t.substring(at, to + end.length).toByteArray(kotlin.text.Charsets.ISO_8859_1))) as java.security.cert.X509Certificate) } catch (_: java.lang.Exception) { throw Refused(damaged) }
            at = t.indexOf(begin, to)
        }
        return all
    }
    private fun store(): java.security.KeyStore = java.security.KeyStore.getInstance(java.security.KeyStore.getDefaultType()).also { it.load(null, null) }

    /** Prepares a call to the server with this name, or this address. Without `trust`, the system's own list counts. */
    private fun open(name: kotlin.String, address: kotlin.ByteArray, trust: kotlin.ByteArray?): kotlin.Any {
        val known = if (trust == null) system else managers(store().also { s -> certificates(trust, "there is no certificate in the text to trust", "the certificates to trust can't be read: they are damaged").forEachIndexed { i, c -> s.setCertificateEntry("c$i", c) } })
        val judge = Judge(known, name, address.copyOf())
        val e = prepared(context(null, arrayOf(judge)).createSSLEngine(name, 443))
        e.useClientMode = true
        val p = e.sslParameters
        p.endpointIdentificationAlgorithm = "HTTPS"
        if (address.isEmpty()) try { p.serverNames = kotlin.collections.listOf(javax.net.ssl.SNIHostName(name)) } catch (_: java.lang.IllegalArgumentException) { throw Refused("the name $name can't be checked") }
        e.sslParameters = p
        return Line(e, judge)
    }

    /** What a listener shows to those who call. */
    private class Keys(val all: kotlin.Array<javax.net.ssl.KeyManager>)
    /** Each connection gets one of its own, so none can go on with the keys of another. */
    private fun context(keys: kotlin.Array<javax.net.ssl.KeyManager>?, judges: kotlin.Array<javax.net.ssl.TrustManager>) = javax.net.ssl.SSLContext.getInstance("TLS").also { it.init(keys, judges, null) }

    /** The certificate and key that a listener shows to those who call. */
    private fun serving(chain: kotlin.ByteArray, key: kotlin.ByteArray): kotlin.Any {
        val all = certificates(chain, "there is no certificate in the text", "the certificate can't be used: it is damaged")
        val unread = "the key of the certificate can't be read; on Android it has to be without a password, and start with \"BEGIN PRIVATE KEY\""
        val t = kotlin.text.String(key, kotlin.text.Charsets.ISO_8859_1)
        val begin = "-----BEGIN PRIVATE KEY-----"
        if (!t.contains(begin) || !t.contains("-----END PRIVATE KEY-----")) throw Refused(unread)
        val own = try {
            java.security.KeyFactory.getInstance(all[0].publicKey.algorithm).generatePrivate(java.security.spec.PKCS8EncodedKeySpec(plain(t.substringAfter(begin).substringBefore("-----END"))))
        } catch (_: java.security.spec.InvalidKeySpecException) { throw Refused("the key does not belong to the certificate") } catch (_: java.lang.Exception) { throw Refused(unread) }
        // Signs something, to see that both belong together.
        val how = if (all[0].publicKey.algorithm == "RSA") "SHA256withRSA" else "SHA256withECDSA"
        val sign = java.security.Signature.getInstance(how).run { initSign(own); update(nothing); sign() }
        if (!try { java.security.Signature.getInstance(how).run { initVerify(all[0].publicKey); update(nothing); verify(sign) } } catch (_: java.security.SignatureException) { false }) throw Refused("the key does not belong to the certificate")
        val keys = javax.net.ssl.KeyManagerFactory.getInstance(javax.net.ssl.KeyManagerFactory.getDefaultAlgorithm())
        keys.init(store().also { it.setKeyEntry("own", own, kotlin.CharArray(0), all.toTypedArray()) }, kotlin.CharArray(0))
        return Keys(keys.keyManagers)
    }
    /** Bytes from Base64, for which Android has no common class before version 8. */
    private fun plain(t: kotlin.String): kotlin.ByteArray {
        val out = java.io.ByteArrayOutputStream()
        var n = 0
        var bits = 0
        for (c in t) {
            val v = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/".indexOf(c)
            if (v < 0) if (c.isWhitespace() || c == '=') continue else throw java.lang.IllegalArgumentException()
            n = (n shl 6 or v) and 0xFFFFFF
            bits += 6
            if (bits >= 8) { bits -= 8; out.write(n shr bits) }
        }
        return out.toByteArray()
    }

    /**
     * Decides about a server's certificates. The system decides first, and then a few things are checked that not every version of Android is
     * strict about. `why` is the number that OpenSSL has for the reason, so that a program says the same everywhere.
     */
    private class Judge(private val system: javax.net.ssl.X509TrustManager, private val name: kotlin.String, private val address: kotlin.ByteArray) : javax.net.ssl.X509ExtendedTrustManager() {
        var why = 0
        var done = false
        private fun judge(chain: kotlin.Array<java.security.cert.X509Certificate>, ask: () -> kotlin.Unit) {
            try { ask() } catch (e: java.lang.Exception) {
                why = reason(chain, e)
                throw java.security.cert.CertificateException("refused", e)
            }
            why = own(chain)
            if (why != 0) throw java.security.cert.CertificateException("refused")
            done = true
        }
        override fun checkServerTrusted(chain: kotlin.Array<java.security.cert.X509Certificate>, type: kotlin.String, engine: javax.net.ssl.SSLEngine) = judge(chain) { if (system is javax.net.ssl.X509ExtendedTrustManager) system.checkServerTrusted(chain, type, engine) else system.checkServerTrusted(chain, type) }
        override fun checkServerTrusted(chain: kotlin.Array<java.security.cert.X509Certificate>, type: kotlin.String, socket: java.net.Socket?) = judge(chain) { system.checkServerTrusted(chain, type) }
        override fun checkServerTrusted(chain: kotlin.Array<java.security.cert.X509Certificate>, type: kotlin.String) = judge(chain) { system.checkServerTrusted(chain, type) }
        override fun checkClientTrusted(chain: kotlin.Array<java.security.cert.X509Certificate>, type: kotlin.String, engine: javax.net.ssl.SSLEngine): kotlin.Unit = throw java.security.cert.CertificateException()
        override fun checkClientTrusted(chain: kotlin.Array<java.security.cert.X509Certificate>, type: kotlin.String, socket: java.net.Socket?): kotlin.Unit = throw java.security.cert.CertificateException()
        override fun checkClientTrusted(chain: kotlin.Array<java.security.cert.X509Certificate>, type: kotlin.String): kotlin.Unit = throw java.security.cert.CertificateException()
        override fun getAcceptedIssuers(): kotlin.Array<java.security.cert.X509Certificate> = system.acceptedIssuers

        private fun signedItself(c: java.security.cert.X509Certificate): kotlin.Boolean = c.subjectX500Principal == c.issuerX500Principal
        private fun signed(c: java.security.cert.X509Certificate, by: java.security.cert.X509Certificate): kotlin.Boolean = try { c.verify(by.publicKey); true } catch (_: java.lang.Exception) { false }

        /** What this program checks itself. */
        private fun own(chain: kotlin.Array<java.security.cert.X509Certificate>): kotlin.Int {
            for (c in chain) {
                val k = c.publicKey
                if (k is java.security.interfaces.RSAPublicKey && k.modulus.bitLength() < 2048 || k is java.security.interfaces.ECPublicKey && k.params.curve.field.fieldSize < 224) return 66
                val how = c.sigAlgName.uppercase(java.util.Locale.ROOT)
                if ((how.startsWith("SHA1") || how.startsWith("MD")) && !signedItself(c)) return 68
            }
            val uses = chain[0].extendedKeyUsage
            if (uses != null && "1.3.6.1.5.5.7.3.1" !in uses && "2.5.29.37.0" !in uses) return 26
            return if (named(chain[0])) 0 else if (address.isEmpty()) 62 else 64
        }
        private fun named(c: java.security.cert.X509Certificate): kotlin.Boolean {
            val names = try { c.subjectAlternativeNames } catch (_: java.security.cert.CertificateParsingException) { null } ?: return false
            return names.any { n ->
                val v = n[1]
                if (v !is kotlin.String) false
                else if (address.isNotEmpty()) n[0] == 7 && v.isNotEmpty() && v.all { it in "0123456789abcdefABCDEF.:" } && java.net.InetAddress.getByName(v).address.contentEquals(address)
                else n[0] == 2 && fits(v.lowercase(java.util.Locale.ROOT), name.lowercase(java.util.Locale.ROOT))
            }
        }
        /** A star stands for the whole first part of a name, and never for a part right below the top. */
        private fun fits(pattern: kotlin.String, name: kotlin.String): kotlin.Boolean {
            if (!pattern.startsWith("*.")) return pattern == name && '*' !in pattern
            val rest = pattern.substring(2)
            return '.' in rest && '*' !in rest && !name.startsWith("xn--") && name.indexOf('.') > 0 && name.substringAfter('.') == rest
        }

        /** Why the system refused. It names its reasons in many ways, so they are looked for here. */
        private fun reason(chain: kotlin.Array<java.security.cert.X509Certificate>, e: java.lang.Exception): kotlin.Int {
            for (c in chain) try { c.checkValidity() } catch (_: java.security.cert.CertificateExpiredException) { return 10 } catch (_: java.security.cert.CertificateNotYetValidException) { return 9 }
            // The way up, as far as it is known.
            val way = java.util.ArrayList<java.security.cert.X509Certificate>()
            var c = chain[0]
            var genuine = true
            val others = chain.toList() + system.acceptedIssuers
            while (way.size < 20) {
                way.add(c)
                if (signedItself(c)) break
                val above = others.filter { it.subjectX500Principal == c.issuerX500Principal }
                if (above.isEmpty()) break
                c = above.firstOrNull { signed(c, it) } ?: above[0].also { genuine = false }
                if (!genuine) break
            }
            if (!genuine) return 7
            for (i in 1 until way.size) {
                val limit = way[i].basicConstraints
                if (limit < 0 || i - 1 > limit) return 79
            }
            var x: kotlin.Throwable? = e
            while (x != null) {
                if (x is java.security.cert.CertPathValidatorException) when (x.reason) {
                    java.security.cert.PKIXReason.INVALID_NAME -> return own(chain).let { if (it == 62 || it == 64) it else 47 }
                    java.security.cert.CertPathValidatorException.BasicReason.REVOKED -> return 23
                    else -> {}
                }
                x = x.cause
            }
            val strict = own(chain)
            if (strict == 66 || strict == 68 || strict == 26) return strict
            val top = way[way.size - 1]
            if (top !in system.acceptedIssuers) return if (way.size == 1 && signedItself(top)) 18 else 20
            return if (strict != 0) strict else 1
        }
    }

    /** One connection. Calls for the same one never overlap. */
    private inner class Line(private val engine: javax.net.ssl.SSLEngine, private val judge: Judge?) {
        private var came = java.nio.ByteBuffer.allocate(0)
        private var started = false
        private var odd = false
        private var finished = false
        private val early = java.io.ByteArrayOutputStream()
        private val none = java.nio.ByteBuffer.allocate(0)

        private fun add(more: kotlin.ByteArray) {
            if (more.isEmpty()) return
            val all = java.nio.ByteBuffer.allocate(came.remaining() + more.size)
            all.put(came)
            all.put(more)
            all.flip()
            came = all
        }
        private fun wrap(from: java.nio.ByteBuffer, out: java.io.ByteArrayOutputStream): javax.net.ssl.SSLEngineResult {
            var room = engine.session.packetBufferSize
            while (true) {
                val to = java.nio.ByteBuffer.allocate(room)
                val r = engine.wrap(from, to)
                if (r.status == javax.net.ssl.SSLEngineResult.Status.BUFFER_OVERFLOW) { room *= 2; continue }
                out.write(to.array(), 0, to.position())
                return r
            }
        }
        private fun unwrap(plain: java.io.ByteArrayOutputStream): javax.net.ssl.SSLEngineResult {
            var room = engine.session.applicationBufferSize
            while (true) {
                val to = java.nio.ByteBuffer.allocate(room)
                val r = engine.unwrap(came, to)
                if (r.status == javax.net.ssl.SSLEngineResult.Status.BUFFER_OVERFLOW) { room *= 2; continue }
                plain.write(to.array(), 0, to.position())
                return r
            }
        }
        private fun work() { while (true) (engine.delegatedTask ?: return).run() }
        private fun failed(e: java.lang.Exception, out: java.io.ByteArrayOutputStream): kotlin.ByteArray {
            // What tells the other side, if there is something.
            try { while (engine.handshakeStatus == javax.net.ssl.SSLEngineResult.HandshakeStatus.NEED_WRAP && wrap(none, out).bytesProduced() > 0) { /* more */ } } catch (_: java.lang.Exception) { /* nothing to tell */ }
            val no = judge?.why ?: 0
            return answer(2, bytes(if (no != 0) "#$no" else if (odd) "what comes back is not encrypted" else plainly(e)), out.toByteArray())
        }

        /** Goes on with agreeing on keys. */
        fun agree(more: kotlin.ByteArray): kotlin.ByteArray {
            if (more.isNotEmpty() && !came.hasRemaining() && more[0] !in 20..23) odd = true
            add(more)
            val out = java.io.ByteArrayOutputStream()
            try {
                if (!started) { started = true; engine.beginHandshake() }
                while (true) {
                    val r = when (engine.handshakeStatus) {
                        javax.net.ssl.SSLEngineResult.HandshakeStatus.NEED_TASK -> { work(); continue }
                        javax.net.ssl.SSLEngineResult.HandshakeStatus.NEED_WRAP -> wrap(none, out)
                        javax.net.ssl.SSLEngineResult.HandshakeStatus.FINISHED, javax.net.ssl.SSLEngineResult.HandshakeStatus.NOT_HANDSHAKING -> {
                            // A server is only trusted after it was judged, whatever the system does.
                            if (judge != null && !judge.done) throw Refused("nobody looked at its certificate")
                            return answer(1, nothing, out.toByteArray())
                        }
                        else -> {
                            val r = unwrap(early)
                            if (r.status == javax.net.ssl.SSLEngineResult.Status.BUFFER_UNDERFLOW) return answer(0, nothing, out.toByteArray())
                            r
                        }
                    }
                    if (r.status == javax.net.ssl.SSLEngineResult.Status.CLOSED && engine.handshakeStatus != javax.net.ssl.SSLEngineResult.HandshakeStatus.NEED_WRAP) throw Refused("it ended before it began")
                }
            } catch (e: java.lang.Exception) { return failed(e, out) }
        }
        fun decrypt(more: kotlin.ByteArray): kotlin.ByteArray {
            add(more)
            val out = java.io.ByteArrayOutputStream()
            val plain = java.io.ByteArrayOutputStream()
            early.writeTo(plain)
            early.reset()
            try {
                while (true) {
                    val r = unwrap(plain)
                    if (r.handshakeStatus == javax.net.ssl.SSLEngineResult.HandshakeStatus.NEED_TASK) work()
                    if (engine.isInboundDone) return answer(if (plain.size() > 0) 4 else 3, plain.toByteArray(), out.toByteArray())
                    while (engine.handshakeStatus == javax.net.ssl.SSLEngineResult.HandshakeStatus.NEED_WRAP && wrap(none, out).bytesProduced() > 0) { /* more */ }
                    // Some systems take in everything at once and then give it piece by piece, so only a round in which nothing moves is the last one.
                    if (r.bytesConsumed() == 0 && r.bytesProduced() == 0) {
                        if (r.status == javax.net.ssl.SSLEngineResult.Status.CLOSED) throw Refused("nothing can be read")
                        return answer(if (plain.size() > 0) 1 else 0, plain.toByteArray(), out.toByteArray())
                    }
                }
            } catch (e: java.lang.Exception) { return failed(if (finished) Refused("this version of Android reads nothing any more after `finish`") else e, out) }
        }
        fun encrypt(plain: kotlin.ByteArray): kotlin.ByteArray {
            val from = java.nio.ByteBuffer.wrap(plain)
            val out = java.io.ByteArrayOutputStream()
            try {
                while (from.hasRemaining()) if (wrap(from, out).status == javax.net.ssl.SSLEngineResult.Status.CLOSED) throw Refused("the other side is done, and on this system that ends both directions")
            } catch (e: java.lang.Exception) { return failed(e, out) }
            return answer(1, nothing, out.toByteArray())
        }
        fun end(): kotlin.ByteArray {
            val out = java.io.ByteArrayOutputStream()
            finished = true
            try {
                engine.closeOutbound()
                while (!engine.isOutboundDone && wrap(none, out).run { status != javax.net.ssl.SSLEngineResult.Status.CLOSED && bytesProduced() > 0 }) { /* more */ }
            } catch (_: java.lang.Exception) { /* the other side will notice */ }
            return answer(1, nothing, out.toByteArray())
        }
    }
}
