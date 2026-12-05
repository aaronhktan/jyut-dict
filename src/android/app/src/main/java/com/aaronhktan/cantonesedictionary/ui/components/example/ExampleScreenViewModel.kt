package com.aaronhktan.cantonesedictionary.ui.components.example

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

class ExampleScreenViewModel(application: Application) : AndroidViewModel(application) {
    private val _databaseManager: Deferred<DatabaseManager> =
        (application as MainApplication).container.databaseManager
    private val _repository: DictionaryRepository =
        (application as MainApplication).container.dictionaryRepository

    private val _uiState = MutableStateFlow(ExampleScreenUiState())
    val uiState: StateFlow<ExampleScreenUiState> = _uiState

    init {
        initializeUIState()
    }

    private fun initializeUIState() {
        viewModelScope.launch {
            _repository.examples
                .collect { examples ->
                    _uiState.update {
                        it.copy(
                            examples = examples
                        )
                    }
                }
        }

        viewModelScope.launch {
            _repository.selectedExample
                .collect { example ->
                    _uiState.update {
                        it.copy(
                            currentExample = example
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
}
