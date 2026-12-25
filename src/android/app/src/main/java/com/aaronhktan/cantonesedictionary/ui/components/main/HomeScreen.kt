package com.aaronhktan.cantonesedictionary.ui.components.main

import androidx.activity.ComponentActivity
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.statusBars
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ExperimentalMaterial3ExpressiveApi
import androidx.compose.material3.LoadingIndicator
import androidx.compose.material3.SheetValue
import androidx.compose.material3.Text
import androidx.compose.material3.adaptive.ExperimentalMaterial3AdaptiveApi
import androidx.compose.material3.adaptive.layout.AnimatedPane
import androidx.compose.material3.adaptive.layout.ListDetailPaneScaffoldRole
import androidx.compose.material3.adaptive.layout.PaneAdaptedValue
import androidx.compose.material3.adaptive.navigation.NavigableListDetailPaneScaffold
import androidx.compose.material3.adaptive.navigation.rememberListDetailPaneScaffoldNavigator
import androidx.compose.material3.rememberSearchBarState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.res.dimensionResource
import androidx.compose.ui.window.Dialog
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.navigation.compose.rememberNavController
import com.aaronhktan.cantonesedictionary.MainApplication
import com.aaronhktan.cantonesedictionary.R
import com.aaronhktan.cantonesedictionary.data.repository.DictionaryRepository
import com.aaronhktan.cantonesedictionary.logic.database.DatabaseManager
import com.aaronhktan.cantonesedictionary.logic.utils.InputMethod
import com.aaronhktan.cantonesedictionary.ui.components.entry.EntryDetailViewModel
import com.aaronhktan.cantonesedictionary.ui.components.handwriting.HandwritingScreen
import com.aaronhktan.cantonesedictionary.ui.components.handwriting.HandwritingScreenViewModel
import com.aaronhktan.cantonesedictionary.ui.components.history.HistoryScreen
import com.aaronhktan.cantonesedictionary.ui.components.history.HistoryScreenViewModel
import com.aaronhktan.cantonesedictionary.ui.components.saved.SavedScreen
import com.aaronhktan.cantonesedictionary.ui.components.saved.SavedScreenViewModel
import com.aaronhktan.cantonesedictionary.ui.components.search.SearchScreenViewModel
import com.aaronhktan.cantonesedictionary.ui.components.settings.SettingsScreen
import com.aaronhktan.cantonesedictionary.ui.components.settings.SettingsScreenViewModel
import com.aaronhktan.cantonesedictionary.ui.components.transcription.TranscriptionScreen
import com.aaronhktan.cantonesedictionary.ui.components.transcription.TranscriptionScreenViewModel
import kotlinx.coroutines.Deferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlin.coroutines.cancellation.CancellationException

private const val LOG_TAG = "HomeScreen"

