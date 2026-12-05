package com.aaronhktan.cantonesedictionary.data.repository

import android.content.Context
import android.speech.tts.TextToSpeech
import android.util.Log
import androidx.compose.ui.graphics.Color
import androidx.datastore.core.CorruptionException
import com.aaronhktan.cantonesedictionary.data.datastore.Settings
import com.aaronhktan.cantonesedictionary.data.datastore.dataStore
import com.aaronhktan.cantonesedictionary.logic.entry.CantoneseOptions
import com.aaronhktan.cantonesedictionary.logic.entry.Entry
import com.aaronhktan.cantonesedictionary.logic.entry.EntryCharactersOptions
import com.aaronhktan.cantonesedictionary.logic.entry.EntryColourPhoneticType
import com.aaronhktan.cantonesedictionary.logic.entry.EntryPhoneticOptions
import com.aaronhktan.cantonesedictionary.logic.entry.MandarinOptions
import com.aaronhktan.cantonesedictionary.logic.example.Example
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.catch
import kotlinx.coroutines.flow.map
import java.util.EnumSet
import java.util.Locale

private const val LOG_TAG = "DictionaryRepository"

class DictionaryRepository(private val _context: Context) {
    private val _selectedEntryID = MutableStateFlow<Int?>(null)
    val selectedEntryId = _selectedEntryID.asStateFlow()

    private val _examples = MutableStateFlow<List<Example>?>(null)
    val examples = _examples.asStateFlow()

    private val _selectedExample = MutableStateFlow<Example?>(null)
    val selectedExample = _selectedExample.asStateFlow()

    private var _ttsReady = MutableStateFlow<Boolean?>(null)
    val ttsReady = _ttsReady.asStateFlow()
    private var _ttsError = MutableStateFlow<Int?>(null)
    val ttsError = _ttsError.asStateFlow()
    private val _tts = TextToSpeech(
        _context,
        { status ->
            _ttsReady.value = status == TextToSpeech.SUCCESS
        },
        "com.google.android.tts"
    )

    fun speak(romanization: String, characters: String, locale: Locale) {
        if (_ttsReady.value != null && _ttsReady.value == true) {
            val languageStatus = _tts.setLanguage(locale)
            if (setOf(TextToSpeech.LANG_MISSING_DATA, TextToSpeech.LANG_NOT_SUPPORTED).contains(
                    languageStatus
                )
            ) {
                Log.e(LOG_TAG, "Couldn't load language for locale $locale")
                _ttsError.value = languageStatus
                return
            }

            Log.i(LOG_TAG, "Speaking $characters in locale $locale")
            _tts.speak(characters, TextToSpeech.QUEUE_FLUSH, null, characters)
        } else {
            _ttsError.value = TextToSpeech.ERROR_SERVICE
        }
    }

    fun selectEntry(entry: Entry?) {
        _selectedEntryID.value = entry?.id
    }

    fun selectEntryId(id: Int) {
        _selectedEntryID.value = id
    }

    fun setExamples(examples: List<Example>?) {
        _examples.value = examples
    }

    fun selectExample(example: Example?) {
        _selectedExample.value = example
    }

    val entryCharactersOptions: Flow<EntryCharactersOptions> = _context.dataStore.data
        .catch { if (it is CorruptionException) emit(Settings()) else throw it }
        .map { settings -> settings.entryCharactersOptions }

    suspend fun setEntryCharactersOptions(value: EntryCharactersOptions) {
        _context.dataStore.updateData { settings ->
            settings.copy(entryCharactersOptions = value)
        }
    }

    val entryColourPhoneticType: Flow<EntryColourPhoneticType> = _context.dataStore.data
        .catch { if (it is CorruptionException) emit(Settings()) else throw it }
        .map { settings -> settings.entryColourPhoneticType }

    suspend fun setEntryColourPhoneticType(value: EntryColourPhoneticType) {
        _context.dataStore.updateData { settings ->
            settings.copy(entryColourPhoneticType = value)
        }
    }

