package com.aaronhktan.cantonesedictionary.ui.components.history

import androidx.compose.foundation.background
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.WindowInsetsSides
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.only
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyListState
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.BookmarkRemove
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.HistoryToggleOff
import androidx.compose.material3.ButtonGroupDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ExperimentalMaterial3ExpressiveApi
import androidx.compose.material3.Icon
import androidx.compose.material3.LoadingIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.SheetValue
import androidx.compose.material3.SwipeToDismissBox
import androidx.compose.material3.SwipeToDismissBoxValue
import androidx.compose.material3.Text
import androidx.compose.material3.ToggleButton
import androidx.compose.material3.rememberBottomSheetState
import androidx.compose.material3.rememberSwipeToDismissBoxState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.res.dimensionResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.role
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.tooling.preview.Preview
import com.aaronhktan.cantonesedictionary.R
import com.aaronhktan.cantonesedictionary.logic.database.SearchHistoryItem
import com.aaronhktan.cantonesedictionary.logic.entry.Entry
import com.aaronhktan.cantonesedictionary.logic.utils.InputMethod
import com.aaronhktan.cantonesedictionary.ui.components.shared.CopyMenu
import com.aaronhktan.cantonesedictionary.ui.theme.CantoneseDictionaryTheme
import java.util.Objects

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun HistoryScreen(
    historyScreenUiState: HistoryScreenUiState,
    historySelectedIndex: Int,
    searchListState: LazyListState,
    viewListState: LazyListState,
    onSelectedIndexChanged: (Int) -> Unit,
    onNavToEntry: (Int) -> Unit,
    onCopyVisibilityChange: (Int, Boolean) -> Unit,
    onRemoveSearch: (SearchHistoryItem) -> Unit,
    onRemoveView: (Entry) -> Unit,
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
        contentWindowInsets = {
            WindowInsets.safeDrawing.only(WindowInsetsSides.Bottom)
        },
    ) {
        HistoryScreenContent(
            historyScreenUiState,
            historySelectedIndex,
            searchListState,
            viewListState,
            onSelectedIndexChanged,
            onNavToEntry,
            onCopyVisibilityChange,
            onRemoveSearch,
            onRemoveView,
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
    onCopyVisibilityChange: (Int, Boolean) -> Unit,
    onRemoveSearch: (SearchHistoryItem) -> Unit,
    onRemoveView: (Entry) -> Unit,
    onDismissRequest: () -> Unit,
    onSearch: (String, InputMethod) -> Unit,
    modifier: Modifier = Modifier
) {
    val haptics = LocalHapticFeedback.current

    Box(
        modifier = modifier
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
                    if (!historyScreenUiState.searchHistory.isNullOrEmpty()) {
                        LazyColumn(
                            state = searchListState
                        ) {
                            items(
                                historyScreenUiState.searchHistory,
                                key = { item -> Objects.hash(item) }) { item ->
                                SearchHistoryRow(
                                    item = item,
                                    onRemoveSearch,
                                    modifier = Modifier
                                        .animateItem()
                                        .fillMaxWidth()
                                        .combinedClickable(
                                            role = Role.Button,
                                            onClick = {
                                                onDismissRequest()
                                                onSearch(item.searchTerm, item.inputMethod)
                                            }
                                        )
                                )
                            }
                        }
                    } else if (historyScreenUiState.searchHistory != null && historyScreenUiState.searchHistory.isEmpty()) {
                        NoHistoryScreen("No search history was found...")
                    } else {
                        LoadingHistoryScreen()
                    }
                }

                1 -> {
                    if (!historyScreenUiState.viewHistory.isNullOrEmpty()) {
                        LazyColumn(
                            state = viewListState,
                        ) {
                            items(
                                historyScreenUiState.viewHistory,
                                key = { item -> item.id }) { entry ->

                                Box(
                                    modifier = Modifier.animateItem()
                                ) {
                                    EntryRow(
                                        entry,
                                        historyScreenUiState,
                                        onRemoveView,
                                        modifier = Modifier
                                            .fillMaxWidth()
                                            .combinedClickable(
                                                role = Role.Button,
                                                onClick = {
                                                    onDismissRequest()
                                                    onNavToEntry(entry.id)
                                                },
                                                onLongClick = {
                                                    haptics.performHapticFeedback(
                                                        HapticFeedbackType.LongPress
                                                    )
                                                    onCopyVisibilityChange(entry.id, true)
                                                }
                                            )
                                    )

                                    CopyMenu(
                                        entry,
                                        historyScreenUiState.copyMenuVisible.getOrDefault(
                                            entry.id,
                                            false
                                        ),
                                        onCopyMenuDismissed = {
                                            onCopyVisibilityChange(
                                                entry.id,
                                                false
                                            )
                                        },
                                    )
                                }
                            }
                        }
                    } else if (historyScreenUiState.viewHistory != null && historyScreenUiState.viewHistory.isEmpty()) {
                        NoHistoryScreen("No viewed entries were found...")
                    } else {
                        LoadingHistoryScreen()
                    }
                }
            }
        }
    }
}

