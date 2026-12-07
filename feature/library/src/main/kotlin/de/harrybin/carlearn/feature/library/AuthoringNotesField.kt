package de.harrybin.carlearn.feature.library

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import de.harrybin.carlearn.core.model.AuthoringNotes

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
        label = { Text("Hinweise zur Erstellung (optional)") },
        placeholder = { Text("z. B. Fokus auf Prüfungsfragen, mehr Praxisbeispiele, kurze Kapitel") },
        supportingText = {
            Text("${value.length} / ${AuthoringNotes.MAX_LENGTH}", style = MaterialTheme.typography.labelSmall)
        },
        minLines = 2,
        maxLines = 6,
        enabled = enabled,
        modifier = modifier.testTag("authoringNotes"),
    )
}
