package com.aaronhktan.cantonesedictionary.ui.components

import androidx.compose.foundation.text.input.TextFieldState
import com.aaronhktan.cantonesedictionary.logic.entry.CantoneseOptions
import com.aaronhktan.cantonesedictionary.logic.entry.Entry
import com.aaronhktan.cantonesedictionary.logic.entry.EntryCharactersOptions
import com.aaronhktan.cantonesedictionary.logic.entry.EntryColourPhoneticType
import com.aaronhktan.cantonesedictionary.logic.entry.EntryPhoneticOptions
import com.aaronhktan.cantonesedictionary.logic.entry.MandarinOptions
import com.aaronhktan.cantonesedictionary.logic.utils.InputMethod

data class SearchScreenUiState(
    // See https://developer.android.com/develop/ui/compose/text/migrate-state-based#state-based
    val textFieldState: TextFieldState = TextFieldState(),
    val shouldReexpand: Boolean = false,

    val selectedInputMethod: InputMethod = InputMethod.AUTO_DETECT,
    val detectedInputMethod: InputMethod? = null,

    val searchResults: List<Entry>? = null,

    val previewPhoneticOptions: EntryPhoneticOptions = EntryPhoneticOptions.PREFER_CANTONESE,
    val previewCantonesePhoneticOptions: CantoneseOptions = CantoneseOptions.RAW_JYUTPING,
    val previewMandarinPhoneticOptions: MandarinOptions = MandarinOptions.PRETTY_PINYIN,

    val entryCharactersOptions: EntryCharactersOptions = EntryCharactersOptions.PREFER_TRADITIONAL,
    val entryColourPhoneticType: EntryColourPhoneticType = EntryColourPhoneticType.CANTONESE,

    val unsafeFuzzyJyutping: Boolean = false,
)