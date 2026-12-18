package dev.jiaqi.hkradio

import android.Manifest
import android.app.NotificationManager
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Color as AndroidColor
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Add
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material.icons.rounded.Favorite
import androidx.compose.material.icons.rounded.FavoriteBorder
import androidx.compose.material.icons.rounded.Fullscreen
import androidx.compose.material.icons.rounded.Pause
import androidx.compose.material.icons.rounded.PlayArrow
import androidx.compose.material.icons.rounded.Radio
import androidx.compose.material.icons.rounded.Refresh
import androidx.compose.material.icons.rounded.Search
import androidx.compose.material.icons.rounded.Stop
import androidx.compose.material.icons.rounded.Subtitles
import androidx.compose.material.icons.rounded.Timer
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.BottomSheetDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Snackbar
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.runtime.snapshotFlow
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import coil.compose.AsyncImage
import kotlinx.coroutines.launch
import kotlin.math.abs

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge(
            statusBarStyle = SystemBarStyle.dark(AndroidColor.TRANSPARENT),
            navigationBarStyle = SystemBarStyle.dark(AndroidColor.TRANSPARENT)
        )
        setContent {
            RadioTheme {
                RadioApp()
            }
        }
    }
}

private val BgGradient = Brush.verticalGradient(
    listOf(Color(0xFF0E2A25), Color(0xFF0A1A17), Color(0xFF060E0C))
)
private val AccentGradient = Brush.linearGradient(
    listOf(Color(0xFF7DF3E1), Color(0xFF2DD4BF))
)

@Composable
private fun RadioApp(vm: MainViewModel = viewModel()) {
    val hk by vm.hkStations.collectAsStateWithLifecycle()
    val favorites by vm.favorites.collectAsStateWithLifecycle()
    val query by vm.query.collectAsStateWithLifecycle()
    val tab by vm.tab.collectAsStateWithLifecycle()
    val results by vm.searchResults.collectAsStateWithLifecycle()
    val searching by vm.searching.collectAsStateWithLifecycle()
    val refreshing by vm.refreshingHk.collectAsStateWithLifecycle()
    val message by vm.message.collectAsStateWithLifecycle()
    val current by vm.currentStation.collectAsStateWithLifecycle()
    val playing by vm.isPlaying.collectAsStateWithLifecycle()
    val buffering by vm.isBuffering.collectAsStateWithLifecycle()
    val playbackError by vm.playbackError.collectAsStateWithLifecycle()
    val sleepRemaining by vm.sleepRemainingSec.collectAsStateWithLifecycle()
    val cap by vm.captionState.collectAsStateWithLifecycle()

    val snackbar = remember { SnackbarHostState() }
    LaunchedEffect(message) {
        message?.let {
            snackbar.showSnackbar(it)
            vm.clearMessage()
        }
    }

    val ctx = LocalContext.current
    val permLauncher = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) {}
    LaunchedEffect(Unit) {
        if (Build.VERSION.SDK_INT >= 33 && ctx.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            runCatching { permLauncher.launch(Manifest.permission.POST_NOTIFICATIONS) }
        }
    }

    var showAddDialog by remember { mutableStateOf(false) }
    var showPlayer by remember { mutableStateOf(false) }
    var showCaptionDownload by remember { mutableStateOf(false) }
    var showCaptionsFull by remember { mutableStateOf(false) }
    LaunchedEffect(current == null) {
        if (current == null) showPlayer = false
    }
    val captionOn = cap.enabled || cap.active || cap.initializing || cap.downloading
    LaunchedEffect(current == null, captionOn) {
        if (current == null || !captionOn) showCaptionsFull = false
    }
    LaunchedEffect(cap.downloading, cap.modelReady, cap.enabled) {
        if (showCaptionDownload && !cap.downloading && cap.modelReady && cap.enabled) {
            showCaptionDownload = false
        }
    }
    val onToggleCaptions: () -> Unit = {
        when {
            captionOn -> {
                vm.disableCaptions()
                showCaptionDownload = false
            }
            cap.modelReady -> vm.enableCaptions()
            else -> showCaptionDownload = true
        }
    }

    val searchMode = query.trim().length >= 2
    val list: List<Station> = when {
        searchMode -> results
        tab == FeedTab.HK -> hk
        tab == FeedTab.SEED -> vm.seedStations
        else -> favorites
    }

    Box(
        modifier = Modifier
            .fillMaxSize()
            .background(BgGradient)
    ) {
        Scaffold(
            modifier = Modifier
                .fillMaxSize()
                .imePadding(),
            containerColor = Color.Transparent,
            contentWindowInsets = WindowInsets(0, 0, 0, 0),
            snackbarHost = {
                SnackbarHost(snackbar) { data ->
                    Snackbar(
                        snackbarData = data,
                        containerColor = Color(0xFF1B3530),
                        contentColor = Color(0xFFE6F1EE),
                        shape = RoundedCornerShape(16.dp)
                    )
                }
            },
            topBar = {
                Header(
                    modifier = Modifier.statusBarsPadding(),
                    refreshing = refreshing,
                    onRefresh = { vm.refreshHk(true) },
                    onAdd = { showAddDialog = true }
                )
            },
            bottomBar = {
                if (current != null) {
                    Column(Modifier.navigationBarsPadding()) {
                        if (captionOn) {
                            CaptionStrip(
                                state = cap,
                                onClick = { showCaptionsFull = true },
                                modifier = Modifier
                                    .padding(horizontal = 12.dp)
                                    .padding(top = 8.dp)
                            )
                        }
                        MiniPlayer(
                            station = current!!,
                            isPlaying = playing,
                            isBuffering = buffering,
                            error = playbackError,
                            captionOn = captionOn,
                            onTogglePlay = vm::togglePlayPause,
                            onToggleCaption = onToggleCaptions,
                            onOpen = { showPlayer = true },
                            modifier = Modifier
                        )
                    }
                }
            }
        ) { padding ->
            Column(
                modifier = Modifier
                    .padding(padding)
                    .fillMaxSize()
            ) {
                OutlinedTextField(
                    value = query,
                    onValueChange = vm::onQueryChange,
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(horizontal = 16.dp, vertical = 4.dp),
                    placeholder = { Text("Search stations…") },
                    leadingIcon = { Icon(Icons.Rounded.Search, contentDescription = null) },
                    trailingIcon = {
                        if (query.isNotEmpty()) {
                            IconButton(onClick = { vm.onQueryChange("") }) {
                                Icon(Icons.Rounded.Close, contentDescription = "Clear")
                            }
                        }
                    },
                    singleLine = true,
                    shape = RoundedCornerShape(50),
                    keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search),
                    colors = OutlinedTextFieldDefaults.colors(
                        focusedBorderColor = Color.Transparent,
                        unfocusedBorderColor = Color.Transparent,
                        disabledBorderColor = Color.Transparent,
                        focusedContainerColor = Color.White.copy(alpha = 0.09f),
                        unfocusedContainerColor = Color.White.copy(alpha = 0.055f),
                        cursorColor = MaterialTheme.colorScheme.primary,
                        focusedLeadingIconColor = MaterialTheme.colorScheme.primary,
                        unfocusedLeadingIconColor = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                )

                if (!searchMode) {
                    SegmentedTabs(
                        selected = tab,
                        onSelect = vm::selectTab,
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(horizontal = 16.dp, vertical = 10.dp)
                    )
                } else {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(horizontal = 22.dp, vertical = 12.dp),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        if (searching) {
                            CircularProgressIndicator(Modifier.size(14.dp), strokeWidth = 2.dp)
                            Spacer(Modifier.width(8.dp))
                            Text(
                                "Searching…",
                                style = MaterialTheme.typography.labelLarge,
                                color = MaterialTheme.colorScheme.onSurfaceVariant
                            )
                        } else {
                            Text(
                                "${list.size} results",
                                style = MaterialTheme.typography.labelLarge,
                                color = MaterialTheme.colorScheme.onSurfaceVariant
                            )
                        }
                    }
                }

                if (refreshing && tab == FeedTab.HK && !searchMode) {
                    LinearProgressIndicator(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(horizontal = 16.dp),
                        color = MaterialTheme.colorScheme.primary,
                        trackColor = Color.White.copy(alpha = 0.06f)
                    )
                }

                LazyColumn(
                    modifier = Modifier.fillMaxSize(),
                    contentPadding = PaddingValues(start = 16.dp, end = 16.dp, top = 2.dp, bottom = 22.dp),
                    verticalArrangement = Arrangement.spacedBy(10.dp)
                ) {
                    items(list, key = { it.id.ifBlank { it.streamUrl } }) { station ->
                        StationCard(
                            station = station,
                            isCurrent = current?.id == station.id,
                            isPlaying = playing,
                            isBuffering = buffering,
                            isFavorite = favorites.any { it.id == station.id },
                            onClick = { vm.playStation(station) },
                            onToggleFavorite = { vm.toggleFavorite(station) }
                        )
                    }
                    item {
                        if (list.isEmpty() && !searching) {
                            EmptyState(searchMode = searchMode, tab = tab)
                        }
                    }
                }
            }
        }

        if (showAddDialog) {
            AddStationDialog(
                onDismiss = { showAddDialog = false },
                onAdd = { name, url ->
                    if (vm.addCustomStation(name, url)) showAddDialog = false
                }
            )
        }

        if (showPlayer && current != null) {
            NowPlayingSheet(
                station = current!!,
                isPlaying = playing,
                isBuffering = buffering,
                error = playbackError,
                isFavorite = favorites.any { it.id == current!!.id },
                sleepRemaining = sleepRemaining,
                captionState = cap,
                captionOn = captionOn,
                onToggleCaption = onToggleCaptions,
                onExpandCaptions = {
                    showPlayer = false
                    showCaptionsFull = true
                },
                onTogglePlay = vm::togglePlayPause,
                onStop = vm::stopPlayback,
                onSleep = vm::setSleepTimer,
                onToggleFavorite = { vm.toggleFavorite(current!!) },
                onDismiss = { showPlayer = false }
            )
        }

        if (showCaptionDownload) {
            CaptionDownloadDialog(
                state = cap,
                onDownload = vm::downloadCaptionModels,
                onDismiss = { showCaptionDownload = false }
            )
        }

        if (showCaptionsFull && current != null && captionOn) {
            CaptionScreen(
                station = current!!,
                cap = cap,
                isPlaying = playing,
                isBuffering = buffering,
                error = playbackError,
                sleepRemaining = sleepRemaining,
                onTogglePlay = vm::togglePlayPause,
                onStop = vm::stopPlayback,
                onSleep = vm::setSleepTimer,
                onToggleCaption = onToggleCaptions,
                onClose = { showCaptionsFull = false }
            )
        }
    }
}

