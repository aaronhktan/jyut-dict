package com.aaronhktan.cantonesedictionary.ui.components.entry

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Bookmark
import androidx.compose.material.icons.filled.BookmarkRemove
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.SwipeToDismissBox
import androidx.compose.material3.SwipeToDismissBoxValue
import androidx.compose.material3.Text
import androidx.compose.material3.rememberSwipeToDismissBoxState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.dimensionResource
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.tooling.preview.Preview
import com.aaronhktan.cantonesedictionary.MainApplication
import com.aaronhktan.cantonesedictionary.R
import com.aaronhktan.cantonesedictionary.logic.database.DatabaseManager
import com.aaronhktan.cantonesedictionary.logic.database.SQLUserData
import com.aaronhktan.cantonesedictionary.logic.entry.Definition
import com.aaronhktan.cantonesedictionary.logic.entry.DefinitionsSet
import com.aaronhktan.cantonesedictionary.logic.entry.Entry
import com.aaronhktan.cantonesedictionary.ui.components.SearchScreenUiState
import com.aaronhktan.cantonesedictionary.ui.theme.CantoneseDictionaryTheme
import kotlinx.coroutines.Deferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlin.time.Duration.Companion.milliseconds

@Composable
fun EntryRow(
    entry: Entry,
    searchScreenUiState: SearchScreenUiState,
    onSaveEntry: (Entry, Boolean) -> Unit,
    modifier: Modifier = Modifier
) {
    val context = LocalContext.current
    val application = context.applicationContext as MainApplication
    val databaseManager: Deferred<DatabaseManager> =
        application.container.databaseManager

    val scope = rememberCoroutineScope()
    val dismissState = rememberSwipeToDismissBoxState()
    var entrySaved by remember { mutableStateOf(false) }
    var containerWidth by remember { mutableIntStateOf(0) }

    LaunchedEffect(Unit) {
        scope.launch(Dispatchers.IO) {
            val userData = SQLUserData(databaseManager.await())
            entrySaved = userData.fetchSavedByUnique(
                traditional = entry.traditional,
                simplified = entry.simplified,
                jyutping = entry.jyutping,
                pinyin = entry.pinyin
            )
        }
    }

    SwipeToDismissBox(
        state = dismissState,
        backgroundContent = {
            val direction = dismissState.dismissDirection
            val color =
                if (direction == SwipeToDismissBoxValue.StartToEnd) {
                    if (entrySaved) {
                        MaterialTheme.colorScheme.errorContainer
                    } else {
                        MaterialTheme.colorScheme.secondaryContainer
                    }
                } else {
                    Color.Transparent
                }
            val icon =
                if (direction == SwipeToDismissBoxValue.StartToEnd) {
                    if (entrySaved) {
                        Icons.Filled.BookmarkRemove
                    } else {
                        Icons.Filled.Bookmark
                    }
                } else {
                    null
                }
            Row(
                modifier = Modifier
                    .fillMaxSize()
                    .onSizeChanged {
                        containerWidth = it.width
                    }
                    .background(color)
                    .padding(horizontal = dimensionResource(R.dimen.content_padding)),
                horizontalArrangement = if (
                    direction == SwipeToDismissBoxValue.StartToEnd
                ) Arrangement.Start else Arrangement.End,
                verticalAlignment = Alignment.CenterVertically
            ) {
                if (icon != null && (dismissState.requireOffset() / containerWidth) > 0.15f
                ) {
                    Icon(
                        imageVector = icon,
                        contentDescription = if (entrySaved) "Unsave entry" else "Save entry",
                        tint = if (entrySaved) MaterialTheme.colorScheme.onErrorContainer else MaterialTheme.colorScheme.onSecondaryContainer
                    )
                }
            }
        },
        enableDismissFromStartToEnd = true,
        enableDismissFromEndToStart = false,
        modifier = modifier,
        onDismiss = {
            scope.launch(Dispatchers.IO) {
                dismissState.reset()
                onSaveEntry(entry, !entrySaved)
                delay(50.milliseconds)
                val userData = SQLUserData(databaseManager.await())
                entrySaved = userData.fetchSavedByUnique(
                    traditional = entry.traditional,
                    simplified = entry.simplified,
                    jyutping = entry.jyutping,
                    pinyin = entry.pinyin
                )
            }
        }
    ) {
        Column(
            modifier = modifier
                .padding(
                    horizontal = dimensionResource(R.dimen.content_padding),
                    vertical = dimensionResource(R.dimen.content_padding)
                )
        ) {
            Text(
                text = entry.getCharacters(
                    options = searchScreenUiState.entryCharactersOptions,
                    useColours = true,
                    colourPhoneticType = searchScreenUiState.entryColourPhoneticType,
                    jyutpingToneColours = searchScreenUiState.jyutpingToneColours,
                    pinyinToneColours = searchScreenUiState.pinyinToneColours,
                ),
                style = MaterialTheme.typography.headlineSmall,
                overflow = TextOverflow.Ellipsis,
                maxLines = 1,
            )
            Text(
                text = entry.getPhonetic(
                    options = searchScreenUiState.previewPhoneticOptions,
                    cantoneseOptions = searchScreenUiState.previewCantonesePhoneticOptions,
                    mandarinOptions = searchScreenUiState.previewMandarinPhoneticOptions,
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
fun EntryRowPreview() {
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

    CantoneseDictionaryTheme {
        EntryRow(entry, SearchScreenUiState(), { _, _ -> })
    }
}