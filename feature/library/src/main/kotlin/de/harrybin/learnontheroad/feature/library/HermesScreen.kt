package de.harrybin.learnontheroad.feature.library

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
import androidx.compose.ui.res.pluralStringResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import de.harrybin.learnontheroad.core.designsystem.asString
import de.harrybin.learnontheroad.core.hermes.HermesController
import de.harrybin.learnontheroad.core.hermes.HermesErrorKind
import de.harrybin.learnontheroad.core.hermes.HermesErrors
import de.harrybin.learnontheroad.core.hermes.HermesLanguages
import de.harrybin.learnontheroad.core.hermes.HermesPackageItem
import de.harrybin.learnontheroad.core.hermes.HermesUiState
import de.harrybin.learnontheroad.core.hermes.RemoteJob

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
                title = { Text(stringResource(R.string.hermes_ui_title)) },
                navigationIcon = {
                    IconButton(
                        onClick = onBack,
                    ) { Icon(Icons.AutoMirrored.Filled.ArrowBack, stringResource(R.string.hermes_ui_back)) }
                },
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
            state.message?.let { text -> item(key = "message") { Text(text.asString(), style = MaterialTheme.typography.bodyMedium) } }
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
                item(
                    key = "packages-title",
                ) { Text(stringResource(R.string.hermes_ui_packages_title), style = MaterialTheme.typography.titleMedium) }
                if (state.packages.isEmpty()) {
                    item(
                        key = "packages-empty",
                    ) { Text(stringResource(R.string.hermes_ui_packages_empty)) }
                }
                items(state.packages, key = { it.remote.id }) { item -> PackageRow(item, enabled = !state.busy) { actions.install(item) } }
            }
        }
    }
    state.keyChange?.let { change ->
        AlertDialog(
            onDismissRequest = actions::dismissMessage,
            title = { Text(stringResource(R.string.hermes_ui_key_changed_title)) },
            text = {
                Text(
                    stringResource(
                        R.string.hermes_ui_key_changed_text,
                        change.uiText.asString(),
                        short(change.pinnedFingerprint),
                        short(change.newFingerprint),
                    ),
                )
            },
            confirmButton = { TextButton(onClick = actions::confirmNewKey) { Text(stringResource(R.string.hermes_ui_trust_new_key)) } },
            dismissButton = { TextButton(onClick = actions::dismissMessage) { Text(stringResource(R.string.library_cancel)) } },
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
            Text(stringResource(R.string.hermes_ui_connect_title), style = MaterialTheme.typography.titleMedium)
            Text(
                stringResource(R.string.hermes_ui_connect_hint),
                style = MaterialTheme.typography.bodySmall,
            )
            OutlinedTextField(
                url,
                { url = it },
                label = { Text(stringResource(R.string.hermes_ui_address)) },
                singleLine = true,
                enabled = enabled,
                isError = state.connectError?.kind in URL_ERRORS,
                supportingText =
                    if (HermesErrors.pathHasUppercase(url)) {
                        { Text(stringResource(R.string.hermes_ui_uppercase_path)) }
                    } else {
                        null
                    },
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri),
                modifier = Modifier.fillMaxWidth(),
            )
            OutlinedTextField(
                user,
                { user = it },
                label = { Text(stringResource(R.string.hermes_ui_user)) },
                singleLine = true,
                enabled = enabled,
                modifier = Modifier.fillMaxWidth(),
            )
            OutlinedTextField(
                password,
                { password = it },
                label = { Text(stringResource(R.string.hermes_ui_password)) },
                singleLine = true,
                enabled = enabled,
                isError = state.connectError?.kind == HermesErrorKind.AUTH,
                visualTransformation = PasswordVisualTransformation(),
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password),
                modifier = Modifier.fillMaxWidth(),
            )
            state.connectError?.let { problem ->
                Text(
                    problem.text.asString(),
                    color = MaterialTheme.colorScheme.error,
                    style = MaterialTheme.typography.bodyMedium,
                    modifier = Modifier.testTag("hermes-connect-error"),
                )
            }
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp), verticalAlignment = Alignment.CenterVertically) {
                Button(
                    onClick = { onConnect(url, user, password) },
                    enabled = enabled && url.trim().length > "https://".length && user.isNotBlank() && password.isNotEmpty(),
                ) { Text(stringResource(if (state.connecting) R.string.hermes_ui_connecting else R.string.hermes_ui_connect)) }
                if (state.connecting) CircularProgressIndicator(Modifier.size(24.dp), strokeWidth = 3.dp)
                if (onCancel != null && enabled) TextButton(onClick = onCancel) { Text(stringResource(R.string.library_cancel)) }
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
            Text(stringResource(R.string.hermes_ui_key, short(state.fingerprint.orEmpty())), style = MaterialTheme.typography.bodySmall)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedButton(onClick = onTest, enabled = !state.busy) { Text(stringResource(R.string.hermes_ui_test)) }
                TextButton(onClick = onEdit, enabled = !state.busy) { Text(stringResource(R.string.hermes_ui_edit)) }
                TextButton(onClick = onDisconnect) { Text(stringResource(R.string.hermes_ui_disconnect)) }
            }
        }
    }
}

