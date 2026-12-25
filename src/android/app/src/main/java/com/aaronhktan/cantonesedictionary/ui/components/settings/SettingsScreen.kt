package com.aaronhktan.cantonesedictionary.ui.components.settings

import android.net.Uri
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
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
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.WindowInsetsSides
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.only
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.selection.selectableGroup
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ArrowBackIosNew
import androidx.compose.material.icons.filled.ChevronRight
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
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.res.dimensionResource
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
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
import com.aaronhktan.cantonesedictionary.logic.source.SourceMetadata
import com.aaronhktan.cantonesedictionary.ui.theme.CantoneseDictionaryTheme
import kotlinx.coroutines.launch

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
    onNavToSourceManagement: () -> Unit,
    onSourceSelected: (SourceMetadata) -> Unit,
    onRemoveSource: suspend (String, Boolean) -> Boolean,
    onSourceRemoved: () -> Unit,
    onAddSource: (Uri, Boolean) -> Unit,
    onUnsafeFuzzyJyutpingChanged: (Boolean) -> Unit,
    onResetSettings: () -> Unit,
    onStartLogging: () -> Unit,
    onStopLogging: () -> Unit,
    onDatabaseStateChange: (String?) -> Unit,
    onDatabaseErrorChange: (String?) -> Unit,
    onDismissDatabaseStateError: () -> Unit,
    onDismissConflictError: () -> Unit,
    onLicenceSelected: (String) -> Unit,
    onDismissRequest: () -> Unit,
    modifier: Modifier = Modifier
) {
    val scope = rememberCoroutineScope()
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
        contentWindowInsets = {
            WindowInsets.safeDrawing.only(WindowInsetsSides.Bottom)
        },
    ) {
        Box(
            modifier = Modifier.fillMaxHeight(0.95f)
        ) {
            val enterAnimation = slideInHorizontally(tween(300, easing = FastOutSlowInEasing)) { it / 10 } +
                    fadeIn(tween(300, delayMillis = 90))
            val exitAnimation = slideOutHorizontally(tween(300, easing = FastOutSlowInEasing)) { it / 10 } +
                    fadeOut(tween(90))
            val popEnterAnimation = slideInHorizontally(tween(300, easing = FastOutSlowInEasing)) { -it / 10 } +
                    fadeIn(tween(300, delayMillis = 90))

            NavHost(
                navController = settingsNavController,
                startDestination = "settingsList",
                modifier = Modifier.fillMaxHeight(),
                enterTransition = { enterAnimation },
                exitTransition = { exitAnimation },
                popEnterTransition = { popEnterAnimation },
                popExitTransition = { exitAnimation },
                predictivePopEnterTransition = { popEnterAnimation },
                predictivePopExitTransition = { exitAnimation },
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
                        onNavToSourceManagement = {
                            scope.launch {
                                onNavToSourceManagement()
                                settingsNavController.navigate("sourceManagement")
                            }
                        },
                        onNavToAbout = {
                            settingsNavController.navigate("about")
                        },
                        onNavToAdvanced = {
                            settingsNavController.navigate("advanced")
                        },
                        onNavToLegal = {
                            settingsNavController.navigate("legal")
                        },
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
                    route = "sourceManagement",
                ) {
                    SourceManagementScreen(
                        settingsScreenUiState,
                        navController = settingsNavController,
                        onSourceSelected = { source ->
                            onSourceSelected(source)
                            settingsNavController.navigate("sourceDetail")
                        },
                        onAddSource = onAddSource,
                        onDismissDatabaseStateError = onDismissDatabaseStateError,
                        onDismissConflictError = onDismissConflictError,
                    )
                }

                composable(
                    route = "sourceDetail"
                ) {
                    SourceDetailScreen(
                        settingsScreenUiState,
                        navController = settingsNavController,
                        onRemoveSource = onRemoveSource,
                        onSourceRemoved = onSourceRemoved,
                        onDatabaseStateChange = onDatabaseStateChange,
                        onDatabaseErrorChange = onDatabaseErrorChange,
                    )
                }

                composable(
                    route = "about"
                ) {
                    AboutScreen(navController = settingsNavController)
                }

                composable(
                    route = "advanced"
                ) {
                    AdvancedScreen(
                        settingsScreenUiState,
                        navController = settingsNavController,
                        onUnsafeFuzzyJyutpingChanged = onUnsafeFuzzyJyutpingChanged,
                        onResetSettings = onResetSettings,
                        onStartLogging = onStartLogging,
                        onStopLogging = onStopLogging,
                        onDatabaseStateChange = onDatabaseStateChange,
                    )
                }

                composable(
                    route = "legal"
                ) {
                    LegalScreen(
                        navController = settingsNavController,
                        onNavToLicence = { licence ->
                            onLicenceSelected(licence)
                            settingsNavController.navigate("legalDetail")
                        },
                    )
                }

                composable(
                    route = "legalDetail"
                ) {
                    LegalDetail(
                        settingsScreenUiState = settingsScreenUiState,
                        navController = settingsNavController,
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
    onNavToSourceManagement: () -> Unit,
    onNavToAbout: () -> Unit,
    onNavToAdvanced: () -> Unit,
    onNavToLegal: () -> Unit,
    modifier: Modifier = Modifier
) {
    val toneIndicatorSize =
        with(LocalDensity.current) { MaterialTheme.typography.bodyLarge.fontSize.toDp() }

    LazyColumn(
        modifier = modifier,
        contentPadding = PaddingValues(dimensionResource(R.dimen.content_padding)),
    ) {
        item {
            Text(
                text = "Settings",
                color = MaterialTheme.colorScheme.secondary,
                style = MaterialTheme.typography.headlineSmall,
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
                style = MaterialTheme.typography.titleSmallEmphasized,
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
                    .padding(
                        bottom = if (index < chineseCharactersItems.lastIndex) ListItemDefaults.SegmentedGap else 0.dp
                    )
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
                style = MaterialTheme.typography.titleSmallEmphasized,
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
                    .padding(
                        bottom = if (index < previewItems.lastIndex) ListItemDefaults.SegmentedGap else 0.dp
                    )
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
                style = MaterialTheme.typography.titleSmallEmphasized,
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
                    .padding(
                        bottom = if (index < entryCantonesePhoneticOptions.lastIndex) ListItemDefaults.SegmentedGap else 0.dp
                    )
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
                    .padding(
                        bottom = if (index < entryMandarinPhoneticOptions.lastIndex) ListItemDefaults.SegmentedGap else 0.dp
                    )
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
                style = MaterialTheme.typography.titleSmallEmphasized,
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
                    .padding(
                        bottom = if (index < 5) ListItemDefaults.SegmentedGap else 0.dp
                    )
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
                style = MaterialTheme.typography.titleSmallEmphasized,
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
                    .padding(
                        bottom = if (index < 4) ListItemDefaults.SegmentedGap else 0.dp
                    )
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
                text = "Sources",
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                style = MaterialTheme.typography.titleSmallEmphasized,
            )
        }

        item {
            Spacer(
                modifier.height(
                    dimensionResource(R.dimen.section_header_padding_vertical)
                )
            )
        }

        item {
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
                        onNavToSourceManagement()
                    },
                trailingContent = {
                    Icon(
                        imageVector = Icons.Filled.ChevronRight,
                        contentDescription = "View source management screen",
                        tint = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
            ) {
                Text(
                    text = "Manage sources",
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
                style = MaterialTheme.typography.titleSmallEmphasized,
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
                    .padding(
                        bottom = if (idx < moreItems.lastIndex) ListItemDefaults.SegmentedGap else 0.dp
                    )
                    .clip(
                        ListItemDefaults.segmentedShapes(
                            index = idx,
                            count = moreItems.size
                        ).shape
                    )
                    .clickable {
                        when (item) {
                            "About Jyut Dictionary" -> {
                                onNavToAbout()
                            }

                            "Advanced" -> {
                                onNavToAdvanced()
                            }

                            "Legal" -> {
                                onNavToLegal()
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
                        .padding(
                            bottom = if (index < items.lastIndex) ListItemDefaults.SegmentedGap else 0.dp
                        )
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
                        .padding(
                            bottom = if (index < items.lastIndex) ListItemDefaults.SegmentedGap else 0.dp
                        )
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
                        .padding(
                            bottom = if (index < items.lastIndex) ListItemDefaults.SegmentedGap else 0.dp
                        )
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
                        .padding(
                            bottom = if (index < items.lastIndex) ListItemDefaults.SegmentedGap else 0.dp
                        )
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
                        .padding(
                            bottom = if (index < items.lastIndex) ListItemDefaults.SegmentedGap else 0.dp
                        )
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
            onNavToSourceManagement = {},
            onNavToAbout = {},
            onNavToAdvanced = {},
            onNavToLegal = {},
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
