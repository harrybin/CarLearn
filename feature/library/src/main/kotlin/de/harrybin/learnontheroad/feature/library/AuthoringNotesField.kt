package de.harrybin.learnontheroad.feature.library

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import de.harrybin.learnontheroad.core.model.AuthoringNotes

/** Optional free-text notes for course production, shared by the PC (Studio) and Hermes (NAS) order forms. */
@Composable
fun AuthoringNotesField(
    value: String,
    onValueChange: (String) -> Unit,
    enabled: Boolean,
    modifier: Modifier = Modifier,
) {
    OutlinedTextField(
        value = value,
        onValueChange = { onValueChange(it.take(AuthoringNotes.MAX_LENGTH)) },
        label = { Text(stringResource(R.string.authoring_notes_label)) },
        placeholder = { Text(stringResource(R.string.authoring_notes_placeholder)) },
        supportingText = {
            Text("${value.length} / ${AuthoringNotes.MAX_LENGTH}", style = MaterialTheme.typography.labelSmall)
        },
        minLines = 2,
        maxLines = 6,
        enabled = enabled,
        modifier = modifier.testTag("authoringNotes"),
    )
}
