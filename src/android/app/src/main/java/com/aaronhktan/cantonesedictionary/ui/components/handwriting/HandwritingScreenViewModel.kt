package com.aaronhktan.cantonesedictionary.ui.components.handwriting

import android.app.Application
import android.util.Log
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.SheetValue
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.input.pointer.PointerInputChange
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.google.mlkit.common.model.DownloadConditions
import com.google.mlkit.common.model.RemoteModelManager
import com.google.mlkit.vision.digitalink.common.RecognitionResult
import com.google.mlkit.vision.digitalink.recognition.DigitalInkRecognition
import com.google.mlkit.vision.digitalink.recognition.DigitalInkRecognitionModel
import com.google.mlkit.vision.digitalink.recognition.DigitalInkRecognitionModelIdentifier
import com.google.mlkit.vision.digitalink.recognition.DigitalInkRecognizer
import com.google.mlkit.vision.digitalink.recognition.DigitalInkRecognizerOptions
import com.google.mlkit.vision.digitalink.recognition.Ink
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.tasks.await

private const val LOG_TAG = "HandwritingScreenViewModel"

class HandwritingScreenViewModel(application: Application) : AndroidViewModel(application) {
    @OptIn(ExperimentalMaterial3Api::class)
    private val _sheetStateValue = MutableStateFlow(SheetValue.Hidden)

    @OptIn(ExperimentalMaterial3Api::class)
    val sheetState = _sheetStateValue.asStateFlow()

    private var _validatingModel = MutableStateFlow(false)
    var validatingModel = _validatingModel.asStateFlow()

    private var _downloadingModel = MutableStateFlow(false)
    var downloadingModel = _downloadingModel.asStateFlow()

    private var _handwritingError = MutableStateFlow<String?>(null)
    var handwritingError = _handwritingError.asStateFlow()

    private var _strokes: MutableStateFlow<List<List<Offset>>> =
        MutableStateFlow(listOf())
    val strokes = _strokes.asStateFlow()

    private var _inkBuilder = Ink.builder()
    private lateinit var _strokeBuilder: Ink.Stroke.Builder
    private var _modelIdentifier: DigitalInkRecognitionModelIdentifier? = null
    private lateinit var _model: DigitalInkRecognitionModel
    private lateinit var _recognizer: DigitalInkRecognizer

    private var _candidates: MutableStateFlow<List<String>> = MutableStateFlow(listOf())
    var candidates = _candidates.asStateFlow()

    private var _searchText = MutableStateFlow("")
    val searchText = _searchText.asStateFlow()

    @OptIn(ExperimentalMaterial3Api::class)
    private val _uiState = MutableStateFlow(HandwritingScreenUiState())
    val uiState: StateFlow<HandwritingScreenUiState> = _uiState

    init {
        initializeUiState()

        try {
            val modelIdentifier =
                DigitalInkRecognitionModelIdentifier.fromLanguageTag("zh-HK")
                    ?: throw IllegalStateException(
                        "No Digital Ink model identifier for zh-HK"
                    )

            _modelIdentifier = modelIdentifier

            val model = DigitalInkRecognitionModel.builder(modelIdentifier).build()
            _model = model

            val remoteModelManager: RemoteModelManager? =
                RemoteModelManager.getInstance()
            if (remoteModelManager == null) {
                throw IllegalStateException("remoteModelManager is null")
            }

            viewModelScope.launch {
                _validatingModel.value = true
                val modelDownloaded = remoteModelManager.isModelDownloaded(_model).await()
                _validatingModel.value = false
                if (!modelDownloaded) {
                    _downloadingModel.value = true
                    remoteModelManager.download(_model, DownloadConditions.Builder().build())
                        .addOnSuccessListener {
                            Log.i(LOG_TAG, "Model downloaded")
                            _downloadingModel.value = false
                        }
                        .addOnFailureListener { e: Exception ->
                            Log.e(LOG_TAG, "Error while downloading a model: $e")
                            _downloadingModel.value = false
                            _handwritingError.value = "Failed to download handwriting model!"
                        }
                }
                _recognizer =
                    DigitalInkRecognition.getClient(
                        DigitalInkRecognizerOptions.builder(_model).build()
                    )
            }
        } catch (e: Exception) {
            Log.e(LOG_TAG, "Failed to initialize handwriting recognition", e)
            _downloadingModel.value = false
            _handwritingError.value =
                "Failed to initialize handwriting recognition: ${e.message}"
        }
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
            validatingModel
                .collect { value ->
                    _uiState.update {
                        it.copy(
                            validatingModel = value
                        )
                    }
                }
        }

