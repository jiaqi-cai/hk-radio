package dev.jiaqi.hkradio

import org.json.JSONArray
import org.json.JSONObject

data class Station(
    val id: String,
    val name: String,
    val streamUrl: String,
    val faviconUrl: String = "",
    val country: String = "",
    val countryCode: String = "",
    val tags: List<String> = emptyList(),
    val codec: String = "",
    val bitrate: Int = 0,
    val hls: Boolean = false,
    val source: String = ""
) {
    fun isValidStream(): Boolean {
        val u = streamUrl.trim().lowercase()
        return (u.startsWith("http://") || u.startsWith("https://")) && name.isNotBlank()
    }

    fun toJson(): JSONObject = JSONObject().apply {
        put("id", id)
        put("name", name)
        put("streamUrl", streamUrl)
        put("faviconUrl", faviconUrl)
        put("country", country)
        put("countryCode", countryCode)
        put("tags", JSONArray(tags))
        put("codec", codec)
        put("bitrate", bitrate)
        put("hls", hls)
        put("source", source)
    }

    companion object {
        fun fromJson(o: JSONObject): Station {
            val tags = ArrayList<String>()
            val arr = o.optJSONArray("tags")
            if (arr != null) {
                for (i in 0 until arr.length()) {
                    val t = arr.optString(i).trim()
                    if (t.isNotEmpty()) tags.add(t)
                }
            }
            return Station(
                id = o.optString("id"),
                name = o.optString("name").trim(),
                streamUrl = o.optString("streamUrl").trim(),
                faviconUrl = o.optString("faviconUrl").trim(),
                country = o.optString("country").trim(),
                countryCode = o.optString("countryCode").trim(),
                tags = tags,
                codec = o.optString("codec").trim(),
                bitrate = o.optInt("bitrate"),
                hls = o.optBoolean("hls"),
                source = o.optString("source")
            )
        }

        fun listFromJson(text: String): List<Station> {
            val arr = JSONArray(text)
            val out = ArrayList<Station>(arr.length())
            for (i in 0 until arr.length()) {
                val o = arr.optJSONObject(i) ?: continue
                val s = runCatching { fromJson(o) }.getOrNull() ?: continue
                if (s.isValidStream()) out.add(s)
            }
            return out
        }

        fun listToJson(list: List<Station>): String {
            val arr = JSONArray()
            list.forEach { arr.put(it.toJson()) }
            return arr.toString()
        }

        fun fromRadioBrowser(o: JSONObject): Station {
            val uuid = o.optString("stationuuid")
            val resolved = o.optString("url_resolved").trim().ifBlank { o.optString("url").trim() }
            val rawTags = o.optString("tags")
            val tags = rawTags.split(',').map { it.trim() }.filter { it.isNotEmpty() }
            val hlsRaw = o.opt("hls")
            val hls = when (hlsRaw) {
                is Boolean -> hlsRaw
                is Number -> hlsRaw.toInt() == 1
                else -> o.optString("hls") == "1" || o.optString("hls").equals("true", ignoreCase = true)
            }
            val cc = o.optString("countrycode").trim()
            val country = o.optString("country").trim()
            return Station(
                id = "rb:$uuid",
                name = o.optString("name").trim(),
                streamUrl = resolved,
                faviconUrl = o.optString("favicon").trim(),
                country = country,
                countryCode = cc,
                tags = tags,
                codec = o.optString("codec").trim(),
                bitrate = o.optInt("bitrate"),
                hls = hls,
                source = "radio-browser"
            )
        }
    }
}
