package com.aaronhktan.cantonesedictionary.ui.components.example

import androidx.compose.ui.graphics.Color
import com.aaronhktan.cantonesedictionary.data.datastore.Defaults
import com.aaronhktan.cantonesedictionary.logic.entry.CantoneseOptions
import com.aaronhktan.cantonesedictionary.logic.entry.Entry
import com.aaronhktan.cantonesedictionary.logic.entry.EntryCharactersOptions
import com.aaronhktan.cantonesedictionary.logic.entry.EntryColourPhoneticType
import com.aaronhktan.cantonesedictionary.logic.entry.EntryPhoneticOptions
import com.aaronhktan.cantonesedictionary.logic.entry.MandarinOptions
import com.aaronhktan.cantonesedictionary.logic.example.Example
import java.util.EnumSet

data class ExampleScreenUiState(
    val currentExample: Example? = null,
    val examples: List<Example>? = null,

    val entryCharactersOptions: EntryCharactersOptions = EntryCharactersOptions.PREFER_TRADITIONAL,
    val entryColourPhoneticType: EntryColourPhoneticType = EntryColourPhoneticType.CANTONESE,

    val previewPhoneticOptions: EntryPhoneticOptions = EntryPhoneticOptions.PREFER_CANTONESE,
    val previewCantonesePhoneticOptions: CantoneseOptions = CantoneseOptions.RAW_JYUTPING,
    val previewMandarinPhoneticOptions: MandarinOptions = MandarinOptions.PRETTY_PINYIN,

    val entryCantonesePhoneticOptions: EnumSet<CantoneseOptions> = EnumSet.of(CantoneseOptions.RAW_JYUTPING),
    val entryMandarinPhoneticOptions: EnumSet<MandarinOptions> = EnumSet.of(MandarinOptions.PRETTY_PINYIN),

    val ttsError: Int? = null,
    val ttsFailure: String? = null,
)