package com.aaronhktan.cantonesedictionary.ui.components.entry

import android.app.Application
import android.speech.tts.TextToSpeech
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.aaronhktan.cantonesedictionary.MainApplication
import com.aaronhktan.cantonesedictionary.data.repository.DictionaryRepository
import com.aaronhktan.cantonesedictionary.logic.database.DatabaseManager
import com.aaronhktan.cantonesedictionary.logic.database.SQLUserData
import com.aaronhktan.cantonesedictionary.logic.database.SQLUserHistory
import com.aaronhktan.cantonesedictionary.logic.entry.Entry
import com.aaronhktan.cantonesedictionary.logic.example.Example
import com.aaronhktan.cantonesedictionary.logic.search.SQLSearch
import kotlinx.coroutines.Deferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.delay
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.flatMapLatest
import kotlinx.coroutines.flow.flow
import kotlinx.coroutines.flow.onEach
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlin.collections.mutableListOf
import kotlin.time.Duration.Companion.milliseconds

class EntryDetailViewModel(application: Application) : AndroidViewModel(application) {
    private val _databaseManager: Deferred<DatabaseManager> =
        (application as MainApplication).container.databaseManager
    private val _repository: DictionaryRepository =
        (application as MainApplication).container.dictionaryRepository

    private val _uiState = MutableStateFlow(EntryDetailUiState())
    val uiState: StateFlow<EntryDetailUiState> = _uiState

    private val _currentEntry = MutableStateFlow<Entry?>(null)
    private val currentEntry = _currentEntry.asStateFlow()

    private val _entrySaved = MutableStateFlow(false)
    private val entrySaved = _entrySaved.asStateFlow()

    init {
        initializeUIState()
    }

    @OptIn(ExperimentalCoroutinesApi::class)
    private fun initializeUIState() {
        viewModelScope.launch {
            val searcher = SQLSearch(_databaseManager.await())
            _repository.selectedEntryId
                .flatMapLatest { id ->
                    flow {
                        if (id == null) {
                            emit(null)
                            return@flow
                        }

                        _uiState.update {
                            it.copy(
                                allExamples = null,
                                examplesBySource = null,
                            )
                        }

                        emit(searcher.searchByRowId(id.toString()))
                    }.onEach { entry ->
                        if (entry == null) {
                            _uiState.update {
                                it.copy(
                                    currentEntry = null,
                                    allExamples = null,
                                    examplesBySource = null
                                )
                            }
                            return@onEach
                        }

                        delay(150.milliseconds)
                        currentCoroutineContext().ensureActive()

                        viewModelScope.launch(Dispatchers.IO) {
                            val userHistory = SQLUserHistory(_databaseManager.await())
                            userHistory.addViewToHistory(entry)
                        }

                        viewModelScope.launch(Dispatchers.IO) {
                            val userData = SQLUserData(_databaseManager.await())
                            _entrySaved.value = userData.fetchSavedByUnique(
                                traditional = entry.traditional,
                                simplified = entry.simplified,
                                jyutping = entry.jyutping,
                                pinyin = entry.pinyin
                            )
                        }

                        _currentEntry.value = entry

                        val examples = searcher.searchExamplesByTraditional(entry.traditional)
                        val examplesBySource: MutableMap<String, MutableList<Example>> =
                            mutableMapOf()
                        for (e in examples) {
                            currentCoroutineContext().ensureActive()
                            val source = e.getTranslationSets().firstOrNull()?.source
                            if (!source.isNullOrEmpty()) {
                                if (examplesBySource.getOrPut(
                                        source,
                                        { mutableListOf() }).size >= 2
                                ) {
                                    continue
                                }
                                examplesBySource[source]?.add(e)
                            }
                        }

                        currentCoroutineContext().ensureActive()

                        _uiState.update {
                            it.copy(
                                examplesBySource = examplesBySource,
                                allExamples = examples,
                            )
                        }
                    }
                }
                .collect {
                    Unit
                }
        }

        viewModelScope.launch {
            currentEntry
                .collect { value ->
                    _uiState.update {
                        it.copy(
                            currentEntry = value
                        )
                    }
                }
        }

        viewModelScope.launch {
            _repository.entryCharactersOptions
                .collect { value ->
                    _uiState.update {
                        it.copy(
                            entryCharactersOptions = value
                        )
                    }
                }
        }

        viewModelScope.launch {
            _repository.entryColourPhoneticType
                .collect { value ->
                    _uiState.update {
                        it.copy(
                            entryColourPhoneticType = value
                        )
                    }
                }
        }

        viewModelScope.launch {
            _repository.previewPhoneticOptions
                .collect { value ->
                    _uiState.update {
                        it.copy(
                            previewPhoneticOptions = value
                        )
                    }
                }
        }

        viewModelScope.launch {
            _repository.previewCantonesePhoneticOptions
                .collect { value ->
                    _uiState.update {
                        it.copy(
                            previewCantonesePhoneticOptions = value
                        )
                    }
                }
        }

        viewModelScope.launch {
            _repository.previewMandarinPhoneticOptions
                .collect { value ->
                    _uiState.update {
                        it.copy(
                            previewMandarinPhoneticOptions = value
                        )
                    }
                }
        }

        viewModelScope.launch {
            _repository.entryCantonesePhoneticOptions
                .collect { value ->
                    _uiState.update {
                        it.copy(
                            entryCantonesePhoneticOptions = value
                        )
                    }
                }
        }

        viewModelScope.launch {
            _repository.entryMandarinPhoneticOptions
                .collect { value ->
                    _uiState.update {
                        it.copy(
                            entryMandarinPhoneticOptions = value
                        )
                    }
                }
        }

        viewModelScope.launch {
            _repository.jyutpingToneColours
                .collect { value ->
                    _uiState.update {
                        it.copy(
                            jyutpingToneColours = value
                        )
                    }
                }
        }

        viewModelScope.launch {
            _repository.pinyinToneColours
                .collect { value ->
                    _uiState.update {
                        it.copy(
                            pinyinToneColours = value
                        )
                    }
                }
        }

        viewModelScope.launch {
            entrySaved
                .collect { value ->
                    _uiState.update {
                        it.copy(
                            entrySaved = value
                        )
                    }
                }
        }

        viewModelScope.launch {
            _repository.ttsError
                .collect { value ->
                    if (value == null) {
                        _uiState.update {
                            it.copy(
                                ttsFailure = value
                            )
                        }

                        return@collect
                    }

                    val error = when (value) {
                        TextToSpeech.LANG_MISSING_DATA -> {
                            "Language is missing data!"
                        }

                        TextToSpeech.LANG_NOT_SUPPORTED -> {
                            "Language is not supported!"
                        }

                        TextToSpeech.ERROR_SERVICE -> {
                            "Text-to-speech engine failed to init. Please verify that you have Google Speech Recognition and Synthesis installed."
                        }

                        else -> {
                            "An unknown error occurred."
                        }
                    }

                    _uiState.update {
                        it.copy(
                            ttsError = value,
                            ttsFailure = error
                        )
                    }
                }
        }
    }



