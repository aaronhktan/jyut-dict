package com.aaronhktan.cantonesedictionary.ui.components.main

import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.wrapContentSize
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Bookmarks
import androidx.compose.material.icons.filled.History
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material3.FloatingToolbarDefaults
import androidx.compose.material3.HorizontalFloatingToolbar
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SearchBarState
import androidx.compose.material3.Text
import androidx.compose.material3.rememberSearchBarState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.focusProperties
import androidx.compose.ui.res.dimensionResource
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import com.aaronhktan.cantonesedictionary.R
import com.aaronhktan.cantonesedictionary.logic.entry.Entry
import com.aaronhktan.cantonesedictionary.logic.utils.InputMethod
import com.aaronhktan.cantonesedictionary.ui.components.SearchScreenUiState
import com.aaronhktan.cantonesedictionary.ui.components.search.SearchScreenContents
import com.aaronhktan.cantonesedictionary.ui.theme.CantoneseDictionaryTheme

@Composable
fun ListScreen(
    searchScreenUiState: SearchScreenUiState,
    searchBarState: SearchBarState,
    isSinglePane: Boolean,
    isListPaneActive: Boolean,
    onShowHistory: () -> Unit,
    onShowSaved: () -> Unit,
    onShowSettings: () -> Unit,
    onClearText: () -> Unit,
    onShowTranscription: () -> Unit,
    onShowHandwriting: () -> Unit,
    onInputMethodChanged: (InputMethod) -> Unit,
    onSearchResultsHandled: () -> Unit,
    onEntrySelected: (Entry) -> Unit,
    onSaveEntry: (Entry, Boolean) -> Unit,
    onCopyVisibilityChange: (Int, Boolean) -> Unit,
    modifier: Modifier = Modifier
) {
    val listState = rememberLazyListState()
    var inputMethodSelectorExpanded by rememberSaveable { mutableStateOf(false) }

    Scaffold(
        topBar = {
            if (!isSinglePane) {
                SearchScreenContents(
                    searchScreenUiState = searchScreenUiState,
                    searchBarState = searchBarState,
                    listState = listState,
                    inputMethodSelectorExpanded = inputMethodSelectorExpanded,
                    isSinglePane = isSinglePane,
                    isListPaneActive = isListPaneActive,
                    onClearText = onClearText,
                    onShowTranscription = onShowTranscription,
                    onShowHandwriting = onShowHandwriting,
                    onInputMethodSelectorToggled = { value ->
                        inputMethodSelectorExpanded = value
                    },
                    onInputMethodChanged = { method ->
                        onInputMethodChanged(method)
                        inputMethodSelectorExpanded = false
                    },
                    onSearchResultsHandled = onSearchResultsHandled,
                    onEntrySelected = onEntrySelected,
                    onSaveEntry = onSaveEntry,
                    onCopyVisibilityChange = onCopyVisibilityChange,
                    Modifier
                        .padding(
                            horizontal = dimensionResource(R.dimen.horizontal_padding),
                            vertical = dimensionResource(R.dimen.vertical_padding)
                        )
                )
            }
        },
        bottomBar = {
            if (isSinglePane) {
                SearchScreenContents(
                    searchScreenUiState = searchScreenUiState,
                    searchBarState = searchBarState,
                    listState = listState,
                    inputMethodSelectorExpanded = inputMethodSelectorExpanded,
                    isSinglePane = isSinglePane,
                    isListPaneActive = isListPaneActive,
                    onClearText = onClearText,
                    onShowTranscription = onShowTranscription,
                    onShowHandwriting = onShowHandwriting,
                    onInputMethodSelectorToggled = { value ->
                        inputMethodSelectorExpanded = value
                    },
                    onInputMethodChanged = { method ->
                        onInputMethodChanged(method)
                        inputMethodSelectorExpanded = false
                    },
                    onSearchResultsHandled = onSearchResultsHandled,
                    onEntrySelected = onEntrySelected,
                    onSaveEntry = onSaveEntry,
                    onCopyVisibilityChange = onCopyVisibilityChange,
                    Modifier
                        .fillMaxWidth()
                        .padding(
                            horizontal = dimensionResource(R.dimen.horizontal_padding),
                            vertical = dimensionResource(R.dimen.vertical_padding)
                        )
                )
            }
        },
        modifier = modifier
    ) { innerPadding ->
        Column(
            modifier = Modifier.padding(innerPadding),
        ) {
            WelcomeScreen(
                onShowHistory = onShowHistory,
                onShowSaved = onShowSaved,
                onShowSettings = onShowSettings
            )
        }
    }
}