@Composable
private fun Header(modifier: Modifier = Modifier, refreshing: Boolean, onRefresh: () -> Unit, onAdd: () -> Unit) {
    Row(
        modifier = modifier
            .fillMaxWidth()
            .padding(horizontal = 20.dp, vertical = 14.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        Text(
            "HK Radio",
            style = MaterialTheme.typography.headlineLarge,
            fontSize = 34.sp,
            fontWeight = FontWeight.ExtraBold,
            letterSpacing = (-0.8).sp,
            color = Color(0xFFF2F8F6),
            modifier = Modifier.weight(1f)
        )
        Box(
            modifier = Modifier
                .size(40.dp)
                .clip(CircleShape)
                .background(Color.White.copy(alpha = 0.07f))
                .clickable(enabled = !refreshing, onClick = onRefresh),
            contentAlignment = Alignment.Center
        ) {
            if (refreshing) {
                CircularProgressIndicator(Modifier.size(18.dp), strokeWidth = 2.dp, color = MaterialTheme.colorScheme.primary)
            } else {
                Icon(Icons.Rounded.Refresh, contentDescription = "Refresh", tint = Color(0xFFD7E5E1), modifier = Modifier.size(21.dp))
            }
        }
        Spacer(Modifier.width(10.dp))
        Box(
            modifier = Modifier
                .size(40.dp)
                .clip(CircleShape)
                .background(AccentGradient)
                .clickable(onClick = onAdd),
            contentAlignment = Alignment.Center
        ) {
            Icon(Icons.Rounded.Add, contentDescription = "Add custom station", tint = Color(0xFF00352F), modifier = Modifier.size(23.dp))
        }
    }
}

@Composable
private fun SegmentedTabs(selected: FeedTab, onSelect: (FeedTab) -> Unit, modifier: Modifier = Modifier) {
    Box(
        modifier = modifier
            .clip(RoundedCornerShape(50))
            .background(Color.White.copy(alpha = 0.055f))
            .padding(4.dp)
    ) {
        Row(Modifier.fillMaxWidth()) {
            FeedTab.entries.forEach { t ->
                val isSelected = t == selected
                Box(
                    modifier = Modifier
                        .weight(1f)
                        .clip(RoundedCornerShape(50))
                        .then(if (isSelected) Modifier.background(AccentGradient) else Modifier)
                        .clickable { onSelect(t) }
                        .padding(vertical = 9.dp),
                    contentAlignment = Alignment.Center
                ) {
                    Text(
                        t.label,
                        style = MaterialTheme.typography.labelLarge,
                        fontWeight = if (isSelected) FontWeight.Bold else FontWeight.Medium,
                        color = if (isSelected) Color(0xFF00352F) else Color(0xFFA8BEB8)
                    )
                }
            }
        }
    }
}

@Composable
private fun StationArtwork(station: Station, size: Dp, corner: Dp = 16.dp) {
    val palettes = listOf(
        listOf(Color(0xFF2DD4BF), Color(0xFF0F766E)),
        listOf(Color(0xFF60A5FA), Color(0xFF1D4ED8)),
        listOf(Color(0xFFFBBF24), Color(0xFFB45309)),
        listOf(Color(0xFFF472B6), Color(0xFF9D174D)),
        listOf(Color(0xFFA78BFA), Color(0xFF5B21B6)),
        listOf(Color(0xFF34D399), Color(0xFF047857))
    )
    val palette = palettes[abs(station.name.hashCode()) % palettes.size]
    Box(
        modifier = Modifier
            .size(size)
            .clip(RoundedCornerShape(corner))
            .background(Brush.linearGradient(palette)),
        contentAlignment = Alignment.Center
    ) {
        Text(
            station.name.trim().take(1).uppercase().ifBlank { "R" },
            color = Color.White,
            fontWeight = FontWeight.ExtraBold,
            fontSize = (size.value * 0.36f).sp
        )
        if (station.faviconUrl.isNotBlank()) {
            AsyncImage(
                model = station.faviconUrl,
                contentDescription = null,
                contentScale = ContentScale.Crop,
                modifier = Modifier.matchParentSize()
            )
        }
    }
}

@Composable
private fun EqualizerBars(color: Color, modifier: Modifier = Modifier) {
    val transition = rememberInfiniteTransition(label = "equalizer")
    val h1 by transition.animateFloat(
        initialValue = 0.35f,
        targetValue = 1f,
        animationSpec = infiniteRepeatable(tween(420, easing = LinearEasing), RepeatMode.Reverse),
        label = "bar1"
    )
    val h2 by transition.animateFloat(
        initialValue = 0.65f,
        targetValue = 0.3f,
        animationSpec = infiniteRepeatable(tween(360, easing = LinearEasing), RepeatMode.Reverse),
        label = "bar2"
    )
    val h3 by transition.animateFloat(
        initialValue = 0.4f,
        targetValue = 0.95f,
        animationSpec = infiniteRepeatable(tween(500, easing = LinearEasing), RepeatMode.Reverse),
        label = "bar3"
    )
    Row(
        modifier = modifier.height(12.dp),
        verticalAlignment = Alignment.Bottom,
        horizontalArrangement = Arrangement.spacedBy(2.dp)
    ) {
        listOf(h1, h2, h3).forEach { h ->
            Box(
                modifier = Modifier
                    .width(2.5.dp)
                    .fillMaxHeight(h)
                    .clip(RoundedCornerShape(2.dp))
                    .background(color)
            )
        }
    }
}

private fun stationMeta(station: Station): String {
    val parts = ArrayList<String>(3)
    val place = when (station.countryCode.uppercase()) {
        "HK" -> "Hong Kong"
        "CN" -> "China"
        else -> station.country.ifBlank { station.countryCode }
    }
    if (place.isNotBlank()) parts.add(place)
    val quality = listOf(station.codec, if (station.bitrate > 0) "${station.bitrate}k" else "").filter { it.isNotBlank() }.joinToString(" ")
    val tail = listOf(quality, if (station.hls) "HLS" else "").filter { it.isNotBlank() }.joinToString(" · ")
    if (tail.isNotBlank()) {
        if (parts.isEmpty()) parts.add(tail) else parts[parts.size - 1] = parts[parts.size - 1] + " · " + tail
    }
    return parts.joinToString(" · ").ifBlank { "Station" }
}

@Composable
private fun StationCard(
    station: Station,
    isCurrent: Boolean,
    isPlaying: Boolean,
    isBuffering: Boolean,
    isFavorite: Boolean,
    onClick: () -> Unit,
    onToggleFavorite: () -> Unit
) {
    val shape = RoundedCornerShape(22.dp)
    val bgBrush = if (isCurrent) {
        Brush.linearGradient(listOf(Color(0xFF1A4D44), Color(0xFF102B26)))
    } else {
        Brush.linearGradient(listOf(Color.White.copy(alpha = 0.065f), Color.White.copy(alpha = 0.03f)))
    }
    Box(
        modifier = Modifier
            .fillMaxWidth()
            .clip(shape)
            .background(bgBrush)
            .then(
                if (isCurrent) Modifier.border(1.dp, Color(0xFF5EEAD4).copy(alpha = 0.5f), shape)
                else Modifier
            )
            .clickable(onClick = onClick)
            .padding(start = 12.dp, end = 10.dp, top = 12.dp, bottom = 12.dp)
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            StationArtwork(station, 58.dp, 17.dp)
            Spacer(Modifier.width(13.dp))
            Column(Modifier.weight(1f)) {
                Text(
                    station.name,
                    style = MaterialTheme.typography.titleMedium,
                    fontWeight = FontWeight.SemiBold,
                    color = Color(0xFFF0F7F5),
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis
                )
                Spacer(Modifier.height(3.dp))
                if (isCurrent) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        if (isBuffering) {
                            CircularProgressIndicator(Modifier.size(10.dp), strokeWidth = 1.5.dp, color = MaterialTheme.colorScheme.primary)
                        } else if (isPlaying) {
                            EqualizerBars(color = MaterialTheme.colorScheme.primary)
                        }
                        if (isBuffering || isPlaying) Spacer(Modifier.width(6.dp))
                        Text(
                            when {
                                isBuffering -> "Buffering…"
                                isPlaying -> "Playing"
                                else -> "Paused"
                            },
                            style = MaterialTheme.typography.labelMedium,
                            color = MaterialTheme.colorScheme.primary,
                            fontWeight = FontWeight.SemiBold
                        )
                    }
                } else {
                    Text(
                        stationMeta(station),
                        style = MaterialTheme.typography.bodySmall,
                        color = Color(0xFFA4BAB4),
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis
                    )
                }
            }
            IconButton(onClick = onToggleFavorite, modifier = Modifier.size(40.dp)) {
                Icon(
                    if (isFavorite) Icons.Rounded.Favorite else Icons.Rounded.FavoriteBorder,
                    contentDescription = if (isFavorite) "Remove from favorites" else "Favorite",
                    tint = if (isFavorite) Color(0xFF5EEAD4) else Color(0xFF8FA6A0),
                    modifier = Modifier.size(22.dp)
                )
            }
            Box(
                modifier = Modifier
                    .size(42.dp)
                    .clip(CircleShape)
                    .then(
                        if (isCurrent) Modifier.background(AccentGradient)
                        else Modifier.background(Color.White.copy(alpha = 0.09f))
                    ),
                contentAlignment = Alignment.Center
            ) {
                Icon(
                    if (isCurrent && (isPlaying || isBuffering)) Icons.Rounded.Pause else Icons.Rounded.PlayArrow,
                    contentDescription = "Play",
                    tint = if (isCurrent) Color(0xFF00352F) else Color(0xFFE6F1EE),
                    modifier = Modifier.size(23.dp)
                )
            }
        }
    }
}

