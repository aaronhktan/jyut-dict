package com.aaronhktan.cantonesedictionary.ui.components.settings

import android.app.Activity
import android.content.Intent
import android.net.Uri
import android.util.Log
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.foundation.Image
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.AddCircleOutline
import androidx.compose.material.icons.filled.ArrowBackIosNew
import androidx.compose.material.icons.filled.ChevronRight
import androidx.compose.material.icons.filled.DeleteForever
import androidx.compose.material.icons.filled.ErrorOutline
import androidx.compose.material.icons.filled.Language
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.AlertDialogDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.ExperimentalMaterial3ExpressiveApi
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.ListItemDefaults
import androidx.compose.material3.LoadingIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.SegmentedListItem
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.res.dimensionResource
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.navigation.NavController
import com.aaronhktan.cantonesedictionary.R
import com.aaronhktan.cantonesedictionary.logic.database.SQLDatabaseUtils.SQLError
import com.aaronhktan.cantonesedictionary.logic.database.SQLDatabaseUtils.State.ADD_SOURCE_FAILED
import com.aaronhktan.cantonesedictionary.logic.source.SourceMetadata
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import java.util.Objects
import kotlin.time.Duration.Companion.milliseconds

private const val LOG_TAG = "SourceManagementScreen"

@Composable
fun SourceManagementScreen(
    settingsScreenUiState: SettingsScreenUiState,
    navController: NavController,
    onSourceSelected: (SourceMetadata) -> Unit,
    onAddSource: (Uri, Boolean) -> Unit,
    onDismissDatabaseStateError: () -> Unit,
    onDismissConflictError: () -> Unit,
    modifier: Modifier = Modifier
) {
    val scope = rememberCoroutineScope()
    var uri: Uri? by rememberSaveable { mutableStateOf(null) }
    val launcher = rememberLauncherForActivityResult(
        ActivityResultContracts.StartActivityForResult()
    ) { result ->
        if (result.resultCode == Activity.RESULT_OK) {
            uri = result.data?.data
            scope.launch(Dispatchers.IO) {
                onAddSource(uri!!, false)
            }
        }
    }

    AnimatedVisibility(
        settingsScreenUiState.databaseState != null
                && settingsScreenUiState.databaseError == null
    ) {
        if (settingsScreenUiState.databaseState != null) {
            Box(modifier = Modifier.padding(horizontal = dimensionResource(R.dimen.content_padding))) {
                DatabaseStateDialog(
                    settingsScreenUiState.databaseState
                )
            }
        }
    }

    AnimatedVisibility(
        settingsScreenUiState.databaseState != null
                && settingsScreenUiState.databaseError != null
                && settingsScreenUiState.databaseError != SQLError.DATABASE_SOURCE_CONFLICT.descriptionString()
    ) {
        if (settingsScreenUiState.databaseState != null) {
            Box(modifier = Modifier.padding(horizontal = dimensionResource(R.dimen.content_padding))) {
                AddRemoveFailureDialog(
                    settingsScreenUiState,
                    onDismissRequest = onDismissDatabaseStateError
                )
            }
        }
    }

    AnimatedVisibility(
        settingsScreenUiState.databaseState != null
                && settingsScreenUiState.databaseState == ADD_SOURCE_FAILED.descriptionString()
                && settingsScreenUiState.databaseError != null
                && settingsScreenUiState.databaseError == SQLError.DATABASE_SOURCE_CONFLICT.descriptionString()
    ) {
        if (settingsScreenUiState.databaseError != null) {
            Box(modifier = Modifier.padding(horizontal = dimensionResource(R.dimen.content_padding))) {
                DatabaseOverwriteDialog(
                    settingsScreenUiState = settingsScreenUiState,
                    uri = uri!!,
                    onAddSource = onAddSource,
                    onDismissRequest = onDismissConflictError,
                )
            }
        }
    }

    LazyColumn(
        contentPadding = PaddingValues(dimensionResource(R.dimen.content_padding)),
    ) {
        item {
            Row(modifier = Modifier.fillMaxWidth()) {
                IconButton(onClick = {
                    navController.popBackStack()
                }) {
                    Icon(
                        imageVector = Icons.Filled.ArrowBackIosNew,
                        contentDescription = "Return to all settings",
                    )
                }
                Spacer(Modifier.weight(1f))
                IconButton(onClick = {
                    scope.launch(Dispatchers.IO) {
                        val intent = Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
                            addCategory(Intent.CATEGORY_OPENABLE)
                            type = "*/*"
                        }
                        launcher.launch(intent)
                    }
                }) {
                    Icon(
                        imageVector = Icons.Filled.AddCircleOutline,
                        contentDescription = "Return to all settings",
                    )
                }
            }
        }

        item {
            Spacer(
                modifier.height(
                    dimensionResource(R.dimen.section_header_padding_vertical)
                )
            )
        }

        if (settingsScreenUiState.sources != null) {
            itemsIndexed(
                settingsScreenUiState.sources,
                key = { _, source -> Objects.hash(source) }) { index, source ->
                SegmentedListItem(
                    shapes = ListItemDefaults.segmentedShapes(
                        index = index,
                        count = settingsScreenUiState.sources.size
                    ),
                    modifier = Modifier
                        .padding(
                            bottom = if (index < settingsScreenUiState.sources.lastIndex) ListItemDefaults.SegmentedGap else 0.dp
                        )
                        .clip(
                            ListItemDefaults.segmentedShapes(
                                index = index,
                                count = settingsScreenUiState.sources.size
                            ).shape
                        )
                        .clickable {
                            onSourceSelected(source)
                        },
                    trailingContent = {
                        Icon(
                            imageVector = Icons.Filled.ChevronRight,
                            contentDescription = "View details for source",
                            tint = MaterialTheme.colorScheme.onSurfaceVariant
                        )
                    }
                ) {
                    Text(source.name)
                }
            }
        }
    }
}

