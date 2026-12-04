package com.aaronhktan.cantonesedictionary.ui.components.transcription

import android.app.Application
import android.content.ComponentName
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import android.speech.RecognitionListener
import android.speech.RecognitionService
import android.speech.RecognizerIntent
import android.speech.RecognizerIntent.ACTION_RECOGNIZE_SPEECH
import android.speech.SpeechRecognizer
import android.util.Log
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.SheetValue
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import java.util.Locale
import kotlin.time.Clock
import kotlin.time.Duration.Companion.milliseconds
import kotlin.time.Instant

private const val LOG_TAG = "TranscriptionScreenViewModel"
private val window = 100.milliseconds

class TranscriptionScreenViewModel(application: Application) : AndroidViewModel(application) {
    @OptIn(ExperimentalMaterial3Api::class)
    private val _sheetStateValue = MutableStateFlow(SheetValue.Hidden)

    @OptIn(ExperimentalMaterial3Api::class)
    val sheetState = _sheetStateValue.asStateFlow()

    private var _speechRecognizer: SpeechRecognizer? = null
    private var _sessionId = 0
    private var _isTranscribing = MutableStateFlow(false)
    val isTranscribing = _isTranscribing.asStateFlow()
    private var _speechRecognizerError = MutableStateFlow<Int?>(null)
    val speechRecognizerError = _speechRecognizerError.asStateFlow()
    private var _micDBSamples: ArrayDeque<Pair<Instant, Float>> = ArrayDeque()
    private var _micDBSum = 0.0f
    private var _micDBLastUpdate = Clock.System.now()
    private var _micDB = MutableStateFlow(0.0f)
    val micDB = _micDB.asStateFlow()
    private var _transcript = MutableStateFlow("")
    val transcript = _transcript.asStateFlow()

    @OptIn(ExperimentalMaterial3Api::class)
    private val _uiState = MutableStateFlow(TranscriptionScreenUiState())
    val uiState: StateFlow<TranscriptionScreenUiState> = _uiState

    init {
        initializeUiState()
    }

    override fun onCleared() {
        _speechRecognizer?.destroy()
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
            isTranscribing
                .collect { value ->
                    _uiState.update {
                        it.copy(
                            isTranscribing = value
                        )
                    }
                }
        }

        viewModelScope.launch {
            speechRecognizerError
                .collect { value ->
                    _uiState.update {
                        it.copy(
                            speechRecognizerError = value
                        )
                    }
                }
        }

        viewModelScope.launch {
            micDB
                .collect { value ->
                    val now = Clock.System.now()
                    _micDBSamples.add(now to value)
                    _micDBSum += value
                    while (_micDBSamples.isNotEmpty() && now - _micDBSamples.first().first > window) {
                        _micDBSum -= _micDBSamples.removeFirst().second
                    }
                    if (now - _micDBLastUpdate > window) {
                        _uiState.update {
                            it.copy(
                                micDB = _micDBSum / _micDBSamples.size
                            )
                        }
                    }
                }
        }

        viewModelScope.launch {
            transcript
                .collect { value ->
                    _uiState.update {
                        it.copy(
                            transcript = value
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

    private fun listenerForSession(id: Int) = object : RecognitionListener {
        override fun onReadyForSpeech(params: Bundle?) {
            if (id != _sessionId) {
                return
            }
            _isTranscribing.value = true
        }

        override fun onBeginningOfSpeech() {
            if (id != _sessionId) {
                return
            }
            _isTranscribing.value = true
        }

        override fun onRmsChanged(rmsdB: Float) {
            if (id != _sessionId) {
                return
            }
            _micDB.value = rmsdB
        }

        override fun onBufferReceived(buffer: ByteArray?) {
            if (id != _sessionId) {
                return
            }
            _isTranscribing.value = true
        }

        override fun onEndOfSpeech() {
            if (id != _sessionId) {
                return
            }
            _isTranscribing.value = false
        }

        override fun onError(error: Int) {
            if (id != _sessionId) {
                return
            }
            _speechRecognizerError.value = error
            _isTranscribing.value = false
        }

        override fun onResults(results: Bundle?) {
            if (id != _sessionId) {
                return
            }
            val matches = results?.getStringArrayList(
                SpeechRecognizer.RESULTS_RECOGNITION
            )

            _transcript.value = matches?.firstOrNull() ?: ""
            _isTranscribing.value = false
        }

        override fun onPartialResults(partialResults: Bundle?) {}
        override fun onEvent(eventType: Int, params: Bundle?) {}
    }

    private fun googleRecognitionComponent(): ComponentName? {
        val serviceIntent = Intent(RecognitionService.SERVICE_INTERFACE)

        val services = getApplication<Application>().packageManager
            .queryIntentServices(serviceIntent, 0)

        val preferredPackages = listOf(
            "com.google.android.googlequicksearchbox",
            "com.google.android.tts"
        )

        for (s in services) {
            Log.d(
                LOG_TAG,
                "For serviceIntent, found ${s.serviceInfo.packageName}, ${s.serviceInfo.name}"
            )
            if (s.serviceInfo.packageName in preferredPackages) {
                return ComponentName(s.serviceInfo.packageName, s.serviceInfo.name)
            }
        }

        return null
    }

    fun transcribe(locale: Locale) {
        stopTranscription()

        viewModelScope.launch {
            // Give some time for the speech recognizer to be destroyed
            delay(100.milliseconds)

            val intent = Intent(ACTION_RECOGNIZE_SPEECH).apply {
                putExtra(
                    RecognizerIntent.EXTRA_LANGUAGE_MODEL,
                    RecognizerIntent.LANGUAGE_MODEL_FREE_FORM
                )

                putExtra(
                    RecognizerIntent.EXTRA_LANGUAGE,
                    locale.toString().replace("_", "-")
                )
            }

            val sessionId = ++_sessionId
            Log.d(LOG_TAG, "Querying for Google speech recognition service")
            val googleRecognizer = googleRecognitionComponent()
            if (googleRecognizer != null) {
                Log.d(LOG_TAG, "Got Google speech recognition service")
                _speechRecognizer = SpeechRecognizer.createSpeechRecognizer(
                    getApplication(),
                    googleRecognizer
                )
                Log.d(LOG_TAG, "Created speech recognizer")
                _speechRecognizer?.setRecognitionListener(listenerForSession(sessionId))
                _speechRecognizer?.startListening(intent)
                Log.d(LOG_TAG, "Started transcription")
            } else {
                Log.e(LOG_TAG, "Couldn't locate Google speech recognition service")
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                    _speechRecognizerError.value = SpeechRecognizer.ERROR_CANNOT_CHECK_SUPPORT
                } else {
                    _speechRecognizerError.value = 14
                }
            }
        }
    }

    fun stopTranscription() {
        _sessionId++
        _speechRecognizer?.stopListening()
        _speechRecognizer?.destroy()
        _speechRecognizer = null
    }

    @OptIn(ExperimentalMaterial3Api::class)
    fun setSpeechLocale(locale: Locale) {
        _uiState.update {
            it.copy(
                speechLocale = locale
            )
        }
    }

    @OptIn(ExperimentalMaterial3Api::class)
    fun reset() {
        _isTranscribing.value = false
        _speechRecognizerError.value = null
        _transcript.value = ""
        _micDB.value = 0f
        _micDBSamples.clear()
        _micDBSum = 0f
        _micDBLastUpdate = Clock.System.now()

        _uiState.update { TranscriptionScreenUiState() }
    }
}