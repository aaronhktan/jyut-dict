package com.aaronhktan.cantonesedictionary.ui.components.settings

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ArrowBackIosNew
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.dimensionResource
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import com.aaronhktan.cantonesedictionary.R
import com.aaronhktan.cantonesedictionary.ui.theme.CantoneseDictionaryTheme
import com.github.skydoves.colorpicker.compose.AlphaSlider
import com.github.skydoves.colorpicker.compose.AlphaTile
import com.github.skydoves.colorpicker.compose.BrightnessSlider
import com.github.skydoves.colorpicker.compose.ColorPickerController
import com.github.skydoves.colorpicker.compose.HsvColorPicker
import com.github.skydoves.colorpicker.compose.rememberColorPickerController

@Composable
fun ColourPickerDialog(
    initialColor: Color,
    onDismissRequest: () -> Unit,
    onFinish: (Color) -> Unit,
    modifier: Modifier = Modifier
) {
    val controller = rememberColorPickerController()

    Dialog(
        onDismissRequest = onDismissRequest,
    ) {
        Box(modifier = modifier.padding(horizontal = dimensionResource(R.dimen.content_padding))) {
            ColourPickerContent(controller, initialColor, onDismissRequest, onFinish)
        }
    }
}

@Composable
private fun ColourPickerContent(
    controller: ColorPickerController,
    initialColor: Color,
    onDismissRequest: () -> Unit,
    onFinish: (Color) -> Unit,
    modifier: Modifier = Modifier
) {
    var selectedColor by remember { mutableStateOf(Color.White) }

    Card(
        modifier = modifier,
        shape = MaterialTheme.shapes.extraLarge,
        colors = CardDefaults.cardColors(
            containerColor = MaterialTheme.colorScheme.surfaceContainerHigh,
        ),
    ) {
        Column(
            modifier = Modifier
                .padding(dimensionResource(R.dimen.content_padding))
                .fillMaxHeight(0.75f),
            verticalArrangement = Arrangement.spacedBy(dimensionResource(R.dimen.column_spacing)),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
            ) {
                IconButton(
                    onClick = onDismissRequest
                ) {
                    Icon(
                        imageVector = Icons.Filled.ArrowBackIosNew,
                        contentDescription = "Return to all settings",
                    )
                }
            }

            HsvColorPicker(
                modifier = Modifier
                    .fillMaxWidth(0.5f)
                    .fillMaxHeight(0.5f)
                    .padding(0.dp),
                controller = controller,
                onColorChanged = { colorEnvelope ->
                    selectedColor = colorEnvelope.color
                },
                onColorPickingFinished = { colorEnvelope ->
                    selectedColor = colorEnvelope.color
                    onFinish(selectedColor)
                },
                initialColor = initialColor,
            )
            AlphaSlider(
                modifier = Modifier
                    .fillMaxWidth(0.75f)
                    .height(35.dp),
                controller = controller,
                onColorChanged = { colorEnvelope ->
                    selectedColor = colorEnvelope.color
                },
                onFinish = {
                    onFinish(selectedColor)
                },
            )
            BrightnessSlider(
                modifier = Modifier
                    .fillMaxWidth(0.75f)
                    .height(35.dp),
                controller = controller,
                onColorChanged = { colorEnvelope ->
                    selectedColor = colorEnvelope.color
                },
                onFinish = {
                    onFinish(selectedColor)
                },
            )

            Spacer(
                modifier = Modifier
                    .size(30.dp)
                    .weight(1f)
            )

            AlphaTile(
                modifier = Modifier
                    .size(80.dp)
                    .clip(RoundedCornerShape(6.dp)),
                controller = controller
            )

            Spacer(
                modifier = Modifier
                    .size(30.dp)
                    .weight(1f)
            )
        }
    }
}

@Preview(showBackground = true)
@Composable
fun ColourPickerContentPreview() {
    CantoneseDictionaryTheme {
        ColourPickerContent(
            controller = rememberColorPickerController(),
            initialColor = Color.Green,
            onDismissRequest = {},
            onFinish = {}
        )
    }
}
