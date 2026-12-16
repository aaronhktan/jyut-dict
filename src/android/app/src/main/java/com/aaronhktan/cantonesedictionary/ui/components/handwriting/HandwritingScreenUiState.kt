package com.aaronhktan.cantonesedictionary.ui.components.handwriting

import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.SheetValue
import androidx.compose.ui.geometry.Offset

data class HandwritingScreenUiState @OptIn(ExperimentalMaterial3Api::class) constructor(
    val sheetStateValue: SheetValue = SheetValue.Hidden,

    val strokes: List<List<Offset>>? = null,

    val validatingModel: Boolean = false,
    val downloadingModel: Boolean = false,
    val handwritingError: String? = null,

    val candidates: List<String>? = null,
    val searchText: String = "",
)