@Composable
private fun MiniPlayer(
    station: Station,
    isPlaying: Boolean,
    isBuffering: Boolean,
    error: String?,
    captionOn: Boolean,
    onTogglePlay: () -> Unit,
    onToggleCaption: () -> Unit,
    onOpen: () -> Unit,
    modifier: Modifier = Modifier
) {
    val shape = RoundedCornerShape(26.dp)
    Box(
        modifier = modifier
            .fillMaxWidth()
            .padding(horizontal = 12.dp, vertical = 8.dp)
            .shadow(18.dp, shape, clip = false)
            .clip(shape)
            .background(Brush.linearGradient(listOf(Color(0xFF1B3F38), Color(0xFF112722))))
            .border(1.dp, Color.White.copy(alpha = 0.09f), shape)
            .padding(start = 10.dp, end = 8.dp, top = 10.dp, bottom = 10.dp)
    ) {
        Column {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Row(
                    modifier = Modifier
                        .weight(1f)
                        .clip(RoundedCornerShape(16.dp))
                        .clickable(onClick = onOpen)
                        .padding(end = 6.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    StationArtwork(station, 46.dp, 14.dp)
                    Spacer(Modifier.width(11.dp))
                    Column(Modifier.weight(1f)) {
                        Text(
                            station.name,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                            style = MaterialTheme.typography.titleSmall,
                            fontWeight = FontWeight.SemiBold,
                            color = Color(0xFFF0F7F5)
                        )
                        Spacer(Modifier.height(2.dp))
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            if (error == null && isPlaying) {
                                EqualizerBars(color = MaterialTheme.colorScheme.primary)
                                Spacer(Modifier.width(6.dp))
                            }
                            Text(
                                when {
                                    error != null -> error
                                    isBuffering -> "Buffering…"
                                    isPlaying -> "Playing"
                                    else -> "Paused"
                                },
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis,
                                style = MaterialTheme.typography.labelSmall,
                                color = when {
                                    error != null -> MaterialTheme.colorScheme.error
                                    isPlaying -> MaterialTheme.colorScheme.primary
                                    else -> Color(0xFFA4BAB4)
                                }
                            )
                        }
                    }
                }
                IconButton(onClick = onToggleCaption, modifier = Modifier.size(40.dp)) {
                    Icon(
                        Icons.Rounded.Subtitles,
                        contentDescription = "Live captions",
                        tint = if (captionOn) Color(0xFF5EEAD4) else Color(0xFFB4C7C2),
                        modifier = Modifier.size(22.dp)
                    )
                }
                Box(
                    modifier = Modifier
                        .size(44.dp)
                        .clip(CircleShape)
                        .background(AccentGradient)
                        .clickable(onClick = onTogglePlay),
                    contentAlignment = Alignment.Center
                ) {
                    Icon(
                        if (isPlaying || isBuffering) Icons.Rounded.Pause else Icons.Rounded.PlayArrow,
                        contentDescription = if (isPlaying) "Pause" else "Play",
                        tint = Color(0xFF00352F),
                        modifier = Modifier.size(24.dp)
                    )
                }
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun NowPlayingSheet(
    station: Station,
    isPlaying: Boolean,
    isBuffering: Boolean,
    error: String?,
    isFavorite: Boolean,
    sleepRemaining: Long?,
    captionState: CaptionState,
    captionOn: Boolean,
    onToggleCaption: () -> Unit,
    onExpandCaptions: () -> Unit,
    onTogglePlay: () -> Unit,
    onStop: () -> Unit,
    onSleep: (Int?) -> Unit,
    onToggleFavorite: () -> Unit,
    onDismiss: () -> Unit
) {
    val sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    ModalBottomSheet(
        onDismissRequest = onDismiss,
        sheetState = sheetState,
        containerColor = Color(0xFF0D1F1B),
        contentColor = Color(0xFFE6F1EE),
        dragHandle = { BottomSheetDefaults.DragHandle(color = Color.White.copy(alpha = 0.25f)) }
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 28.dp)
                .padding(bottom = 30.dp),
            horizontalAlignment = Alignment.CenterHorizontally
        ) {
            StationArtwork(station, 176.dp, 38.dp)
            Spacer(Modifier.height(24.dp))
            Text(
                station.name,
                style = MaterialTheme.typography.headlineSmall,
                fontWeight = FontWeight.Bold,
                textAlign = TextAlign.Center,
                color = Color(0xFFF2F8F6),
                maxLines = 2,
                overflow = TextOverflow.Ellipsis
            )
            Spacer(Modifier.height(6.dp))
            Text(
                stationMeta(station),
                style = MaterialTheme.typography.bodyMedium,
                color = Color(0xFFA4BAB4)
            )
            Spacer(Modifier.height(14.dp))
            when {
                error != null -> Text(
                    error,
                    style = MaterialTheme.typography.labelLarge,
                    color = MaterialTheme.colorScheme.error,
                    textAlign = TextAlign.Center
                )
                else -> Row(verticalAlignment = Alignment.CenterVertically) {
                    if (isBuffering) {
                        CircularProgressIndicator(Modifier.size(12.dp), strokeWidth = 2.dp, color = Color(0xFF5EEAD4))
                    } else if (isPlaying) {
                        EqualizerBars(color = Color(0xFF5EEAD4))
                    }
                    if (isBuffering || isPlaying) Spacer(Modifier.width(8.dp))
                    Text(
                        when {
                            isBuffering -> "Buffering…"
                            isPlaying -> "Playing"
                            else -> "Paused"
                        },
                        style = MaterialTheme.typography.labelLarge,
                        fontWeight = FontWeight.SemiBold,
                        color = Color(0xFF5EEAD4)
                    )
                }
            }
            if (captionOn) {
                Spacer(Modifier.height(6.dp))
                CaptionPanel(captionState, onClick = onExpandCaptions, modifier = Modifier.fillMaxWidth())
                Spacer(Modifier.height(8.dp))
            } else {
                Spacer(Modifier.height(20.dp))
            }
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(16.dp)
            ) {
                Box(
                    modifier = Modifier
                        .size(48.dp)
                        .clip(CircleShape)
                        .background(Color.White.copy(alpha = 0.07f))
                        .clickable(onClick = onToggleFavorite),
                    contentAlignment = Alignment.Center
                ) {
                    Icon(
                        if (isFavorite) Icons.Rounded.Favorite else Icons.Rounded.FavoriteBorder,
                        contentDescription = if (isFavorite) "Remove from favorites" else "Favorite",
                        tint = if (isFavorite) Color(0xFF5EEAD4) else Color(0xFFD7E5E1),
                        modifier = Modifier.size(24.dp)
                    )
                }
                Box(
                    modifier = Modifier
                        .size(48.dp)
                        .clip(CircleShape)
                        .background(if (captionOn) Color(0xFF5EEAD4).copy(alpha = 0.2f) else Color.White.copy(alpha = 0.07f))
                        .clickable(onClick = onToggleCaption),
                    contentAlignment = Alignment.Center
                ) {
                    Icon(
                        Icons.Rounded.Subtitles,
                        contentDescription = "Live captions",
                        tint = if (captionOn) Color(0xFF5EEAD4) else Color(0xFFD7E5E1),
                        modifier = Modifier.size(24.dp)
                    )
                }
                Box(
                    modifier = Modifier
                        .size(74.dp)
                        .clip(CircleShape)
                        .background(AccentGradient)
                        .clickable(onClick = onTogglePlay),
                    contentAlignment = Alignment.Center
                ) {
                    Icon(
                        if (isPlaying || isBuffering) Icons.Rounded.Pause else Icons.Rounded.PlayArrow,
                        contentDescription = if (isPlaying) "Pause" else "Play",
                        tint = Color(0xFF00352F),
                        modifier = Modifier.size(38.dp)
                    )
                }
                Box(
                    modifier = Modifier
                        .size(48.dp)
                        .clip(CircleShape)
                        .background(Color.White.copy(alpha = 0.07f))
                        .clickable(onClick = onStop),
                    contentAlignment = Alignment.Center
                ) {
                    Icon(
                        Icons.Rounded.Stop,
                        contentDescription = "Stop",
                        tint = Color(0xFFD7E5E1),
                        modifier = Modifier.size(24.dp)
                    )
                }
            }
            Spacer(Modifier.height(22.dp))
            Text(
                "Sleep timer",
                style = MaterialTheme.typography.labelMedium,
                color = Color(0xFF8FA6A0)
            )
            Spacer(Modifier.height(10.dp))
            Row(
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalAlignment = Alignment.CenterVertically
            ) {
                listOf(15, 30, 60, 90).forEach { m ->
                    SleepPill(text = "$m min", active = false) { onSleep(m) }
                }
            }
            if (sleepRemaining != null) {
                Spacer(Modifier.height(10.dp))
                SleepPill(text = "Cancel timer · ${formatRemaining(sleepRemaining)} left", active = true) { onSleep(null) }
            }
        }
    }
}