    val previewPhoneticOptions: Flow<EntryPhoneticOptions> = _context.dataStore.data
        .catch { if (it is CorruptionException) emit(Settings()) else throw it }
        .map { settings -> settings.previewPhoneticOptions }

    suspend fun setPreviewPhoneticOptions(value: EntryPhoneticOptions) {
        _context.dataStore.updateData { settings ->
            settings.copy(previewPhoneticOptions = value)
        }
    }

    val previewCantonesePhoneticOptions: Flow<CantoneseOptions> = _context.dataStore.data
        .catch { if (it is CorruptionException) emit(Settings()) else throw it }
        .map { settings -> settings.previewCantonesePhoneticOptions }

    suspend fun setPreviewCantonesePhoneticOptions(value: CantoneseOptions) {
        _context.dataStore.updateData { settings ->
            settings.copy(previewCantonesePhoneticOptions = value)
        }
    }

    val previewMandarinPhoneticOptions: Flow<MandarinOptions> = _context.dataStore.data
        .catch { if (it is CorruptionException) emit(Settings()) else throw it }
        .map { settings -> settings.previewMandarinPhoneticOptions }

    suspend fun setPreviewMandarinPhoneticOptions(value: MandarinOptions) {
        _context.dataStore.updateData { settings ->
            settings.copy(previewMandarinPhoneticOptions = value)
        }
    }

    val entryCantonesePhoneticOptions: Flow<EnumSet<CantoneseOptions>> = _context.dataStore.data
        .catch { if (it is CorruptionException) emit(Settings()) else throw it }
        .map { settings -> settings.entryCantonesePhoneticOptions }

    suspend fun setEntryCantonesePhoneticOptions(value: EnumSet<CantoneseOptions>) {
        _context.dataStore.updateData { settings ->
            settings.copy(entryCantonesePhoneticOptions = value)
        }
    }

    val entryMandarinPhoneticOptions: Flow<EnumSet<MandarinOptions>> = _context.dataStore.data
        .catch { if (it is CorruptionException) emit(Settings()) else throw it }
        .map { settings -> settings.entryMandarinPhoneticOptions }

    suspend fun setEntryMandarinPhoneticOptions(value: EnumSet<MandarinOptions>) {
        _context.dataStore.updateData { settings ->
            settings.copy(entryMandarinPhoneticOptions = value)
        }
    }

    val jyutpingToneColours: Flow<List<Color>> = _context.dataStore.data
        .catch { if (it is CorruptionException) emit(Settings()) else throw it }
        .map { settings -> settings.jyutpingToneColours }

    suspend fun setJyutpingToneColours(value: List<Color>) {
        _context.dataStore.updateData { settings ->
            settings.copy(jyutpingToneColours = value)
        }
    }

    val pinyinToneColours: Flow<List<Color>> = _context.dataStore.data
        .catch { if (it is CorruptionException) emit(Settings()) else throw it }
        .map { settings -> settings.pinyinToneColours }

    suspend fun setPinyinToneColours(value: List<Color>) {
        _context.dataStore.updateData { settings ->
            settings.copy(pinyinToneColours = value)
        }
    }

    val unsafeFuzzyJyutping: Flow<Boolean> = _context.dataStore.data
        .catch { if (it is CorruptionException) emit(Settings()) else throw it }
        .map { settings -> settings.unsafeFuzzyJyutping }

    suspend fun setUnsafeFuzzyJyutping(value: Boolean) {
        _context.dataStore.updateData { settings ->
            settings.copy(unsafeFuzzyJyutping = value)
        }
    }

    val checkForUpdates: Flow<Boolean> = _context.dataStore.data
        .catch { if (it is CorruptionException) emit(Settings()) else throw it }
        .map { settings -> settings.checkForUpdates }

    suspend fun setCheckForUpdates(value: Boolean) {
        _context.dataStore.updateData { settings ->
            settings.copy(checkForUpdates = value)
        }
    }

    suspend fun resetSettings() {
        _context.dataStore.updateData { _ ->
            Settings()
        }
    }

    fun clearTTSError() {
        _ttsError.value = null
    }
}
