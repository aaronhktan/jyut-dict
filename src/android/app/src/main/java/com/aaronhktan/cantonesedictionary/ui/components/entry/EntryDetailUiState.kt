package com.aaronhktan.cantonesedictionary.ui.components.entry

import com.aaronhktan.cantonesedictionary.logic.entry.CantoneseOptions
import com.aaronhktan.cantonesedictionary.logic.entry.Entry
import com.aaronhktan.cantonesedictionary.logic.entry.EntryCharactersOptions
import com.aaronhktan.cantonesedictionary.logic.entry.EntryColourPhoneticType
import com.aaronhktan.cantonesedictionary.logic.entry.EntryPhoneticOptions
import com.aaronhktan.cantonesedictionary.logic.entry.MandarinOptions
import com.aaronhktan.cantonesedictionary.logic.example.Example
import java.util.EnumSet

data class EntryDetailUiState(
    val currentEntry: Entry? = null,
    val allExamples: List<Example>? = null,
    val examplesBySource: Map<String, List<Example>>? = null,

    val entryCharactersOptions: EntryCharactersOptions = EntryCharactersOptions.PREFER_TRADITIONAL,
    val entryColourPhoneticType: EntryColourPhoneticType = EntryColourPhoneticType.CANTONESE,

    val entryCantonesePhoneticOptions: EnumSet<CantoneseOptions> = EnumSet.of(CantoneseOptions.RAW_JYUTPING),
    val entryMandarinPhoneticOptions: EnumSet<MandarinOptions> = EnumSet.of(MandarinOptions.PRETTY_PINYIN),
)