@Composable
private fun SleepPill(text: String, active: Boolean, onClick: () -> Unit) {
    Box(
        modifier = Modifier
            .clip(RoundedCornerShape(50))
            .background(if (active) Color(0xFF5EEAD4).copy(alpha = 0.18f) else Color.White.copy(alpha = 0.055f))
            .clickable(onClick = onClick)
            .padding(horizontal = 14.dp, vertical = 8.dp)
    ) {
        Text(
            text,
            style = MaterialTheme.typography.labelMedium,
            color = if (active) Color(0xFF5EEAD4) else Color(0xFFB4C7C2),
            fontWeight = FontWeight.Medium
        )
    }
}

@Composable
private fun CaptionStrip(state: CaptionState, onClick: () -> Unit, modifier: Modifier = Modifier) {
    val shape = RoundedCornerShape(20.dp)
    val idle = state.error == null && !state.downloading && !state.initializing &&
        state.lines.isEmpty() && state.partial.isBlank()
    val fullText = when {
        state.error != null -> state.error
        state.downloading -> "Downloading caption model ${(state.downloadProgress * 100).toInt()}%"
        state.initializing -> "Loading caption model…"
        idle -> "Listening…"
        else -> (listOfNotNull(state.lines.lastOrNull()?.text) + state.partial)
            .filter { it.isNotBlank() }
            .joinToString(" ")
    }
    val text = if (fullText.length > 40) "…" + fullText.takeLast(40) else fullText
    Box(
        modifier = modifier
            .fillMaxWidth()
            .clip(shape)
            .background(Color(0xF210211D))
            .clickable(onClick = onClick)
            .border(1.dp, Color.White.copy(alpha = 0.07f), shape)
            .padding(start = 14.dp, end = 10.dp, top = 11.dp, bottom = 11.dp)
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(
                "CC",
                fontSize = 10.sp,
                fontWeight = FontWeight.ExtraBold,
                color = Color(0xFF5EEAD4),
                modifier = Modifier
                    .clip(RoundedCornerShape(5.dp))
                    .background(Color(0xFF5EEAD4).copy(alpha = 0.14f))
                    .padding(horizontal = 5.dp, vertical = 2.dp)
            )
            Spacer(Modifier.width(10.dp))
            Text(
                text,
                modifier = Modifier.weight(1f),
                color = when {
                    state.error != null -> MaterialTheme.colorScheme.error
                    idle || state.initializing || state.downloading -> Color(0xFF8FA6A0)
                    else -> Color(0xFFEAF4F1)
                },
                fontSize = 15.sp,
                lineHeight = 20.sp,
                fontWeight = FontWeight.Medium,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis
            )
            Spacer(Modifier.width(6.dp))
            Icon(
                Icons.Rounded.Fullscreen,
                contentDescription = "Full-screen captions",
                tint = Color(0xFF8FA6A0),
                modifier = Modifier.size(18.dp)
            )
        }
    }
}