@Composable
private fun WelcomeScreen(
    onShowHistory: () -> Unit,
    onShowSaved: () -> Unit,
    onShowSettings: () -> Unit,
    modifier: Modifier = Modifier,
) {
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
            verticalArrangement = Arrangement.spacedBy(dimensionResource(R.dimen.content_padding)),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            Spacer(Modifier.weight(1f))

            Image(
                painter = painterResource(R.drawable.icon),
                contentDescription = "App icon",
                modifier = Modifier.width(150.dp)
            )

            Text(
                text = "Welcome to Jyut Dictionary",
                textAlign = TextAlign.Center,
                style = MaterialTheme.typography.displaySmall,
            )

            Text(
                text = "A Project by Aaron Tan",
                color = MaterialTheme.colorScheme.secondary,
                textAlign = TextAlign.Center,
                style = MaterialTheme.typography.bodyLarge,
            )

            Spacer(Modifier.weight(1f))
        }

        Box(
            modifier = Modifier
                .wrapContentSize()
                .align(Alignment.BottomCenter)
                .imePadding()
                .padding(bottom = dimensionResource(R.dimen.content_padding))
                .focusProperties {
                    canFocus = false
                }
        ) {
            NavigationToolbar(
                onShowHistory = onShowHistory,
                onShowSaved = onShowSaved,
                onShowSettings = onShowSettings
            )
        }
    }
}

@Composable
private fun NavigationToolbar(
    onShowHistory: () -> Unit,
    onShowSaved: () -> Unit,
    onShowSettings: () -> Unit,
    modifier: Modifier = Modifier
) {
    HorizontalFloatingToolbar(
        expanded = false,
        modifier = modifier,
        colors = FloatingToolbarDefaults.vibrantFloatingToolbarColors(),
    ) {
        IconButton(
            onClick = onShowHistory,
        ) {
            Icon(Icons.Filled.History, contentDescription = "History")
        }
        IconButton(
            onClick = onShowSaved,
        ) {
            Icon(Icons.Filled.Bookmarks, contentDescription = "Saved")
        }
        IconButton(
            onClick = onShowSettings,
        ) {
            Icon(Icons.Filled.Settings, contentDescription = "Settings")
        }
    }
}

@Preview(showBackground = true)
@Composable
fun SearchScreenPreviewSinglePane() {
    CantoneseDictionaryTheme {
        ListScreen(
            searchScreenUiState = SearchScreenUiState(),
            searchBarState = rememberSearchBarState(),
            isSinglePane = true,
            isListPaneActive = true,
            onShowHistory = {},
            onShowSaved = {},
            onShowSettings = {},
            onClearText = {},
            onShowTranscription = {},
            onShowHandwriting = {},
            onInputMethodChanged = {},
            onSearchResultsHandled = {},
            onEntrySelected = {},
            onSaveEntry = { _, _, -> },
            onCopyVisibilityChange = { _, _ -> }
        )
    }
}

@Preview(showBackground = true, widthDp = 700)
@Composable
fun SearchScreenPreviewDoublePane() {
    CantoneseDictionaryTheme {
        ListScreen(
            searchScreenUiState = SearchScreenUiState(),
            searchBarState = rememberSearchBarState(),
            isSinglePane = false,
            isListPaneActive = true,
            onShowHistory = {},
            onShowSaved = {},
            onShowSettings = {},
            onClearText = {},
            onShowTranscription = {},
            onShowHandwriting = {},
            onInputMethodChanged = {},
            onSearchResultsHandled = {},
            onEntrySelected = {},
            onSaveEntry = { _, _ -> },
            onCopyVisibilityChange = { _, _ -> }
        )
    }
}
