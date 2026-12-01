package com.aaronhktan.cantonesedictionary.ui.components.settings

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.slideInHorizontally
import androidx.compose.animation.slideOutHorizontally
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.selection.selectableGroup
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ArrowBackIosNew
import androidx.compose.material.icons.filled.ChevronRight
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.Checkbox
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.ListItemDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.RadioButton
import androidx.compose.material3.SegmentedListItem
import androidx.compose.material3.SheetValue
import androidx.compose.material3.Text
import androidx.compose.material3.rememberBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.res.dimensionResource
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.navigation.NavController
import androidx.navigation.NavHostController
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.rememberNavController
import com.aaronhktan.cantonesedictionary.R
import com.aaronhktan.cantonesedictionary.logic.entry.CantoneseOptions
import com.aaronhktan.cantonesedictionary.logic.entry.EntryCharactersOptions
import com.aaronhktan.cantonesedictionary.logic.entry.EntryColourPhoneticType
import com.aaronhktan.cantonesedictionary.logic.entry.EntryPhoneticOptions
import com.aaronhktan.cantonesedictionary.logic.entry.MandarinOptions
import com.aaronhktan.cantonesedictionary.ui.theme.CantoneseDictionaryTheme
import com.github.skydoves.colorpicker.compose.AlphaSlider
import com.github.skydoves.colorpicker.compose.AlphaTile
import com.github.skydoves.colorpicker.compose.BrightnessSlider
import com.github.skydoves.colorpicker.compose.HsvColorPicker
import com.github.skydoves.colorpicker.compose.rememberColorPickerController

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SettingsScreen(
    settingsScreenUiState: SettingsScreenUiState,
    settingsNavController: NavHostController,
    onEntryCharactersOptionsChanged: (EntryCharactersOptions) -> Unit,
    onEntryColourPhoneticTypeChanged: (EntryColourPhoneticType) -> Unit,
    onPreviewPhoneticOptionsChanged: (EntryPhoneticOptions) -> Unit,
    onPreviewCantonesePhoneticOptionsChanged: (CantoneseOptions) -> Unit,
    onPreviewMandarinPhoneticOptionsChanged: (MandarinOptions) -> Unit,
    onEntryCantonesePhoneticOptionsChanged: (CantoneseOptions, Boolean) -> Unit,
    onEntryMandarinPhoneticOptionsChanged: (MandarinOptions, Boolean) -> Unit,
    onColourPickerVisibleSet: (Boolean) -> Unit,
    onColourPickerInitialColourSet: (Color) -> Unit,
    onColourPickerTypeSet: (EntryColourPhoneticType) -> Unit,
    onJyutpingColoursChanged: (Color, Int) -> Unit,
    onPinyinColoursChanged: (Color, Int) -> Unit,
    onResetSettings: () -> Unit,
    onDismissRequest: () -> Unit,
    modifier: Modifier = Modifier
) {
    var toneIndex by rememberSaveable { mutableIntStateOf(0) }

    val sheetState = rememberBottomSheetState(
        initialValue = SheetValue.Hidden,
        enabledValues = setOf(SheetValue.Hidden, SheetValue.Expanded)
    )

    LaunchedEffect(settingsScreenUiState.sheetStateValue) {
        when (settingsScreenUiState.sheetStateValue) {
            SheetValue.Expanded -> sheetState.expand()
            else -> sheetState.hide()
        }
    }

    ModalBottomSheet(
        onDismissRequest = onDismissRequest,
        modifier = modifier,
        sheetState = sheetState,
        tonalElevation = dimensionResource(R.dimen.sheet_elevation),
    ) {
        Box(
            modifier = Modifier.fillMaxHeight(0.95f)
        ) {
            NavHost(
                navController = settingsNavController,
                startDestination = "settingsList",
                enterTransition = {
                    slideInHorizontally { it }
                },
                exitTransition = {
                    slideOutHorizontally { -it }
                },
                popEnterTransition = {
                    slideInHorizontally { -it }
                },
                popExitTransition = {
                    slideOutHorizontally { it }
                }
            ) {
                composable("settingsList") {
                    SettingsList(
                        settingsScreenUiState = settingsScreenUiState,
                        onNavToEntryCharactersOptions = {
                            settingsNavController.navigate("entryCharactersOptions")
                        },
                        onNavToEntryColourPhoneticType = {
                            settingsNavController.navigate("entryColourPhoneticType")
                        },
                        onNavToPreviewPhoneticOptions = {
                            settingsNavController.navigate("previewPhoneticOptions")
                        },
                        onNavToPreviewCantonesePhoneticOptions = {
                            settingsNavController.navigate("previewCantonesePhoneticOptions")
                        },
                        onNavToPreviewMandarinPhoneticOptions = {
                            settingsNavController.navigate("previewMandarinPhoneticOptions")
                        },
                        onEntryCantonesePhoneticOptionsChanged = onEntryCantonesePhoneticOptionsChanged,
                        onEntryMandarinPhoneticOptionsChanged = onEntryMandarinPhoneticOptionsChanged,
                        onShowCantoneseColourPicker = { colour, index ->
                            onColourPickerInitialColourSet(colour)
                            toneIndex = index
                            onColourPickerTypeSet(EntryColourPhoneticType.CANTONESE)
                            onColourPickerVisibleSet(true)
                        },
                        onShowMandarinColourPicker = { colour, index ->
                            onColourPickerInitialColourSet(colour)
                            toneIndex = index
                            onColourPickerTypeSet(EntryColourPhoneticType.MANDARIN)
                            onColourPickerVisibleSet(true)
                        },
                        onNavToAdvanced = {
                            settingsNavController.navigate("advanced")
                        }
                    )
                }

                composable(
                    route = "entryCharactersOptions"
                ) {
                    EntryCharactersOptions(
                        settingsScreenUiState,
                        settingsNavController,
                        onEntryCharactersOptionsChanged,
                    )
                }

                composable(
                    route = "entryColourPhoneticType",
                ) {
                    EntryColourPhoneticTypeOptions(
                        settingsScreenUiState,
                        navController = settingsNavController,
                        onEntryColourPhoneticTypeChanged,
                    )
                }

                composable(
                    route = "previewPhoneticOptions",
                ) {
                    PronunciationLanguageOptions(
                        settingsScreenUiState,
                        navController = settingsNavController,
                        onPreviewPhoneticOptionsChanged,
                    )
                }

                composable(
                    route = "previewCantonesePhoneticOptions",
                ) {
                    PreviewCantonesePhoneticOptions(
                        settingsScreenUiState,
                        navController = settingsNavController,
                        onPreviewCantonesePhoneticOptionsChanged,
                    )
                }

                composable(
                    route = "previewMandarinPhoneticOptions",
                ) {
                    PreviewMandarinPhoneticOptions(
                        settingsScreenUiState,
                        navController = settingsNavController,
                        onPreviewMandarinPhoneticOptionsChanged,
                    )
                }

                composable(
                    route = "advanced"
                ) {
                    Advanced(
                        navController = settingsNavController,
                        onResetSettings,
                    )
                }
            }
        }
    }

    AnimatedVisibility(settingsScreenUiState.colourPickerVisible) {
        ColourPickerDialog(
            initialColor = settingsScreenUiState.colourPickerInitialColour,
            onDismissRequest = { onColourPickerVisibleSet(false) },
            onFinish = { color ->
                when (settingsScreenUiState.colourPickerType) {
                    EntryColourPhoneticType.CANTONESE -> {
                        onJyutpingColoursChanged(color, toneIndex)
                    }

                    EntryColourPhoneticType.MANDARIN -> {
                        onPinyinColoursChanged(color, toneIndex)
                    }

                    else -> {}
                }
            }
        )
    }
}