@Composable
private fun CaptionPanel(state: CaptionState, onClick: (() -> Unit)? = null, modifier: Modifier = Modifier) {
    Box(
        modifier = modifier
            .heightIn(min = 96.dp)
            .padding(horizontal = 10.dp)
            .then(if (onClick != null) Modifier.clickable(onClick = onClick) else Modifier),
        contentAlignment = Alignment.Center
    ) {
        if (onClick != null) {
            Icon(
                Icons.Rounded.Fullscreen,
                contentDescription = "Full-screen captions",
                tint = Color(0xFF7E9791),
                modifier = Modifier
                    .align(Alignment.TopEnd)
                    .padding(top = 6.dp, end = 2.dp)
                    .size(17.dp)
            )
        }
        when {
            state.error != null -> {
                Text(
                    state.error,
                    color = MaterialTheme.colorScheme.error,
                    fontSize = 15.sp,
                    lineHeight = 22.sp,
                    textAlign = TextAlign.Center
                )
            }
            state.downloading -> {
                Text(
                    "Downloading caption model ${(state.downloadProgress * 100).toInt()}%",
                    color = Color(0xFFA4BAB4),
                    fontSize = 15.sp,
                    lineHeight = 22.sp,
                    textAlign = TextAlign.Center
                )
            }
            state.initializing -> {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    CircularProgressIndicator(Modifier.size(14.dp), strokeWidth = 2.dp, color = Color(0xFF5EEAD4))
                    Spacer(Modifier.width(8.dp))
                    Text("Loading caption model…", color = Color(0xFFA4BAB4), fontSize = 15.sp)
                }
            }
            state.lines.isEmpty() && state.partial.isBlank() -> {
                Text("Listening…", color = Color(0xFF8FA6A0), fontSize = 15.sp)
            }
            else -> {
                val current = state.partial.ifBlank { state.lines.lastOrNull()?.text.orEmpty() }
                val previous = if (state.partial.isNotBlank()) {
                    state.lines.lastOrNull()?.text
                } else {
                    state.lines.dropLast(1).lastOrNull()?.text
                }
                Column(
                    horizontalAlignment = Alignment.CenterHorizontally,
                    verticalArrangement = Arrangement.spacedBy(5.dp)
                ) {
                    if (!previous.isNullOrBlank()) {
                        Text(
                            previous,
                            color = Color(0xFF93ACA6),
                            fontSize = 15.sp,
                            lineHeight = 21.sp,
                            textAlign = TextAlign.Center,
                            maxLines = 2,
                            overflow = TextOverflow.Ellipsis
                        )
                    }
                    Text(
                        current,
                        color = Color(0xFFF5FBF9),
                        fontSize = 19.sp,
                        lineHeight = 26.sp,
                        fontWeight = FontWeight.SemiBold,
                        textAlign = TextAlign.Center,
                        maxLines = 2,
                        overflow = TextOverflow.Ellipsis
                    )
                }
            }
        }
    }
}

