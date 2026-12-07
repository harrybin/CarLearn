package de.harrybin.carlearn

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.work.WorkInfo
import de.harrybin.carlearn.feature.library.AuthoringNotesField
import java.util.UUID

@Composable
fun StudioScreen(
    state: StudioUiState,
    jobs: List<StudioWork>,
    onPairing: (String) -> Unit,
    onUrl: (String) -> Unit,
    onPair: () -> Unit,
    onScan: () -> Unit,
    onConfirmPairing: () -> Unit,
    onDismissPairing: () -> Unit,
    onSubmit: () -> Unit,
    onPreview: () -> Unit,
    onModels: () -> Unit,
    onModel: (String?) -> Unit,
    onLanguage: (String) -> Unit,
    onInstructions: (String) -> Unit,
    onFile: () -> Unit,
    onCancel: (UUID) -> Unit,
    onRetry: (StudioWork) -> Unit,
    onBack: () -> Unit,
    onDelegateHermes: (() -> Unit)? = null,
) {
    Scaffold { padding ->
        Column(
            Modifier.padding(padding).verticalScroll(rememberScrollState()).padding(24.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp),
        ) {
            TextButton(onClick = onBack) { Text("Zur Bibliothek") }
            Text("Kurs am PC erstellen", style = MaterialTheme.typography.headlineMedium)
            if (onDelegateHermes != null) {
                OutlinedButton(onClick = onDelegateHermes, enabled = !state.busy, modifier = Modifier.fillMaxWidth()) {
                    Text("Stattdessen an Hermes (NAS) delegieren")
                }
            }
            Text(
                "CarLearn Studio auf dem PC im selben WLAN starten und den angezeigten QR-Code direkt hier scannen. " +
                    "Eine separate Scanner-App ist nicht nötig.",
            )
            state.pairedHost?.let { Text("Gekoppelt mit $it", color = MaterialTheme.colorScheme.primary) }
            state.outboxStatus?.let { Text("Vom PC: $it", style = MaterialTheme.typography.bodySmall) }
            Button(onClick = onScan, enabled = !state.busy, modifier = Modifier.fillMaxWidth()) {
                Text(if (state.pairedHost == null) "QR-Code scannen" else "Neu koppeln: QR-Code scannen")
            }
            state.pairingError?.let { Text(it, color = MaterialTheme.colorScheme.error) }
            var manual by rememberSaveable { mutableStateOf(false) }
            TextButton(onClick = { manual = !manual }, enabled = !state.busy) { Text("Code manuell einfügen") }
            if (manual || state.pairingCode.isNotBlank()) {
                OutlinedTextField(
                    value = state.pairingCode,
                    onValueChange = onPairing,
                    label = { Text("Pairing-Code") },
                    visualTransformation = PasswordVisualTransformation(),
                    modifier = Modifier.fillMaxWidth(),
                    enabled = !state.busy,
                    singleLine = true,
                )
                Button(onClick = onPair, enabled = !state.busy && state.pairingCode.isNotBlank()) { Text("Studio sicher koppeln") }
            }
            state.pendingPairing?.let { pending ->
                AlertDialog(
                    onDismissRequest = onDismissPairing,
                    title = { Text("Mit diesem Studio koppeln?") },
                    text = {
                        Text(
                            "Host: ${pending.host}:${pending.port}\nFingerprint: ${pending.fingerprintShort}\n\n" +
                                "Der Fingerprint muss mit der Anzeige im Studio übereinstimmen. Die bisherige Kopplung wird ersetzt.",
                        )
                    },
                    confirmButton = { TextButton(onClick = onConfirmPairing) { Text("Koppeln") } },
                    dismissButton = { TextButton(onClick = onDismissPairing) { Text("Abbrechen") } },
                )
            }
            OutlinedTextField(
                value = state.url,
                onValueChange = onUrl,
                label = { Text("Microsoft-Learn-URL") },
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri),
                modifier = Modifier.fillMaxWidth(),
                enabled = !state.busy,
            )
            Text("KI-Modell: ${state.models.firstOrNull { it.id == state.model }?.name ?: "Studio-Standard"}")
            Text(
                "Hörbuchsprache: ${when (state.language) {
                    "de" -> "Deutsch"
                    "en" -> "Englisch"
                    else -> "Bitte wählen"
                }}",
            )
            TextButton(onClick = { onLanguage("de") }, enabled = !state.busy) { Text("Deutsch") }
            TextButton(onClick = { onLanguage("en") }, enabled = !state.busy) { Text("English") }
            if (state.url.isNotBlank() && state.language == null) {
                Text("Diese URL enthält keine unterstützte Learn-Sprache. Bitte Deutsch oder Englisch wählen.")
            }
            TextButton(onClick = onModels, enabled = !state.busy && state.pairedHost != null) { Text("Verfügbare Modelle laden") }
            if (state.models.isNotEmpty()) {
                TextButton(onClick = { onModel(null) }) { Text("Studio-Standard verwenden") }
                state.models.forEach { model ->
                    TextButton(onClick = { onModel(model.id) }) { Text(model.name) }
                }
            }
            Button(
                onClick = onPreview,
                enabled = !state.busy && state.pairedHost != null && state.url.isNotBlank() && state.language != null,
            ) { Text("Kursvorschau laden") }
            state.preview?.let { preview ->
                Text(preview.title, style = MaterialTheme.typography.titleLarge)
                Text("${preview.chapterCount} Kapitel · ca. ${kotlin.math.ceil(preview.estimatedDurationMinutes).toInt()} Minuten")
                Text("Hörzeit ist eine Studio-Schätzung.", style = MaterialTheme.typography.bodySmall)
                preview.units.forEachIndexed { index, unit -> Text("${index + 1}. ${unit.title}") }
                if (preview.skills.isNotEmpty()) {
                    Text("Lernziele", style = MaterialTheme.typography.titleMedium)
                    preview.skills.forEach { Text(it) }
                }
            }
            AuthoringNotesField(
                value = state.instructions,
                onValueChange = onInstructions,
                enabled = !state.busy,
                modifier = Modifier.fillMaxWidth(),
            )
            Button(
                onClick = onSubmit,
                enabled = !state.busy && state.pairedHost != null && state.preview != null,
            ) {
                Text("Hörbuch im Studio erzeugen")
            }
            TextButton(onClick = onFile, enabled = !state.busy && state.pairedHost != null) { Text("Signierte .clpkg-Datei öffnen") }
            Text(
                "Dateien werden nur mit dem Signaturschlüssel des gekoppelten Studios angenommen.",
                style = MaterialTheme.typography.bodySmall,
            )
            if (state.busy) {
                CircularProgressIndicator()
                Text(state.busyMessage)
            }
            state.error?.let { Text(it, color = MaterialTheme.colorScheme.error) }
            jobs.sortedByDescending { it.request?.createdAt ?: 0 }.forEach { entry ->
                val job = entry.info
                val terminal = job.state.isFinished
                val message =
                    if (terminal) {
                        job.outputData.getString("message")
                            ?: if (job.state == WorkInfo.State.CANCELLED) "Auftrag abgebrochen" else "Auftrag beendet"
                    } else {
                        job.progress.getString("message") ?: "Wartet auf Ausführung / Netzwerk"
                    }
                Text(
                    message,
                    color =
                        if (job.state ==
                            WorkInfo.State.FAILED
                        ) {
                            MaterialTheme.colorScheme.error
                        } else {
                            MaterialTheme.colorScheme.onSurface
                        },
                )
                if (!terminal) {
                    val progress = job.progress.getFloat("progress", -1f)
                    if (progress in 0f..1f) LinearProgressIndicator(progress = { progress }, modifier = Modifier.fillMaxWidth())
                    TextButton(onClick = { onCancel(job.id) }) { Text("In App abbrechen") }
                } else if (job.state == WorkInfo.State.FAILED || job.state == WorkInfo.State.CANCELLED) {
                    if (StudioViewModel.OUTBOX_TAG in job.tags) {
                        Text("Am PC erneut „An Handy senden“ wählen.", style = MaterialTheme.typography.bodySmall)
                    } else if (entry.request?.file == null) {
                        TextButton(onClick = { onRetry(entry) }, enabled = !state.busy) { Text("Erneut versuchen") }
                    } else {
                        TextButton(onClick = onFile, enabled = !state.busy) { Text("Datei erneut öffnen") }
                    }
                }
            }
        }
    }
}
