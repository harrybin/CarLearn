package de.harrybin.learnontheroad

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
import androidx.compose.ui.res.pluralStringResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.work.WorkInfo
import de.harrybin.learnontheroad.core.designsystem.asString
import de.harrybin.learnontheroad.feature.library.AuthoringNotesField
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
            TextButton(onClick = onBack) { Text(stringResource(R.string.studio_back_to_library)) }
            Text(stringResource(R.string.studio_title), style = MaterialTheme.typography.headlineMedium)
            if (onDelegateHermes != null) {
                OutlinedButton(onClick = onDelegateHermes, enabled = !state.busy, modifier = Modifier.fillMaxWidth()) {
                    Text(stringResource(R.string.studio_delegate_hermes))
                }
            }
            Text(stringResource(R.string.studio_intro))
            state.pairedHost?.let { Text(stringResource(R.string.studio_paired_with, it), color = MaterialTheme.colorScheme.primary) }
            state.outboxStatus?.let {
                Text(
                    stringResource(R.string.studio_from_pc, it.text.asString()),
                    style = MaterialTheme.typography.bodySmall,
                )
            }
            Button(onClick = onScan, enabled = !state.busy, modifier = Modifier.fillMaxWidth()) {
                Text(stringResource(if (state.pairedHost == null) R.string.studio_scan_qr else R.string.studio_rescan_qr))
            }
            state.pairingError?.let { Text(it.asString(), color = MaterialTheme.colorScheme.error) }
            var manual by rememberSaveable { mutableStateOf(false) }
            TextButton(onClick = { manual = !manual }, enabled = !state.busy) { Text(stringResource(R.string.studio_paste_code)) }
            if (manual || state.pairingCode.isNotBlank()) {
                OutlinedTextField(
                    value = state.pairingCode,
                    onValueChange = onPairing,
                    label = { Text(stringResource(R.string.studio_pairing_code)) },
                    visualTransformation = PasswordVisualTransformation(),
                    modifier = Modifier.fillMaxWidth(),
                    enabled = !state.busy,
                    singleLine = true,
                )
                Button(
                    onClick = onPair,
                    enabled = !state.busy && state.pairingCode.isNotBlank(),
                ) { Text(stringResource(R.string.studio_pair_securely)) }
            }
            state.pendingPairing?.let { pending ->
                AlertDialog(
                    onDismissRequest = onDismissPairing,
                    title = { Text(stringResource(R.string.studio_confirm_pair_title)) },
                    text = {
                        Text(stringResource(R.string.studio_confirm_pair_text, "${pending.host}:${pending.port}", pending.fingerprintShort))
                    },
                    confirmButton = { TextButton(onClick = onConfirmPairing) { Text(stringResource(R.string.studio_pair)) } },
                    dismissButton = { TextButton(onClick = onDismissPairing) { Text(stringResource(R.string.studio_cancel)) } },
                )
            }
            OutlinedTextField(
                value = state.url,
                onValueChange = onUrl,
                label = { Text(stringResource(R.string.studio_learn_url)) },
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri),
                modifier = Modifier.fillMaxWidth(),
                enabled = !state.busy,
            )
            Text(
                stringResource(
                    R.string.studio_ai_model,
                    state.models.firstOrNull { it.id == state.model }?.name ?: stringResource(R.string.studio_default_model),
                ),
            )
            Text(
                stringResource(
                    R.string.studio_audiobook_language,
                    stringResource(
                        when (state.language) {
                            "de" -> R.string.studio_language_german
                            "en" -> R.string.studio_language_english
                            else -> R.string.studio_language_choose
                        },
                    ),
                ),
            )
            TextButton(onClick = { onLanguage("de") }, enabled = !state.busy) { Text("Deutsch") }
            TextButton(onClick = { onLanguage("en") }, enabled = !state.busy) { Text("English") }
            if (state.url.isNotBlank() && state.language == null) {
                Text(stringResource(R.string.studio_url_language_unsupported))
            }
            TextButton(
                onClick = onModels,
                enabled = !state.busy && state.pairedHost != null,
            ) { Text(stringResource(R.string.studio_load_models)) }
            if (state.models.isNotEmpty()) {
                TextButton(onClick = { onModel(null) }) { Text(stringResource(R.string.studio_use_default_model)) }
                state.models.forEach { model ->
                    TextButton(onClick = { onModel(model.id) }) { Text(model.name) }
                }
            }
            Button(
                onClick = onPreview,
                enabled = !state.busy && state.pairedHost != null && state.url.isNotBlank() && state.language != null,
            ) { Text(stringResource(R.string.studio_load_preview)) }
            state.preview?.let { preview ->
                Text(preview.title, style = MaterialTheme.typography.titleLarge)
                val minutes = kotlin.math.ceil(preview.estimatedDurationMinutes).toInt()
                Text(
                    stringResource(
                        R.string.studio_preview_summary,
                        pluralStringResource(R.plurals.studio_chapters, preview.chapterCount, preview.chapterCount),
                        pluralStringResource(R.plurals.studio_minutes, minutes, minutes),
                    ),
                )
                Text(stringResource(R.string.studio_duration_estimate), style = MaterialTheme.typography.bodySmall)
                preview.units.forEachIndexed { index, unit -> Text("${index + 1}. ${unit.title}") }
                if (preview.skills.isNotEmpty()) {
                    Text(stringResource(R.string.studio_skills), style = MaterialTheme.typography.titleMedium)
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
                Text(stringResource(R.string.studio_generate))
            }
            TextButton(
                onClick = onFile,
                enabled = !state.busy && state.pairedHost != null,
            ) { Text(stringResource(R.string.studio_open_signed_file)) }
            Text(
                stringResource(R.string.studio_signed_files_only),
                style = MaterialTheme.typography.bodySmall,
            )
            if (state.busy) {
                CircularProgressIndicator()
                state.busyMessage?.let { Text(it.asString()) }
            }
            state.error?.let { Text(it.asString(), color = MaterialTheme.colorScheme.error) }
            jobs.sortedByDescending { it.request?.createdAt ?: 0 }.forEach { entry ->
                val job = entry.info
                val terminal = job.state.isFinished
                val message =
                    if (terminal) {
                        job.outputData.getString("message")
                            ?: stringResource(
                                if (job.state ==
                                    WorkInfo.State.CANCELLED
                                ) {
                                    R.string.studio_job_cancelled
                                } else {
                                    R.string.studio_job_finished
                                },
                            )
                    } else {
                        job.progress.getString("message") ?: stringResource(R.string.studio_job_waiting)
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
                    TextButton(onClick = { onCancel(job.id) }) { Text(stringResource(R.string.studio_cancel_in_app)) }
                } else if (job.state == WorkInfo.State.FAILED || job.state == WorkInfo.State.CANCELLED) {
                    if (StudioViewModel.OUTBOX_TAG in job.tags) {
                        Text(stringResource(R.string.studio_resend_from_pc), style = MaterialTheme.typography.bodySmall)
                    } else if (entry.request?.file == null) {
                        TextButton(onClick = { onRetry(entry) }, enabled = !state.busy) { Text(stringResource(R.string.studio_retry)) }
                    } else {
                        TextButton(onClick = onFile, enabled = !state.busy) { Text(stringResource(R.string.studio_reopen_file)) }
                    }
                }
            }
        }
    }
}