@OptIn(ExperimentalMaterial3AdaptiveApi::class, ExperimentalMaterial3Api::class)
@Composable
fun HomeScreen(
    modifier: Modifier = Modifier
) {
    val context = LocalContext.current
    val density = LocalDensity.current
    val application = context.applicationContext as MainApplication
    val repository: DictionaryRepository =
        application.container.dictionaryRepository

    val searchScreenViewModel: SearchScreenViewModel = viewModel()
    val searchScreenUiState = searchScreenViewModel.uiState.collectAsStateWithLifecycle().value
    val searchBarState = rememberSearchBarState()

    val entryDetailViewModel: EntryDetailViewModel = viewModel()
    val entryDetailUiState = entryDetailViewModel.uiState.collectAsStateWithLifecycle().value

    val historyScreenViewModel: HistoryScreenViewModel = viewModel()
    val historyScreenUiState = historyScreenViewModel.uiState.collectAsStateWithLifecycle().value
    val searchListState = rememberLazyListState()
    val viewListState = rememberLazyListState()
    var historySelectedIndex by rememberSaveable { mutableIntStateOf(0) }

    val savedScreenViewModel: SavedScreenViewModel = viewModel()
    val savedScreenUiState = savedScreenViewModel.uiState.collectAsStateWithLifecycle().value
    val savedListState = rememberLazyListState()

    val settingsScreenViewModel: SettingsScreenViewModel = viewModel()
    val settingsScreenUiState = settingsScreenViewModel.uiState.collectAsStateWithLifecycle().value

    val transcriptionScreenViewModel: TranscriptionScreenViewModel = viewModel()
    val transcriptionScreenUiState =
        transcriptionScreenViewModel.uiState.collectAsStateWithLifecycle().value

    val handwritingScreenViewModel: HandwritingScreenViewModel = viewModel()
    val handwritingScreenUiState =
        handwritingScreenViewModel.uiState.collectAsStateWithLifecycle().value

    val coroutineScope = rememberCoroutineScope()
    val scaffoldNavigator = rememberListDetailPaneScaffoldNavigator<Int>()
    val isSinglePane = scaffoldNavigator.scaffoldDirective.maxHorizontalPartitions == 1
    val isListPaneActive =
        scaffoldNavigator.currentDestination?.pane == ListDetailPaneScaffoldRole.List &&
                !scaffoldNavigator.scaffoldState.isPredictiveBackInProgress

    val settingsNavController = rememberNavController()
    val detailNavController = rememberNavController()

    val databaseManager: Deferred<DatabaseManager> =
        (application).container.databaseManager
    var isDatabaseReady by remember(databaseManager) {
        mutableStateOf(databaseManager.isCompleted && !databaseManager.isCancelled)
    }

    LaunchedEffect(scaffoldNavigator.scaffoldValue) {
        val isDetailVisible =
            scaffoldNavigator.scaffoldValue[ListDetailPaneScaffoldRole.Detail] ==
                    PaneAdaptedValue.Expanded
        if (!isDetailVisible) {
            repository.selectEntry(null)
        }
    }

    LaunchedEffect(databaseManager) {
        try {
            databaseManager.await()
            isDatabaseReady = true
        } catch (e: CancellationException) {
            throw e
        } catch (_: Exception) {
            isDatabaseReady = false
        }
    }

    if (!isDatabaseReady) {
        PreparingDatabase()
    }

    if (historyScreenUiState.sheetStateValue == SheetValue.Expanded) {
        HistoryScreen(
            historyScreenUiState,
            historySelectedIndex,
            searchListState,
            viewListState,
            onSelectedIndexChanged = { index ->
                historySelectedIndex = index
            },
            onNavToEntry = { id ->
                repository.selectEntryId(id)
                coroutineScope.launch {
                    scaffoldNavigator.navigateTo(
                        pane = ListDetailPaneScaffoldRole.Detail,
                        contentKey = id
                    )
                }
            },
            onCopyVisibilityChange = { id, value ->
                historyScreenViewModel.setCopyMenuVisible(id, value)
            },
            onRemoveSearch = { item ->
                coroutineScope.launch {
                    historyScreenViewModel.removeSearch(item)
                    historyScreenViewModel.refreshSearchHistory()
                }
            },
            onRemoveView = { entry ->
                coroutineScope.launch {
                    historyScreenViewModel.removeView(entry)
                    historyScreenViewModel.refreshViewHistory()
                }
            },
            onDismissRequest = {
                historyScreenViewModel.hideSheet()
            },
            onSearch = { searchTerm, inputMethod ->
                searchScreenViewModel.updateInputMethod(inputMethod)
                searchScreenViewModel.setSearchInputText(searchTerm)
                coroutineScope.launch {
                    searchBarState.animateToExpanded()
                }
            },
        )
    }

    if (savedScreenUiState.sheetStateValue == SheetValue.Expanded) {
        SavedScreen(
            savedScreenUiState,
            savedListState,
            onNavToEntry = { id ->
                repository.selectEntryId(id)
                coroutineScope.launch {
                    scaffoldNavigator.navigateTo(
                        pane = ListDetailPaneScaffoldRole.Detail,
                        contentKey = id
                    )
                }
            },
            onCopyVisibilityChange = { id, value ->
                savedScreenViewModel.setCopyMenuVisible(id, value)
            },
            onSaveEntry = { entry, save ->
                coroutineScope.launch {
                    if (save) {
                        savedScreenViewModel.saveEntry(entry)
                    } else {
                        savedScreenViewModel.removeSavedEntry(entry)
                    }
                    savedScreenViewModel.refreshSaved()
                    entryDetailViewModel.refreshEntrySaved()
                }
            },
            onDismissRequest = {
                savedScreenViewModel.hideSheet()
            },
        )
    }

    if (settingsScreenUiState.sheetStateValue == SheetValue.Expanded) {
        SettingsScreen(
            settingsScreenUiState,
            settingsNavController,
            onEntryCharactersOptionsChanged = { value ->
                coroutineScope.launch {
                    settingsScreenViewModel.setEntryCharactersOptions(value)
                }
            },
            onEntryColourPhoneticTypeChanged = { value ->
                coroutineScope.launch {
                    settingsScreenViewModel.setEntryColourPhoneticType(value)
                }
            },
            onPreviewPhoneticOptionsChanged = { value ->
                coroutineScope.launch {
                    settingsScreenViewModel.setPreviewPhoneticOptions(value)
                }
            },
            onPreviewCantonesePhoneticOptionsChanged = { value ->
                coroutineScope.launch {
                    settingsScreenViewModel.setPreviewCantonesePhoneticOptions(value)
                }
            },
            onPreviewMandarinPhoneticOptionsChanged = { value ->
                coroutineScope.launch {
                    settingsScreenViewModel.setPreviewMandarinPhoneticOptions(value)
                }
            },
            onEntryCantonesePhoneticOptionsChanged = { value, add ->
                val options = settingsScreenUiState.entryCantonesePhoneticOptions.clone()
                if (add) {
                    options.add(value)
                } else {
                    options.remove(value)
                }
                coroutineScope.launch {
                    settingsScreenViewModel.setEntryCantonesePhoneticOptions(options)
                }
            },
            onEntryMandarinPhoneticOptionsChanged = { value, add ->
                val options = settingsScreenUiState.entryMandarinPhoneticOptions.clone()
                if (add) {
                    options.add(value)
                } else {
                    options.remove(value)
                }
                coroutineScope.launch {
                    settingsScreenViewModel.setEntryMandarinPhoneticOptions(options)
                }
            },
            onColourPickerVisibleSet = { value ->
                settingsScreenViewModel.setColourPickerVisible(value)
            },
            onColourPickerInitialColourSet = { value ->
                settingsScreenViewModel.setColourPickerInitialColour(value)
            },
            onColourPickerTypeSet = { value ->
                settingsScreenViewModel.setColourPickerType(value)
            },
            onJyutpingColoursChanged = { colour, index ->
                val colours = settingsScreenUiState.jyutpingToneColours.toMutableList()
                colours[index] = colour
                coroutineScope.launch {
                    settingsScreenViewModel.setJyutpingToneColours(colours)
                }
            },
            onPinyinColoursChanged = { colour, index ->
                val colours = settingsScreenUiState.pinyinToneColours.toMutableList()
                colours[index] = colour
                coroutineScope.launch {
                    settingsScreenViewModel.setPinyinToneColours(colours)
                }
            },
            onNavToSourceManagement = {
                settingsScreenViewModel.refreshSources()
            },
            onSourceSelected = { source ->
                coroutineScope.launch {
                    settingsScreenViewModel.setCurrentSource(source)
                }
            },
            onRemoveSource = { source, skipCleanup ->
                settingsScreenViewModel.removeSource(context, source, skipCleanup)
            },
            onSourceRemoved = {
                settingsScreenViewModel.refreshSources()
            },
            onAddSource = { uri, overwrite ->
                coroutineScope.launch(Dispatchers.IO) {
                    settingsScreenViewModel.addSource(context, uri, overwrite)
                    settingsScreenViewModel.refreshSources()
                }
            },
            onUnsafeFuzzyJyutpingChanged = { value ->
                coroutineScope.launch(Dispatchers.IO) {
                    settingsScreenViewModel.setUnsafeFuzzyJyutping(value)
                }
            },
            onResetSettings = {
                coroutineScope.launch {
                    settingsScreenViewModel.resetSettings()
                }
            },
            onStartLogging = {
                coroutineScope.launch(Dispatchers.IO) {
                    settingsScreenViewModel.startLogging()
                }
            },
            onStopLogging = {
                coroutineScope.launch(Dispatchers.IO) {
                    settingsScreenViewModel.stopLogging()
                }
            },
            onDismissRequest = {
                settingsScreenViewModel.hideSheet()
            },
            onDatabaseStateChange = { state ->
                settingsScreenViewModel.setDatabaseState(state)
            },
            onDatabaseErrorChange = { error ->
                settingsScreenViewModel.setDatabaseError(error)
            },
            onDismissDatabaseStateError = {
                settingsScreenViewModel.resetDatabaseState()
            },
            onDismissConflictError = {
                settingsScreenViewModel.resetDatabaseState()
            },
            onLicenceSelected = { licence ->
                settingsScreenViewModel.setCurrentLicence(licence)
            },
            modifier = Modifier
                .padding(top = with(density) {
                    WindowInsets.statusBars.getTop(this).toDp()
                } + dimensionResource(R.dimen.vertical_padding)),
        )
    }

    if (transcriptionScreenUiState.sheetStateValue == SheetValue.Expanded) {
        TranscriptionScreen(
            transcriptionScreenUiState,
            onTranscriptionStart = { locale -> transcriptionScreenViewModel.transcribe(locale) },
            onTranscriptionLanguageChanged = { locale ->
                transcriptionScreenViewModel.setSpeechLocale(locale)
                transcriptionScreenViewModel.stopTranscription()
                transcriptionScreenViewModel.transcribe(locale)
            },
            onDismissRequest = {
                transcriptionScreenViewModel.hideSheet()
                transcriptionScreenViewModel.stopTranscription()
                transcriptionScreenViewModel.reset()
            },
            onSearch = { locale, searchTerm ->
                if (locale.toString().replace("_", "-") == "en-US") {
                    searchScreenViewModel.updateInputMethod(InputMethod.ENGLISH)
                } else {
                    searchScreenViewModel.updateInputMethod(InputMethod.AUTO_DETECT)
                }
                searchScreenViewModel.setSearchInputText(searchTerm)
                coroutineScope.launch {
                    searchBarState.animateToExpanded()
                }
            },
            modifier = Modifier
                .padding(top = with(density) {
                    WindowInsets.statusBars.getTop(this).toDp()
                } + dimensionResource(R.dimen.vertical_padding)),
        )
    }

    if (handwritingScreenUiState.sheetStateValue == SheetValue.Expanded) {
        HandwritingScreen(
            handwritingScreenUiState,
            onDismissRequest = {
                handwritingScreenViewModel.hideSheet()
                handwritingScreenViewModel.reset()
            },
            onDragStart = { offset ->
                handwritingScreenViewModel.onDragStart(offset)
            },
            onDrag = { change, offset ->
                handwritingScreenViewModel.onDrag(change, offset)
            },
            onDragEnd = {
                handwritingScreenViewModel.onDragEnd()
            },
            onRemoveAllStrokes = {
                handwritingScreenViewModel.removeAllStrokes()
            },
            onRemoveLastStroke = {
                handwritingScreenViewModel.removeLastStroke()
            },
            onDeleteLastCharacter = {
                handwritingScreenViewModel.deleteLastCharacter()
            },
            onCandidateSelected = { text ->
                handwritingScreenViewModel.appendCharacter(text)
            },
            onSearch = { searchTerm ->
                searchScreenViewModel.setSearchInputText(searchTerm)
                coroutineScope.launch {
                    searchBarState.animateToExpanded()
                }
            },
            modifier = Modifier
                .padding(top = with(density) {
                    WindowInsets.statusBars.getTop(this).toDp()
                } + dimensionResource(R.dimen.vertical_padding)),
        )
    }

    NavigableListDetailPaneScaffold(
        navigator = scaffoldNavigator,
        listPane = {
            AnimatedPane(
                modifier = if (isSinglePane) modifier else modifier
                    .preferredWidth(dimensionResource(R.dimen.search_pane_default_width))
            ) {
                ListScreen(
                    searchScreenUiState = searchScreenUiState,
                    searchBarState = searchBarState,
                    isSinglePane = isSinglePane,
                    isListPaneActive = isListPaneActive,
                    onShowHistory = {
                        historyScreenViewModel.showSheet()
                    },
                    onShowSaved = {
                        savedScreenViewModel.showSheet()
                    },
                    onShowSettings = {
                        settingsScreenViewModel.showSheet()
                    },
                    onClearText = {
                        searchScreenViewModel.clearSearchInputText()
                    },
                    onShowTranscription = {
                        transcriptionScreenViewModel.showSheet()
                    },
                    onShowHandwriting = {
                        handwritingScreenViewModel.showSheet()
                    },
                    onInputMethodChanged = { method ->
                        searchScreenViewModel.updateInputMethod(method)
                    },
                    onSearchResultsHandled = {
                        searchScreenViewModel.setSearchResultsHandled()
                    },
                    onEntrySelected = { entry ->
                        searchScreenViewModel.updateSelectedEntry(entry)
                        coroutineScope.launch {
                            detailNavController.popBackStack("detail", inclusive = false)
                            scaffoldNavigator.navigateTo(
                                pane = ListDetailPaneScaffoldRole.Detail,
                                contentKey = entry.id
                            )
                        }
                    },
                    onSaveEntry = { entry, save ->
                        coroutineScope.launch {
                            if (save) {
                                searchScreenViewModel.saveEntry(entry)
                            } else {
                                searchScreenViewModel.removeSavedEntry(entry)
                            }
                            entryDetailViewModel.refreshEntrySaved()
                        }
                    },
                    onCopyVisibilityChange = { id, value ->
                        searchScreenViewModel.setCopyMenuVisible(id, value)
                    },
                )
            }
        },
        detailPane = {
            val context = LocalContext.current
            val activity = context as? ComponentActivity

            AnimatedPane {
                DetailScreen(
                    entryDetailUiState,
                    detailNavController,
                    onBack = {
                        if (detailNavController.previousBackStackEntry != null) {
                            detailNavController.popBackStack()
                        } else {
                            activity?.onBackPressedDispatcher?.onBackPressed()
                        }
                    },
                    isSinglePane,
                    onCopyVisibilityChange = { value ->
                        entryDetailViewModel.setCopyMenuVisible(value)
                    },
                    onEntrySaved = { save ->
                        coroutineScope.launch {
                            if (save) {
                                entryDetailViewModel.saveEntry()
                            } else {
                                entryDetailViewModel.removeSavedEntry()
                            }
                        }
                    },
                    onSpeak = { romanization, characters, locale ->
                        repository.speak(romanization, characters, locale)
                    },
                    onSpeakErrorDismissed = {
                        repository.clearTTSError()
                    }
                )
            }
        },
    )
}

@OptIn(ExperimentalMaterial3ExpressiveApi::class)
@Composable
private fun PreparingDatabase(modifier: Modifier = Modifier) {
    Dialog(
        onDismissRequest = {},
    ) {
        Box(modifier = modifier.padding(horizontal = dimensionResource(R.dimen.content_padding))) {
            Card(
                shape = CardDefaults.elevatedShape,
            ) {
                Row(
                    modifier = Modifier.padding(dimensionResource(R.dimen.content_padding)),
                    horizontalArrangement = Arrangement.spacedBy(dimensionResource(R.dimen.row_spacing)),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    LoadingIndicator()
                    Text("Preparing database for first launch...")
                }
            }
        }
    }
}
