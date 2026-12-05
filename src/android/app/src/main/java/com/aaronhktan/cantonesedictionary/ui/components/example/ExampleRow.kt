package com.aaronhktan.cantonesedictionary.ui.components.example

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.dimensionResource
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.tooling.preview.Preview
import com.aaronhktan.cantonesedictionary.R
import com.aaronhktan.cantonesedictionary.data.local.LocalLanguageDataProvider
import com.aaronhktan.cantonesedictionary.logic.example.Example
import com.aaronhktan.cantonesedictionary.logic.example.Translation
import com.aaronhktan.cantonesedictionary.logic.example.TranslationSet
import com.aaronhktan.cantonesedictionary.ui.components.utils.getContrastingColour
import com.aaronhktan.cantonesedictionary.ui.theme.CantoneseDictionaryTheme

@Composable
fun ExampleRow(
    example: Example,
    exampleScreenUiState: ExampleScreenUiState,
    modifier: Modifier = Modifier
) {
    Column(
        modifier = modifier
            .padding(
                horizontal = dimensionResource(R.dimen.content_padding),
                vertical = dimensionResource(R.dimen.content_padding)
            )
    ) {
        val backgroundColour =
            LocalLanguageDataProvider.iso693ToColour[example.sourceLanguage] ?: Color.Gray
        Text(
            text = LocalLanguageDataProvider.iso693ToLanguageName[example.sourceLanguage]
                ?: "Other",
            modifier = Modifier
                .background(
                    color = backgroundColour,
                    shape = RoundedCornerShape(50)
                )
                .padding(
                    horizontal = dimensionResource(R.dimen.language_capsule_padding_horizontal),
                    vertical = dimensionResource(R.dimen.language_capsule_padding_vertical)
                ),
            color = getContrastingColour(backgroundColour),
            style = MaterialTheme.typography.bodyMedium
        )
        Text(
            text = example.getCharacters(
                options = exampleScreenUiState.entryCharactersOptions,
            ),
            style = MaterialTheme.typography.headlineSmall,
            overflow = TextOverflow.Ellipsis,
            maxLines = 1,
        )
        val phonetic = example.getPhonetic(
            options = exampleScreenUiState.previewPhoneticOptions,
            cantoneseOptions = exampleScreenUiState.previewCantonesePhoneticOptions,
            mandarinOptions = exampleScreenUiState.previewMandarinPhoneticOptions,
        )
        Text(
            text = phonetic.ifEmpty { "-" },
            color = MaterialTheme.colorScheme.secondary,
            style = MaterialTheme.typography.bodyMedium,
            overflow = TextOverflow.Ellipsis,
            maxLines = 1,
        )
        Text(
            text = example.getTranslationSnippet(),
            style = MaterialTheme.typography.bodyMedium,
            overflow = TextOverflow.Ellipsis,
            maxLines = 1,
        )
    }
}

@Preview(showBackground = true)
@Composable
fun ExampleRowPreview() {
    val translation = Translation(
        content = "I can't get the charcoal-grilled egg waffles from that shop out of my mind. I really wish for a chance to try it again.",
        language = "eng",
        directTarget = true
    )
    val translationSet = TranslationSet(
        source = "粵典—words.hk",
        translations = listOf(translation)
    )
    val example = Example(
        sourceLanguage = "yue",
        traditional = "我對嗰檔炭燒雞蛋仔念念不忘，好想揾機會去食多次。",
        simplified = "我对\uD842\uDFB6档炭烧鸡蛋仔念念不忘，好想揾机会去食多次。",
        jyutping = "ngo5 deoi3 go2 dong3 taan3 siu1 gai1 daan6 zai2 nim6 nim6 bat1 mong4, hou2 soeng2 wan2 gei1 wui6 heoi3 sik6 do1 ci3.",
        pinyin = "",
        translations = listOf(translationSet),
    )

    CantoneseDictionaryTheme {
        ExampleRow(example, ExampleScreenUiState())
    }
}