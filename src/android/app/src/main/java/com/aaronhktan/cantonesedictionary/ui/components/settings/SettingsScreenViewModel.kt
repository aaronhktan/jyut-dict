package com.aaronhktan.cantonesedictionary.ui.components.settings

import android.app.Application
import android.util.Log
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.SheetValue
import androidx.compose.ui.graphics.Color
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.aaronhktan.cantonesedictionary.MainApplication
import com.aaronhktan.cantonesedictionary.data.repository.DictionaryRepository
import com.aaronhktan.cantonesedictionary.logic.entry.CantoneseOptions
import com.aaronhktan.cantonesedictionary.logic.entry.EntryCharactersOptions
import com.aaronhktan.cantonesedictionary.logic.entry.EntryColourPhoneticType
import com.aaronhktan.cantonesedictionary.logic.entry.EntryPhoneticOptions
import com.aaronhktan.cantonesedictionary.logic.entry.MandarinOptions
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import java.io.File
import java.util.EnumSet

private const val LOG_TAG = "SettingsScreenViewModel"

class SettingsScreenViewModel(application: Application) : AndroidViewModel(application) {
    private val _repository: DictionaryRepository =
        (application as MainApplication).container.dictionaryRepository

    @OptIn(ExperimentalMaterial3Api::class)
    private val _sheetStateValue = MutableStateFlow(SheetValue.Hidden)

    @OptIn(ExperimentalMaterial3Api::class)
    val sheetState = _sheetStateValue.asStateFlow()

    private var process: Process? = null

    private val _loggingStarted = MutableStateFlow(false)
    val loggingStarted = _loggingStarted.asStateFlow()

    private val _logFile = MutableStateFlow<File?>(null)
    val logFile = _logFile.asStateFlow()

    private val _databaseState = MutableStateFlow<String?>(null)
    val databaseState = _databaseState.asStateFlow()

    @OptIn(ExperimentalMaterial3Api::class)
    private val _uiState = MutableStateFlow(SettingsScreenUiState())
    val uiState: StateFlow<SettingsScreenUiState> = _uiState

    init {
        initializeUiState()
    }

    @OptIn(ExperimentalMaterial3Api::class)
    private fun initializeUiState() {
        viewModelScope.launch {
            sheetState
                .collect { value ->
                    _uiState.update {
                        it.copy(
                            sheetStateValue = value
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
            _repository.unsafeFuzzyJyutping
                .collect { value ->
                    _uiState.update {
                        it.copy(
                            unsafeFuzzyJyutping = value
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
            _repository.checkForUpdates
                .collect { value ->
                    _uiState.update {
                        it.copy(
                            checkForUpdates = value
                        )
                    }
                }
        }

        viewModelScope.launch {
            loggingStarted
                .collect { value ->
                    _uiState.update {
                        it.copy(
                            loggingStarted = value
                        )
                    }
                }
        }

        viewModelScope.launch {
            logFile
                .collect { value ->
                    _uiState.update {
                        it.copy(
                            logFile = value
                        )
                    }
                }
        }

        viewModelScope.launch {
            databaseState
                .collect { value ->
                    _uiState.update {
                        it.copy(
                            databaseState = value
                        )
                    }
                }
        }
    }

    @OptIn(ExperimentalMaterial3Api::class)
    fun showSheet() {
        _sheetStateValue.value = SheetValue.Expanded
    }

    @OptIn(ExperimentalMaterial3Api::class)
    fun hideSheet() {
        _sheetStateValue.value = SheetValue.Hidden
    }

    @OptIn(ExperimentalMaterial3Api::class)
    fun setColourPickerVisible(value: Boolean) {
        _uiState.update {
            it.copy(
                colourPickerVisible = value
            )
        }
    }

    @OptIn(ExperimentalMaterial3Api::class)
    fun setColourPickerInitialColour(value: Color) {
        _uiState.update {
            it.copy(
                colourPickerInitialColour = value
            )
        }
    }

    @OptIn(ExperimentalMaterial3Api::class)
    fun setColourPickerType(value: EntryColourPhoneticType) {
        _uiState.update {
            it.copy(
                colourPickerType = value
            )
        }
    }

    suspend fun setPreviewPhoneticOptions(value: EntryPhoneticOptions) {
        _repository.setPreviewPhoneticOptions(value)
    }

    suspend fun setPreviewCantonesePhoneticOptions(value: CantoneseOptions) {
        _repository.setPreviewCantonesePhoneticOptions(value)
    }

    suspend fun setPreviewMandarinPhoneticOptions(value: MandarinOptions) {
        _repository.setPreviewMandarinPhoneticOptions(value)
    }

    suspend fun setEntryCantonesePhoneticOptions(value: EnumSet<CantoneseOptions>) {
        _repository.setEntryCantonesePhoneticOptions(value)
    }

    suspend fun setEntryMandarinPhoneticOptions(value: EnumSet<MandarinOptions>) {
        _repository.setEntryMandarinPhoneticOptions(value)
    }

    suspend fun setEntryCharactersOptions(value: EntryCharactersOptions) {
        _repository.setEntryCharactersOptions(value)
    }

    suspend fun setEntryColourPhoneticType(value: EntryColourPhoneticType) {
        _repository.setEntryColourPhoneticType(value)
    }

    suspend fun setJyutpingToneColours(value: List<Color>) {
        _repository.setJyutpingToneColours(value)
    }

    suspend fun setPinyinToneColours(value: List<Color>) {
        _repository.setPinyinToneColours(value)
    }

    suspend fun setCheckForUpdates(value: Boolean) {
        _repository.setCheckForUpdates(value)
    }

    suspend fun resetSettings() {
        _repository.resetSettings()
    }

    fun startLogging() {
        val context = getApplication<MainApplication>()
        val filename = "logcat.txt"
        val logDirectory = File(context.cacheDir, "logs")
        logDirectory.mkdirs()
        _logFile.value = File(logDirectory, filename)

        val pid = android.os.Process.myPid()
        process = ProcessBuilder(
            "logcat", "-v", "threadtime", "--pid=$pid", "-f", _logFile.value!!.absolutePath
        ).start()
        Log.d(LOG_TAG, "Started logging to file ${_logFile.value!!.absolutePath}")
        _loggingStarted.value = true
    }

    fun stopLogging() {
        process?.destroy()
        process = null
        _loggingStarted.value = false
        Log.d(LOG_TAG, "Stopped logging to file ${_logFile.value!!.absolutePath}")
    }

    fun setDatabaseState(state: String?) {
        _databaseState.value = state
    }
}