@Composable
private fun NoHistoryScreen(text: String, modifier: Modifier = Modifier) {
    Column(
        verticalArrangement = Arrangement.spacedBy(dimensionResource(R.dimen.content_padding)),
        horizontalAlignment = Alignment.CenterHorizontally,
        modifier = modifier
            .fillMaxWidth()
    ) {
        Spacer(Modifier.weight(1f))
        Icon(
            imageVector = Icons.Filled.HistoryToggleOff,
            contentDescription = "No history icon",
            modifier = Modifier
                .size(with(LocalDensity.current) { MaterialTheme.typography.displayLarge.fontSize.toDp() }),
            tint = MaterialTheme.colorScheme.onPrimaryContainer,
        )
        Text(
            text = text,
            color = MaterialTheme.colorScheme.secondary,
            textAlign = TextAlign.Center,
            style = MaterialTheme.typography.bodyLarge,
        )
        Spacer(Modifier.weight(1f))
    }
}

@OptIn(ExperimentalMaterial3ExpressiveApi::class)
@Composable
private fun LoadingHistoryScreen(modifier: Modifier = Modifier) {
    Column(
        verticalArrangement = Arrangement.spacedBy(dimensionResource(R.dimen.content_padding)),
        horizontalAlignment = Alignment.CenterHorizontally,
        modifier = modifier
            .fillMaxWidth()
    ) {
        Spacer(Modifier.weight(1f))
        LoadingIndicator()
        Text(
            text = "Loading history...",
            color = MaterialTheme.colorScheme.secondary,
            textAlign = TextAlign.Center,
            style = MaterialTheme.typography.bodyLarge,
        )
        Spacer(Modifier.weight(1f))
    }
}

@Composable
private fun SearchHistoryRow(
    item: SearchHistoryItem,
    onRemoveSearch: (SearchHistoryItem) -> Unit,
    modifier: Modifier = Modifier
) {
    val dismissState = rememberSwipeToDismissBoxState()

    SwipeToDismissBox(
        state = dismissState,
        backgroundContent = {
            val direction = dismissState.dismissDirection
            val color =
                if (direction == SwipeToDismissBoxValue.EndToStart) MaterialTheme.colorScheme.errorContainer else Color.Transparent
            val icon =
                if (direction == SwipeToDismissBoxValue.EndToStart) Icons.Default.Delete else null
            Row(
                modifier = Modifier
                    .fillMaxSize()
                    .background(color)
                    .padding(horizontal = dimensionResource(R.dimen.content_padding)),
                horizontalArrangement = if (
                    direction == SwipeToDismissBoxValue.StartToEnd
                ) Arrangement.Start else Arrangement.End,
                verticalAlignment = Alignment.CenterVertically
            ) {
                if (icon != null) {
                    Icon(
                        imageVector = icon,
                        contentDescription = null,
                        tint = MaterialTheme.colorScheme.onErrorContainer
                    )
                }
            }
        },
        enableDismissFromStartToEnd = false,
        enableDismissFromEndToStart = true,
        modifier = modifier,
        onDismiss = { onRemoveSearch(item) }
    ) {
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
}

@Composable
private fun EntryRow(
    entry: Entry,
    historyScreenUiState: HistoryScreenUiState,
    onRemoveView: (Entry) -> Unit,
    modifier: Modifier = Modifier
) {
    val dismissState = rememberSwipeToDismissBoxState()

    SwipeToDismissBox(
        state = dismissState,
        backgroundContent = {
            val direction = dismissState.dismissDirection
            val color =
                if (direction == SwipeToDismissBoxValue.EndToStart) MaterialTheme.colorScheme.errorContainer else Color.Transparent
            val icon =
                if (direction == SwipeToDismissBoxValue.EndToStart) Icons.Default.Delete else null
            Row(
                modifier = Modifier
                    .fillMaxSize()
                    .background(color)
                    .padding(horizontal = dimensionResource(R.dimen.content_padding)),
                horizontalArrangement = if (
                    direction == SwipeToDismissBoxValue.StartToEnd
                ) Arrangement.Start else Arrangement.End,
                verticalAlignment = Alignment.CenterVertically
            ) {
                if (icon != null) {
                    Icon(
                        imageVector = icon,
                        contentDescription = null,
                        tint = MaterialTheme.colorScheme.onErrorContainer
                    )
                }
            }
        },
        enableDismissFromStartToEnd = false,
        enableDismissFromEndToStart = true,
        modifier = modifier,
        onDismiss = { onRemoveView(entry) }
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
            ),
            onRemoveSearch = {}
        )
    }
}
