package com.aaronhktan.cantonesedictionary.ui.components.settings

import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.SheetValue
import androidx.compose.ui.graphics.Color
import com.aaronhktan.cantonesedictionary.data.datastore.Defaults
import com.aaronhktan.cantonesedictionary.logic.database.SQLDatabaseUtils
import com.aaronhktan.cantonesedictionary.logic.entry.CantoneseOptions
import com.aaronhktan.cantonesedictionary.logic.entry.EntryCharactersOptions
import com.aaronhktan.cantonesedictionary.logic.entry.EntryColourPhoneticType
import com.aaronhktan.cantonesedictionary.logic.entry.EntryPhoneticOptions
import com.aaronhktan.cantonesedictionary.logic.entry.MandarinOptions
import com.aaronhktan.cantonesedictionary.logic.source.SourceMetadata
import java.io.File
import java.util.EnumSet

data class SettingsScreenUiState @OptIn(ExperimentalMaterial3Api::class) constructor(
    val sheetStateValue: SheetValue = SheetValue.Hidden,

    val colourPickerVisible: Boolean = false,
    val colourPickerInitialColour: Color = Color.White,
    val colourPickerType: EntryColourPhoneticType = EntryColourPhoneticType.CANTONESE,

    val entryCharactersOptions: EntryCharactersOptions = EntryCharactersOptions.PREFER_TRADITIONAL,
    val entryColourPhoneticType: EntryColourPhoneticType = EntryColourPhoneticType.CANTONESE,

    val previewPhoneticOptions: EntryPhoneticOptions = EntryPhoneticOptions.PREFER_CANTONESE,
    val previewCantonesePhoneticOptions: CantoneseOptions = CantoneseOptions.RAW_JYUTPING,
    val previewMandarinPhoneticOptions: MandarinOptions = MandarinOptions.PRETTY_PINYIN,

    val entryCantonesePhoneticOptions: EnumSet<CantoneseOptions> = EnumSet.of(CantoneseOptions.RAW_JYUTPING),
    val entryMandarinPhoneticOptions: EnumSet<MandarinOptions> = EnumSet.of(MandarinOptions.PRETTY_PINYIN),

    val unsafeFuzzyJyutping: Boolean = false,

    val jyutpingToneColours: List<Color> = Defaults.jyutpingToneColours,
    val pinyinToneColours: List<Color> = Defaults.pinyinToneColours,

    val checkForUpdates: Boolean = false,

    val loggingStarted: Boolean = false,
    val logFile: File? = null,

    val sources: List<SourceMetadata>? = null,
    val currentSource: SourceMetadata? = null,
    val databaseState: String? = null,
    val databaseError: String? = null,
    val conflicting: List<SQLDatabaseUtils.ConflictingSource>? = null,

    val currentLicence: String? = null,
)