@Composable
private fun SettingsList(
    settingsScreenUiState: SettingsScreenUiState,
    onNavToEntryCharactersOptions: () -> Unit,
    onNavToEntryColourPhoneticType: () -> Unit,
    onNavToPreviewPhoneticOptions: () -> Unit,
    onNavToPreviewCantonesePhoneticOptions: () -> Unit,
    onNavToPreviewMandarinPhoneticOptions: () -> Unit,
    onEntryCantonesePhoneticOptionsChanged: (CantoneseOptions, Boolean) -> Unit,
    onEntryMandarinPhoneticOptionsChanged: (MandarinOptions, Boolean) -> Unit,
    onShowCantoneseColourPicker: (Color, Int) -> Unit,
    onShowMandarinColourPicker: (Color, Int) -> Unit,
    onNavToAdvanced: () -> Unit,
    modifier: Modifier = Modifier
) {
    val toneIndicatorSize =
        with(LocalDensity.current) { MaterialTheme.typography.bodyLarge.fontSize.toDp() }

    LazyColumn(
        contentPadding = PaddingValues(dimensionResource(R.dimen.content_padding)),
    ) {
        item {
            Text(
                text = "Settings",
                color = MaterialTheme.colorScheme.secondary,
                style = MaterialTheme.typography.headlineMedium,
            )
        }

        item {
            Spacer(
                modifier.height(
                    dimensionResource(R.dimen.section_padding_vertical)
                )
            )
        }

        item {
            Text(
                text = "Chinese Characters",
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                style = MaterialTheme.typography.titleLarge,
            )
        }

        item {
            Spacer(
                modifier.height(
                    dimensionResource(R.dimen.section_header_padding_vertical)
                )
            )
        }

        val chineseCharactersItems = listOf("Character Set", "Colour Characters with Tones from")
        itemsIndexed(chineseCharactersItems, key = { _, item -> item }) { index, string ->
            SegmentedListItem(
                shapes = ListItemDefaults.segmentedShapes(
                    index = index,
                    count = chineseCharactersItems.size
                ),
                modifier = Modifier
                    .clip(
                        ListItemDefaults.segmentedShapes(
                            index = index,
                            count = chineseCharactersItems.size
                        ).shape
                    )
                    .clickable {
                        when (string) {
                            "Character Set" -> {
                                onNavToEntryCharactersOptions()
                            }

                            "Colour Characters with Tones from" -> {
                                onNavToEntryColourPhoneticType()
                            }
                        }
                    },
                trailingContent = {
                    Icon(
                        imageVector = Icons.Filled.ChevronRight,
                        contentDescription = "Change setting",
                        tint = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
            ) {
                Text(
                    text = string,
                    style = MaterialTheme.typography.bodyLarge,
                )
            }
        }

        item {
            Spacer(
                modifier.height(
                    dimensionResource(R.dimen.section_padding_vertical)
                )
            )
        }

        item {
            Text(
                text = "In Search Results and Examples",
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                style = MaterialTheme.typography.titleLarge,
            )
        }

        item {
            Spacer(
                modifier.height(
                    dimensionResource(R.dimen.section_header_padding_vertical)
                )
            )
        }

        val previewItems =
            listOf("Pronunciation Language", "Cantonese Pronunciation", "Mandarin Pronunciation")
        itemsIndexed(previewItems, key = { _, item -> item }) { index, string ->
            SegmentedListItem(
                shapes = ListItemDefaults.segmentedShapes(index = index, count = previewItems.size),
                modifier = Modifier
                    .clip(
                        ListItemDefaults.segmentedShapes(
                            index = index,
                            count = previewItems.size
                        ).shape
                    )
                    .clickable {
                        when (string) {
                            "Pronunciation Language" -> {
                                onNavToPreviewPhoneticOptions()
                            }

                            "Cantonese Pronunciation" -> {
                                onNavToPreviewCantonesePhoneticOptions()
                            }

                            "Mandarin Pronunciation" -> {
                                onNavToPreviewMandarinPhoneticOptions()
                            }
                        }
                    },
                trailingContent = {
                    Icon(
                        imageVector = Icons.Filled.ChevronRight,
                        contentDescription = "Change setting",
                        tint = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
            ) {
                Text(
                    text = string,
                    style = MaterialTheme.typography.bodyLarge,
                )
            }
        }

        item {
            Spacer(
                modifier.height(
                    dimensionResource(R.dimen.section_padding_vertical)
                )
            )
        }

        item {
            Text(
                text = "When Viewing Entry",
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                style = MaterialTheme.typography.titleLarge,
            )
        }

        item {
            Spacer(
                modifier.height(
                    dimensionResource(R.dimen.section_header_padding_vertical)
                )
            )
        }

        val entryCantonesePhoneticOptions =
            listOf(
                CantoneseOptions.RAW_JYUTPING,
                CantoneseOptions.PRETTY_YALE,
                CantoneseOptions.CANTONESE_IPA,

                )
        itemsIndexed(entryCantonesePhoneticOptions, key = { _, item -> item.name }) { index, item ->
            SegmentedListItem(
                shapes = ListItemDefaults.segmentedShapes(
                    index = index,
                    count = entryCantonesePhoneticOptions.size
                ),
                modifier = Modifier
                    .clip(
                        ListItemDefaults.segmentedShapes(
                            index = index,
                            count = entryCantonesePhoneticOptions.size
                        ).shape
                    )
                    .clickable {
                        onEntryCantonesePhoneticOptionsChanged(
                            item,
                            !settingsScreenUiState.entryCantonesePhoneticOptions.contains(item)
                        )
                    },
                trailingContent = {
                    Checkbox(
                        checked = settingsScreenUiState.entryCantonesePhoneticOptions.contains(item),
                        onCheckedChange = { value ->
                            onEntryCantonesePhoneticOptionsChanged(item, value)
                        },
                    )
                }
            ) {
                Text(
                    text = item.descriptionString(),
                    style = MaterialTheme.typography.bodyLarge,
                )
            }
        }

        item {
            Spacer(
                modifier.height(
                    dimensionResource(R.dimen.section_header_padding_vertical)
                )
            )
        }

        val entryMandarinPhoneticOptions = listOf(
            MandarinOptions.PRETTY_PINYIN,
            MandarinOptions.NUMBERED_PINYIN,
            MandarinOptions.ZHUYIN,
            MandarinOptions.MANDARIN_IPA
        )
        itemsIndexed(entryMandarinPhoneticOptions, key = { _, item -> item.name }) { index, item ->
            SegmentedListItem(
                shapes = ListItemDefaults.segmentedShapes(
                    index = index,
                    count = entryMandarinPhoneticOptions.size
                ),
                modifier = Modifier
                    .clip(
                        ListItemDefaults.segmentedShapes(
                            index = index,
                            count = entryMandarinPhoneticOptions.size
                        ).shape
                    )
                    .clickable {
                        onEntryMandarinPhoneticOptionsChanged(
                            item,
                            !settingsScreenUiState.entryMandarinPhoneticOptions.contains(item)
                        )
                    },
                trailingContent = {
                    Checkbox(
                        checked = settingsScreenUiState.entryMandarinPhoneticOptions.contains(item),
                        onCheckedChange = { value ->
                            onEntryMandarinPhoneticOptionsChanged(item, value)
                        },
                    )
                }
            ) {
                Text(
                    text = item.descriptionString(),
                    style = MaterialTheme.typography.bodyLarge,
                )
            }
        }

        item {
            Spacer(
                modifier.height(
                    dimensionResource(R.dimen.section_padding_vertical)
                )
            )
        }

        item {
            Text(
                text = "Cantonese Tone Colours",
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                style = MaterialTheme.typography.titleLarge,
            )
        }

        item {
            Spacer(
                modifier.height(
                    dimensionResource(R.dimen.section_header_padding_vertical)
                )
            )
        }

        items(6) { index ->
            val tone = index + 1
            SegmentedListItem(
                shapes = ListItemDefaults.segmentedShapes(
                    index = index,
                    count = 6
                ),
                modifier = Modifier
                    .clip(
                        ListItemDefaults.segmentedShapes(
                            index = index,
                            count = 6
                        ).shape
                    )
                    .clickable {
                        onShowCantoneseColourPicker(
                            settingsScreenUiState.jyutpingToneColours[tone],
                            tone
                        )
                    },
                trailingContent = {
                    Box(
                        modifier = Modifier
                            .size(toneIndicatorSize)
                            .background(
                                color = settingsScreenUiState.jyutpingToneColours[tone],
                                CircleShape
                            )
                    )
                }
            ) {
                Text(
                    text = "Jyutping Tone $tone",
                    style = MaterialTheme.typography.bodyLarge,
                )
            }
        }

        item {
            Spacer(
                modifier.height(
                    dimensionResource(R.dimen.section_padding_vertical)
                )
            )
        }

        item {
            Text(
                text = "Mandarin Tone Colours",
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                style = MaterialTheme.typography.titleLarge,
            )
        }

        item {
            Spacer(
                modifier.height(
                    dimensionResource(R.dimen.section_header_padding_vertical)
                )
            )
        }

        items(5) { index ->
            val tone = index + 1
            SegmentedListItem(
                shapes = ListItemDefaults.segmentedShapes(
                    index = index,
                    count = 5
                ),
                modifier = Modifier
                    .clip(
                        ListItemDefaults.segmentedShapes(
                            index = index,
                            count = 5
                        ).shape
                    )
                    .clickable {
                        onShowMandarinColourPicker(
                            settingsScreenUiState.pinyinToneColours[tone],
                            tone
                        )
                    },
                trailingContent = {
                    Box(
                        modifier = Modifier
                            .size(toneIndicatorSize)
                            .background(settingsScreenUiState.pinyinToneColours[tone], CircleShape)
                    )
                }
            ) {
                Text(
                    text = "Mandarin Tone $tone",
                    style = MaterialTheme.typography.bodyLarge,
                )
            }
        }

        item {
            Spacer(
                modifier.height(
                    dimensionResource(R.dimen.section_padding_vertical)
                )
            )
        }

        item {
            Text(
                text = "More",
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                style = MaterialTheme.typography.titleLarge,
            )
        }

        item {
            Spacer(
                modifier.height(
                    dimensionResource(R.dimen.section_header_padding_vertical)
                )
            )
        }

        val moreItems: List<String> = listOf("About Jyut Dictionary", "Advanced", "Legal")
        itemsIndexed(moreItems, key = { _, item -> item }) { idx, item ->
            SegmentedListItem(
                shapes = ListItemDefaults.segmentedShapes(
                    index = idx,
                    count = moreItems.size
                ),
                modifier = Modifier
                    .clip(
                        ListItemDefaults.segmentedShapes(
                            index = idx,
                            count = moreItems.size
                        ).shape
                    )
                    .clickable {
                        when (item) {
                            "About Jyut Dictionary" -> { /* TODO: Implmement about view */
                            }

                            "Advanced" -> {
                                onNavToAdvanced()
                            }

                            "Legal" -> { /* TODO: Implement legal view */
                            }
                        }
                    },
                trailingContent = {
                    Icon(
                        imageVector = Icons.Filled.ChevronRight,
                        contentDescription = "Change setting",
                        tint = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
            ) {
                Text(
                    text = item,
                    style = MaterialTheme.typography.bodyLarge,
                )
            }
        }
    }
}

@Composable
private fun EntryCharactersOptions(
    settingsScreenUiState: SettingsScreenUiState,
    navController: NavController,
    onEntryCharactersOptionsChanged: (EntryCharactersOptions) -> Unit,
    modifier: Modifier = Modifier
) {
    val items = EntryCharactersOptions.entries.toTypedArray()

    Column(
        modifier = modifier
            .padding(dimensionResource(R.dimen.content_padding)),
        verticalArrangement = Arrangement.spacedBy(dimensionResource(R.dimen.column_spacing)),
    ) {
        Row(modifier = Modifier.fillMaxWidth()) {
            IconButton(onClick = {
                navController.popBackStack()
            }) {
                Icon(
                    imageVector = Icons.Filled.ArrowBackIosNew,
                    contentDescription = "Return to all settings",
                )
            }
        }
        LazyColumn(
            modifier = Modifier
                .selectableGroup(),
        ) {
            itemsIndexed(items) { index, item ->
                SegmentedListItem(
                    shapes = ListItemDefaults.segmentedShapes(index = index, count = items.size),
                    modifier = Modifier
                        .clip(
                            ListItemDefaults.segmentedShapes(
                                index = index,
                                count = items.size
                            ).shape
                        )
                        .clickable {
                            onEntryCharactersOptionsChanged(item)
                        },
                    trailingContent = {
                        RadioButton(
                            selected = settingsScreenUiState.entryCharactersOptions == item,
                            onClick = { onEntryCharactersOptionsChanged(item) },
                        )
                    },
                ) {
                    Text(item.descriptionString())
                }
            }
        }
    }
}

@Composable
private fun EntryColourPhoneticTypeOptions(
    settingsScreenUiState: SettingsScreenUiState,
    navController: NavController,
    onEntryColourPhoneticTypeChanged: (EntryColourPhoneticType) -> Unit,
    modifier: Modifier = Modifier
) {
    val items = EntryColourPhoneticType.entries.toTypedArray()

    Column(
        modifier = modifier
            .padding(dimensionResource(R.dimen.content_padding)),
        verticalArrangement = Arrangement.spacedBy(dimensionResource(R.dimen.column_spacing)),
    ) {
        Row(modifier = Modifier.fillMaxWidth()) {
            IconButton(onClick = {
                navController.popBackStack()
            }) {
                Icon(
                    imageVector = Icons.Filled.ArrowBackIosNew,
                    contentDescription = "Return to all settings",
                )
            }
        }

        LazyColumn(
            modifier = Modifier
                .selectableGroup(),
        ) {
            itemsIndexed(items) { index, item ->
                SegmentedListItem(
                    shapes = ListItemDefaults.segmentedShapes(
                        index = index,
                        count = items.size
                    ),
                    modifier = Modifier
                        .clip(
                            ListItemDefaults.segmentedShapes(
                                index = index,
                                count = items.size
                            ).shape
                        )
                        .clickable {
                            onEntryColourPhoneticTypeChanged(item)
                        },
                    trailingContent = {
                        RadioButton(
                            selected = settingsScreenUiState.entryColourPhoneticType == item,
                            onClick = { onEntryColourPhoneticTypeChanged(item) },
                        )
                    },
                ) {
                    Text(item.descriptionString())
                }
            }
        }
    }
}

@Composable
private fun PronunciationLanguageOptions(
    settingsScreenUiState: SettingsScreenUiState,
    navController: NavController,
    onPronunciationLanguageChanged: (EntryPhoneticOptions) -> Unit,
    modifier: Modifier = Modifier
) {
    val items = EntryPhoneticOptions.entries.toTypedArray()

    Column(
        modifier = modifier
            .padding(dimensionResource(R.dimen.content_padding)),
        verticalArrangement = Arrangement.spacedBy(dimensionResource(R.dimen.column_spacing)),
    ) {
        Row(modifier = Modifier.fillMaxWidth()) {
            IconButton(onClick = {
                navController.popBackStack()
            }) {
                Icon(
                    imageVector = Icons.Filled.ArrowBackIosNew,
                    contentDescription = "Return to all settings",
                )
            }
        }

        LazyColumn(
            modifier = Modifier
                .selectableGroup(),
        ) {
            itemsIndexed(items) { index, item ->
                SegmentedListItem(
                    shapes = ListItemDefaults.segmentedShapes(
                        index = index,
                        count = items.size
                    ),
                    modifier = Modifier
                        .clip(
                            ListItemDefaults.segmentedShapes(
                                index = index,
                                count = items.size
                            ).shape
                        )
                        .clickable {
                            onPronunciationLanguageChanged(item)
                        },
                    trailingContent = {
                        RadioButton(
                            selected = settingsScreenUiState.previewPhoneticOptions == item,
                            onClick = { onPronunciationLanguageChanged(item) },
                        )
                    },
                ) {
                    Text(item.descriptionString())
                }
            }
        }
    }
}

@Composable
private fun PreviewCantonesePhoneticOptions(
    settingsScreenUiState: SettingsScreenUiState,
    navController: NavController,
    onPreviewCantonesePhoneticOptionsChanged: (CantoneseOptions) -> Unit,
    modifier: Modifier = Modifier
) {
    val items = CantoneseOptions.entries.toTypedArray()

    Column(
        modifier = modifier
            .padding(dimensionResource(R.dimen.content_padding)),
        verticalArrangement = Arrangement.spacedBy(dimensionResource(R.dimen.column_spacing)),
    ) {
        Row(modifier = Modifier.fillMaxWidth()) {
            IconButton(onClick = {
                navController.popBackStack()
            }) {
                Icon(
                    imageVector = Icons.Filled.ArrowBackIosNew,
                    contentDescription = "Return to all settings",
                )
            }
        }

        LazyColumn(
            modifier = Modifier
                .selectableGroup(),
        ) {
            itemsIndexed(items) { index, item ->
                SegmentedListItem(
                    shapes = ListItemDefaults.segmentedShapes(
                        index = index,
                        count = items.size
                    ),
                    modifier = Modifier
                        .clip(
                            ListItemDefaults.segmentedShapes(
                                index = index,
                                count = items.size
                            ).shape
                        )
                        .clickable {
                            onPreviewCantonesePhoneticOptionsChanged(item)
                        },
                    trailingContent = {
                        RadioButton(
                            selected = settingsScreenUiState.previewCantonesePhoneticOptions == item,
                            onClick = { onPreviewCantonesePhoneticOptionsChanged(item) },
                        )
                    },
                ) {
                    Text(item.descriptionString())
                }
            }
        }
    }
}

@Composable
private fun PreviewMandarinPhoneticOptions(
    settingsScreenUiState: SettingsScreenUiState,
    navController: NavController,
    onPreviewMandarinPhoneticOptionsChanged: (MandarinOptions) -> Unit,
    modifier: Modifier = Modifier
) {
    val items = listOf(
        MandarinOptions.PRETTY_PINYIN, MandarinOptions.NUMBERED_PINYIN,
        MandarinOptions.ZHUYIN, MandarinOptions.MANDARIN_IPA
    )

    Column(
        modifier = modifier
            .padding(dimensionResource(R.dimen.content_padding)),
        verticalArrangement = Arrangement.spacedBy(dimensionResource(R.dimen.column_spacing)),
    ) {
        Row(modifier = Modifier.fillMaxWidth()) {
            IconButton(onClick = {
                navController.popBackStack()
            }) {
                Icon(
                    imageVector = Icons.Filled.ArrowBackIosNew,
                    contentDescription = "Return to all settings",
                )
            }
        }

        LazyColumn(
            modifier = Modifier
                .selectableGroup(),
        ) {
            itemsIndexed(items) { index, item ->
                SegmentedListItem(
                    shapes = ListItemDefaults.segmentedShapes(
                        index = index,
                        count = items.size
                    ),
                    modifier = Modifier
                        .clip(
                            ListItemDefaults.segmentedShapes(
                                index = index,
                                count = items.size
                            ).shape
                        )
                        .clickable {
                            onPreviewMandarinPhoneticOptionsChanged(item)
                        },
                    trailingContent = {
                        RadioButton(
                            selected = settingsScreenUiState.previewMandarinPhoneticOptions == item,
                            onClick = { onPreviewMandarinPhoneticOptionsChanged(item) },
                        )
                    },
                ) {
                    Text(item.descriptionString())
                }
            }
        }
    }
}

@Composable
private fun ColourPickerDialog(
    initialColor: Color,
    onDismissRequest: () -> Unit,
    onFinish: (Color) -> Unit,
    modifier: Modifier = Modifier
) {
    val controller = rememberColorPickerController()
    var selectedColor by remember { mutableStateOf(Color.White) }

    Dialog(
        onDismissRequest = onDismissRequest,
    ) {
        Card(
            modifier = modifier,
            shape = MaterialTheme.shapes.extraLarge,
            colors = CardDefaults.cardColors(
                containerColor = MaterialTheme.colorScheme.surfaceContainerHigh,
            ),
        ) {
            Column(
                modifier = Modifier
                    .padding(dimensionResource(R.dimen.content_padding))
                    .fillMaxHeight(0.75f),
                verticalArrangement = Arrangement.spacedBy(dimensionResource(R.dimen.column_spacing)),
                horizontalAlignment = Alignment.CenterHorizontally,
            ) {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                ) {
                    IconButton(
                        onClick = onDismissRequest
                    ) {
                        Icon(
                            imageVector = Icons.Filled.ArrowBackIosNew,
                            contentDescription = "Return to all settings",
                        )
                    }
                }

                HsvColorPicker(
                    modifier = Modifier
                        .fillMaxWidth(0.5f)
                        .fillMaxHeight(0.5f)
                        .padding(0.dp),
                    controller = controller,
                    onColorChanged = { colorEnvelope ->
                        selectedColor = colorEnvelope.color
                    },
                    onColorPickingFinished = { colorEnvelope ->
                        selectedColor = colorEnvelope.color
                        onFinish(selectedColor)
                    },
                    initialColor = initialColor,
                )
                AlphaSlider(
                    modifier = Modifier
                        .fillMaxWidth(0.75f)
                        .height(35.dp),
                    controller = controller,
                    onColorChanged = { colorEnvelope ->
                        selectedColor = colorEnvelope.color
                    },
                    onFinish = {
                        onFinish(selectedColor)
                    },
                )
                BrightnessSlider(
                    modifier = Modifier
                        .fillMaxWidth(0.75f)
                        .height(35.dp),
                    controller = controller,
                    onColorChanged = { colorEnvelope ->
                        selectedColor = colorEnvelope.color
                    },
                    onFinish = {
                        onFinish(selectedColor)
                    },
                )

                Spacer(
                    modifier = Modifier
                        .size(30.dp)
                        .weight(1f)
                )

                AlphaTile(
                    modifier = Modifier
                        .size(80.dp)
                        .clip(RoundedCornerShape(6.dp)),
                    controller = controller
                )

                Spacer(
                    modifier = Modifier
                        .size(30.dp)
                        .weight(1f)
                )
            }
        }
    }
}

@Composable
private fun Advanced(
    navController: NavController,
    onResetSettings: () -> Unit,
    modifier: Modifier = Modifier
) {
    var text by remember { mutableStateOf("Reset all settings") }

    Column(
        modifier = modifier
            .padding(dimensionResource(R.dimen.content_padding)),
        verticalArrangement = Arrangement.spacedBy(dimensionResource(R.dimen.column_spacing)),
    ) {
        Row(modifier = Modifier.fillMaxWidth()) {
            IconButton(onClick = {
                navController.popBackStack()
            }) {
                Icon(
                    imageVector = Icons.Filled.ArrowBackIosNew,
                    contentDescription = "Return to all settings",
                )
            }
        }

        SegmentedListItem(
            shapes = ListItemDefaults.segmentedShapes(
                index = 0,
                count = 1
            ),
            modifier = Modifier
                .clip(
                    ListItemDefaults.segmentedShapes(
                        index = 0,
                        count = 1
                    ).shape
                )
                .clickable {
                    onResetSettings()
                    text = "Settings reset!"
                },
        ) {
            Text(text)
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Preview(showBackground = true)
@Composable
fun SettingsListPreview() {
    CantoneseDictionaryTheme {
        SettingsList(
            settingsScreenUiState = SettingsScreenUiState(),
            onNavToEntryCharactersOptions = {},
            onNavToEntryColourPhoneticType = {},
            onNavToPreviewPhoneticOptions = {},
            onNavToPreviewCantonesePhoneticOptions = {},
            onNavToPreviewMandarinPhoneticOptions = {},
            onEntryCantonesePhoneticOptionsChanged = { _, _ -> },
            onEntryMandarinPhoneticOptionsChanged = { _, _ -> },
            onShowCantoneseColourPicker = { _, _ -> },
            onShowMandarinColourPicker = { _, _ -> },
            onNavToAdvanced = {},
        )
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Preview(showBackground = true)
@Composable
fun EntryCharactersOptionsPreview() {
    CantoneseDictionaryTheme {
        EntryCharactersOptions(
            settingsScreenUiState = SettingsScreenUiState(),
            navController = rememberNavController(),
            onEntryCharactersOptionsChanged = {},
        )
    }
}