@Composable
fun SourceDetailScreen(
    settingsScreenUiState: SettingsScreenUiState,
    navController: NavController,
    onRemoveSource: suspend (String, Boolean) -> Boolean,
    onSourceRemoved: () -> Unit,
    onDatabaseStateChange: (String?) -> Unit,
    onDatabaseErrorChange: (String?) -> Unit,
    modifier: Modifier = Modifier
) {
    val scope = rememberCoroutineScope()

    AnimatedVisibility(
        settingsScreenUiState.databaseState != null
    ) {
        if (settingsScreenUiState.databaseState != null) {
            Box(modifier = Modifier.padding(horizontal = dimensionResource(R.dimen.content_padding))) {
                DatabaseStateDialog(
                    settingsScreenUiState.databaseState
                )
            }
        }
    }

    LazyColumn(
        contentPadding = PaddingValues(dimensionResource(R.dimen.content_padding)),
    ) {
        item {
            Row(modifier = Modifier.fillMaxWidth()) {
                IconButton(onClick = {
                    navController.popBackStack()
                }) {
                    Icon(
                        imageVector = Icons.Filled.ArrowBackIosNew,
                        contentDescription = "Return to list of sources",
                    )
                }

                Spacer(Modifier.weight(1f))

                IconButton(onClick = {
                    scope.launch {
                        if (settingsScreenUiState.currentSource != null) {
                            Log.d(
                                LOG_TAG,
                                "Removing source ${settingsScreenUiState.currentSource.name}"
                            )
                            val succeeded =
                                onRemoveSource(settingsScreenUiState.currentSource.name, false)
                            delay(1500.milliseconds)
                            onDatabaseStateChange(null)
                            onDatabaseErrorChange(null)
                            if (succeeded) {
                                onSourceRemoved()
                                navController.popBackStack()
                            }
                        }
                    }
                }) {
                    Icon(
                        imageVector = Icons.Filled.DeleteForever,
                        contentDescription = "Remove source",
                    )
                }
            }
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
                    count = 3,
                ),
                modifier = Modifier
                    .padding(
                        bottom = ListItemDefaults.SegmentedGap
                    )
                    .clip(
                        ListItemDefaults.segmentedShapes(
                            index = 0,
                            count = 3,
                        ).shape
                    )
            ) {
                Column(verticalArrangement = Arrangement.spacedBy(dimensionResource(R.dimen.column_spacing))) {
                    Text(
                        text = "About",
                        color = MaterialTheme.colorScheme.secondary,
                        style = MaterialTheme.typography.titleLarge
                    )
                    settingsScreenUiState.currentSource?.description?.let { Text(it) }
                }
            }
        }

        item {
            SegmentedListItem(
                shapes = ListItemDefaults.segmentedShapes(
                    index = 1,
                    count = 3,
                ),
                modifier = Modifier
                    .padding(
                        bottom = ListItemDefaults.SegmentedGap
                    )
                    .clip(
                        ListItemDefaults.segmentedShapes(
                            index = 1,
                            count = 3,
                        ).shape
                    )
            ) {
                Column(verticalArrangement = Arrangement.spacedBy(dimensionResource(R.dimen.column_spacing))) {
                    Text(
                        text = "Licence",
                        color = MaterialTheme.colorScheme.secondary,
                        style = MaterialTheme.typography.titleLarge
                    )
                    settingsScreenUiState.currentSource?.let { Text(it.legal) }
                }
            }
        }

        item {
            SegmentedListItem(
                shapes = ListItemDefaults.segmentedShapes(
                    index = 2,
                    count = 3,
                ),
                modifier = Modifier
                    .clip(
                        ListItemDefaults.segmentedShapes(
                            index = 2,
                            count = 3,
                        ).shape
                    )
            ) {
                Column(verticalArrangement = Arrangement.spacedBy(dimensionResource(R.dimen.column_spacing))) {
                    Text(
                        text = "Version",
                        color = MaterialTheme.colorScheme.secondary,
                        style = MaterialTheme.typography.titleLarge
                    )
                    settingsScreenUiState.currentSource?.let { Text(it.version) }
                }
            }
        }

        item {
            Spacer(
                modifier.height(
                    dimensionResource(R.dimen.section_header_padding_vertical)
                )
            )
        }

        item {
            val uriHandler = LocalUriHandler.current
            FilledTonalButton(
                onClick = {
                    uriHandler.openUri(settingsScreenUiState.currentSource?.link ?: "")
                }
            ) {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(dimensionResource(R.dimen.wide_button_padding)),
                    horizontalArrangement = Arrangement.Center
                ) {
                    Icon(
                        imageVector = Icons.Filled.Language,
                        contentDescription = "Globe icon",
                        tint = MaterialTheme.colorScheme.onSecondaryContainer
                    )
                    Spacer(Modifier.size(dimensionResource(R.dimen.row_spacing)))
                    Text(
                        text = "Visit website",
                        color = MaterialTheme.colorScheme.onSecondaryContainer
                    )
                }
            }
        }
    }
}

