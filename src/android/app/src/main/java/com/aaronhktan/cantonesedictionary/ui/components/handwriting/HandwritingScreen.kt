package com.aaronhktan.cantonesedictionary.ui.components.handwriting

import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.detectDragGestures
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.WindowInsetsSides
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.only
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.Backspace
import androidx.compose.material.icons.automirrored.filled.Undo
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.ErrorOutline
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.AlertDialogDefaults
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ExperimentalMaterial3ExpressiveApi
import androidx.compose.material3.FilledIconButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButtonDefaults
import androidx.compose.material3.LoadingIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.SheetValue
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.ColorFilter
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.PointMode
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.input.pointer.PointerInputChange
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.res.dimensionResource
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.window.Dialog
import com.aaronhktan.cantonesedictionary.R
import com.aaronhktan.cantonesedictionary.ui.theme.CantoneseDictionaryTheme

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun HandwritingScreen(
    handwritingScreenUiState: HandwritingScreenUiState,
    onDismissRequest: () -> Unit,
    onDragStart: (Offset) -> Unit,
    onDrag: (PointerInputChange, Offset) -> Unit,
    onDragEnd: () -> Unit,
    onRemoveAllStrokes: () -> Unit,
    onRemoveLastStroke: () -> Unit,
    onDeleteLastCharacter: () -> Unit,
    onCandidateSelected: (String) -> Unit,
    onSearch: (String) -> Unit,
    modifier: Modifier = Modifier
) {
    val sheetState = rememberBottomSheetState(
        initialValue = SheetValue.Hidden,
        enabledValues = setOf(SheetValue.Hidden, SheetValue.Expanded)
    )

    LaunchedEffect(handwritingScreenUiState.sheetStateValue) {
        when (handwritingScreenUiState.sheetStateValue) {
            SheetValue.Expanded -> sheetState.expand()
            else -> sheetState.hide()
        }
    }

    ModalBottomSheet(
        onDismissRequest = onDismissRequest,
        modifier = modifier,
        sheetState = sheetState,
        tonalElevation = dimensionResource(R.dimen.sheet_elevation),
        contentWindowInsets = {
            WindowInsets.safeDrawing.only(WindowInsetsSides.Bottom)
        },
    ) {
        HandwritingScreenContent(
            handwritingScreenUiState,
            onDismissRequest,
            onDragStart,
            onDrag,
            onDragEnd,
            onRemoveAllStrokes,
            onRemoveLastStroke,
            onDeleteLastCharacter,
            onCandidateSelected,
            onSearch,
            modifier = Modifier.fillMaxHeight(0.95f)
        )
    }

    AnimatedVisibility(
        handwritingScreenUiState.handwritingError != null
    ) {
        if (handwritingScreenUiState.handwritingError != null) {
            Box(modifier = Modifier.padding(horizontal = dimensionResource(R.dimen.content_padding))) {
                HandwritingError(
                    handwritingScreenUiState.handwritingError,
                    onDismissRequest = onDismissRequest
                )
            }
        }
    }

    AnimatedVisibility(
        handwritingScreenUiState.downloadingModel
    ) {
        HandwritingDownloadingModel()
    }

    AnimatedVisibility(
        handwritingScreenUiState.validatingModel
    ) {
        HandwritingValidatingModel()
    }
}

