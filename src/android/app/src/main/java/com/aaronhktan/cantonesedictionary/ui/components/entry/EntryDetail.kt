package com.aaronhktan.cantonesedictionary.ui.components.entry

import android.content.ClipData
import android.speech.tts.TextToSpeech
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.tween
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Grid
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowForward
import androidx.compose.material.icons.automirrored.filled.VolumeUp
import androidx.compose.material.icons.filled.ArrowBackIosNew
import androidx.compose.material.icons.filled.Bookmark
import androidx.compose.material.icons.filled.BookmarkBorder
import androidx.compose.material.icons.filled.ContentCopy
import androidx.compose.material.icons.filled.ErrorOutline
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.AlertDialogDefaults
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.FilledIconButton
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.IconButtonDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.ClipEntry
import androidx.compose.ui.platform.LocalClipboard
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.res.dimensionResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import com.aaronhktan.cantonesedictionary.R
import com.aaronhktan.cantonesedictionary.data.datastore.Defaults
import com.aaronhktan.cantonesedictionary.logic.entry.CantoneseOptions
import com.aaronhktan.cantonesedictionary.logic.entry.Definition
import com.aaronhktan.cantonesedictionary.logic.entry.DefinitionsSet
import com.aaronhktan.cantonesedictionary.logic.entry.Entry
import com.aaronhktan.cantonesedictionary.logic.entry.EntryCharactersOptions
import com.aaronhktan.cantonesedictionary.logic.entry.EntryColourPhoneticType
import com.aaronhktan.cantonesedictionary.logic.entry.EntryPhoneticOptions
import com.aaronhktan.cantonesedictionary.logic.entry.MandarinOptions
import com.aaronhktan.cantonesedictionary.logic.example.Example
import com.aaronhktan.cantonesedictionary.ui.components.shared.CopyMenu
import com.aaronhktan.cantonesedictionary.ui.theme.CantoneseDictionaryTheme
import kotlinx.coroutines.launch
import java.util.EnumSet
import java.util.Locale

