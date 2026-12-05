package com.aaronhktan.cantonesedictionary.ui.components.example

import androidx.activity.ComponentActivity
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ArrowBackIosNew
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import com.aaronhktan.cantonesedictionary.logic.example.Example

@Composable
fun ExampleList(
    exampleScreenUiState: ExampleScreenUiState,
    onNavToExample: (Example) -> Unit,
    modifier: Modifier = Modifier
) {
    val context = LocalContext.current
    val activity = context as? ComponentActivity

    Scaffold(
        modifier = modifier,
        topBar = {
            TopAppBar(
                title = {},
                navigationIcon = {
                    IconButton(onClick = { activity?.onBackPressedDispatcher?.onBackPressed() }) {
                        Icon(
                            imageVector = Icons.Filled.ArrowBackIosNew,
                            contentDescription = "Return to search results",
                        )
                    }
                },
            )
        }
    ) { paddingValues ->
        if (exampleScreenUiState.examples != null) {
            LazyColumn(modifier = Modifier.padding(paddingValues)) {
                items(exampleScreenUiState.examples, key = { it.hashCode() }) { example ->
                    ExampleRow(
                        example,
                        exampleScreenUiState,
                        Modifier
                            .clickable(
                                onClick = { onNavToExample(example) }
                            )
                    )
                }
            }
        }
    }
}