package de.harrybin.carlearn.feature.library

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import de.harrybin.carlearn.core.hermes.HermesController
import de.harrybin.carlearn.core.hermes.HermesErrorKind
import de.harrybin.carlearn.core.hermes.HermesErrors
import de.harrybin.carlearn.core.hermes.HermesLanguages
import de.harrybin.carlearn.core.hermes.HermesPackageItem
import de.harrybin.carlearn.core.hermes.HermesUiState
import de.harrybin.carlearn.core.hermes.RemoteJob

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun HermesScreen(
    state: HermesUiState,
    actions: HermesController,
    onBack: () -> Unit,
    initialUrl: String = "",
) {
    var editing by rememberSaveable { mutableStateOf(false) }
    LaunchedEffect(state.connectionVersion) { if (state.connectionVersion > 0) editing = false }
    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text("Hermes") },
                navigationIcon = { IconButton(onClick = onBack) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Zurück") } },
            )
        },
    ) { padding ->
        // Stable keys: inserting the progress/message rows must not move the form to a new slot and reset its fields.
        LazyColumn(
            contentPadding = PaddingValues(start = 16.dp, end = 16.dp, top = padding.calculateTopPadding(), bottom = 32.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
            modifier = Modifier.testTag("hermes"),
        ) {
            if (state.busy) item(key = "busy") { LinearProgressIndicator(Modifier.fillMaxWidth()) }
            state.message?.let { text -> item(key = "message") { Text(text, style = MaterialTheme.typography.bodyMedium) } }
            if (!state.connected || editing) {
                item(key = "connect-form") {
                    ConnectForm(state, onCancel = if (state.connected) ({ editing = false }) else null, onConnect = actions::connect)
                }
            } else {
                item(key = "connection") {
                    ConnectionCard(
                        state,
                        onEdit = { editing = true },
                        onTest = actions::test,
                        onDisconnect = actions::disconnect,
                    )
                }
                item(key = "new-package") {
                    NewPackageCard(enabled = !state.busy, initialUrl = initialUrl, onCreate = actions::createPackage)
                }
                state.activeJob?.let { job -> item(key = "job") { JobCard(job, onCancel = actions::cancelJob) } }
                item(key = "packages-title") { Text("Lernpakete auf Hermes", style = MaterialTheme.typography.titleMedium) }
                if (state.packages.isEmpty()) {
                    item(
                        key = "packages-empty",
                    ) { Text("Noch keine Pakete. Schick Hermes eine Microsoft-Learn-URL.") }
                }
                items(state.packages, key = { it.remote.id }) { item -> PackageRow(item, enabled = !state.busy) { actions.install(item) } }
            }
        }
    }
    state.keyChange?.let { change ->
        AlertDialog(
            onDismissRequest = actions::dismissMessage,
            title = { Text("Signaturschlüssel geändert") },
            text = {
                Text(
                    "${change.message}\n\nBisher: ${short(change.pinnedFingerprint)}\nNeu: ${short(change.newFingerprint)}",
                )
            },
            confirmButton = { TextButton(onClick = actions::confirmNewKey) { Text("Neuem Schlüssel vertrauen") } },
            dismissButton = { TextButton(onClick = actions::dismissMessage) { Text("Abbrechen") } },
        )
    }
}

@Composable
private fun ConnectForm(
    state: HermesUiState,
    onCancel: (() -> Unit)?,
    onConnect: (String, String, String) -> Unit,
) {
    var url by rememberSaveable(state.formUrl) { mutableStateOf(state.formUrl) }
    var user by rememberSaveable(state.formUser) { mutableStateOf(state.formUser) }
    var password by rememberSaveable { mutableStateOf("") }
    val enabled = !state.connecting
    Card(Modifier.fillMaxWidth().testTag("hermes-connect-form")) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text("Mit Hermes verbinden", style = MaterialTheme.typography.titleMedium)
            Text(
                "Adresse des Hermes-Dashboards (https, z. B. über Tailscale) und dein Dashboard-Login.",
                style = MaterialTheme.typography.bodySmall,
            )
            OutlinedTextField(
                url,
                { url = it },
                label = { Text("Adresse") },
                singleLine = true,
                enabled = enabled,
                isError = state.connectError?.kind in URL_ERRORS,
                supportingText =
                    if (HermesErrors.pathHasUppercase(url)) {
                        { Text("Achtung: Großbuchstaben im Pfad – der Pfad ist meist klein, z. B. /hermes/.") }
                    } else {
                        null
                    },
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri),
                modifier = Modifier.fillMaxWidth(),
            )
            OutlinedTextField(
                user,
                { user = it },
                label = { Text("Benutzer") },
                singleLine = true,
                enabled = enabled,
                modifier = Modifier.fillMaxWidth(),
            )
            OutlinedTextField(
                password,
                { password = it },
                label = { Text("Passwort") },
                singleLine = true,
                enabled = enabled,
                isError = state.connectError?.kind == HermesErrorKind.AUTH,
                visualTransformation = PasswordVisualTransformation(),
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password),
                modifier = Modifier.fillMaxWidth(),
            )
            state.connectError?.let { problem ->
                Text(
                    problem.message,
                    color = MaterialTheme.colorScheme.error,
                    style = MaterialTheme.typography.bodyMedium,
                    modifier = Modifier.testTag("hermes-connect-error"),
                )
            }
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp), verticalAlignment = Alignment.CenterVertically) {
                Button(
                    onClick = { onConnect(url, user, password) },
                    enabled = enabled && url.trim().length > "https://".length && user.isNotBlank() && password.isNotEmpty(),
                ) { Text(if (state.connecting) "Verbinde …" else "Verbinden") }
                if (state.connecting) CircularProgressIndicator(Modifier.size(24.dp), strokeWidth = 3.dp)
                if (onCancel != null && enabled) TextButton(onClick = onCancel) { Text("Abbrechen") }
            }
        }
    }
}

