package de.harrybin.learnontheroad.core.designsystem

import android.graphics.BitmapFactory
import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.Box
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.produceState
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.File

/** Loads a local image file off the main thread; shows [placeholder] while loading or on failure. */
@Composable
fun FileImage(
    file: File?,
    contentDescription: String?,
    modifier: Modifier = Modifier,
    contentScale: ContentScale = ContentScale.Fit,
    placeholder: @Composable () -> Unit = {},
) {
    val bitmap by produceState<ImageBitmap?>(null, file) {
        value =
            file?.let {
                withContext(Dispatchers.IO) { runCatching { BitmapFactory.decodeFile(it.path)?.asImageBitmap() }.getOrNull() }
            }
    }
    val current = bitmap
    if (current != null) {
        Image(current, contentDescription, modifier, contentScale = contentScale)
    } else {
        Box(modifier) { placeholder() }
    }
}
