package com.aaronhktan.cantonesedictionary.ui.components.settings

import android.app.Activity
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.util.Log
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.ActivityResultLauncher
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.AnimatedVisibility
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
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ArrowBackIosNew
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.Checkbox
import androidx.compose.material3.ExperimentalMaterial3ExpressiveApi
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.ListItemDefaults
import androidx.compose.material3.LoadingIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.SegmentedListItem
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.dimensionResource
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.core.content.FileProvider
import androidx.navigation.NavController
import com.aaronhktan.cantonesedictionary.MainApplication
import com.aaronhktan.cantonesedictionary.R
import com.aaronhktan.cantonesedictionary.logic.database.DatabaseManager
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Deferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import java.io.File
import kotlin.time.Duration.Companion.milliseconds

private const val LOG_TAG = "AdvancedScreen"

@Composable
fun AdvancedScreen(
    settingsScreenUiState: SettingsScreenUiState,
    navController: NavController,
    onUnsafeFuzzyJyutpingChanged: (Boolean) -> Unit,
    onResetSettings: () -> Unit,
    onStartLogging: () -> Unit,
    onStopLogging: () -> Unit,
    onDatabaseStateChange: (String?) -> Unit,
    modifier: Modifier = Modifier
) {
    val context = LocalContext.current
    val application = context.applicationContext as MainApplication
    val databaseManager: Deferred<DatabaseManager> =
        application.container.databaseManager

    val scope = rememberCoroutineScope()
    var resetSettingsText by remember { mutableStateOf("Reset all settings") }
    var launcherAction by remember { mutableStateOf("") }
    val launcher = rememberLauncherForActivityResult(
        ActivityResultContracts.StartActivityForResult()
    ) { result ->
        if (result.resultCode == Activity.RESULT_OK) {
            val uri = result.data?.data
            when (launcherAction) {
                "Import dictionary database" -> {
                    importDatabase(
                        context = context,
                        scope = scope,
                        databaseManager = databaseManager,
                        from = uri,
                        onDatabaseStateChange = onDatabaseStateChange
                    )
                }

                "Import user database" -> {
                    importUserDatabase(
                        context = context,
                        scope = scope,
                        databaseManager = databaseManager,
                        from = uri,
                        onDatabaseStateChange = onDatabaseStateChange
                    )
                }
            }
        }
    }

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
        modifier = modifier,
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
            }
        }

        item {
            Spacer(
                Modifier.height(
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
                            count = 1,
                        ).shape
                    )
                    .clickable {
                        onUnsafeFuzzyJyutpingChanged(!settingsScreenUiState.unsafeFuzzyJyutping)
                    },
                trailingContent = {
                    Checkbox(
                        checked = settingsScreenUiState.unsafeFuzzyJyutping,
                        onCheckedChange = { value ->
                            onUnsafeFuzzyJyutpingChanged(value)
                        },
                    )
                }
            ) {
                Column(verticalArrangement = Arrangement.spacedBy(dimensionResource(R.dimen.column_spacing))) {
                    Text(
                        text = "Enable unsafe fuzzy Jyutping",
                        style = MaterialTheme.typography.bodyLarge,
                    )
                    Text(
                        text = "Several fuzzy Jyutping substitutions are risky. These include (1) ts -> c, and (2) kwu ->(g|k)w?u. Do not enable this setting unless you are confident that you understand and accept the consequences.",
                        style = MaterialTheme.typography.labelMedium,
                        color = MaterialTheme.colorScheme.secondary
                    )
                }
            }
        }

        item {
            Spacer(
                Modifier.height(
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
                        onResetSettings()
                        resetSettingsText = "Settings reset!"
                    },
            ) {
                Text(resetSettingsText)
            }
        }

        item {
            Spacer(
                Modifier.height(
                    dimensionResource(R.dimen.section_header_padding_vertical)
                )
            )
        }

        val loggingText = if (settingsScreenUiState.loggingStarted) {
            "\uD83E\uDE9A Logging started. Tap again to stop and export logs."
        } else {
            "\uD83E\uDEB5 Start logging"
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
                        if (!settingsScreenUiState.loggingStarted) {
                            onStartLogging()
                        } else {
                            onStopLogging()
                            scope.launch(Dispatchers.IO) {
                                val file = settingsScreenUiState.logFile ?: return@launch
                                val uri = FileProvider.getUriForFile(
                                    context,
                                    "${context.packageName}.fileprovider",
                                    file
                                )
                                val intent = Intent(Intent.ACTION_SEND).apply {
                                    type = "text/plain"
                                    putExtra(Intent.EXTRA_STREAM, uri)
                                    addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                                }
                                context.startActivity(Intent.createChooser(intent, "Share logs"))
                            }
                        }
                    },
            ) {
                Text(loggingText)
            }
        }

        item {
            Spacer(
                Modifier.height(
                    dimensionResource(R.dimen.section_header_padding_vertical)
                )
            )
        }

        val databaseActions = listOf(
            "Export dictionary database",
            "Import dictionary database",
            "Restore from most recent dictionary database backup",
            "Erase all dictionary database backups",
            "Restore dictionary database to default"
        )
        itemsIndexed(databaseActions, key = { _, action -> action }) { index, action ->
            SegmentedListItem(
                shapes = ListItemDefaults.segmentedShapes(
                    index = index,
                    count = databaseActions.size
                ),
                modifier = Modifier
                    .padding(
                        bottom = if (index < databaseActions.lastIndex) ListItemDefaults.SegmentedGap else 0.dp
                    )
                    .clip(
                        ListItemDefaults.segmentedShapes(
                            index = index,
                            count = databaseActions.size
                        ).shape
                    )
                    .clickable {
                        when (action) {
                            "Export dictionary database" -> {
                                exportDictionaryDatabase(context, scope, databaseManager)
                            }

                            "Import dictionary database" -> {
                                launcherAction = "Import dictionary database"
                                pickDatabaseFile(scope, launcher)
                            }

                            "Restore from most recent dictionary database backup" -> {
                                restoreDatabaseFromBackup(
                                    context,
                                    scope,
                                    databaseManager,
                                    onDatabaseStateChange
                                )
                            }

                            "Erase all dictionary database backups" -> {
                                eraseDatabaseBackups(
                                    context,
                                    scope,
                                    databaseManager,
                                    onDatabaseStateChange
                                )
                            }

                            "Restore dictionary database to default" -> {
                                restoreDatabase(
                                    context,
                                    scope,
                                    databaseManager,
                                    onDatabaseStateChange
                                )
                            }
                        }
                    },
            ) {
                Text(action)
            }
        }

        item {
            Spacer(
                Modifier.height(
                    dimensionResource(R.dimen.section_header_padding_vertical)
                )
            )
        }

        val userDatabaseActions = listOf(
            "Export history and saved entries database",
            "Import history and saved entries database",
            "Erase all history and saved entries",
        )
        itemsIndexed(userDatabaseActions, key = { _, action -> action }) { index, action ->
            SegmentedListItem(
                shapes = ListItemDefaults.segmentedShapes(
                    index = index,
                    count = userDatabaseActions.size
                ),
                modifier = Modifier
                    .padding(
                        bottom = if (index < userDatabaseActions.lastIndex) ListItemDefaults.SegmentedGap else 0.dp
                    )
                    .clip(
                        ListItemDefaults.segmentedShapes(
                            index = index,
                            count = userDatabaseActions.size
                        ).shape
                    )
                    .clickable {
                        scope.launch(Dispatchers.IO) {
                            when (action) {
                                "Export history and saved entries database" -> {
                                    exportUserDatabase(context, scope, databaseManager)
                                }

                                "Import history and saved entries database" -> {
                                    launcherAction = "Import user database"
                                    pickDatabaseFile(scope, launcher)
                                }

                                "Erase all history and saved entries" -> {
                                    eraseUserDatabase(
                                        context,
                                        scope,
                                        databaseManager,
                                        onDatabaseStateChange
                                    )
                                }
                            }

                        }
                    },
            ) {
                Text(action)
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

private fun exportDictionaryDatabase(
    context: Context,
    scope: CoroutineScope,
    databaseManager: Deferred<DatabaseManager>,
) {
    scope.launch(Dispatchers.IO) {
        val manager = databaseManager.await()
        manager.checkpointDatabase()
        val file = File(manager.localFilePath)
        val uri = FileProvider.getUriForFile(
            context,
            "${context.packageName}.fileprovider",
            file
        )
        val intent = Intent(Intent.ACTION_SEND).apply {
            type = "application/vnd.sqlite3"
            putExtra(Intent.EXTRA_STREAM, uri)
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        }
        context.startActivity(
            Intent.createChooser(
                intent,
                "Export dictionary database"
            )
        )
    }
}

private fun pickDatabaseFile(
    scope: CoroutineScope,
    launcher: ActivityResultLauncher<Intent>,
) {
    scope.launch(Dispatchers.IO) {
        val intent = Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
            addCategory(Intent.CATEGORY_OPENABLE)
            type = "*/*"
        }
        launcher.launch(intent)
    }
}

private fun importDatabase(
    context: Context,
    scope: CoroutineScope,
    databaseManager: Deferred<DatabaseManager>,
    from: Uri?,
    onDatabaseStateChange: (String?) -> Unit,
) {
    scope.launch(Dispatchers.IO) {
        if (from == null) {
            onDatabaseStateChange("The selected file was null!")
            delay(500.milliseconds)
            onDatabaseStateChange(null)
            return@launch
        }

        val manager = databaseManager.await()
        try {
            onDatabaseStateChange("Backing up current database...")
            try {
                manager.backupDatabase(context)
            } catch (t: Throwable) {
                Log.d(LOG_TAG, "Couldn't back up current database, error: ${t.message}")
                onDatabaseStateChange("Couldn't back up current database!")
                delay(500.milliseconds)
                onDatabaseStateChange(null)
            }
            onDatabaseStateChange("Deleting current database...")
            if (!manager.deleteDatabase(context)) {
                onDatabaseStateChange("Couldn't delete existing database!")
                delay(500.milliseconds)
                onDatabaseStateChange(null)
                return@launch
            }
            onDatabaseStateChange("Importing new database...")
            if (!manager.importDatabase(from = from, context = context)) {
                throw (RuntimeException("Couldn't import new database!"))
            }
            onDatabaseStateChange("Setting up new database...")
            manager.setupDatabase(context)
            onDatabaseStateChange("Complete!")
            delay(500.milliseconds)
            onDatabaseStateChange(null)
        } catch (t: Throwable) {
            onDatabaseStateChange("Error: ${t.localizedMessage}")
            delay(1500.milliseconds)
            onDatabaseStateChange("Restoring from backup...")
            manager.restoreDatabase(context)
            manager.setupDatabase(context)
            onDatabaseStateChange("Complete!")
            delay(500.milliseconds)
            onDatabaseStateChange(null)
        }
    }
}

private fun restoreDatabaseFromBackup(
    context: Context,
    scope: CoroutineScope,
    databaseManager: Deferred<DatabaseManager>,
    onDatabaseStateChange: (String?) -> Unit,
) {
    scope.launch(Dispatchers.IO) {
        val manager = databaseManager.await()
        onDatabaseStateChange("Restoring database...")
        manager.restoreDatabase(context)
        onDatabaseStateChange("Setting up database...")
        manager.setupDatabase(context)
        onDatabaseStateChange("Complete!")
        delay(500.milliseconds)
        onDatabaseStateChange(null)
    }
}

private fun eraseDatabaseBackups(
    context: Context,
    scope: CoroutineScope,
    databaseManager: Deferred<DatabaseManager>,
    onDatabaseStateChange: (String?) -> Unit,
) {
    scope.launch(Dispatchers.IO) {
        val manager = databaseManager.await()
        onDatabaseStateChange("Erasing database backups...")
        manager.deleteBackups(context)
        onDatabaseStateChange("Complete!")
        delay(500.milliseconds)
        onDatabaseStateChange(null)
    }
}

private fun restoreDatabase(
    context: Context,
    scope: CoroutineScope,
    databaseManager: Deferred<DatabaseManager>,
    onDatabaseStateChange: (String?) -> Unit,
) {
    scope.launch(Dispatchers.IO) {
        val manager = databaseManager.await()
        onDatabaseStateChange("Deleting current database...")
        manager.deleteDatabase(context)
        onDatabaseStateChange("Copying fresh database...")
        manager.copyDatabaseFromBundle(context)
        onDatabaseStateChange("Setting up database...")
        manager.setupDatabase(context)
        onDatabaseStateChange("Complete!")
        delay(500.milliseconds)
        onDatabaseStateChange(null)
    }
}

private fun exportUserDatabase(
    context: Context,
    scope: CoroutineScope,
    databaseManager: Deferred<DatabaseManager>
) {
    scope.launch(Dispatchers.IO) {
        val manager = databaseManager.await()
        manager.checkpointUserDatabase()
        val file = File(manager.localUserFilePath)
        val uri = FileProvider.getUriForFile(
            context,
            "${context.packageName}.fileprovider",
            file
        )
        val intent = Intent(Intent.ACTION_SEND).apply {
            type = "application/vnd.sqlite3"
            putExtra(Intent.EXTRA_STREAM, uri)
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        }
        context.startActivity(
            Intent.createChooser(
                intent,
                "Export history and saved entries"
            )
        )
    }
}

private fun importUserDatabase(
    context: Context,
    scope: CoroutineScope,
    databaseManager: Deferred<DatabaseManager>,
    from: Uri?,
    onDatabaseStateChange: (String?) -> Unit,
) {
    scope.launch(Dispatchers.IO) {
        if (from == null) {
            onDatabaseStateChange("The selected file was null!")
            delay(500.milliseconds)
            onDatabaseStateChange(null)
            return@launch
        }

        val manager = databaseManager.await()
        onDatabaseStateChange("Deleting current database...")
        manager.deleteUserDatabase(context)
        onDatabaseStateChange("Importing new database...")
        manager.importUserDatabase(from = from, context = context)
        onDatabaseStateChange("Setting up new database...")
        manager.setupDatabase(context)
        onDatabaseStateChange("Complete!")
        delay(500.milliseconds)
        onDatabaseStateChange(null)
    }
}

private fun eraseUserDatabase(
    context: Context,
    scope: CoroutineScope,
    databaseManager: Deferred<DatabaseManager>,
    onDatabaseStateChange: (String?) -> Unit,
) {
    scope.launch {
        val manager = databaseManager.await()
        onDatabaseStateChange("Resetting history and saved entries database...")
        manager.deleteUserDatabase(context)
        manager.copyUserDatabaseFromBundle(context)
        manager.setupDatabase(context)
        onDatabaseStateChange("Complete!")
        delay(500.milliseconds)
        onDatabaseStateChange(null)
    }
}