    fun setCopyMenuVisible(visible: Boolean) {
        _uiState.update {
            it.copy(
                copyMenuVisible = visible
            )
        }
    }

    suspend fun saveEntry() {
        if (_currentEntry.value == null) {
            return
        }
        val userData = SQLUserData(_databaseManager.await())
        userData.addSaved(
            traditional = _currentEntry.value!!.traditional,
            simplified = _currentEntry.value!!.simplified,
            jyutping = _currentEntry.value!!.jyutping,
            pinyin = _currentEntry.value!!.pinyin
        )

        _entrySaved.value = userData.fetchSavedByUnique(
            traditional = _currentEntry.value!!.traditional,
            simplified = _currentEntry.value!!.simplified,
            jyutping = _currentEntry.value!!.jyutping,
            pinyin = _currentEntry.value!!.pinyin
        )
    }

    suspend fun removeSavedEntry() {
        if (_currentEntry.value == null) {
            return
        }

        val userData = SQLUserData(_databaseManager.await())
        userData.removeSaved(
            traditional = _currentEntry.value!!.traditional,
            simplified = _currentEntry.value!!.simplified,
            jyutping = _currentEntry.value!!.jyutping,
            pinyin = _currentEntry.value!!.pinyin
        )

        _entrySaved.value = userData.fetchSavedByUnique(
            traditional = _currentEntry.value!!.traditional,
            simplified = _currentEntry.value!!.simplified,
            jyutping = _currentEntry.value!!.jyutping,
            pinyin = _currentEntry.value!!.pinyin
        )
    }

    suspend fun refreshEntrySaved() {
        if (_currentEntry.value == null) {
            return
        }

        val userData = SQLUserData(_databaseManager.await())

        _entrySaved.value = userData.fetchSavedByUnique(
            traditional = _currentEntry.value!!.traditional,
            simplified = _currentEntry.value!!.simplified,
            jyutping = _currentEntry.value!!.jyutping,
            pinyin = _currentEntry.value!!.pinyin
        )
    }
}