@Composable
private fun connectedLabel(state: HermesUiState): String =
    stringResource(R.string.hermes_ui_connected_as, state.username.orEmpty(), state.host.orEmpty())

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
            Text(stringResource(R.string.hermes_ui_new_package), style = MaterialTheme.typography.titleMedium)
            OutlinedTextField(
                url,
                { url = it },
                label = { Text(stringResource(R.string.hermes_ui_learn_url)) },
                singleLine = true,
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri),
                modifier = Modifier.fillMaxWidth(),
            )
            Text(
                stringResource(if (detected == null) R.string.hermes_ui_choose_language else R.string.hermes_ui_detected_language),
                style = MaterialTheme.typography.bodySmall,
            )
            Row {
                HermesLanguages.SUPPORTED.forEach { code ->
                    Row(
                        Modifier.selectable(selected = language == code, onClick = { chosen = code }).padding(end = 16.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        RadioButton(selected = language == code, onClick = { chosen = code })
                        Text(stringResource(if (code == "en") R.string.hermes_ui_language_en else R.string.hermes_ui_language_de))
                    }
                }
            }
            AuthoringNotesField(notes, { notes = it }, enabled = enabled, modifier = Modifier.fillMaxWidth())
            Button(onClick = { onCreate(url, language, notes) }, enabled = enabled && url.startsWith("https://") && language != null) {
                Text(stringResource(R.string.hermes_ui_create))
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
                TextButton(onClick = onCancel) { Text(stringResource(R.string.library_cancel)) }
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
                    stringResource(
                        R.string.hermes_ui_package_summary,
                        pluralStringResource(R.plurals.library_chapters, item.remote.chapterCount, item.remote.chapterCount),
                        formatDuration(item.remote.durationMs),
                        item.remote.language,
                    ),
                    style = MaterialTheme.typography.bodySmall,
                )
            }
            if (item.installed) {
                Text(stringResource(R.string.hermes_ui_installed), style = MaterialTheme.typography.labelMedium)
            } else {
                Button(onClick = onInstall, enabled = enabled) { Text(stringResource(R.string.hermes_ui_load)) }
            }
        }
    }
}

@Composable
private fun jobLabel(job: RemoteJob): String =
    when (job.state) {
        "queued" -> stringResource(R.string.hermes_ui_job_queued)
        "running" -> stringResource(R.string.hermes_ui_job_running, (job.progress * 100).toInt(), job.message.ifBlank { job.stage })
        "succeeded" -> stringResource(R.string.hermes_ui_job_succeeded)
        "cancelled" -> stringResource(R.string.hermes_ui_job_cancelled)
        else -> stringResource(R.string.hermes_ui_job_failed, job.error ?: job.message)
    }

internal fun short(fingerprint: String): String = fingerprint.take(16).chunked(4).joinToString(" ")