@Composable
private fun CaptionDownloadDialog(state: CaptionState, onDownload: () -> Unit, onDismiss: () -> Unit) {
    AlertDialog(
        onDismissRequest = onDismiss,
        containerColor = Color(0xFF10221E),
        titleContentColor = Color(0xFFF2F8F6),
        textContentColor = Color(0xFFB4C7C2),
        title = {
            Text(
                when {
                    state.downloading -> "Downloading caption model"
                    state.downloadError != null -> "Download failed"
                    else -> "Offline caption model"
                },
                fontWeight = FontWeight.Bold
            )
        },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                when {
                    state.downloading -> {
                        LinearProgressIndicator(
                            progress = { state.downloadProgress },
                            modifier = Modifier
                                .fillMaxWidth()
                                .clip(RoundedCornerShape(50)),
                            color = Color(0xFF5EEAD4),
                            trackColor = Color.White.copy(alpha = 0.08f)
                        )
                        Text(
                            "${(state.downloadProgress * 100).toInt()}%  ·  ${formatMb(state.downloadedBytes)} / ${formatMb(state.totalBytes)} MB",
                            style = MaterialTheme.typography.bodySmall,
                            color = Color(0xFFB4C7C2)
                        )
                        Text(
                            "You can close this dialog; the download continues in the background.",
                            style = MaterialTheme.typography.bodySmall,
                            color = Color(0xFF8FA6A0)
                        )
                    }
                    state.downloadError != null -> {
                        Text("${state.downloadError}\nCheck your network and try again.")
                    }
                    else -> {
                        Text("Download the Cantonese/English speech model (~238 MB). It runs fully offline after downloading.")
                        Text(
                            "Large download — Wi-Fi is recommended.",
                            style = MaterialTheme.typography.bodySmall,
                            color = Color(0xFF8FA6A0)
                        )
                    }
                }
            }
        },
        confirmButton = {
            when {
                state.downloading -> TextButton(onClick = onDismiss) { Text("Background") }
                state.downloadError != null -> TextButton(onClick = onDownload) { Text("Retry") }
                else -> TextButton(onClick = onDownload) { Text("Download") }
            }
        },
        dismissButton = {
            if (!state.downloading && state.downloadError == null) {
                TextButton(onClick = onDismiss) { Text("Cancel") }
            }
        }
    )
}

private fun formatMb(bytes: Long): String {
    return "%.1f".format(bytes / 1_000_000.0)
}

