package com.aaronhktan.cantonesedictionary.ui.components.saved

import androidx.compose.foundation.background
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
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
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.tooling.preview.Preview
import com.aaronhktan.cantonesedictionary.R
import com.aaronhktan.cantonesedictionary.logic.entry.Entry
import com.aaronhktan.cantonesedictionary.ui.components.shared.CopyMenu
import com.aaronhktan.cantonesedictionary.ui.theme.CantoneseDictionaryTheme

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SavedScreen(
    savedScreenUiState: SavedScreenUiState,
    savedListState: LazyListState,
    onNavToEntry: (Int) -> Unit,
    onCopyVisibilityChange: (Int, Boolean) -> Unit,
    onSaveEntry: (Entry, Boolean) -> Unit,
    onDismissRequest: () -> Unit,
    modifier: Modifier = Modifier
) {
    val sheetState = rememberBottomSheetState(
        initialValue = SheetValue.Hidden,
        enabledValues = setOf(SheetValue.Hidden, SheetValue.Expanded)
    )


    LaunchedEffect(savedScreenUiState.sheetStateValue) {
        when (savedScreenUiState.sheetStateValue) {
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
        SavedScreenContent(
            savedScreenUiState,
            savedListState,
            onNavToEntry,
            onCopyVisibilityChange,
            onSaveEntry,
            onDismissRequest,
            modifier = Modifier.fillMaxHeight(0.95f)
        )
    }
}

@Composable
private fun SavedScreenContent(
    savedScreenUiState: SavedScreenUiState,
    savedListState: LazyListState,
    onNavToEntry: (Int) -> Unit,
    onCopyVisibilityChange: (Int, Boolean) -> Unit,
    onSaveEntry: (Entry, Boolean) -> Unit,
    onDismissRequest: () -> Unit,
    modifier: Modifier = Modifier
) {
    val haptics = LocalHapticFeedback.current

    if (!savedScreenUiState.saved.isNullOrEmpty()) {
        LazyColumn(
            state = savedListState,
            modifier = modifier
        ) {
            items(
                savedScreenUiState.saved,
                key = { item -> item.id }) { entry ->
                Box(
                    modifier = Modifier.animateItem()
                ) {
                    EntryRow(
                        entry,
                        savedScreenUiState,
                        onSaveEntry,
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
                        savedScreenUiState.copyMenuVisible.getOrDefault(entry.id, false),
                        onCopyMenuDismissed = { onCopyVisibilityChange(entry.id, false) },
                    )
                }
            }
        }
    } else if (savedScreenUiState.saved != null && savedScreenUiState.saved.isEmpty()) {
        NothingSavedScreen(modifier)
    } else {
        LoadingSavedScreen(modifier)
    }
}

@Composable
private fun NothingSavedScreen(modifier: Modifier = Modifier) {
    Column(
        verticalArrangement = Arrangement.spacedBy(dimensionResource(R.dimen.content_padding)),
        horizontalAlignment = Alignment.CenterHorizontally,
        modifier = modifier
            .fillMaxWidth()
    ) {
        Spacer(Modifier.weight(1f))
        Icon(
            imageVector = Icons.Filled.BookmarkRemove,
            contentDescription = "No saved entries icon",
            modifier = Modifier
                .size(with(LocalDensity.current) { MaterialTheme.typography.displayLarge.fontSize.toDp() }),
            tint = MaterialTheme.colorScheme.onPrimaryContainer,
        )
        Text(
            text = "No entries have been saved yet!",
            color = MaterialTheme.colorScheme.secondary,
            textAlign = TextAlign.Center,
            style = MaterialTheme.typography.bodyLarge,
        )
        Spacer(Modifier.weight(1f))
    }
}

@OptIn(ExperimentalMaterial3ExpressiveApi::class)
@Composable
private fun LoadingSavedScreen(modifier: Modifier = Modifier) {
    Column(
        verticalArrangement = Arrangement.spacedBy(dimensionResource(R.dimen.content_padding)),
        horizontalAlignment = Alignment.CenterHorizontally,
        modifier = modifier
            .fillMaxWidth()
    ) {
        Spacer(Modifier.weight(1f))
        LoadingIndicator()
        Text(
            text = "Loading saved entries...",
            color = MaterialTheme.colorScheme.secondary,
            textAlign = TextAlign.Center,
            style = MaterialTheme.typography.bodyLarge,
        )
        Spacer(Modifier.weight(1f))
    }
}

@Composable
private fun EntryRow(
    entry: Entry,
    savedScreenUiState: SavedScreenUiState,
    onSaveEntry: (Entry, Boolean) -> Unit,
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
                if (direction == SwipeToDismissBoxValue.EndToStart) Icons.Filled.BookmarkRemove else null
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
        onDismiss = { onSaveEntry(entry, false) }
    ) {
        Column(
            modifier = Modifier
                .padding(dimensionResource(R.dimen.content_padding))
        ) {
            Text(
                text = entry.getCharacters(
                    options = savedScreenUiState.entryCharactersOptions,
                    useColours = true,
                    colourPhoneticType = savedScreenUiState.entryColourPhoneticType,
                    jyutpingToneColours = savedScreenUiState.jyutpingToneColours,
                    pinyinToneColours = savedScreenUiState.pinyinToneColours,
                ),
                style = MaterialTheme.typography.headlineSmall,
                overflow = TextOverflow.Ellipsis,
                maxLines = 1,
            )
            Text(
                text = entry.getPhonetic(
                    options = savedScreenUiState.previewPhoneticOptions,
                    cantoneseOptions = savedScreenUiState.previewCantonesePhoneticOptions,
                    mandarinOptions = savedScreenUiState.previewMandarinPhoneticOptions,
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
fun NothingSavedPreview() {
    CantoneseDictionaryTheme {
        NothingSavedScreen()
    }
}

@Preview(showBackground = true)
@Composable
fun LoadingSavedPreview() {
    CantoneseDictionaryTheme {
        LoadingSavedScreen()
    }
}