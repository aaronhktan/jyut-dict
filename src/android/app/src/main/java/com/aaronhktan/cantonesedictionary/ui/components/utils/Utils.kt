package com.aaronhktan.cantonesedictionary.ui.components.utils

import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.toArgb
import com.aaronhktan.cantonesedictionary.logic.entry.CantoneseOptions
import com.aaronhktan.cantonesedictionary.logic.entry.MandarinOptions
import kotlinx.serialization.KSerializer
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.builtins.SetSerializer
import kotlinx.serialization.descriptors.PrimitiveKind
import kotlinx.serialization.descriptors.PrimitiveSerialDescriptor
import kotlinx.serialization.descriptors.SerialDescriptor
import kotlinx.serialization.encoding.Decoder
import kotlinx.serialization.encoding.Encoder
import kotlinx.serialization.serializer
import java.util.EnumSet

fun getContrastingColour(backgroundColour: Color): Color {
    val brightness =
        backgroundColour.red * 0.299 + backgroundColour.green * 0.587 + backgroundColour.blue * 0.114
    return if (brightness > 0.65) Color.Black else Color.White
}

inline fun <reified E : Enum<E>> enumSetSerializer(): KSerializer<EnumSet<E>> =
    object : KSerializer<EnumSet<E>> {
        private val delegate = SetSerializer(serializer<E>())
        override val descriptor: SerialDescriptor = delegate.descriptor

        override fun serialize(encoder: Encoder, value: EnumSet<E>) =
            delegate.serialize(encoder, value)

        override fun deserialize(decoder: Decoder): EnumSet<E> {
            val set = delegate.deserialize(decoder)
            return if (set.isEmpty()) EnumSet.noneOf(E::class.java)
            else EnumSet.copyOf(set)
        }
    }

object CantoneseOptionsEnumSetSerializer :
    KSerializer<EnumSet<CantoneseOptions>> by enumSetSerializer()

object MandarinOptionsEnumSetSerializer :
    KSerializer<EnumSet<MandarinOptions>> by enumSetSerializer()

object ColorSerializer : KSerializer<Color> {
    override val descriptor: SerialDescriptor =
        PrimitiveSerialDescriptor("Color", PrimitiveKind.STRING)

    override fun serialize(encoder: Encoder, value: Color) {
        val argb = value.toArgb()
        encoder.encodeString("#%08X".format(argb))
    }

    override fun deserialize(decoder: Decoder): Color {
        return Color(decoder.decodeString().drop(1).toLong(16).toULong().toLong())
    }
}

object ColorListSerializer : KSerializer<List<Color>> by
ListSerializer(ColorSerializer)