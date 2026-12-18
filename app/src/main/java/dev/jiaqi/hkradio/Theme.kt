package dev.jiaqi.hkradio

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

val RadioBg = Color(0xFF08110F)

private val RadioColors = darkColorScheme(
    primary = Color(0xFF5EEAD4),
    onPrimary = Color(0xFF00352F),
    primaryContainer = Color(0xFF0F5F55),
    onPrimaryContainer = Color(0xFFB8FFF0),
    secondary = Color(0xFF9AD9CE),
    onSecondary = Color(0xFF003731),
    background = RadioBg,
    onBackground = Color(0xFFE6F1EE),
    surface = Color(0xFF0F1B18),
    onSurface = Color(0xFFE6F1EE),
    surfaceVariant = Color(0xFF1A2B27),
    onSurfaceVariant = Color(0xFFA7BCB6),
    outline = Color(0xFF3A4F4A),
    error = Color(0xFFFF8A80),
    onError = Color(0xFF690005)
)

@Composable
fun RadioTheme(content: @Composable () -> Unit) {
    MaterialTheme(colorScheme = RadioColors, content = content)
}