        viewModelScope.launch {
            downloadingModel
                .collect { value ->
                    _uiState.update {
                        it.copy(
                            downloadingModel = value
                        )
                    }
                }
        }

        viewModelScope.launch {
            handwritingError
                .collect { value ->
                    _uiState.update {
                        it.copy(
                            handwritingError = value
                        )
                    }
                }
        }

        viewModelScope.launch {
            strokes
                .collect { value ->
                    _uiState.update {
                        it.copy(
                            strokes = value
                        )
                    }
                }
        }

        viewModelScope.launch {
            candidates
                .collect { value ->
                    _uiState.update {
                        it.copy(
                            candidates = value
                        )
                    }
                }
        }

        viewModelScope.launch {
            searchText
                .collect { value ->
                    _uiState.update {
                        it.copy(
                            searchText = value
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

    fun onDragStart(offset: Offset) {
        _strokes.update { strokes ->
            strokes + listOf(listOf(offset))
        }

        _strokeBuilder = Ink.Stroke.builder()
        _strokeBuilder.addPoint(Ink.Point.create(offset.x, offset.y))
    }

    fun onDrag(change: PointerInputChange, offset: Offset) {
        change.consume()


        _strokes.update { strokes ->
            strokes.dropLast(1) + listOf(strokes.last() + offset)
        }
        _strokeBuilder.addPoint(Ink.Point.create(offset.x, offset.y))
    }

    fun onDragEnd() {
        _inkBuilder.addStroke(_strokeBuilder.build())
        val ink = _inkBuilder.build()

        viewModelScope.launch(Dispatchers.Default) {
            _recognizer.recognize(ink)
                .addOnSuccessListener { result: RecognitionResult ->
                    Log.i(LOG_TAG, result.candidates[0].text)
                    val candidates: MutableList<String> = mutableListOf()
                    for (i in 0..9) {
                        if (i < result.candidates.size) {
                            candidates.add(result.candidates[i].text)
                        }
                    }
                    _candidates.value = candidates
                }
                .addOnFailureListener { e: Exception ->
                    Log.e(LOG_TAG, "Error during recognition: $e")
                    _handwritingError.value = "Error during recognition: $e"
                }
        }
    }

    fun removeAllStrokes() {
        _strokes.value = listOf()
        _candidates.value = listOf()
        _inkBuilder = Ink.builder()
    }

    fun removeLastStroke() {
        _strokes.update { strokes ->
            strokes.dropLast(1)
        }

        viewModelScope.launch(Dispatchers.Default) {
            _inkBuilder = Ink.builder()
            for (stroke in _strokes.value) {
                _strokeBuilder = Ink.Stroke.builder()
                for (point in stroke) {
                    _strokeBuilder.addPoint(Ink.Point.create(point.x, point.y))
                }
                _inkBuilder.addStroke(_strokeBuilder.build())
            }

            val ink = _inkBuilder.build()
            _recognizer.recognize(ink)
                .addOnSuccessListener { result: RecognitionResult ->
                    Log.i(LOG_TAG, result.candidates[0].text)
                    val candidates: MutableList<String> = mutableListOf()
                    for (i in 0..9) {
                        if (i < result.candidates.size) {
                            candidates.add(result.candidates[i].text)
                        }
                    }
                    _candidates.value = candidates
                }
                .addOnFailureListener { e: Exception ->
                    Log.e(LOG_TAG, "Error during recognition: $e")
                    _handwritingError.value = "Error during recognition: $e"
                }
        }
    }

    fun deleteLastCharacter() {
        _searchText.value = _searchText.value.dropLast(1)
    }

    fun appendCharacter(text: String) {
        _searchText.value += text

        _strokes.value = listOf()
        _candidates.value = listOf()
        _inkBuilder = Ink.builder()
    }

    @OptIn(ExperimentalMaterial3Api::class)
    fun reset() {
        _searchText.value = ""

        _strokes.value = listOf()
        _candidates.value = listOf()
        _inkBuilder = Ink.builder()

        _uiState.update { HandwritingScreenUiState() }
    }
}