private val URL_ERRORS =
    setOf(
        HermesErrorKind.NOT_FOUND,
        HermesErrorKind.TLS,
        HermesErrorKind.UNKNOWN_HOST,
        HermesErrorKind.UNREACHABLE,
        HermesErrorKind.TIMEOUT,
    )

@Composable
private fun ConnectionCard(
    state: HermesUiState,
    onEdit: () -> Unit,
    onTest: () -> Unit,
    onDisconnect: () -> Unit,
) {
    Card(Modifier.fillMaxWidth().testTag("hermes-connected")) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Icon(Icons.Filled.CheckCircle, contentDescription = null, tint = MaterialTheme.colorScheme.primary)
                Text(connectedLabel(state), style = MaterialTheme.typography.titleSmall)
            }
            Text(state.baseUrl.orEmpty(), style = MaterialTheme.typography.bodySmall)
            Text("Schlüssel: ${short(state.fingerprint.orEmpty())}", style = MaterialTheme.typography.bodySmall)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedButton(onClick = onTest, enabled = !state.busy) { Text("Testen") }
                TextButton(onClick = onEdit, enabled = !state.busy) { Text("Ändern") }
                TextButton(onClick = onDisconnect) { Text("Trennen") }
            }
        }
    }
}

internal fun connectedLabel(state: HermesUiState): String = "Verbunden als ${state.username} @ ${state.host}"

@Composable
private fun NewPackageCard(
    enabled: Boolean,
    initialUrl: String,
    onCreate: (String, String?, String?) -> Unit,
) {
    var url by rememberSaveable(initialUrl) { mutableStateOf(initialUrl) }
    var notes by rememberSaveable { mutableStateOf("") }
    var chosen by rememberSaveable { mutableStateOf<String?>(null) }
    val detected = HermesLanguages.detect(url)
    val language = chosen ?: detected
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text("Neues Lernpaket", style = MaterialTheme.typography.titleMedium)
            OutlinedTextField(
                url,
                { url = it },
                label = { Text("Microsoft-Learn-URL") },
                singleLine = true,
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri),
                modifier = Modifier.fillMaxWidth(),
            )
            Text(
                if (detected == null) "Sprache wählen:" else "Sprache (aus der URL erkannt):",
                style = MaterialTheme.typography.bodySmall,
            )
            Row {
                HermesLanguages.SUPPORTED.forEach { (code, label) ->
                    Row(
                        Modifier.selectable(selected = language == code, onClick = { chosen = code }).padding(end = 16.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        RadioButton(selected = language == code, onClick = { chosen = code })
                        Text(label)
                    }
                }
            }
            AuthoringNotesField(notes, { notes = it }, enabled = enabled, modifier = Modifier.fillMaxWidth())
            Button(onClick = { onCreate(url, language, notes) }, enabled = enabled && url.startsWith("https://") && language != null) {
                Text("Auf Hermes erstellen")
            }
        }
    }
}

@Composable
private fun JobCard(
    job: RemoteJob,
    onCancel: () -> Unit,
) {
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Text(job.title ?: job.url, style = MaterialTheme.typography.titleSmall)
            Text(jobLabel(job), style = MaterialTheme.typography.bodySmall)
            if (!job.isFinished) {
                LinearProgressIndicator(progress = { job.progress.toFloat().coerceIn(0f, 1f) }, modifier = Modifier.fillMaxWidth())
                TextButton(onClick = onCancel) { Text("Abbrechen") }
            }
        }
    }
}

@Composable
private fun PackageRow(
    item: HermesPackageItem,
    enabled: Boolean,
    onInstall: () -> Unit,
) {
    Card(Modifier.fillMaxWidth()) {
        Row(Modifier.padding(16.dp), verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text(item.remote.title, style = MaterialTheme.typography.titleSmall)
                Text(
                    "${item.remote.chapterCount} Kapitel · ${formatDuration(item.remote.durationMs)} · ${item.remote.language}",
                    style = MaterialTheme.typography.bodySmall,
                )
            }
            if (item.installed) {
                Text("installiert", style = MaterialTheme.typography.labelMedium)
            } else {
                Button(onClick = onInstall, enabled = enabled) { Text("Laden") }
            }
        }
    }
}

internal fun jobLabel(job: RemoteJob): String =
    when (job.state) {
        "queued" -> "Wartet …"
        "running" -> "${(job.progress * 100).toInt()} % · ${job.message.ifBlank { job.stage }}"
        "succeeded" -> "Fertig – wird geladen"
        "cancelled" -> "Abgebrochen"
        else -> "Fehlgeschlagen: ${job.error ?: job.message}"
    }

internal fun short(fingerprint: String): String = fingerprint.take(16).chunked(4).joinToString(" ")
