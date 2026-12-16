package com.aaronhktan.cantonesedictionary.ui.components.shared

import android.content.ClipData
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.height
import androidx.compose.material3.DropdownMenuGroup
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.DropdownMenuPopup
import androidx.compose.material3.MenuAnchorPosition
import androidx.compose.material3.MenuDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.ClipEntry
import androidx.compose.ui.platform.LocalClipboard
import com.aaronhktan.cantonesedictionary.data.datastore.Defaults
import com.aaronhktan.cantonesedictionary.logic.entry.CantoneseOptions
import com.aaronhktan.cantonesedictionary.logic.entry.Entry
import com.aaronhktan.cantonesedictionary.logic.entry.EntryCharactersOptions
import com.aaronhktan.cantonesedictionary.logic.entry.EntryColourPhoneticType
import com.aaronhktan.cantonesedictionary.logic.entry.MandarinOptions
import kotlinx.coroutines.launch

@Composable
fun CopyMenu(
    entry: Entry,
    expanded: Boolean,
    onCopyMenuDismissed: (Boolean) -> Unit,
    modifier: Modifier = Modifier
) {
    val scope = rememberCoroutineScope()
    val clipboardManager = LocalClipboard.current

    val charactersGroup: Map<String, EntryCharactersOptions> = mapOf(
        "Copy Traditional Chinese" to EntryCharactersOptions.ONLY_TRADITIONAL,
        "Copy Simplified Chinese" to EntryCharactersOptions.ONLY_SIMPLIFIED
    )
    val cantoneseGroup: Map<String, CantoneseOptions> = mapOf(
        "Copy Jyutping" to CantoneseOptions.RAW_JYUTPING,
        "Copy Yale" to CantoneseOptions.PRETTY_YALE,
        "Copy Cantonese IPA" to CantoneseOptions.CANTONESE_IPA
    )
    val mandarinGroup: Map<String, MandarinOptions> = mapOf(
        "Copy Pinyin" to MandarinOptions.PRETTY_PINYIN,
        "Copy Pinyin with digits" to MandarinOptions.NUMBERED_PINYIN,
        "Copy Zhuyin" to MandarinOptions.ZHUYIN,
        "Copy Mandarin IPA" to MandarinOptions.MANDARIN_IPA,
    )

    DropdownMenuPopup(
        expanded = expanded,
        onDismissRequest = { onCopyMenuDismissed(false) },
        modifier = modifier,
        popupPositionProvider = MenuDefaults.rememberDropdownMenuPopupPositionProvider(
            dropdownMenuAnchorPosition = MenuAnchorPosition.Below
        ),
    ) {
        DropdownMenuGroup(
            shapes = MenuDefaults.groupShape(0, 3),
            containerColor = MenuDefaults.groupVibrantContainerColor,
        ) {
            charactersGroup.forEach { (label, option) ->
                DropdownMenuItem(
                    text = { Text(label) },
                    onClick = {
                        scope.launch {
                            clipboardManager.setClipEntry(
                                ClipEntry(
                                    ClipData.newPlainText(
                                        "",
                                        entry.getCharactersNoSecondary(
                                            options = option,
                                            useColours = false,
                                            colourPhoneticType = EntryColourPhoneticType.NONE,
                                            jyutpingToneColours = Defaults.jyutpingToneColours,
                                            pinyinToneColours = Defaults.pinyinToneColours,
                                        )
                                    )
                                )
                            )
                        }
                        onCopyMenuDismissed(false)
                    },
                    colors = MenuDefaults.itemVibrantColors(),
                )
            }
        }

        Spacer(
            modifier = Modifier.height(MenuDefaults.GroupSpacing)
        )

        DropdownMenuGroup(
            shapes = MenuDefaults.groupShape(1, 3),
            containerColor = MenuDefaults.groupVibrantContainerColor,
        ) {
            cantoneseGroup.forEach { (label, option) ->
                DropdownMenuItem(
                    text = { Text(label) },
                    onClick = {
                        scope.launch {
                            clipboardManager.setClipEntry(
                                ClipEntry(
                                    ClipData.newPlainText(
                                        "",
                                        entry.getCantonesePhonetic(option)
                                    )
                                )
                            )
                        }
                        onCopyMenuDismissed(false)
                    },
                    colors = MenuDefaults.itemVibrantColors(),
                )
            }
        }

        Spacer(
            modifier = Modifier.height(MenuDefaults.GroupSpacing)
        )

        DropdownMenuGroup(
            shapes = MenuDefaults.groupShape(2, 3),
            containerColor = MenuDefaults.groupVibrantContainerColor,
        ) {
            mandarinGroup.forEach { (label, option) ->
                DropdownMenuItem(
                    text = { Text(label) },
                    onClick = {
                        scope.launch {
                            clipboardManager.setClipEntry(
                                ClipEntry(
                                    ClipData.newPlainText(
                                        "",
                                        entry.getMandarinPhonetic(option)
                                    )
                                )
                            )
                        }
                        onCopyMenuDismissed(false)
                    },
                    colors = MenuDefaults.itemVibrantColors(),
                )
            }
        }
    }
}