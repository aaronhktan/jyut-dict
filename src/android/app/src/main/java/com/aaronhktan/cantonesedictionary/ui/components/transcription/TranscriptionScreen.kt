package com.aaronhktan.cantonesedictionary.ui.components.transcription

import android.Manifest
import android.content.ClipData
import android.content.pm.PackageManager
import android.os.Build
import android.speech.SpeechRecognizer
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.animateContentSize
import androidx.compose.animation.core.EaseOut
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.focusable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.WindowInsetsSides
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.only
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.wrapContentSize
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ErrorOutline
import androidx.compose.material.icons.filled.KeyboardArrowDown
import androidx.compose.material.icons.filled.Mic
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.AlertDialogDefaults
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.DropdownMenuGroup
import androidx.compose.material3.DropdownMenuPopup
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.MenuAnchorPosition
import androidx.compose.material3.MenuDefaults
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.PlainTooltip
import androidx.compose.material3.SelectableDropdownMenuItem
import androidx.compose.material3.SheetValue
import androidx.compose.material3.SplitButtonDefaults
import androidx.compose.material3.SplitButtonLayout
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TooltipAnchorPosition
import androidx.compose.material3.TooltipBox
import androidx.compose.material3.TooltipDefaults
import androidx.compose.material3.rememberBottomSheetState
import androidx.compose.material3.rememberTooltipState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.TransformOrigin
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.platform.ClipEntry
import androidx.compose.ui.platform.LocalClipboard
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.res.dimensionResource
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.paneTitle
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import com.aaronhktan.cantonesedictionary.R
import com.aaronhktan.cantonesedictionary.ui.theme.CantoneseDictionaryTheme
import kotlinx.coroutines.launch
import java.util.Locale

private val dicationLocales: Map<Locale, String> = mapOf(
    Locale.forLanguageTag("yue-HK") to "Cantonese",
    Locale.forLanguageTag("zh-TW") to "Mandarin",
    Locale.forLanguageTag("en-US") to "English",
)

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun TranscriptionScreen(
    transcriptionScreenUiState: TranscriptionScreenUiState,
    onTranscriptionStart: (Locale) -> Unit,
    onTranscriptionLanguageChanged: (Locale) -> Unit,
    onDismissRequest: () -> Unit,
    onSearch: (Locale, String) -> Unit,
    modifier: Modifier = Modifier
) {
    val context = LocalContext.current

    val sheetState = rememberBottomSheetState(
        initialValue = SheetValue.Hidden,
        enabledValues = setOf(SheetValue.Hidden, SheetValue.Expanded)
    )
    var transcriptionLanguageSelectorExpanded by rememberSaveable { mutableStateOf(false) }

    LaunchedEffect(transcriptionScreenUiState.sheetStateValue) {
        when (transcriptionScreenUiState.sheetStateValue) {
            SheetValue.Expanded -> sheetState.expand()
            else -> sheetState.hide()
        }
    }

    ModalBottomSheet(
        onDismissRequest = onDismissRequest,
        modifier = modifier,
        sheetState = sheetState,
        tonalElevation = dimensionResource(R.dimen.sheet_elevation),
        contentWindowInsets = {
            WindowInsets.safeDrawing.only(WindowInsetsSides.Bottom)
        },
    ) {
        var hasAudioPermission by remember {
            mutableStateOf(
                ContextCompat.checkSelfPermission(
                    context,
                    Manifest.permission.RECORD_AUDIO
                ) == PackageManager.PERMISSION_GRANTED
            )
        }
        var audioPermissionRequested by remember { mutableStateOf(false) }

        val permissionLauncher = rememberLauncherForActivityResult(
            contract = ActivityResultContracts.RequestPermission()
        ) { isGranted ->
            audioPermissionRequested = true
            hasAudioPermission = isGranted
        }

        LaunchedEffect(Unit) {
            if (!hasAudioPermission) {
                permissionLauncher.launch(
                    Manifest.permission.RECORD_AUDIO
                )
            } else {
                audioPermissionRequested = true
            }
        }

        TranscriptionScreenContent(
            transcriptionScreenUiState,
            transcriptionLanguageSelectorExpanded,
            audioPermissionRequested,
            hasAudioPermission,
            onDismissRequest,
            onTranscriptionStart,
            onTranscriptionLanguageSelectorToggled = { value ->
                transcriptionLanguageSelectorExpanded = value
            },
            onTranscriptionLanguageChanged = { locale ->
                onTranscriptionLanguageChanged(locale)
                transcriptionLanguageSelectorExpanded = false
            },
            onSearch,
            modifier = Modifier.fillMaxHeight(0.75f)
        )
    }

    val speechErrors = mutableSetOf(
        SpeechRecognizer.ERROR_NETWORK,
        SpeechRecognizer.ERROR_NETWORK_TIMEOUT,
        SpeechRecognizer.ERROR_AUDIO,
        SpeechRecognizer.ERROR_SERVER,
        SpeechRecognizer.ERROR_CLIENT,
        SpeechRecognizer.ERROR_RECOGNIZER_BUSY,
        SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS,
    )
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
        speechErrors.addAll(
            listOf(
                SpeechRecognizer.ERROR_SERVER_DISCONNECTED,
                SpeechRecognizer.ERROR_TOO_MANY_REQUESTS,
                SpeechRecognizer.ERROR_LANGUAGE_NOT_SUPPORTED,
                SpeechRecognizer.ERROR_LANGUAGE_UNAVAILABLE,
            )
        )
    }
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
        speechErrors.add(SpeechRecognizer.ERROR_CANNOT_CHECK_SUPPORT)
    }
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.UPSIDE_DOWN_CAKE) {
        speechErrors.add(SpeechRecognizer.ERROR_CANNOT_LISTEN_TO_DOWNLOAD_EVENTS)
    }

    AnimatedVisibility(
        transcriptionScreenUiState.speechRecognizerError != null &&
                speechErrors.contains(transcriptionScreenUiState.speechRecognizerError)
    ) {
        Box(modifier = Modifier.padding(horizontal = dimensionResource(R.dimen.content_padding))) {
            TranscriptionError(
                transcriptionScreenUiState.speechRecognizerError,
                onDismissRequest = onDismissRequest
            )
        }
    }
}

