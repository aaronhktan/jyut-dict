package com.aaronhktan.cantonesedictionary.ui.components.history

import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.SheetValue
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import com.aaronhktan.cantonesedictionary.data.datastore.Defaults
import com.aaronhktan.cantonesedictionary.logic.database.SearchHistoryItem
import com.aaronhktan.cantonesedictionary.logic.entry.CantoneseOptions
import com.aaronhktan.cantonesedictionary.logic.entry.Entry
import com.aaronhktan.cantonesedictionary.logic.entry.EntryCharactersOptions
import com.aaronhktan.cantonesedictionary.logic.entry.EntryColourPhoneticType
import com.aaronhktan.cantonesedictionary.logic.entry.EntryPhoneticOptions
import com.aaronhktan.cantonesedictionary.logic.entry.MandarinOptions

data class HistoryScreenUiState @OptIn(ExperimentalMaterial3Api::class) constructor(
    val sheetStateValue: SheetValue = SheetValue.Hidden,

    val searchHistory: List<SearchHistoryItem>? = null,
    val viewHistory: List<Entry>? = null,

    val entryCharactersOptions: EntryCharactersOptions = EntryCharactersOptions.PREFER_TRADITIONAL,
    val entryColourPhoneticType: EntryColourPhoneticType = EntryColourPhoneticType.CANTONESE,

    val previewPhoneticOptions: EntryPhoneticOptions = EntryPhoneticOptions.PREFER_CANTONESE,
    val previewCantonesePhoneticOptions: CantoneseOptions = CantoneseOptions.RAW_JYUTPING,
    val previewMandarinPhoneticOptions: MandarinOptions = MandarinOptions.PRETTY_PINYIN,

    val jyutpingToneColours: List<Color> = Defaults.jyutpingToneColours,
    val pinyinToneColours: List<Color> = Defaults.pinyinToneColours,

    val copyMenuVisible: Map<Int, Boolean> = mapOf(),
)