@Composable
private fun HandwritingScreenContent(
    handwritingScreenUiState: HandwritingScreenUiState,
    onDismissRequest: () -> Unit,
    onDragStart: (Offset) -> Unit,
    onDrag: (PointerInputChange, Offset) -> Unit,
    onDragEnd: () -> Unit,
    onRemoveAllStrokes: () -> Unit,
    onRemoveLastStroke: () -> Unit,
    onDeleteLastCharacter: () -> Unit,
    onCandidateSelected: (String) -> Unit,
    onSearch: (String) -> Unit,
    modifier: Modifier = Modifier
) {
    val listState = rememberLazyListState()
    LaunchedEffect(handwritingScreenUiState.candidates) {
        listState.scrollToItem(0)
    }

    BoxWithConstraints(
        modifier = modifier
            .fillMaxSize(),
    ) {
        Column(
            modifier = Modifier
                .padding(dimensionResource(R.dimen.content_padding))
                .fillMaxWidth()
                .heightIn(min = maxHeight)
                .verticalScroll(rememberScrollState()),
            verticalArrangement = Arrangement.spacedBy(dimensionResource(R.dimen.column_spacing)),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            val strokeColour = MaterialTheme.colorScheme.onSurface

            Box {
                BoxWithConstraints {
                    val canvasSize = minOf(maxWidth * 0.8f, maxHeight / 3)
                    Canvas(
                        modifier = Modifier
                            .align(Alignment.TopCenter)
                            .size(canvasSize)
                            .aspectRatio(1.0f)
                            .clip(CardDefaults.shape)
                            .background(MaterialTheme.colorScheme.surfaceContainerHighest)
                            .pointerInput(Unit) {
                                detectTapGestures(
                                    onTap = { offset ->
                                        onDragStart(
                                            Offset(
                                                offset.x / size.width,
                                                offset.y / size.height
                                            )
                                        )
                                        onDragEnd()
                                    },
                                )
                            }
                            .pointerInput(Unit) {
                                detectDragGestures(
                                    onDragStart = { offset ->
                                        onDragStart(
                                            Offset(
                                                offset.x / size.width,
                                                offset.y / size.height
                                            )
                                        )
                                    },
                                    onDrag = { change, _ ->
                                        val normalizedPosition =
                                            Offset(
                                                change.position.x / size.width,
                                                change.position.y / size.height
                                            )
                                        onDrag(change, normalizedPosition)
                                    },
                                    onDragEnd = onDragEnd,
                                )
                            }
                    ) {
                        handwritingScreenUiState.strokes?.forEach { points ->
                            if (points.size == 1) {
                                drawPoints(
                                    points = listOf(
                                        Offset(
                                            points.first().x * size.width,
                                            points.first().y * size.height
                                        )
                                    ),
                                    pointMode = PointMode.Points,
                                    color = strokeColour,
                                    strokeWidth = 8f,
                                    cap = StrokeCap.Round,
                                )
                            } else {
                                val path = Path().apply {
                                    moveTo(
                                        points.first().x * size.width,
                                        points.first().y * size.height
                                    )
                                    for (i in 1..<points.size) {
                                        lineTo(points[i].x * size.width, points[i].y * size.height)
                                    }
                                }
                                drawPath(
                                    path = path,
                                    color = strokeColour,
                                    style = Stroke(
                                        width = 8f,
                                        cap = StrokeCap.Round,
                                        join = StrokeJoin.Round
                                    )
                                )
                            }
                        }
                    }
                }

                Box(
                    modifier = Modifier
                        .padding(dimensionResource(R.dimen.content_padding))
                        .align(Alignment.TopStart)
                ) {
                    FilledIconButton(
                        onClick = onRemoveAllStrokes,
                        shape = IconButtonDefaults.extraSmallSquareShape,
                        modifier = Modifier
                            .size(IconButtonDefaults.extraSmallContainerSize())
                    ) {
                        Icon(Icons.Filled.Delete, contentDescription = "Remove all strokes")
                    }
                }

                Box(
                    modifier = Modifier
                        .padding(dimensionResource(R.dimen.content_padding))
                        .align(Alignment.TopEnd)
                ) {
                    FilledIconButton(
                        onClick = onRemoveLastStroke,
                        shape = IconButtonDefaults.extraSmallSquareShape,
                        modifier = Modifier
                            .size(IconButtonDefaults.extraSmallContainerSize())
                    ) {
                        Icon(
                            Icons.AutoMirrored.Filled.Undo,
                            contentDescription = "Remove last stroke"
                        )
                    }
                }
            }

            LazyRow(
                state = listState,
                contentPadding = PaddingValues(vertical = dimensionResource(R.dimen.content_padding)),
                horizontalArrangement = Arrangement.spacedBy(dimensionResource(R.dimen.row_spacing))
            ) {
                if (!handwritingScreenUiState.candidates.isNullOrEmpty()) {
                    items(handwritingScreenUiState.candidates) { candidate ->
                        Button(
                            onClick = { onCandidateSelected(candidate) },
                            shape = ButtonDefaults.shape
                        ) {
                            Text(text = candidate)
                        }
                    }
                }
            }

            Spacer(modifier = Modifier.weight(1f))

            Button(
                onClick = onDeleteLastCharacter,
                modifier = Modifier
                    .fillMaxWidth(),
                enabled = handwritingScreenUiState.searchText.isNotEmpty(),
                shape = ButtonDefaults.shape,
                colors = ButtonDefaults.filledTonalButtonColors(),
                contentPadding = PaddingValues(dimensionResource(R.dimen.wide_button_padding)),
            ) {
                Image(
                    imageVector = Icons.AutoMirrored.Filled.Backspace,
                    contentDescription = "Backspace",
                    colorFilter = ColorFilter.tint(MaterialTheme.colorScheme.onSurfaceVariant),
                )
            }

            Button(
                onClick = {
                    onDismissRequest()
                    onSearch(
                        handwritingScreenUiState.searchText
                    )
                },
                modifier = Modifier
                    .fillMaxWidth(),
                enabled = handwritingScreenUiState.searchText.isNotEmpty(),
                shape = ButtonDefaults.shape,
                colors = ButtonDefaults.filledTonalButtonColors(),
                contentPadding = PaddingValues(dimensionResource(R.dimen.wide_button_padding)),
            ) {
                AnimatedContent(
                    targetState = "Search for: ${handwritingScreenUiState.searchText}",
                    label = "Search button text",
                ) { text ->
                    Text(
                        text = text,
                        overflow = TextOverflow.Ellipsis,
                        maxLines = 1,
                        style = MaterialTheme.typography.bodyLarge,
                    )
                }
            }
        }
    }
}

