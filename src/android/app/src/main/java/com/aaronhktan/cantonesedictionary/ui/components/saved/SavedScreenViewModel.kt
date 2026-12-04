package com.aaronhktan.cantonesedictionary.ui.components.saved

import android.app.Application
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.SheetValue
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.aaronhktan.cantonesedictionary.MainApplication
import com.aaronhktan.cantonesedictionary.data.repository.DictionaryRepository
import com.aaronhktan.cantonesedictionary.logic.database.DatabaseManager
import com.aaronhktan.cantonesedictionary.logic.database.SQLUserData
import com.aaronhktan.cantonesedictionary.logic.entry.Entry
import kotlinx.coroutines.Deferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

private const val LOG_TAG = "SavedScreenViewModel"

class SavedScreenViewModel(application: Application) : AndroidViewModel(application) {
    private val _databaseManager: Deferred<DatabaseManager> =
        (application as MainApplication).container.databaseManager
    private val _repository: DictionaryRepository =
        (application as MainApplication).container.dictionaryRepository

    @OptIn(ExperimentalMaterial3Api::class)
    private val _sheetStateValue = MutableStateFlow(SheetValue.Hidden)

    @OptIn(ExperimentalMaterial3Api::class)
    val sheetState = _sheetStateValue.asStateFlow()

    private val _saved = MutableStateFlow<List<Entry>?>(null)
    val saved = _saved.asStateFlow()

    @OptIn(ExperimentalMaterial3Api::class)
    private val _uiState = MutableStateFlow(SavedScreenUiState())
    val uiState: StateFlow<SavedScreenUiState> = _uiState

    init {
        initializeUiState()
    }

    @OptIn(ExperimentalMaterial3Api::class)
    private fun initializeUiState() {
        viewModelScope.launch {
            saved
                .collect { value ->
                    _uiState.update {
                        it.copy(
                            saved = value
                        )
                    }
                }
        }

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
    }

    @OptIn(ExperimentalMaterial3Api::class)
    fun showSheet() {
        _sheetStateValue.value = SheetValue.Expanded
        viewModelScope.launch(Dispatchers.IO) {
            refreshSaved()
        }
    }

    @OptIn(ExperimentalMaterial3Api::class)
    fun hideSheet() {
        _sheetStateValue.value = SheetValue.Hidden
    }

    suspend fun saveEntry(entry: Entry) {
        val userData = SQLUserData(_databaseManager.await())
        userData.addSaved(
            traditional = entry.traditional,
            simplified = entry.simplified,
            jyutping = entry.jyutping,
            pinyin = entry.pinyin
        )
    }

    suspend fun removeSavedEntry(entry: Entry) {
        val userData = SQLUserData(_databaseManager.await())
        userData.removeSaved(
            traditional = entry.traditional,
            simplified = entry.simplified,
            jyutping = entry.jyutping,
            pinyin = entry.pinyin
        )
    }

    suspend fun refreshSaved() {
        val userData = SQLUserData(_databaseManager.await())
        _saved.value = userData.fetchSaved()
    }

    @OptIn(ExperimentalMaterial3Api::class)
    fun setCopyMenuVisible(id: Int, visible: Boolean) {
        _uiState.update {
            val tmp = _uiState.value.copyMenuVisible.toMutableMap()
            if (visible) {
                tmp[id] = true
            } else {
                tmp.remove(id)
            }
            it.copy(
                copyMenuVisible = tmp.toMap()
            )
        }
    }

    @OptIn(ExperimentalMaterial3Api::class)
    fun reset() {
        _uiState.update { SavedScreenUiState() }
    }
}