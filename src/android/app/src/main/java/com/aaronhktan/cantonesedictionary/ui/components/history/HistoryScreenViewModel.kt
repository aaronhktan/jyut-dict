package com.aaronhktan.cantonesedictionary.ui.components.history

import android.app.Application
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.SheetValue
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.aaronhktan.cantonesedictionary.MainApplication
import com.aaronhktan.cantonesedictionary.data.repository.DictionaryRepository
import com.aaronhktan.cantonesedictionary.logic.database.DatabaseManager
import com.aaronhktan.cantonesedictionary.logic.database.SQLUserHistory
import com.aaronhktan.cantonesedictionary.logic.database.SearchHistoryItem
import com.aaronhktan.cantonesedictionary.logic.entry.Entry
import kotlinx.coroutines.Deferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

private const val LOG_TAG = "HistoryScreenViewModel"

class HistoryScreenViewModel(application: Application) : AndroidViewModel(application) {
    private val _databaseManager: Deferred<DatabaseManager> =
        (application as MainApplication).container.databaseManager
    private val _repository: DictionaryRepository =
        (application as MainApplication).container.dictionaryRepository

    @OptIn(ExperimentalMaterial3Api::class)
    private val _sheetStateValue = MutableStateFlow(SheetValue.Hidden)

    @OptIn(ExperimentalMaterial3Api::class)
    val sheetState = _sheetStateValue.asStateFlow()

    private val _searchHistory = MutableStateFlow<List<SearchHistoryItem>?>(null)
    val searchHistory = _searchHistory.asStateFlow()

    private val _viewHistory = MutableStateFlow<List<Entry>?>(null)
    val viewHistory = _viewHistory.asStateFlow()

    @OptIn(ExperimentalMaterial3Api::class)
    private val _uiState = MutableStateFlow(HistoryScreenUiState())
    val uiState: StateFlow<HistoryScreenUiState> = _uiState

    init {
        initializeUiState()
    }

    @OptIn(ExperimentalMaterial3Api::class)
    private fun initializeUiState() {
        viewModelScope.launch {
            searchHistory
                .collect { value ->
                    _uiState.update {
                        it.copy(
                            searchHistory = value
                        )
                    }
                }
        }

        viewModelScope.launch {
            viewHistory
                .collect { value ->
                    _uiState.update {
                        it.copy(
                            viewHistory = value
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
            refreshSearchHistory()
        }
        viewModelScope.launch(Dispatchers.IO) {
            refreshViewHistory()
        }
    }

    @OptIn(ExperimentalMaterial3Api::class)
    fun hideSheet() {
        _sheetStateValue.value = SheetValue.Hidden
    }

    suspend fun refreshSearchHistory() {
        val userHistory = SQLUserHistory(_databaseManager.await())
        _searchHistory.value = userHistory.fetchSearchHistory()
    }

    suspend fun removeSearch(item: SearchHistoryItem) {
        val userHistory = SQLUserHistory(_databaseManager.await())
        userHistory.removeSearchFromHistory(item)
    }

    suspend fun refreshViewHistory() {
        val userHistory = SQLUserHistory(_databaseManager.await())
        _viewHistory.value = userHistory.fetchViewHistory()
    }

    suspend fun removeView(entry: Entry) {
        val userHistory = SQLUserHistory(_databaseManager.await())
        userHistory.removeViewFromHistory(entry)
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
        _uiState.update { HistoryScreenUiState() }
    }
}