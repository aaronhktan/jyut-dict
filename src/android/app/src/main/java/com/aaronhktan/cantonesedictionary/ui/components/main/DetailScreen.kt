package com.aaronhktan.cantonesedictionary.ui.components.main

import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInHorizontally
import androidx.compose.animation.slideOutHorizontally
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.navigation.NavHostController
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import com.aaronhktan.cantonesedictionary.MainApplication
import com.aaronhktan.cantonesedictionary.data.repository.DictionaryRepository
import com.aaronhktan.cantonesedictionary.ui.components.entry.EntryDetail
import com.aaronhktan.cantonesedictionary.ui.components.entry.EntryDetailUiState
import com.aaronhktan.cantonesedictionary.ui.components.example.ExampleDetail
import com.aaronhktan.cantonesedictionary.ui.components.example.ExampleList
import com.aaronhktan.cantonesedictionary.ui.components.example.ExampleScreenViewModel
import java.util.Locale

@Composable
fun DetailScreen(
    entryDetailUiState: EntryDetailUiState,
    detailNavController: NavHostController,
    onBack: () -> Unit,
    isSinglePane: Boolean,
    onCopyVisibilityChange: (Boolean) -> Unit,
    onEntrySaved: (Boolean) -> Unit,
    onSpeak: (String, String, Locale) -> Unit,
    onSpeakErrorDismissed: () -> Unit,
    modifier: Modifier = Modifier
) {
    val context = LocalContext.current
    val application = context.applicationContext as MainApplication
    val repository: DictionaryRepository =
        application.container.dictionaryRepository

    val exampleScreenViewModel: ExampleScreenViewModel = viewModel()
    val exampleScreenUiState = exampleScreenViewModel.uiState.collectAsStateWithLifecycle().value

    val enterAnimation = slideInHorizontally(tween(300, easing = FastOutSlowInEasing)) { it / 10 } +
            fadeIn(tween(300, delayMillis = 90))
    val exitAnimation = slideOutHorizontally(tween(300, easing = FastOutSlowInEasing)) { it / 10 } +
            fadeOut(tween(90))
    val popEnterAnimation = slideInHorizontally(tween(300, easing = FastOutSlowInEasing)) { -it / 10 } +
            fadeIn(tween(300, delayMillis = 90))

    NavHost(
        navController = detailNavController,
        startDestination = "detail",
        enterTransition = { enterAnimation },
        exitTransition = { exitAnimation },
        popEnterTransition = { popEnterAnimation },
        popExitTransition = { exitAnimation },
        predictivePopEnterTransition = { popEnterAnimation },
        predictivePopExitTransition = { exitAnimation },
    ) {
        composable("detail") {
            EntryDetail(
                entryDetailUiState = entryDetailUiState,
                showBackButton = isSinglePane,
                onBack = onBack,
                onNavToExampleList = { examples ->
                    repository.setExamples(examples)
                    detailNavController.navigate("exampleList")
                },
                onCopyVisibilityChange = onCopyVisibilityChange,
                onEntrySaved = onEntrySaved,
                onSpeak = onSpeak,
                onSpeakErrorDismissed = onSpeakErrorDismissed,
                modifier = modifier,
            )
        }

        composable("examplelist") {
            ExampleList(
                exampleScreenUiState,
                onBack = onBack,
                onNavToExample = { example ->
                    repository.selectExample(example)
                    detailNavController.navigate("example")
                }
            )
        }

        composable("example") {
            ExampleDetail(
                exampleScreenUiState,
                onBack = onBack,
                onSpeak = onSpeak,
                onSpeakErrorDismissed = onSpeakErrorDismissed,
            )
        }
    }
}