@Composable
private fun CaptionScreen(
    station: Station,
    cap: CaptionState,
    isPlaying: Boolean,
    isBuffering: Boolean,
    error: String?,
    sleepRemaining: Long?,
    onTogglePlay: () -> Unit,
    onStop: () -> Unit,
    onSleep: (Int?) -> Unit,
    onToggleCaption: () -> Unit,
    onClose: () -> Unit
) {
    BackHandler(onBack = onClose)
    val view = LocalView.current
    DisposableEffect(view) {
        val prev = view.keepScreenOn
        view.keepScreenOn = true
        onDispose { view.keepScreenOn = prev }
    }
    var menuOpen by remember { mutableStateOf(false) }
    Box(
        modifier = Modifier
            .fillMaxSize()
            .background(BgGradient)
            .pointerInput(Unit) {
                awaitPointerEventScope {
                    while (true) awaitPointerEvent()
                }
            }
    ) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .statusBarsPadding()
                .navigationBarsPadding()
        ) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 20.dp, vertical = 12.dp),
                verticalAlignment = Alignment.CenterVertically
            ) {
                StationArtwork(station, 42.dp, 13.dp)
                Spacer(Modifier.width(12.dp))
                Column(Modifier.weight(1f)) {
                    Text(
                        station.name,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                        fontSize = 16.sp,
                        fontWeight = FontWeight.SemiBold,
                        color = Color(0xFFF2F8F6)
                    )
                    Text(
                        when {
                            error != null -> error
                            isBuffering -> "Buffering…"
                            isPlaying -> "Playing · Live captions"
                            else -> "Paused"
                        },
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                        fontSize = 12.sp,
                        color = when {
                            error != null -> MaterialTheme.colorScheme.error
                            isPlaying -> Color(0xFF5EEAD4)
                            else -> Color(0xFF9FB5AF)
                        }
                    )
                }
                Box(
                    modifier = Modifier
                        .size(40.dp)
                        .clip(CircleShape)
                        .background(Color.White.copy(alpha = 0.07f))
                        .clickable(onClick = onClose),
                    contentAlignment = Alignment.Center
                ) {
                    Icon(
                        Icons.Rounded.Close,
                        contentDescription = "Close captions",
                        tint = Color(0xFFD7E5E1),
                        modifier = Modifier.size(21.dp)
                    )
                }
            }

            Box(
                modifier = Modifier
                    .weight(1f)
                    .fillMaxWidth()
            ) {
                when {
                    cap.error != null -> CenterMessage(cap.error, isError = true)
                    cap.downloading -> Column(
                        modifier = Modifier.align(Alignment.Center),
                        horizontalAlignment = Alignment.CenterHorizontally
                    ) {
                        Text(
                            "Downloading caption model ${(cap.downloadProgress * 100).toInt()}%",
                            color = Color(0xFFA4BAB4),
                            fontSize = 16.sp
                        )
                        Spacer(Modifier.height(4.dp))
                        Text(
                            "${formatMb(cap.downloadedBytes)} / ${formatMb(cap.totalBytes)} MB",
                            color = Color(0xFF7E9791),
                            fontSize = 13.sp
                        )
                    }
                    cap.initializing -> Row(
                        modifier = Modifier.align(Alignment.Center),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        CircularProgressIndicator(Modifier.size(16.dp), strokeWidth = 2.dp, color = Color(0xFF5EEAD4))
                        Spacer(Modifier.width(10.dp))
                        Text("Loading caption model…", color = Color(0xFFA4BAB4), fontSize = 16.sp)
                    }
                    cap.lines.isEmpty() && cap.partial.isBlank() -> Column(
                        modifier = Modifier.align(Alignment.Center),
                        horizontalAlignment = Alignment.CenterHorizontally
                    ) {
                        if (isPlaying) EqualizerBars(color = Color(0xFF5EEAD4))
                        Spacer(Modifier.height(12.dp))
                        Text("Listening…", color = Color(0xFF8FA6A0), fontSize = 16.sp)
                    }
                    else -> CaptionTranscript(cap)
                }
            }

            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(top = 6.dp, bottom = 10.dp),
                horizontalArrangement = Arrangement.Center,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Box {
                    IconButton(onClick = { menuOpen = true }, modifier = Modifier.size(48.dp)) {
                        Icon(
                            Icons.Rounded.Timer,
                            contentDescription = "Sleep timer",
                            tint = if (sleepRemaining != null) Color(0xFF5EEAD4) else Color(0xFFB4C7C2),
                            modifier = Modifier.size(24.dp)
                        )
                    }
                    DropdownMenu(expanded = menuOpen, onDismissRequest = { menuOpen = false }) {
                        DropdownMenuItem(
                            text = { Text("Cancel timer") },
                            onClick = {
                                onSleep(null)
                                menuOpen = false
                            }
                        )
                        listOf(15, 30, 60, 90).forEach { m ->
                            DropdownMenuItem(
                                text = { Text("Pause in $m min") },
                                onClick = {
                                    onSleep(m)
                                    menuOpen = false
                                }
                            )
                        }
                    }
                }
                Spacer(Modifier.width(14.dp))
                Box(
                    modifier = Modifier
                        .size(48.dp)
                        .clip(CircleShape)
                        .background(Color(0xFF5EEAD4).copy(alpha = 0.2f))
                        .clickable(onClick = onToggleCaption),
                    contentAlignment = Alignment.Center
                ) {
                    Icon(
                        Icons.Rounded.Subtitles,
                        contentDescription = "Close captions",
                        tint = Color(0xFF5EEAD4),
                        modifier = Modifier.size(24.dp)
                    )
                }
                Spacer(Modifier.width(14.dp))
                Box(
                    modifier = Modifier
                        .size(64.dp)
                        .clip(CircleShape)
                        .background(AccentGradient)
                        .clickable(onClick = onTogglePlay),
                    contentAlignment = Alignment.Center
                ) {
                    Icon(
                        if (isPlaying || isBuffering) Icons.Rounded.Pause else Icons.Rounded.PlayArrow,
                        contentDescription = if (isPlaying) "Pause" else "Play",
                        tint = Color(0xFF00352F),
                        modifier = Modifier.size(32.dp)
                    )
                }
                Spacer(Modifier.width(14.dp))
                Box(
                    modifier = Modifier
                        .size(48.dp)
                        .clip(CircleShape)
                        .background(Color.White.copy(alpha = 0.07f))
                        .clickable(onClick = onStop),
                    contentAlignment = Alignment.Center
                ) {
                    Icon(
                        Icons.Rounded.Stop,
                        contentDescription = "Stop",
                        tint = Color(0xFFD7E5E1),
                        modifier = Modifier.size(23.dp)
                    )
                }
            }
            if (sleepRemaining != null) {
                Text(
                    "Sleep timer · ${formatRemaining(sleepRemaining)} left",
                    fontSize = 12.sp,
                    color = Color(0xFF5EEAD4),
                    textAlign = TextAlign.Center,
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(bottom = 8.dp)
                )
            }
        }
    }
}

@Composable
private fun CenterMessage(text: String, isError: Boolean = false) {
    Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
        Text(
            text,
            color = if (isError) MaterialTheme.colorScheme.error else Color(0xFF9FB5AF),
            fontSize = 16.sp,
            lineHeight = 24.sp,
            textAlign = TextAlign.Center,
            modifier = Modifier.padding(horizontal = 32.dp)
        )
    }
}

