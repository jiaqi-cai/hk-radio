package dev.jiaqi.hkradio

import android.content.res.AssetManager

/**
 * Simplified -> Traditional Chinese (Hong Kong variant) converter using OpenCC dictionaries.
 * English and punctuation pass through unchanged.
 */
object OpenCC {
    private val stPhrases = HashMap<String, String>(50000)
    private val stChars = HashMap<Char, String>(4096)
    private val hkPhrases = HashMap<String, String>(512)
    private val hkChars = HashMap<Char, String>(128)
    private var maxStPhrase = 1
    private var maxHkPhrase = 1

    @Volatile
    private var loaded = false

    @Synchronized
    fun ensureLoaded(am: AssetManager) {
        if (loaded) return
        stPhrases.clear()
        stChars.clear()
        hkPhrases.clear()
        hkChars.clear()
        loadPhrases(am, "opencc/STPhrases.txt", stPhrases)
        loadChars(am, "opencc/STCharacters.txt", stChars)
        loadPhrases(am, "opencc/HKVariantsPhrases.txt", hkPhrases)
        loadChars(am, "opencc/HKVariants.txt", hkChars)
        maxStPhrase = stPhrases.keys.maxOfOrNull { it.length } ?: 1
        maxHkPhrase = hkPhrases.keys.maxOfOrNull { it.length } ?: 1
        loaded = true
    }

    private fun loadPhrases(am: AssetManager, path: String, out: HashMap<String, String>) {
        am.open(path).bufferedReader(Charsets.UTF_8).useLines { lines ->
            for (line in lines) {
                if (line.isEmpty() || line[0] == '#') continue
                val tab = line.indexOf('\t')
                if (tab <= 0) continue
                val key = line.substring(0, tab)
                val value = line.substring(tab + 1).substringBefore(' ')
                if (key.length >= 2) out[key] = value
            }
        }
    }

    private fun loadChars(am: AssetManager, path: String, out: HashMap<Char, String>) {
        am.open(path).bufferedReader(Charsets.UTF_8).useLines { lines ->
            for (line in lines) {
                if (line.isEmpty() || line[0] == '#') continue
                val tab = line.indexOf('\t')
                if (tab != 1) continue
                val value = line.substring(tab + 1).substringBefore(' ')
                if (value.isNotEmpty()) out[line[0]] = value
            }
        }
    }

    fun toHK(text: String, am: AssetManager): String {
        if (text.isEmpty()) return text
        ensureLoaded(am)
        val stage1 = convert(text, stPhrases, stChars, maxStPhrase)
        return convert(stage1, hkPhrases, hkChars, maxHkPhrase)
    }

    private fun convert(s: String, phrases: Map<String, String>, chars: Map<Char, String>, maxLen: Int): String {
        val sb = StringBuilder(s.length + 8)
        var i = 0
        val n = s.length
        outer@ while (i < n) {
            val limit = minOf(maxLen, n - i)
            var l = limit
            while (l >= 2) {
                val hit = phrases[s.substring(i, i + l)]
                if (hit != null) {
                    sb.append(hit)
                    i += l
                    continue@outer
                }
                l--
            }
            val c = s[i]
            val mapped = chars[c]
            if (mapped != null) sb.append(mapped) else sb.append(c)
            i++
        }
        return sb.toString()
    }
}
