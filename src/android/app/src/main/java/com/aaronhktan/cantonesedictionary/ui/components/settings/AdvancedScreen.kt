package com.aaronhktan.cantonesedictionary.ui.components.settings

import android.R.attr.type
import android.content.Intent
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ArrowBackIosNew
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.ListItemDefaults
import androidx.compose.material3.SegmentedListItem
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.dimensionResource
import androidx.core.content.FileProvider
import androidx.navigation.NavController
import com.aaronhktan.cantonesedictionary.MainApplication
import com.aaronhktan.cantonesedictionary.R
import com.aaronhktan.cantonesedictionary.logic.database.DatabaseManager
import kotlinx.coroutines.Deferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import java.io.File

@Composable
fun AdvancedScreen(
    settingsScreenUiState: SettingsScreenUiState,
    navController: NavController,
    onResetSettings: () -> Unit,
    onStartLogging: () -> Unit,
    onStopLogging: () -> Unit,
    modifier: Modifier = Modifier
) {
    val context = LocalContext.current
    val application = context.applicationContext as MainApplication
    val databaseManager: Deferred<DatabaseManager> =
        application.container.databaseManager

    val scope = rememberCoroutineScope()
    var resetSettingsText by remember { mutableStateOf("Reset all settings") }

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
                    resetSettingsText = "Settings reset!"
                },
        ) {
            Text(resetSettingsText)
        }

        val loggingText = if (settingsScreenUiState.loggingStarted) {
            "\uD83E\uDE9A Logging started. Tap again to stop and export logs."
        } else {
            "\uD83E\uDEB5 Start logging"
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
                    if (!settingsScreenUiState.loggingStarted) {
                        onStartLogging()
                    } else {
                        onStopLogging()
                        scope.launch(Dispatchers.IO) {
                            val file = settingsScreenUiState.logFile ?: return@launch
                            val uri = FileProvider.getUriForFile(context, "${context.packageName}.fileprovider", file)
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
                    scope.launch(Dispatchers.IO) {
                        val file = File(databaseManager.await().localFilePath)
                        val uri = FileProvider.getUriForFile(context, "${context.packageName}.fileprovider", file)
                        val intent = Intent(Intent.ACTION_SEND).apply {
                            type = "application/vnd.sqlite3"
                            putExtra(Intent.EXTRA_STREAM, uri)
                            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                        }
                        context.startActivity(Intent.createChooser(intent, "Export dictionary database"))
                    }
                },
        ) {
            Text("Export dictionary database")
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
                    scope.launch(Dispatchers.IO) {
                        val file = File(databaseManager.await().localUserFilePath)
                        val uri = FileProvider.getUriForFile(context, "${context.packageName}.fileprovider", file)
                        val intent = Intent(Intent.ACTION_SEND).apply {
                            type = "application/vnd.sqlite3"
                            putExtra(Intent.EXTRA_STREAM, uri)
                            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                        }
                        context.startActivity(Intent.createChooser(intent, "Export history and saved entries"))
                    }
                },
        ) {
            Text("Export history and saved entries")
        }
    }
}