@Composable
private fun CaptionTranscript(cap: CaptionState) {
    data class Entry(val key: String, val text: String, val kind: Int, val age: Int)
    val listState = rememberLazyListState()
    val entries = ArrayList<Entry>(cap.lines.size + 1)
    cap.lines.forEachIndexed { i, cue ->
        val age = cap.lines.lastIndex - i
        entries.add(Entry("cue-${cue.id}", cue.text, if (age == 0) 1 else 2, age))
    }
    val partial = cap.partial.trim()
    if (partial.isNotBlank()) entries.add(Entry("partial", partial, 0, 0))
    val scope = rememberCoroutineScope()
    val newestIndex = entries.lastIndex
    // Explicit follow flag: stays true until the user drags the transcript by hand.
    var autoFollow by remember { mutableStateOf(true) }

    // Always pin the newest caption to the bottom reading zone.
    LaunchedEffect(cap.lines.size) {
        if (newestIndex >= 0 && autoFollow) {
            if (partial.isBlank()) listState.animateScrollToItem(newestIndex)
            else listState.scrollToItem(newestIndex)
        }
    }
    LaunchedEffect(cap.partial) {
        if (newestIndex >= 0 && autoFollow) {
            listState.scrollToItem(newestIndex)
        }
    }
    // Resume auto-follow if the user manually scrolls back to the latest caption.
    LaunchedEffect(listState) {
        snapshotFlow { listState.isScrollInProgress to listState.canScrollForward }
            .collect { (scrolling, canScrollForward) ->
                if (!scrolling && !canScrollForward && !autoFollow) {
                    autoFollow = true
                }
            }
    }

    Box(Modifier.fillMaxSize()) {
        LazyColumn(
            state = listState,
            modifier = Modifier
                .fillMaxSize()
                .pointerInput(Unit) {
                    awaitEachGesture {
                        val down = awaitFirstDown(requireUnconsumed = false)
                        var dragged = false
                        var lastY = down.position.y
                        while (true) {
                            val event = awaitPointerEvent()
                            val change = event.changes.firstOrNull { it.id == down.id } ?: break
                            val dy = change.position.y - lastY
                            lastY = change.position.y
                            if (change.pressed && abs(dy) > 0.5f) dragged = true
                            if (!change.pressed) break
                        }
                        if (dragged) {
                            autoFollow = false
                        }
                    }
                },
            // Newest caption stays in the lower-middle reading zone, with generous
            // space above the bottom controls (thumb zone).
            contentPadding = PaddingValues(start = 24.dp, end = 24.dp, top = 12.dp, bottom = 172.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp, Alignment.Bottom)
        ) {
            items(entries, key = { it.key }) { entry ->
                val isPartial = entry.kind == 0
                val isNewest = entry.kind == 0 || entry.kind == 1
                val alpha = if (isNewest) 1f else (0.92f - entry.age.coerceAtMost(8) * 0.07f).coerceAtLeast(0.42f)
                Text(
                    entry.text,
                    color = when {
                        isPartial -> Color(0xFF7DF3E1)
                        entry.kind == 1 -> Color(0xFFF5FBF9)
                        else -> Color(0xFFB9CEC8)
                    }.copy(alpha = alpha),
                    fontSize = if (isNewest) 24.sp else 21.sp,
                    lineHeight = if (isNewest) 34.sp else 30.sp,
                    fontWeight = if (isNewest) FontWeight.SemiBold else FontWeight.Normal
                )
            }
        }
        if (!autoFollow) {
            Box(
                modifier = Modifier
                    .align(Alignment.BottomCenter)
                    .padding(bottom = 14.dp)
                    .clip(RoundedCornerShape(50))
                    .background(Color(0xF21B3F38))
                    .border(1.dp, Color.White.copy(alpha = 0.1f), RoundedCornerShape(50))
                    .clickable {
                        autoFollow = true
                        scope.launch { listState.animateScrollToItem(newestIndex.coerceAtLeast(0)) }
                    }
                    .padding(horizontal = 16.dp, vertical = 9.dp)
            ) {
                Text(
                    "Jump to latest ↓",
                    fontSize = 13.sp,
                    fontWeight = FontWeight.Medium,
                    color = Color(0xFFE6F5F1)
                )
            }
        }
    }
}

@Composable
private fun EmptyState(searchMode: Boolean, tab: FeedTab) {
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .padding(vertical = 56.dp),
        horizontalAlignment = Alignment.CenterHorizontally
    ) {
        Box(
            modifier = Modifier
                .size(72.dp)
                .clip(CircleShape)
                .background(Color.White.copy(alpha = 0.05f)),
            contentAlignment = Alignment.Center
        ) {
            Icon(
                Icons.Rounded.Radio,
                contentDescription = null,
                tint = Color(0xFF5A7A73),
                modifier = Modifier.size(34.dp)
            )
        }
        Spacer(Modifier.height(16.dp))
        when {
            searchMode -> {
                Text("No matching stations", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold, color = Color(0xFFDCE9E6))
                Spacer(Modifier.height(4.dp))
                Text("Try a different keyword", style = MaterialTheme.typography.bodySmall, color = Color(0xFF8FA6A0))
            }
            tab == FeedTab.FAVORITES -> {
                Text("No favorites yet", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold, color = Color(0xFFDCE9E6))
                Spacer(Modifier.height(4.dp))
                Text("Tap the heart next to a station to save it", style = MaterialTheme.typography.bodySmall, color = Color(0xFF8FA6A0))
            }
            else -> {
                Text("No stations available", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold, color = Color(0xFFDCE9E6))
                Spacer(Modifier.height(4.dp))
                Text("Tap refresh at the top right to retry", style = MaterialTheme.typography.bodySmall, color = Color(0xFF8FA6A0))
            }
        }
    }
}

@Composable
private fun AddStationDialog(onDismiss: () -> Unit, onAdd: (String, String) -> Unit) {
    var name by remember { mutableStateOf("") }
    var url by remember { mutableStateOf("") }
    AlertDialog(
        onDismissRequest = onDismiss,
        containerColor = Color(0xFF10221E),
        titleContentColor = Color(0xFFF2F8F6),
        textContentColor = Color(0xFFB4C7C2),
        title = { Text("Add custom station", fontWeight = FontWeight.Bold) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                OutlinedTextField(
                    value = name,
                    onValueChange = { name = it },
                    label = { Text("Name (optional)") },
                    singleLine = true,
                    shape = RoundedCornerShape(14.dp),
                    modifier = Modifier.fillMaxWidth()
                )
                OutlinedTextField(
                    value = url,
                    onValueChange = { url = it },
                    label = { Text("Stream URL") },
                    placeholder = { Text("https://") },
                    singleLine = true,
                    shape = RoundedCornerShape(14.dp),
                    modifier = Modifier.fillMaxWidth()
                )
            }
        },
        confirmButton = {
            TextButton(onClick = { onAdd(name, url) }, enabled = url.isNotBlank()) {
                Text("Add", fontWeight = FontWeight.SemiBold)
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) {
                Text("Cancel")
            }
        }
    )
}

private fun formatRemaining(sec: Long): String {
    val s = sec.coerceAtLeast(0)
    return "%d:%02d".format(s / 60, s % 60)
}
