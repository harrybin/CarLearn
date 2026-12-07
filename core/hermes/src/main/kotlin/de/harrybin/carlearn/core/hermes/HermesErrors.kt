package de.harrybin.carlearn.core.hermes

import java.io.InterruptedIOException
import java.net.ConnectException
import java.net.NoRouteToHostException
import java.net.UnknownHostException
import java.security.cert.CertificateException
import javax.net.ssl.SSLException

/** Why connecting to Hermes failed, so the UI can show a specific hint instead of clearing the form. */
enum class HermesErrorKind { AUTH, FORBIDDEN, NOT_FOUND, TLS, TIMEOUT, UNKNOWN_HOST, UNREACHABLE, RATE_LIMITED, SERVER, INTEGRITY, OTHER }

data class HermesProblem(
    val kind: HermesErrorKind,
    val message: String,
)

object HermesErrors {
    fun classify(error: Throwable): HermesErrorKind {
        val causes = generateSequence(error) { it.cause }.take(8).toList()
        val status = (error as? HermesException)?.status ?: 0
        return when {
            causes.any { it is SSLException || it is CertificateException } -> HermesErrorKind.TLS
            causes.any { it is UnknownHostException } -> HermesErrorKind.UNKNOWN_HOST
            causes.any { it is InterruptedIOException } -> HermesErrorKind.TIMEOUT
            causes.any { it is ConnectException || it is NoRouteToHostException } -> HermesErrorKind.UNREACHABLE
            causes.any { it is java.io.IOException } -> HermesErrorKind.UNREACHABLE
            error is HermesIntegrityException -> HermesErrorKind.INTEGRITY
            status == 401 -> HermesErrorKind.AUTH
            status == 403 -> HermesErrorKind.FORBIDDEN
            status == 404 -> HermesErrorKind.NOT_FOUND
            status == 429 -> HermesErrorKind.RATE_LIMITED
            status >= 500 -> HermesErrorKind.SERVER
            error is HermesAuthException -> HermesErrorKind.AUTH
            else -> HermesErrorKind.OTHER
        }
    }

    fun describe(error: Throwable): HermesProblem {
        val kind = classify(error)
        val status = (error as? HermesException)?.status ?: 0
        val text =
            when (kind) {
                HermesErrorKind.AUTH ->
                    if (status == 401) {
                        "Anmeldung abgelehnt (401): Benutzername oder Passwort falsch."
                    } else {
                        error.message ?: "Anmeldung fehlgeschlagen."
                    }
                HermesErrorKind.FORBIDDEN -> "Zugriff verweigert (403): Dieser Benutzer darf Hermes nicht verwenden."
                HermesErrorKind.NOT_FOUND ->
                    "Unter dieser Adresse nicht gefunden (404). Pfad prüfen – Groß-/Kleinschreibung zählt, z. B. …/hermes/."
                HermesErrorKind.TLS -> "Sichere Verbindung fehlgeschlagen (TLS): Zertifikat ungültig oder nicht vertrauenswürdig."
                HermesErrorKind.TIMEOUT -> "Zeitüberschreitung: Hermes antwortet nicht. Netz oder VPN prüfen."
                HermesErrorKind.UNKNOWN_HOST -> "Adresse unbekannt: Hostname nicht auflösbar. Schreibweise oder VPN prüfen."
                HermesErrorKind.UNREACHABLE -> "Hermes nicht erreichbar: Verbindung abgelehnt. Adresse, Port und Netz prüfen."
                HermesErrorKind.RATE_LIMITED -> "Zu viele Anmeldeversuche (429) – bitte kurz warten."
                HermesErrorKind.SERVER -> "Hermes-Serverfehler ($status). Später erneut versuchen."
                HermesErrorKind.INTEGRITY, HermesErrorKind.OTHER -> error.message ?: error.javaClass.simpleName
            }
        return HermesProblem(kind, text)
    }

    /** Hermes sits behind a case-sensitive reverse-proxy path; uppercase letters there are almost always a typo. */
    fun pathHasUppercase(url: String): Boolean {
        val afterScheme = url.substringAfter("://", "")
        val slash = afterScheme.indexOf('/')
        return slash >= 0 && afterScheme.substring(slash).any { it.isUpperCase() }
    }
}
