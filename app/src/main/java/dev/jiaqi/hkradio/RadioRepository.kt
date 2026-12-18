package dev.jiaqi.hkradio

import android.content.Context
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONArray
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder

class RadioRepository(private val context: Context) {

    private val prefs = context.getSharedPreferences("hkradio_prefs", Context.MODE_PRIVATE)

    private val mirrors = listOf(
        "https://all.api.radio-browser.info",
        "https://de1.api.radio-browser.info",
        "https://at1.api.radio-browser.info",
        "https://nl1.api.radio-browser.info",
        "https://fi1.api.radio-browser.info"
    )

    val seedStations: List<Station> by lazy { loadSeed() }
    val seedHkStations: List<Station> by lazy { seedStations.filter { it.countryCode == "HK" } }

    fun initialHk(): List<Station> {
        val cached = loadCachedHk()
        return if (cached.isNotEmpty()) cached else seedHkStations
    }

    private fun loadSeed(): List<Station> {
        return try {
            val text = context.assets.open("seed_stations.json").bufferedReader(Charsets.UTF_8).use { it.readText() }
            Station.listFromJson(text)
        } catch (_: Throwable) {
            emptyList()
        }
    }

    fun loadCachedHk(): List<Station> = runCatching { Station.listFromJson(prefs.getString("hk_cache", "[]") ?: "[]") }.getOrDefault(emptyList())

    fun saveCachedHk(list: List<Station>) {
        prefs.edit().putString("hk_cache", Station.listToJson(list)).apply()
    }

    fun loadFavorites(): List<Station> = runCatching { Station.listFromJson(prefs.getString("favorites", "[]") ?: "[]") }.getOrDefault(emptyList())

    fun saveFavorites(list: List<Station>) {
        prefs.edit().putString("favorites", Station.listToJson(list)).apply()
    }

    suspend fun fetchHongKong(): List<Station> = withContext(Dispatchers.IO) {
        val path = "/json/stations/bycountrycodeexact/HK?hidebroken=true&order=votes&reverse=true&limit=300"
        fetchFromMirrors(path)
    }

    suspend fun search(query: String): List<Station> = withContext(Dispatchers.IO) {
        val encoded = URLEncoder.encode(query, "UTF-8")
        val path = "/json/stations/search?name=$encoded&hidebroken=true&order=votes&reverse=true&limit=120"
        fetchFromMirrors(path)
    }

    private fun fetchFromMirrors(path: String): List<Station> {
        var last: Throwable? = null
        for (base in mirrors) {
            try {
                val arr = fetchArray(base + path)
                val out = ArrayList<Station>(arr.length())
                for (i in 0 until arr.length()) {
                    val o = arr.optJSONObject(i) ?: continue
                    val s = runCatching { Station.fromRadioBrowser(o) }.getOrNull() ?: continue
                    if (s.isValidStream()) out.add(s)
                }
                if (out.isNotEmpty()) return out
            } catch (t: Throwable) {
                last = t
            }
        }
        throw last ?: IOException("No usable Radio Browser mirror")
    }

    private fun fetchArray(url: String): JSONArray {
        val conn = URL(url).openConnection() as HttpURLConnection
        conn.connectTimeout = 8000
        conn.readTimeout = 12000
        conn.instanceFollowRedirects = true
        conn.setRequestProperty("User-Agent", "HKRadio/1.0 (self-use)")
        conn.setRequestProperty("Accept", "application/json")
        try {
            val code = conn.responseCode
            if (code !in 200..299) throw IOException("HTTP $code")
            val text = conn.inputStream.bufferedReader(Charsets.UTF_8).use { it.readText() }
            return JSONArray(text)
        } finally {
            conn.disconnect()
        }
    }
}