@Composable
fun EntryDetail(
    entryDetailUiState: EntryDetailUiState,
    showBackButton: Boolean,
    onBack: () -> Unit,
    onNavToExampleList: (List<Example>) -> Unit,
    onCopyVisibilityChange: (Boolean) -> Unit,
    onEntrySaved: (Boolean) -> Unit,
    onSpeak: (String, String, Locale) -> Unit,
    onSpeakErrorDismissed: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val scope = rememberCoroutineScope()

    val entry = entryDetailUiState.currentEntry

    val clipboardManager = LocalClipboard.current
    val haptics = LocalHapticFeedback.current

    if (entry != null) {
        Scaffold(
            modifier = modifier,
            topBar = {
                TopAppBar(
                    title = {},
                    navigationIcon = {
                        if (showBackButton) {
                            IconButton(onClick = onBack) {
                                Icon(
                                    imageVector = Icons.Filled.ArrowBackIosNew,
                                    contentDescription = "Return to search results",
                                )
                            }
                        }
                    },
                    actions = {
                        Box {
                            Icon(
                                imageVector = Icons.Filled.ContentCopy,
                                contentDescription = "Copy entry",
                                modifier = Modifier
                                    .clip(CircleShape)
                                    .combinedClickable(
                                        role = Role.Button,
                                        onClick = {
                                            scope.launch {
                                                clipboardManager.setClipEntry(
                                                    ClipEntry(
                                                        ClipData.newPlainText(
                                                            "",
                                                            entry.getCharactersNoSecondary(
                                                                entryDetailUiState.entryCharactersOptions,
                                                                useColours = false,
                                                                colourPhoneticType = entryDetailUiState.entryColourPhoneticType,
                                                                jyutpingToneColours = entryDetailUiState.jyutpingToneColours,
                                                                pinyinToneColours = entryDetailUiState.pinyinToneColours,
                                                            )
                                                        )
                                                    )
                                                )
                                            }
                                        },
                                        onLongClick = {
                                            haptics.performHapticFeedback(HapticFeedbackType.LongPress)
                                            onCopyVisibilityChange(true)
                                        }
                                    )
                                    .padding(dimensionResource(R.dimen.toolbar_button_padding))
                            )
                            CopyMenu(
                                entry = entry,
                                expanded = entryDetailUiState.copyMenuVisible,
                                onCopyMenuDismissed = { onCopyVisibilityChange(false) },
                            )
                        }
                        IconButton(onClick = {
                            onEntrySaved(!entryDetailUiState.entrySaved)
                        }) {
                            AnimatedContent(
                                targetState = entryDetailUiState.entrySaved
                            ) { saved ->
                                Icon(
                                    imageVector = if (saved) Icons.Filled.Bookmark else Icons.Filled.BookmarkBorder,
                                    contentDescription = if (saved) "Unsave entry" else "Save entry",
                                )
                            }
                        }
                    },
                )
            },
        ) { padding ->
            LazyColumn(
                modifier = Modifier
                    .fillMaxSize(),
                state = rememberLazyListState(),
                contentPadding = PaddingValues(
                    start = dimensionResource(R.dimen.content_padding),
                    top = padding.calculateTopPadding(),
                    end = dimensionResource(R.dimen.content_padding),
                    bottom = padding.calculateBottomPadding() + dimensionResource(R.dimen.content_padding)
                ),
                verticalArrangement = Arrangement.spacedBy(dimensionResource(R.dimen.column_spacing)),
            ) {
                item(
                    key = entry.hashCode()
                ) {
                    SelectionContainer {
                        Text(
                            text = entry.getCharacters(
                                options = entryDetailUiState.entryCharactersOptions,
                                useColours = true,
                                colourPhoneticType = entryDetailUiState.entryColourPhoneticType,
                                jyutpingToneColours = entryDetailUiState.jyutpingToneColours,
                                pinyinToneColours = entryDetailUiState.pinyinToneColours,
                            ),
                            style = MaterialTheme.typography.displayMedium,
                        )
                    }
                    Column(verticalArrangement = Arrangement.spacedBy(dimensionResource(R.dimen.column_spacing))) {
                        CantonesePronunciationView(entry, entryDetailUiState, onSpeak)
                        MandarinPronunciationView(entry, entryDetailUiState, onSpeak)
                    }
                }

                val definitionsSets = entry.getDefinitionsSets() ?: listOf()
                items(
                    definitionsSets,
                    key = { definitionSet -> definitionSet.hashCode() }) { definitionSet ->
                    DefinitionCard(entryDetailUiState, definitionSet, onSpeak)
                }

                val examplesBySource = entryDetailUiState.examplesBySource.orEmpty()
                if (examplesBySource.isNotEmpty()) {
                    items(
                        examplesBySource.entries.toList(),
                        key = { (source, _) -> source }
                    ) { (source, examples) ->
                        ExampleCard(
                            entryDetailUiState,
                            source,
                            examples,
                            onSpeak,
                            modifier = Modifier.animateItem(
                                fadeInSpec = tween(durationMillis = 250),
                                fadeOutSpec = tween(durationMillis = 150),
                            )
                        )
                    }
                }

                if (!entryDetailUiState.allExamples.isNullOrEmpty()) {
                    item {
                        Row(
                            modifier = Modifier
                                .animateItem(
                                    fadeInSpec = tween(durationMillis = 250),
                                    fadeOutSpec = tween(durationMillis = 150),
                                )
                        ) {
                            Spacer(Modifier.weight(1f))
                            FilledTonalButton(
                                onClick = { onNavToExampleList(entryDetailUiState.allExamples) },
                                shapes = ButtonDefaults.shapes(),
                            ) {
                                Row(
                                    horizontalArrangement = Arrangement.spacedBy(
                                        dimensionResource(R.dimen.row_spacing)
                                    )
                                ) {
                                    Text("View all examples")
                                    Icon(
                                        imageVector = Icons.AutoMirrored.Filled.ArrowForward,
                                        contentDescription = "Forward arrow"
                                    )
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    AnimatedVisibility(
        entryDetailUiState.ttsFailure != null
    ) {
        if (entryDetailUiState.ttsFailure != null) {
            Box(modifier = Modifier.padding(horizontal = dimensionResource(R.dimen.content_padding))) {
                PronunciationError(
                    error = entryDetailUiState.ttsError!!,
                    failureString = entryDetailUiState.ttsFailure,
                    onDismissRequest = onSpeakErrorDismissed,
                )
            }
        }
    }
}

@Composable
private fun CantonesePronunciationView(
    entry: Entry,
    entryDetailUiState: EntryDetailUiState,
    onSpeak: (String, String, Locale) -> Unit,
    modifier: Modifier = Modifier
) {
    val options = entryDetailUiState.entryCantonesePhoneticOptions
    var rowIdx = 0

    Grid(
        config = {
            rowGap(4.dp)
            columnGap(8.dp)
        },
        modifier = modifier,
    ) {
        if (options.isNotEmpty()) {
            FilledIconButton(
                onClick = {
                    // Weirdly, it seems like passing Jyutping only sometimes works for TTS on Android...
                    val romanization = entry.getPhonetic(
                        EntryPhoneticOptions.ONLY_CANTONESE,
                        CantoneseOptions.RAW_JYUTPING,
                        MandarinOptions.RAW_PINYIN_WITH_V
                    )
                    val characters = entry.getCharactersNoSecondary(
                        EntryCharactersOptions.ONLY_TRADITIONAL,
                        useColours = false,
                        colourPhoneticType = EntryColourPhoneticType.NONE,
                        jyutpingToneColours = Defaults.jyutpingToneColours,
                        pinyinToneColours = Defaults.pinyinToneColours
                    ).toString()
                    onSpeak(romanization, characters, Locale.forLanguageTag("yue-HK"))
                },
                shape = IconButtonDefaults.extraSmallSquareShape,
                modifier = Modifier
                    .gridItem(
                        row = 1,
                        column = 1,
                        rowSpan = 2,
                        alignment = if (options.size == 1) Alignment.Center else Alignment.TopStart
                    )
                    .size(IconButtonDefaults.extraSmallContainerSize())
                    .fillMaxSize(),
            ) {
                Icon(Icons.AutoMirrored.Filled.VolumeUp, contentDescription = "Search")
            }
        }
        if (options.contains(CantoneseOptions.RAW_JYUTPING)) {
            rowIdx++
            Row(
                horizontalArrangement = Arrangement.spacedBy(dimensionResource(R.dimen.row_spacing)),
                modifier = Modifier
                    .gridItem(
                        row = rowIdx,
                        column = 2,
                        rowSpan = if (options.size < 2) 2 else 1,
                        alignment =
                            if (options.size == 1) Alignment.Center else Alignment.CenterStart
                    )
            ) {
                Text(
                    text = "Jyutping",
                    color = MaterialTheme.colorScheme.secondary,
                    style = MaterialTheme.typography.bodyMedium,
                )
                SelectionContainer {
                    Text(
                        text = entry.getPhonetic(
                            EntryPhoneticOptions.ONLY_CANTONESE,
                            CantoneseOptions.RAW_JYUTPING,
                            MandarinOptions.RAW_PINYIN
                        ),
                        style = MaterialTheme.typography.bodyMedium,
                    )
                }
            }
        }
        if (options.contains(CantoneseOptions.PRETTY_YALE)) {
            rowIdx++
            Row(
                horizontalArrangement = Arrangement.spacedBy(dimensionResource(R.dimen.row_spacing)),
                modifier = Modifier
                    .gridItem(
                        row = rowIdx,
                        column = 2,
                        rowSpan = if (options.size < 2) 2 else 1,
                        alignment =
                            if (options.size == 1) Alignment.Center else Alignment.CenterStart
                    )
            ) {
                Text(
                    text = "Yale",
                    color = MaterialTheme.colorScheme.secondary,
                    style = MaterialTheme.typography.bodyMedium,
                )
                SelectionContainer {
                    Text(
                        text = entry.getPhonetic(
                            EntryPhoneticOptions.ONLY_CANTONESE,
                            CantoneseOptions.PRETTY_YALE,
                            MandarinOptions.RAW_PINYIN
                        ),
                        style = MaterialTheme.typography.bodyMedium,
                    )
                }
            }
        }
        if (options.contains(CantoneseOptions.CANTONESE_IPA)) {
            rowIdx++
            Row(
                horizontalArrangement = Arrangement.spacedBy(dimensionResource(R.dimen.row_spacing)),
                modifier = Modifier
                    .gridItem(
                        row = rowIdx++,
                        column = 2,
                        rowSpan = if (options.size < 2) 2 else 1,
                        alignment =
                            if (options.size == 1) Alignment.Center else Alignment.CenterStart
                    )
            ) {
                Text(
                    text = "Cantonese IPA",
                    color = MaterialTheme.colorScheme.secondary,
                    style = MaterialTheme.typography.bodyMedium,
                )
                SelectionContainer {
                    Text(
                        text = entry.getPhonetic(
                            EntryPhoneticOptions.ONLY_CANTONESE,
                            CantoneseOptions.CANTONESE_IPA,
                            MandarinOptions.RAW_PINYIN
                        ),
                        style = MaterialTheme.typography.bodyMedium,
                    )
                }
            }
        }
    }
}

@Composable
private fun MandarinPronunciationView(
    entry: Entry,
    entryDetailUiState: EntryDetailUiState,
    onSpeak: (String, String, Locale) -> Unit,
    modifier: Modifier = Modifier
) {
    val options = entryDetailUiState.entryMandarinPhoneticOptions
    var rowIdx = 0

    Grid(
        config = {
            rowGap(4.dp)
            columnGap(8.dp)
        },
        modifier = modifier,
    ) {
        if (options.isNotEmpty()) {
            FilledIconButton(
                onClick = {
                    // Weirdly, it seems like passing Pinyin doesn't work for TTS on Android...
                    val romanization = entry.getPhonetic(
                        EntryPhoneticOptions.ONLY_MANDARIN,
                        CantoneseOptions.RAW_JYUTPING,
                        MandarinOptions.RAW_PINYIN_WITH_V
                    )
                    val characters = entry.getCharactersNoSecondary(
                        EntryCharactersOptions.ONLY_TRADITIONAL,
                        useColours = false,
                        colourPhoneticType = EntryColourPhoneticType.NONE,
                        jyutpingToneColours = Defaults.jyutpingToneColours,
                        pinyinToneColours = Defaults.pinyinToneColours
                    ).toString()
                    onSpeak(romanization, characters, Locale.forLanguageTag("zh-TW"))
                },
                shape = IconButtonDefaults.extraSmallSquareShape,
                modifier = Modifier
                    .gridItem(row = 1, column = 1, rowSpan = 2, alignment = Alignment.TopStart)
                    .size(IconButtonDefaults.extraSmallContainerSize())
                    .fillMaxSize(),
            ) {
                Icon(Icons.AutoMirrored.Filled.VolumeUp, contentDescription = "Search")
            }
        }
        if (options.contains(MandarinOptions.PRETTY_PINYIN)) {
            rowIdx++
            Row(
                horizontalArrangement = Arrangement.spacedBy(dimensionResource(R.dimen.row_spacing)),
                modifier = Modifier
                    .gridItem(
                        row = rowIdx,
                        column = 2,
                        rowSpan = if (options.size < 2) 2 else 1,
                        alignment =
                            if (options.size == 1) Alignment.Center else Alignment.CenterStart
                    )
            ) {
                Text(
                    text = "Pinyin",
                    color = MaterialTheme.colorScheme.secondary,
                    style = MaterialTheme.typography.bodyMedium,
                )
                SelectionContainer {
                    Text(
                        text = entry.getPhonetic(
                            EntryPhoneticOptions.ONLY_MANDARIN,
                            CantoneseOptions.RAW_JYUTPING,
                            MandarinOptions.PRETTY_PINYIN
                        ),
                        style = MaterialTheme.typography.bodyMedium,
                    )
                }
            }
        }
        if (options.contains(MandarinOptions.NUMBERED_PINYIN)) {
            rowIdx++
            Row(
                horizontalArrangement = Arrangement.spacedBy(dimensionResource(R.dimen.row_spacing)),
                modifier = Modifier
                    .gridItem(
                        row = rowIdx,
                        column = 2,
                        rowSpan = if (options.size < 2) 2 else 1,
                        alignment =
                            if (options.size == 1) Alignment.Center else Alignment.CenterStart
                    )
            ) {
                Text(
                    text = "Pinyin with digits",
                    color = MaterialTheme.colorScheme.secondary,
                    style = MaterialTheme.typography.bodyMedium,
                )
                SelectionContainer {
                    Text(
                        text = entry.getPhonetic(
                            EntryPhoneticOptions.ONLY_MANDARIN,
                            CantoneseOptions.RAW_JYUTPING,
                            MandarinOptions.NUMBERED_PINYIN,
                        ),
                        style = MaterialTheme.typography.bodyMedium,
                    )
                }
            }
        }
        if (options.contains(MandarinOptions.ZHUYIN)) {
            rowIdx++
            Row(
                horizontalArrangement = Arrangement.spacedBy(dimensionResource(R.dimen.row_spacing)),
                modifier = Modifier
                    .gridItem(
                        row = rowIdx,
                        column = 2,
                        rowSpan = if (options.size < 2) 2 else 1,
                        alignment =
                            if (options.size == 1) Alignment.Center else Alignment.CenterStart
                    )
            ) {
                Text(
                    text = "Zhuyin",
                    color = MaterialTheme.colorScheme.secondary,
                    style = MaterialTheme.typography.bodyMedium,
                )
                SelectionContainer {
                    Text(
                        text = entry.getPhonetic(
                            EntryPhoneticOptions.ONLY_MANDARIN,
                            CantoneseOptions.RAW_JYUTPING,
                            MandarinOptions.ZHUYIN
                        ),
                        style = MaterialTheme.typography.bodyMedium,
                    )
                }
            }
        }
        if (options.contains(MandarinOptions.MANDARIN_IPA)) {
            rowIdx++
            Row(
                horizontalArrangement = Arrangement.spacedBy(dimensionResource(R.dimen.row_spacing)),
                modifier = Modifier
                    .gridItem(
                        row = rowIdx,
                        column = 2,
                        rowSpan = if (options.size < 2) 2 else 1,
                        alignment =
                            if (options.size == 1) Alignment.Center else Alignment.CenterStart
                    )
            ) {
                Text(
                    text = "Mandarin IPA",
                    color = MaterialTheme.colorScheme.secondary,
                    style = MaterialTheme.typography.bodyMedium,
                )
                SelectionContainer {
                    Text(
                        text = entry.getPhonetic(
                            EntryPhoneticOptions.ONLY_MANDARIN,
                            CantoneseOptions.RAW_JYUTPING,
                            MandarinOptions.MANDARIN_IPA
                        ),
                        style = MaterialTheme.typography.bodyMedium,
                    )
                }
            }
        }
    }
}

@Composable
private fun PronunciationError(
    error: Int,
    failureString: String,
    onDismissRequest: () -> Unit,
    modifier: Modifier = Modifier
) {
    val uriHandler = LocalUriHandler.current

    AlertDialog(
        onDismissRequest = onDismissRequest,
        confirmButton = { TextButton(onClick = onDismissRequest) { Text("OK") } },
        modifier = modifier,
        dismissButton = {
            if (error == TextToSpeech.ERROR_SERVICE) {
                TextButton(onClick = {
                    uriHandler.openUri("https://play.google.com/store/apps/details?id=com.google.android.tts")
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
        title = { Text(text = "Text to speech failed!") },
        text = { Text(text = failureString) },
    )
}

@Preview(showBackground = true)
@Composable
private fun EntryDetailPreview() {
    val definition = Definition(
        "Qingyuan, prefecture-level city in Guangdong",
        label = "",
        examples = listOf()
    )
    val definitionsSet = DefinitionsSet(
        "CC-CANTO", "CCY", listOf(
            definition
        )
    )
    val entry = Entry(
        rowId = 1,
        traditional = "清遠",
        simplified = "清远",
        jyutping = "cing1 jyun5",
        pinyin = "qing1 yuan3",
        definitions = listOf(
            definitionsSet
        )
    )

    val entryDetailUiState = EntryDetailUiState(
        currentEntry = entry,
        entryCantonesePhoneticOptions = EnumSet.of(
            CantoneseOptions.RAW_JYUTPING,
            CantoneseOptions.PRETTY_YALE,
        ),
        entryMandarinPhoneticOptions = EnumSet.of(
            MandarinOptions.PRETTY_PINYIN,
            MandarinOptions.ZHUYIN,
            MandarinOptions.MANDARIN_IPA,
        )
    )
    CantoneseDictionaryTheme {
        EntryDetail(
            entryDetailUiState = entryDetailUiState,
            showBackButton = true,
            onBack = {},
            onNavToExampleList = {},
            onCopyVisibilityChange = { _ -> },
            onEntrySaved = { _ -> },
            onSpeak = { _, _, _ -> },
            onSpeakErrorDismissed = {}
        )
    }
}