package com.aaronhktan.cantonesedictionary.ui.components.history

import androidx.activity.compose.BackHandler
import androidx.compose.animation.slideInHorizontally
import androidx.compose.animation.slideOutHorizontally
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyListState
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.material3.ButtonGroupDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.SheetValue
import androidx.compose.material3.Text
import androidx.compose.material3.ToggleButton
import androidx.compose.material3.rememberBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.res.dimensionResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.role
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.tooling.preview.Preview
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.navigation.NavHostController
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.rememberNavController
import com.aaronhktan.cantonesedictionary.MainApplication
import com.aaronhktan.cantonesedictionary.R
import com.aaronhktan.cantonesedictionary.data.repository.DictionaryRepository
import com.aaronhktan.cantonesedictionary.logic.database.SearchHistoryItem
import com.aaronhktan.cantonesedictionary.logic.entry.Entry
import com.aaronhktan.cantonesedictionary.logic.utils.InputMethod
import com.aaronhktan.cantonesedictionary.ui.components.entry.EntryDetail
import com.aaronhktan.cantonesedictionary.ui.components.entry.EntryDetailViewModel
import com.aaronhktan.cantonesedictionary.ui.theme.CantoneseDictionaryTheme
import kotlinx.coroutines.launch

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun HistoryScreen(
    historyScreenUiState: HistoryScreenUiState,
    historySelectedIndex: Int,
    searchListState: LazyListState,
    viewListState: LazyListState,
    onSelectedIndexChanged: (Int) -> Unit,
    onNavToEntry: (Int) -> Unit,
    onDismissRequest: () -> Unit,
    onSearch: (String, InputMethod) -> Unit,
    modifier: Modifier = Modifier
) {
    val sheetState = rememberBottomSheetState(
        initialValue = SheetValue.Hidden,
        enabledValues = setOf(SheetValue.Hidden, SheetValue.Expanded)
    )


    LaunchedEffect(historyScreenUiState.sheetStateValue) {
        when (historyScreenUiState.sheetStateValue) {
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
        HistoryScreenContent(
            historyScreenUiState,
            historySelectedIndex,
            searchListState,
            viewListState,
            onSelectedIndexChanged,
            onNavToEntry,
            onDismissRequest,
            onSearch,
            modifier = Modifier.fillMaxHeight(0.95f)
        )
    }
}

@Composable
private fun HistoryScreenContent(
    historyScreenUiState: HistoryScreenUiState,
    historySelectedIndex: Int,
    searchListState: LazyListState,
    viewListState: LazyListState,
    onSelectedIndexChanged: (Int) -> Unit,
    onNavToEntry: (Int) -> Unit,
    onDismissRequest: () -> Unit,
    onSearch: (String, InputMethod) -> Unit,
    modifier: Modifier = Modifier
) {
    val haptics = LocalHapticFeedback.current

    Box(
        modifier = modifier.fillMaxHeight(0.95f)
    ) {
        Column(
            modifier = Modifier.fillMaxWidth(),
            verticalArrangement = Arrangement.spacedBy(dimensionResource(R.dimen.column_spacing)),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            val options = listOf("Search History", "View History")


            FlowRow(
                Modifier
                    .fillMaxWidth(),
                horizontalArrangement = Arrangement.Center,
                verticalArrangement = Arrangement.spacedBy(dimensionResource(R.dimen.column_spacing)),
            ) {
                options.forEachIndexed { index, label ->
                    ToggleButton(
                        checked = historySelectedIndex == index,
                        onCheckedChange = { onSelectedIndexChanged(index) },
                        shapes =
                            when (index) {
                                0 -> ButtonGroupDefaults.connectedLeadingButtonShapes()
                                options.lastIndex -> ButtonGroupDefaults.connectedTrailingButtonShapes()
                                else -> ButtonGroupDefaults.connectedMiddleButtonShapes()
                            },
                        modifier = Modifier.semantics { role = Role.RadioButton },
                    ) {
                        Text(label)
                    }
                }
            }

            when (historySelectedIndex) {
                0 -> {
                    if (historyScreenUiState.searchHistory != null) {
                        LazyColumn(
                            state = searchListState
                        ) {
                            items(
                                historyScreenUiState.searchHistory,
                                key = { item -> item.id }) { item ->
                                SearchHistoryRow(
                                    item = item,
                                    modifier = Modifier
                                        .fillMaxWidth()
                                        .combinedClickable(
                                            role = Role.Button,
                                            onClick = {
                                                onDismissRequest()
                                                onSearch(item.searchTerm, item.inputMethod)
                                            },
                                            onLongClick = {
                                                haptics.performHapticFeedback(
                                                    HapticFeedbackType.LongPress
                                                )
                                                /* TODO: Implement deleting from search history */
                                            }
                                        )
                                )
                            }
                        }
                    }
                }

                1 -> {
                    if (historyScreenUiState.viewHistory != null) {
                        LazyColumn(
                            state = viewListState,
                        ) {
                            items(
                                historyScreenUiState.viewHistory,
                                key = { item -> item.id }) { item ->
                                EntryRow(
                                    item,
                                    historyScreenUiState,
                                    modifier = Modifier
                                        .fillMaxWidth()
                                        .combinedClickable(
                                            role = Role.Button,
                                            onClick = {
                                                onDismissRequest()
                                                onNavToEntry(item.id)
                                            },
                                            onLongClick = {
                                                haptics.performHapticFeedback(
                                                    HapticFeedbackType.LongPress
                                                )
                                                /* TODO: Implement deleting from search history */
                                            }
                                        )
                                )
                            }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun SearchHistoryRow(item: SearchHistoryItem, modifier: Modifier = Modifier) {
    Column(
        modifier = modifier
            .padding(dimensionResource(R.dimen.content_padding))
    ) {
        Text(
            text = item.searchTerm,
            style = MaterialTheme.typography.headlineSmall,
            overflow = TextOverflow.Ellipsis,
            maxLines = 1,
        )
        Text(
            text = item.inputMethod.descriptionString(),
            color = MaterialTheme.colorScheme.secondary,
            style = MaterialTheme.typography.bodyMedium,
            overflow = TextOverflow.Ellipsis,
            maxLines = 1,
        )
    }
}

@Composable
fun EntryRow(
    entry: Entry,
    historyScreenUiState: HistoryScreenUiState,
    modifier: Modifier = Modifier
) {
    Column(
        modifier = modifier
            .padding(dimensionResource(R.dimen.content_padding))
    ) {
        Text(
            text = entry.getCharacters(
                options = historyScreenUiState.entryCharactersOptions,
                useColours = true,
                colourPhoneticType = historyScreenUiState.entryColourPhoneticType,
                jyutpingToneColours = historyScreenUiState.jyutpingToneColours,
                pinyinToneColours = historyScreenUiState.pinyinToneColours,
            ),
            style = MaterialTheme.typography.headlineSmall,
            overflow = TextOverflow.Ellipsis,
            maxLines = 1,
        )
        Text(
            text = entry.getPhonetic(
                options = historyScreenUiState.previewPhoneticOptions,
                cantoneseOptions = historyScreenUiState.previewCantonesePhoneticOptions,
                mandarinOptions = historyScreenUiState.previewMandarinPhoneticOptions,
            ),
            color = MaterialTheme.colorScheme.secondary,
            style = MaterialTheme.typography.bodyMedium,
            overflow = TextOverflow.Ellipsis,
            maxLines = 1,
        )
        Text(
            text = entry.getDefinitionSnippet(),
            style = MaterialTheme.typography.bodyMedium,
            overflow = TextOverflow.Ellipsis,
            maxLines = 1,
        )
    }
}

@Preview(showBackground = true)
@Composable
fun SearchHistoryRowPreview() {
    CantoneseDictionaryTheme {
        SearchHistoryRow(
            item = SearchHistoryItem(
                searchTerm = "Hello",
                inputMethod = InputMethod.AUTO_DETECT,
                timestamp = ""
            )
        )
    }
}
