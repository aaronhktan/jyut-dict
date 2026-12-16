package com.aaronhktan.cantonesedictionary.data.datastore

import android.content.Context
import androidx.compose.ui.graphics.Color
import androidx.datastore.core.CorruptionException
import androidx.datastore.core.DataStore
import androidx.datastore.core.Serializer
import androidx.datastore.dataStore
import com.aaronhktan.cantonesedictionary.logic.entry.CantoneseOptions
import com.aaronhktan.cantonesedictionary.logic.entry.Entry
import com.aaronhktan.cantonesedictionary.logic.entry.EntryCharactersOptions
import com.aaronhktan.cantonesedictionary.logic.entry.EntryColourPhoneticType
import com.aaronhktan.cantonesedictionary.logic.entry.EntryPhoneticOptions
import com.aaronhktan.cantonesedictionary.logic.entry.MandarinOptions
import com.aaronhktan.cantonesedictionary.ui.components.utils.CantoneseOptionsEnumSetSerializer
import com.aaronhktan.cantonesedictionary.ui.components.utils.ColorListSerializer
import com.aaronhktan.cantonesedictionary.ui.components.utils.ColorSerializer
import com.aaronhktan.cantonesedictionary.ui.components.utils.MandarinOptionsEnumSetSerializer
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.withContext
import kotlinx.serialization.Serializable
import kotlinx.serialization.SerializationException
import kotlinx.serialization.json.Json
import java.io.InputStream
import java.io.OutputStream
import java.util.EnumSet

val Context.dataStore: DataStore<Settings> by
dataStore(
    fileName = "settings.json",
    serializer = SettingsSerializer,
    scope = CoroutineScope(Dispatchers.IO + SupervisorJob()),
)

object Defaults {
    val jyutpingToneColours: List<Color> = listOf(
        Color(0xff808080),
        Color(0xff00bcd4),
        Color(0xff7cb342),
        Color(0xff657ff1),
        Color(0xffc2185b),
        Color(0xff068900),
        Color(0xff7651d0),
    )
    
    val pinyinToneColours: List<Color> = listOf(
        Color(0xff808080),
        Color(0xfffc433c),
        Color(0xff02ba1f),
        Color(0xff18a6f2),
        Color(0xff9e77ff),
        Color(0xff808080),
    )
}

@Serializable
data class Settings(
    val entryCharactersOptions: EntryCharactersOptions = EntryCharactersOptions.PREFER_TRADITIONAL,
    val entryColourPhoneticType: EntryColourPhoneticType = EntryColourPhoneticType.CANTONESE,

    val previewPhoneticOptions: EntryPhoneticOptions = EntryPhoneticOptions.PREFER_CANTONESE,
    val previewCantonesePhoneticOptions: CantoneseOptions = CantoneseOptions.RAW_JYUTPING,
    val previewMandarinPhoneticOptions: MandarinOptions = MandarinOptions.PRETTY_PINYIN,

    @Serializable(with = CantoneseOptionsEnumSetSerializer::class)
    val entryCantonesePhoneticOptions: EnumSet<CantoneseOptions> = EnumSet.of(CantoneseOptions.RAW_JYUTPING),
    @Serializable(with = MandarinOptionsEnumSetSerializer::class)
    val entryMandarinPhoneticOptions: EnumSet<MandarinOptions> = EnumSet.of(MandarinOptions.PRETTY_PINYIN),

    @Serializable(with = ColorListSerializer::class)
    val jyutpingToneColours: List<Color> = Defaults.jyutpingToneColours,
    @Serializable(with = ColorListSerializer::class)
    val pinyinToneColours: List<Color> = Defaults.pinyinToneColours,

    val unsafeFuzzyJyutping: Boolean = false,

    val checkForUpdates: Boolean = false,
)

object SettingsSerializer : Serializer<Settings> {
    override val defaultValue: Settings = Settings()

    override suspend fun readFrom(input: InputStream): Settings =
        try {
            Json.decodeFromString(Settings.serializer(), input.readBytes().decodeToString())
        } catch (serialization: SerializationException) {
            throw CorruptionException("Unable to read Settings", serialization)
        }

    override suspend fun writeTo(t: Settings, output: OutputStream) {
        withContext(Dispatchers.IO) {
            output.write(Json.encodeToString(Settings.serializer(), t).encodeToByteArray())
        }
    }
}
