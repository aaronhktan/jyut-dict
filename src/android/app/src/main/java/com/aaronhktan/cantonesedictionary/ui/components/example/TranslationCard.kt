package com.aaronhktan.cantonesedictionary.ui.components.example

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.material3.Card
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.dimensionResource
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import com.aaronhktan.cantonesedictionary.R
import com.aaronhktan.cantonesedictionary.logic.example.Translation
import com.aaronhktan.cantonesedictionary.logic.example.TranslationSet
import com.aaronhktan.cantonesedictionary.ui.theme.CantoneseDictionaryTheme

@Composable
fun TranslationCard(
    translationSet: TranslationSet,
    modifier: Modifier = Modifier
) {
    Card(modifier = modifier) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
        ) {
            Text(
                text = "Translations (${translationSet.source})",
                modifier = Modifier
                    .background(
                        color = MaterialTheme.colorScheme.surfaceContainerHigh,
                        shape = RoundedCornerShape(topEnd = 0.dp, bottomEnd = 0.dp)
                    )
                    .fillMaxWidth()
                    .padding(
                        dimensionResource(R.dimen.content_padding),
                    ),
                color = MaterialTheme.colorScheme.onSurface,
                style = MaterialTheme.typography.titleSmall,
            )

            Surface(
                color = MaterialTheme.colorScheme.surfaceContainer,
                modifier = Modifier
                    .background(
                        // This has no effect but must be passed in anyway to prevent a weird white box
                        color = MaterialTheme.colorScheme.surfaceContainer,
                        shape = RoundedCornerShape(topEnd = 0.dp, bottomEnd = 0.dp)
                    )
                    .fillMaxWidth()
                    .padding(
                        dimensionResource(R.dimen.content_padding),
                    ),
            ) {
                Column(
                    verticalArrangement = Arrangement.spacedBy(
                        dimensionResource(R.dimen.column_spacing)
                    ),
                ) {
                    translationSet.translations.forEachIndexed { index, translation ->
                        Row {
                            Text(
                                text = (index + 1).toString(),
                                modifier = Modifier
                                    .width(dimensionResource(R.dimen.number_width)),
                                color = MaterialTheme.colorScheme.secondary,
                                style = MaterialTheme.typography.bodyMedium,
                            )

                            TranslationView(translation)
                        }
                    }
                }
            }

        }
    }
}

@Composable
private fun TranslationView(
    translation: Translation,
    modifier: Modifier = Modifier
) {
    Column(modifier = modifier) {
        SelectionContainer {
            Text(
                text = translation.content,
                color = MaterialTheme.colorScheme.onSurface,
                style = MaterialTheme.typography.bodyMedium,
            )
        }
    }
}

@Preview(showBackground = true)
@Composable
fun DefinitionCardPreview() {
    val translation = Translation(
        content = "There have been days of heavy raining in Tsingyün (A city in Guangdong), and the situation of flooding is pressing.",
        language = "eng",
        directTarget = true
    )

    val translationSet = TranslationSet(
        source = "粵典—words.hk",
        translations = listOf(translation)
    )

    CantoneseDictionaryTheme {
        TranslationCard(
            translationSet = translationSet
        )
    }
}