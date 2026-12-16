package com.aaronhktan.cantonesedictionary.ui.components.transcription

import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.SheetValue
import java.util.Locale

data class TranscriptionScreenUiState @OptIn(ExperimentalMaterial3Api::class) constructor(
    val sheetStateValue: SheetValue = SheetValue.Hidden,

    val isTranscribing: Boolean = false,
    val speechRecognizerError: Int? = null,
    val speechLocale: Locale = Locale.forLanguageTag("yue-HK"),
    val micDB: Float = 0.0f,
    val transcript: String = "",
)