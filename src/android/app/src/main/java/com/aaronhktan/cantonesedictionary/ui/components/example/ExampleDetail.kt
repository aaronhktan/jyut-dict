package com.aaronhktan.cantonesedictionary.ui.components.example

import android.speech.tts.TextToSpeech
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Grid
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.VolumeUp
import androidx.compose.material.icons.filled.ArrowBackIosNew
import androidx.compose.material.icons.filled.ErrorOutline
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.AlertDialogDefaults
import androidx.compose.material3.FilledIconButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.IconButtonDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.res.dimensionResource
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import com.aaronhktan.cantonesedictionary.R
import com.aaronhktan.cantonesedictionary.data.local.LocalLanguageDataProvider
import com.aaronhktan.cantonesedictionary.logic.entry.CantoneseOptions
import com.aaronhktan.cantonesedictionary.logic.entry.EntryCharactersOptions
import com.aaronhktan.cantonesedictionary.logic.entry.EntryPhoneticOptions
import com.aaronhktan.cantonesedictionary.logic.entry.MandarinOptions
import com.aaronhktan.cantonesedictionary.logic.example.Example
import com.aaronhktan.cantonesedictionary.logic.example.Translation
import com.aaronhktan.cantonesedictionary.logic.example.TranslationSet
import com.aaronhktan.cantonesedictionary.ui.components.utils.getContrastingColour
import com.aaronhktan.cantonesedictionary.ui.theme.CantoneseDictionaryTheme
import java.util.Locale
import kotlin.math.max

@Composable
fun ExampleDetail(
    exampleScreenUiState: ExampleScreenUiState,
    onBack: () -> Unit,
    onSpeak: (String, String, Locale) -> Unit,
    onSpeakErrorDismissed: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val example = exampleScreenUiState.currentExample

    if (example != null) {
        Scaffold(
            modifier = modifier,
            topBar = {
                TopAppBar(
                    title = {},
                    navigationIcon = {
                        IconButton(onClick = onBack) {
                            Icon(
                                imageVector = Icons.Filled.ArrowBackIosNew,
                                contentDescription = "Return to search results",
                            )
                        }
                    },
                )
            },
        ) { padding ->
            LazyColumn(
                modifier = Modifier
                    .fillMaxSize(),
                contentPadding = PaddingValues(
                    start = dimensionResource(R.dimen.content_padding),
                    top = padding.calculateTopPadding(),
                    end = dimensionResource(R.dimen.content_padding),
                    bottom = padding.calculateBottomPadding() + dimensionResource(R.dimen.content_padding)
                ),
                verticalArrangement = Arrangement.spacedBy(dimensionResource(R.dimen.column_spacing)),
            ) {
                item {
                    val backgroundColour =
                        LocalLanguageDataProvider.iso693ToColour[example.sourceLanguage] ?: Color.Gray
                    Text(
                        text = LocalLanguageDataProvider.iso693ToLanguageName[example.sourceLanguage]
                            ?: "Other",
                        modifier = Modifier
                            .background(
                                color = backgroundColour,
                                shape = RoundedCornerShape(50)
                            )
                            .padding(
                                horizontal = dimensionResource(R.dimen.language_capsule_padding_horizontal),
                                vertical = dimensionResource(R.dimen.language_capsule_padding_vertical)
                            ),
                        color = getContrastingColour(backgroundColour),
                        style = MaterialTheme.typography.titleMedium
                    )
                    SelectionContainer {
                        Text(
                            text = example.getCharacters(
                                options = exampleScreenUiState.entryCharactersOptions,
                            ),
                            style = MaterialTheme.typography.headlineLarge,
                        )
                    }
                    when (exampleScreenUiState.entryCharactersOptions) {
                        EntryCharactersOptions.PREFER_TRADITIONAL -> {
                            SelectionContainer {
                                Text(
                                    text = example.simplified,
                                    style = MaterialTheme.typography.headlineLarge,
                                )
                            }
                        }

                        EntryCharactersOptions.PREFER_SIMPLIFIED -> {
                            SelectionContainer {
                                Text(
                                    text = example.traditional,
                                    style = MaterialTheme.typography.headlineLarge,
                                )
                            }
                        }

                        else -> {
                            Unit
                        }
                    }
                }

                item {
                    Column(verticalArrangement = Arrangement.spacedBy(dimensionResource(R.dimen.column_spacing))) {
                        CantonesePronunciationView(example, exampleScreenUiState, onSpeak)
                        MandarinPronunciationView(example, exampleScreenUiState, onSpeak)
                    }
                }

                val translationSets = example.getTranslationSets()
                items(
                    translationSets,
                    key = { it.hashCode() }) { translationSet ->
                    TranslationCard(translationSet)
                }
            }
        }
    }

    AnimatedVisibility(
        exampleScreenUiState.ttsFailure != null
    ) {
        if (exampleScreenUiState.ttsFailure != null) {
            Box(modifier = Modifier.padding(horizontal = dimensionResource(R.dimen.content_padding))) {
                PronunciationError(
                    error = exampleScreenUiState.ttsError!!,
                    failureString = exampleScreenUiState.ttsFailure,
                    onDismissRequest = onSpeakErrorDismissed,
                )
            }
        }
    }
}

