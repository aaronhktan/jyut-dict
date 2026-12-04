package com.aaronhktan.cantonesedictionary.ui.components.main

import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.navigation.NavHostController
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import com.aaronhktan.cantonesedictionary.ui.components.entry.EntryDetail
import com.aaronhktan.cantonesedictionary.ui.components.entry.EntryDetailUiState
import com.aaronhktan.cantonesedictionary.ui.components.settings.SettingsScreenUiState
import java.util.Locale

@Composable
fun DetailScreen(
    entryDetailUiState: EntryDetailUiState,
    detailNavController: NavHostController,
    onBack: () -> Unit,
    isSinglePane: Boolean,
    onCopyVisibilityChange: (Boolean) -> Unit,
    onEntrySaved: (Boolean) -> Unit,
    onSpeak: (String, String, Locale) -> Unit,
    onSpeakErrorDismissed: () -> Unit,
    modifier: Modifier = Modifier
) {
    NavHost(
        navController = detailNavController,
        startDestination = "detail"
    ) {
        composable("detail") {
            EntryDetail(
                entryDetailUiState = entryDetailUiState,
                showBackButton = isSinglePane,
                onBack = onBack,
                onCopyVisibilityChange = onCopyVisibilityChange,
                onEntrySaved = onEntrySaved,
                onSpeak = onSpeak,
                onSpeakErrorDismissed = onSpeakErrorDismissed,
                modifier = modifier,
            )
        }
    }
}