@OptIn(ExperimentalMaterial3ExpressiveApi::class)
@Composable
private fun DatabaseStateDialog(state: String, modifier: Modifier = Modifier) {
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
                    Text(state)
                }
            }
        }
    }
}

@Composable
private fun AddRemoveFailureDialog(
    settingsScreenUiState: SettingsScreenUiState,
    onDismissRequest: () -> Unit,
    modifier: Modifier = Modifier
) {
    AlertDialog(
        onDismissRequest = onDismissRequest,
        confirmButton = {
            TextButton(onClick = onDismissRequest) { Text("OK") }
        },
        modifier = modifier,
        icon = {
            Icon(
                Icons.Filled.ErrorOutline,
                contentDescription = null,
                modifier = Modifier.size(AlertDialogDefaults.IconSize),
            )
        },
        title = { settingsScreenUiState.databaseState?.let { Text(text = it) } },
        text = { settingsScreenUiState.databaseError?.let { Text(text = it) } },
    )
}

@Composable
private fun DatabaseOverwriteDialog(
    settingsScreenUiState: SettingsScreenUiState,
    uri: Uri,
    onAddSource: (Uri, Boolean) -> Unit,
    onDismissRequest: () -> Unit,
    modifier: Modifier = Modifier
) {
    AlertDialog(
        onDismissRequest = onDismissRequest,
        confirmButton = {
            TextButton(onClick = {
                onDismissRequest()
                onAddSource(uri, true)
            }
            ) {
                Text("Overwrite")
            }
        },
        modifier = modifier,
        dismissButton = {
            TextButton(onClick = onDismissRequest) { Text("Cancel") }
        },
        icon = {
            Icon(
                Icons.Filled.ErrorOutline,
                contentDescription = null,
                modifier = Modifier.size(AlertDialogDefaults.IconSize),
            )
        },
        title = { Text(text = "Failed to add source!") },
        text = {
            Text(
                text = "At least one source you tried to add (${
                    settingsScreenUiState.conflicting?.joinToString(
                        separator = ","
                    ) { it.name }
                }) conflicts with existing sources already in your database."
            )
        },
    )
}