@OptIn(ExperimentalMaterial3ExpressiveApi::class)
@Composable
private fun HandwritingValidatingModel(modifier: Modifier = Modifier) {
    Dialog(
        onDismissRequest = {},
    ) {
        Box(modifier = modifier.padding(horizontal = dimensionResource(R.dimen.content_padding))) {
            Card(
                shape = CardDefaults.elevatedShape,
            ) {
                Row(
                    modifier = Modifier.padding(dimensionResource(R.dimen.content_padding)),
                    horizontalArrangement = Arrangement.spacedBy(dimensionResource(R.dimen.row_spacing)),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    LoadingIndicator()
                    Text("Preparing handwriting model...")
                }
            }
        }
    }
}

@OptIn(ExperimentalMaterial3ExpressiveApi::class)
@Composable
private fun HandwritingDownloadingModel(modifier: Modifier = Modifier) {
    Dialog(
        onDismissRequest = {},
    ) {
        Box(modifier = modifier.padding(horizontal = dimensionResource(R.dimen.content_padding))) {
            Card(
                shape = CardDefaults.elevatedShape,
            ) {
                Row(
                    modifier = Modifier.padding(dimensionResource(R.dimen.content_padding)),
                    horizontalArrangement = Arrangement.spacedBy(dimensionResource(R.dimen.row_spacing)),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    LoadingIndicator()
                    Text("Downloading handwriting model...")
                }
            }
        }
    }
}

@Composable
private fun HandwritingError(
    error: String,
    onDismissRequest: () -> Unit,
    modifier: Modifier = Modifier
) {
    AlertDialog(
        onDismissRequest = onDismissRequest,
        confirmButton = { TextButton(onClick = onDismissRequest) { Text("OK") } },
        modifier = modifier,
        icon = {
            Icon(
                Icons.Filled.ErrorOutline,
                contentDescription = null,
                modifier = Modifier.size(AlertDialogDefaults.IconSize),
            )
        },
        title = { Text(text = "Couldn't recognize handwriting!") },
        text = { Text(text = error) },
    )
}

@OptIn(ExperimentalMaterial3Api::class)
@Preview(showBackground = true)
@Composable
fun HandwritingContentPreview() {
    CantoneseDictionaryTheme {
        HandwritingScreenContent(
            HandwritingScreenUiState(
                candidates = listOf(
                    "你",
                    "佢哋",
                    "婆婆媽媽",
                    "聽日",
                    "嗱嗱聲",
                    "明顯",
                    "邊牧犬"
                )
            ),
            onDismissRequest = {},
            onDragStart = { _ -> },
            onDrag = { _, _ -> },
            onDragEnd = {},
            onRemoveAllStrokes = {},
            onRemoveLastStroke = {},
            onDeleteLastCharacter = {},
            onCandidateSelected = { _ -> },
            onSearch = { _ -> })
    }
}
