package com.aaronhktan.cantonesedictionary.ui.components.settings

import androidx.compose.foundation.clickable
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
import androidx.compose.material.icons.filled.ChevronRight
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.ListItemDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.SegmentedListItem
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.dimensionResource
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.unit.dp
import androidx.navigation.NavController
import com.aaronhktan.cantonesedictionary.R
import kotlin.collections.lastIndex

@Composable
fun LegalScreen(
    navController: NavController,
    onNavToLicence: (String) -> Unit,
    modifier: Modifier = Modifier
) {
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

        val licences: Map<String, String> = mapOf(
            "Google ML Kit Licence" to "MLKitLicence.txt",
            "Jyut Dictionary Licence" to "JyutDictionaryLicence.txt",
            "Jyut Dictionary Privacy Policy" to "PrivacyPolicy.txt",
            "PCRE2 Licence" to "PCRE2Licence.txt",
            "SQLite Amalgamation Licence" to "SQLite3AmalgamationLicence.txt",
            "sqlite3-pcre2 Licence" to "sqlite3-pcre2Licence.txt",
        )
        itemsIndexed(licences.entries.toList()) { index, (item, filepath) ->
            SegmentedListItem(
                shapes = ListItemDefaults.segmentedShapes(index = index, count = licences.size),
                modifier = Modifier
                    .padding(
                        bottom = if (index < licences.entries.toList().lastIndex) ListItemDefaults.SegmentedGap else 0.dp
                    )
                    .clip(
                        ListItemDefaults.segmentedShapes(
                            index = index,
                            count = licences.size
                        ).shape
                    )
                    .clickable {
                        onNavToLicence(filepath)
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
fun LegalDetail(
    settingsScreenUiState: SettingsScreenUiState,
    navController: NavController,
    modifier: Modifier = Modifier,
) {
    val context = LocalContext.current

    val text = if (settingsScreenUiState.currentLicence != null) {
        remember {
            context.assets.open(settingsScreenUiState.currentLicence)
                .bufferedReader()
                .use { it.readText() }
        }
    } else {
        ""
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
            Text(
                text = text,
                style = MaterialTheme.typography.bodySmall.copy(
                    fontFamily = FontFamily.Monospace
                ),
            )
        }
    }
}