@Composable
private fun TranscriptionScreenContent(
    transcriptionScreenUiState: TranscriptionScreenUiState,
    transcriptionLanguageSelectorExpanded: Boolean,
    audioPermissionRequested: Boolean,
    hasAudioPermission: Boolean,
    onDismissRequest: () -> Unit,
    onTranscriptionStart: (Locale) -> Unit,
    onTranscriptionLanguageSelectorToggled: (Boolean) -> Unit,
    onTranscriptionLanguageChanged: (Locale) -> Unit,
    onSearch: (Locale, String) -> Unit,
    modifier: Modifier = Modifier
) {
    val clipboardManager = LocalClipboard.current

    val scope = rememberCoroutineScope()
    var seen by rememberSaveable { mutableStateOf(false) }

    val circleSize = (transcriptionScreenUiState.micDB + 2 / 15f).coerceIn(0f, 1f)
    val scale by animateFloatAsState(
        targetValue = circleSize + 0.75f,
        animationSpec = tween(
            durationMillis = 100,
            easing = EaseOut
        ),
    )

    LaunchedEffect(hasAudioPermission, audioPermissionRequested) {
        if (!audioPermissionRequested || transcriptionScreenUiState.isTranscribing || seen) {
            return@LaunchedEffect
        }
        seen = true
        onTranscriptionStart(transcriptionScreenUiState.speechLocale)
    }

    BoxWithConstraints(
        modifier = modifier
            .fillMaxSize(),
    ) {
        Column(
            modifier = Modifier
                .padding(dimensionResource(R.dimen.content_padding))
                .fillMaxWidth()
                .heightIn(min = maxHeight)
                .verticalScroll(rememberScrollState()),
            verticalArrangement = Arrangement.spacedBy(dimensionResource(R.dimen.column_spacing)),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            Box(
                modifier = Modifier
                    .wrapContentSize()
            ) {
                LanguageSelector(
                    transcriptionScreenUiState = transcriptionScreenUiState,
                    languageSelectorExpanded = transcriptionLanguageSelectorExpanded,
                    onLanguageSelectorToggled = onTranscriptionLanguageSelectorToggled,
                    onLanguageChanged = onTranscriptionLanguageChanged
                )
            }

            Spacer(modifier = Modifier.weight(1f))

            Box(
                contentAlignment = Alignment.Center,
                modifier = Modifier
            ) {
                Box(
                    modifier = Modifier
                        .padding(dimensionResource(R.dimen.microphone_circle_padding))
                        .size(140.dp)
                        .graphicsLayer {
                            scaleX = scale
                            scaleY = scale
                            transformOrigin = TransformOrigin.Center
                        }
                        .animateContentSize(),
                    contentAlignment = Alignment.Center
                ) {
                    Box(
                        modifier = Modifier
                            .matchParentSize()
                            .clip(CircleShape)
                            .background(
                                color = if (transcriptionScreenUiState.isTranscribing) MaterialTheme.colorScheme.secondaryContainer else MaterialTheme.colorScheme.surfaceContainer,
                                CircleShape
                            )
                            .clickable(
                                interactionSource = remember { MutableInteractionSource() },
                                indication = null,
                                onClick = {
                                    if (!transcriptionScreenUiState.isTranscribing) {
                                        onTranscriptionStart(transcriptionScreenUiState.speechLocale)
                                    }
                                }
                            )
                    )
                }

                Image(
                    imageVector = Icons.Filled.Mic,
                    contentDescription = "Microphone icon",
                    modifier = Modifier
                        .size(90.dp)
                        .focusable(false)
                )
            }

            Spacer(modifier = Modifier.weight(1f))

            Button(
                onClick = {
                    scope.launch {
                        clipboardManager.setClipEntry(
                            ClipEntry(
                                ClipData.newPlainText(
                                    "",
                                    transcriptionScreenUiState.transcript
                                )
                            )
                        )
                    }
                },
                modifier = Modifier
                    .fillMaxWidth(),
                enabled = transcriptionScreenUiState.transcript.isNotEmpty(),
                shape = ButtonDefaults.shape,
                colors = ButtonDefaults.filledTonalButtonColors(),
                contentPadding = PaddingValues(dimensionResource(R.dimen.wide_button_padding)),
            ) {
                AnimatedContent(
                    targetState = "Copy: ${transcriptionScreenUiState.transcript}",
                    label = "Copy button text",
                ) { text ->
                    Text(
                        text = text,
                        overflow = TextOverflow.Ellipsis,
                        maxLines = 1,
                        style = MaterialTheme.typography.bodyLarge,
                    )
                }
            }

            Button(
                onClick = {
                    onDismissRequest()
                    onSearch(
                        transcriptionScreenUiState.speechLocale,
                        transcriptionScreenUiState.transcript
                    )
                },
                modifier = Modifier
                    .fillMaxWidth(),
                enabled = transcriptionScreenUiState.transcript.isNotEmpty(),
                shape = ButtonDefaults.shape,
                colors = ButtonDefaults.filledTonalButtonColors(),
                contentPadding = PaddingValues(dimensionResource(R.dimen.wide_button_padding)),
            ) {
                AnimatedContent(
                    targetState = "Search for: ${transcriptionScreenUiState.transcript}",
                    label = "Search button text",
                ) { text ->
                    Text(
                        text = text,
                        overflow = TextOverflow.Ellipsis,
                        maxLines = 1,
                        style = MaterialTheme.typography.bodyLarge,
                    )
                }
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun LanguageSelector(
    transcriptionScreenUiState: TranscriptionScreenUiState,
    languageSelectorExpanded: Boolean,
    onLanguageSelectorToggled: (Boolean) -> Unit,
    onLanguageChanged: (Locale) -> Unit,
    modifier: Modifier = Modifier
) {
    SplitButtonLayout(
        leadingButton = {
            SplitButtonDefaults.LeadingButton(
                onClick = { onLanguageSelectorToggled(true) }
            ) {
                val text =
                    when (transcriptionScreenUiState.speechLocale.toString().replace("_", "-")) {
                        "yue-HK" -> {
                            "Cantonese"
                        }

                        "zh-TW" -> {
                            "Mandarin"
                        }

                        else -> {
                            "English"
                        }
                    }
                Text(text, maxLines = 1)
            }
        },
        trailingButton = {
            val description = "Switch dictation language"
            TooltipBox(
                positionProvider =
                    TooltipDefaults.rememberTooltipPositionProvider(
                        TooltipAnchorPosition.Below
                    ),
                tooltip = {
                    PlainTooltip(
                        modifier =
                            Modifier.semantics {
                                liveRegion = LiveRegionMode.Assertive
                                paneTitle = description
                            }
                    ) {
                        Text(description)
                    }
                },
                state = rememberTooltipState(),
            ) {
                SplitButtonDefaults.TrailingButton(
                    checked = languageSelectorExpanded,
                    onCheckedChange = { onLanguageSelectorToggled(it) },
                    modifier =
                        Modifier.semantics {
                            stateDescription =
                                if (languageSelectorExpanded) "Expanded" else "Collapsed"
                            contentDescription = description
                        },
                ) {
                    val rotation: Float by
                    animateFloatAsState(
                        targetValue = if (languageSelectorExpanded) 180f else 0f,
                        label = "Trailing Icon Rotation",
                    )
                    Icon(
                        Icons.Filled.KeyboardArrowDown,
                        modifier =
                            Modifier
                                .size(SplitButtonDefaults.TrailingIconSize)
                                .graphicsLayer {
                                    this.rotationZ = rotation
                                },
                        contentDescription = "Trailing chevron icon",
                    )
                }
            }
        },
        modifier = modifier,
    )

    DropdownMenuPopup(
        expanded = languageSelectorExpanded,
        onDismissRequest = { onLanguageSelectorToggled(false) },
        popupPositionProvider = MenuDefaults.rememberDropdownMenuPopupPositionProvider(
            dropdownMenuAnchorPosition = MenuAnchorPosition.Above
        ),
    ) {
        DropdownMenuGroup(
            shapes = MenuDefaults.groupShape(0, 1),
            containerColor = MenuDefaults.groupVibrantContainerColor,
        ) {
            dicationLocales.entries.forEachIndexed { idx, (locale, description) ->
                SelectableDropdownMenuItem(
                    selected = transcriptionScreenUiState.speechLocale == locale,
                    text = { Text(description) },
                    shapes = MenuDefaults.itemShape(idx, dicationLocales.size),
                    onClick = { onLanguageChanged(locale) },
                    colors = MenuDefaults.selectableItemVibrantColors(),
                )
            }
        }
    }
}

@Composable
private fun TranscriptionError(
    error: Int?,
    onDismissRequest: () -> Unit,
    modifier: Modifier = Modifier
) {
    val uriHandler = LocalUriHandler.current

    val text = when (error) {
        SpeechRecognizer.ERROR_NETWORK, SpeechRecognizer.ERROR_NETWORK_TIMEOUT -> {
            "Speech Recognizer couldn't establish a network connection."
        }

        SpeechRecognizer.ERROR_AUDIO -> {
            "Speech Recognizer ran into an audio issue."
        }

        SpeechRecognizer.ERROR_SERVER, SpeechRecognizer.ERROR_SERVER_DISCONNECTED, SpeechRecognizer.ERROR_TOO_MANY_REQUESTS -> {
            "Speech Recognizer's server could not be reached."
        }

        SpeechRecognizer.ERROR_CLIENT -> {
            "An issue occurred on your device."
        }

        SpeechRecognizer.ERROR_RECOGNIZER_BUSY -> {
            "Speech Recognizer was busy."
        }

        SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS -> {
            "Speech Recognizer did not have sufficient permissions to run."
        }

        SpeechRecognizer.ERROR_LANGUAGE_NOT_SUPPORTED, SpeechRecognizer.ERROR_LANGUAGE_UNAVAILABLE -> {
            "Speech Recognizer cannot recognize speech in this language."
        }

        SpeechRecognizer.ERROR_CANNOT_LISTEN_TO_DOWNLOAD_EVENTS -> {
            "Speech Recognizer cannot get the recognition model."
        }

        SpeechRecognizer.ERROR_CANNOT_CHECK_SUPPORT, 14 -> {
            "Google Speech Recognizer couldn't be located on your device. Please verify that you have the Google app installed."
        }

        else -> {
            ""
        }
    }

    AlertDialog(
        onDismissRequest = onDismissRequest,
        confirmButton = { TextButton(onClick = onDismissRequest) { Text("OK") } },
        modifier = modifier,
        dismissButton = {
            if (error == 14 || error == SpeechRecognizer.ERROR_CANNOT_CHECK_SUPPORT) {
                TextButton(onClick = {
                    uriHandler.openUri("https://play.google.com/store/apps/details?id=com.google.android.googlequicksearchbox")
                }) { Text("Open Google Play") }
            }
        },
        icon = {
            Icon(
                Icons.Filled.ErrorOutline,
                contentDescription = null,
                modifier = Modifier.size(AlertDialogDefaults.IconSize),
            )
        },
        title = { Text(text = "Couldn't transcribe speech!") },
        text = { Text(text = text) },
    )
}

@OptIn(ExperimentalMaterial3Api::class)
@Preview(showBackground = true)
@Composable
fun TranscriptionContentPreview() {
    CantoneseDictionaryTheme {
        TranscriptionScreenContent(
            TranscriptionScreenUiState(),
            transcriptionLanguageSelectorExpanded = false,
            audioPermissionRequested = false,
            hasAudioPermission = false,
            onDismissRequest = {},
            onTranscriptionStart = {},
            onTranscriptionLanguageSelectorToggled = {},
            onTranscriptionLanguageChanged = {},
            onSearch = { _, _ -> })
    }
}