@Composable
fun CantonesePronunciationView(
    example: Example,
    exampleScreenUiState: ExampleScreenUiState,
    onSpeak: (String, String, Locale) -> Unit,
    modifier: Modifier = Modifier
) {
    var containerHeight by remember { mutableIntStateOf(0) }
    var gridHeight by remember { mutableIntStateOf(0) }
    var buttonHeight by remember { mutableIntStateOf(0) }

    val options = exampleScreenUiState.entryCantonesePhoneticOptions
    var rowIdx = 0

    Grid(
        config = {
            rowGap(4.dp)
            columnGap(8.dp)
        },
        modifier = modifier
            .onSizeChanged {
                gridHeight = it.height
                containerHeight = max(containerHeight, gridHeight)
            },
    ) {
        if (options.isNotEmpty()) {
            FilledIconButton(
                onClick = {
                    // Weirdly, it seems like passing Jyutping only sometimes works for TTS on Android...
                    val romanization = example.getPhonetic(
                        EntryPhoneticOptions.ONLY_CANTONESE,
                        CantoneseOptions.RAW_JYUTPING,
                        MandarinOptions.RAW_PINYIN_WITH_V
                    )
                    val characters = example.getCharacters(
                        EntryCharactersOptions.ONLY_TRADITIONAL,
                    )
                    onSpeak(romanization, characters, Locale.forLanguageTag("yue-HK"))
                },
                shape = IconButtonDefaults.extraSmallSquareShape,
                modifier = Modifier
                    .onSizeChanged {
                        buttonHeight = it.height
                        containerHeight = max(containerHeight, buttonHeight)
                    }
                    .gridItem(
                        row = 1,
                        column = 1,
                        rowSpan = 2,
                        alignment = if (containerHeight == buttonHeight) Alignment.Center else Alignment.TopStart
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
                        text = example.getPhonetic(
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
                        text = example.getPhonetic(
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
                        text = example.getPhonetic(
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
fun MandarinPronunciationView(
    example: Example,
    exampleScreenUiState: ExampleScreenUiState,
    onSpeak: (String, String, Locale) -> Unit,
    modifier: Modifier = Modifier
) {
    var containerHeight by remember { mutableIntStateOf(0) }
    var gridHeight by remember { mutableIntStateOf(0) }
    var buttonHeight by remember { mutableIntStateOf(0) }

    val options = exampleScreenUiState.entryMandarinPhoneticOptions
    var rowIdx = 0

    Grid(
        config = {
            rowGap(4.dp)
            columnGap(8.dp)
        },
        modifier = modifier
            .onSizeChanged {
                gridHeight = it.height
                containerHeight = max(containerHeight, gridHeight)
            },
    ) {
        if (options.isNotEmpty()) {
            FilledIconButton(
                onClick = {
                    // Weirdly, it seems like passing Pinyin doesn't work for TTS on Android...
                    val romanization = example.getPhonetic(
                        EntryPhoneticOptions.ONLY_MANDARIN,
                        CantoneseOptions.RAW_JYUTPING,
                        MandarinOptions.RAW_PINYIN_WITH_V
                    )
                    val characters = example.getCharacters(
                        EntryCharactersOptions.ONLY_TRADITIONAL,
                    )
                    onSpeak(romanization, characters, Locale.forLanguageTag("zh-TW"))
                },
                shape = IconButtonDefaults.extraSmallSquareShape,
                modifier = Modifier
                    .onSizeChanged {
                        buttonHeight = it.height
                        containerHeight = max(containerHeight, buttonHeight)
                    }
                    .gridItem(
                        row = 1,
                        column = 1,
                        rowSpan = 2,
                        alignment = if (containerHeight == buttonHeight) Alignment.Center else Alignment.TopStart
                    )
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
                        text = example.getPhonetic(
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
                        text = example.getPhonetic(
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
                        text = example.getPhonetic(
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
                        text = example.getPhonetic(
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
    val translation = Translation(
        content = "I can't get the charcoal-grilled egg waffles from that shop out of my mind. I really wish for a chance to try it again.",
        language = "eng",
        directTarget = true
    )
    val translationSet = TranslationSet(
        source = "粵典—words.hk",
        translations = listOf(translation)
    )
    val example = Example(
        sourceLanguage = "yue",
        traditional = "我對嗰檔炭燒雞蛋仔念念不忘，好想揾機會去食多次。",
        simplified = "我对\uD842\uDFB6档炭烧鸡蛋仔念念不忘，好想揾机会去食多次。",
        jyutping = "ngo5 deoi3 go2 dong3 taan3 siu1 gai1 daan6 zai2 nim6 nim6 bat1 mong4, hou2 soeng2 wan2 gei1 wui6 heoi3 sik6 do1 ci3.",
        pinyin = "",
        translations = listOf(translationSet),
    )

    val exampleScreenUiState = ExampleScreenUiState(
        currentExample = example,
    )
    CantoneseDictionaryTheme {
        ExampleDetail(
            exampleScreenUiState = exampleScreenUiState,
            onBack = {},
            onSpeak = { _, _, _ -> },
            onSpeakErrorDismissed = {}
        )
    }
}