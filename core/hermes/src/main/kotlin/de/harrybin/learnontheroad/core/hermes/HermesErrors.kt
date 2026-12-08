package de.harrybin.learnontheroad.core.hermes

import de.harrybin.learnontheroad.core.model.UiText
import de.harrybin.learnontheroad.core.model.UserFacing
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
    val text: UiText,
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
                    if (status == 401) UiText.res(R.string.hermes_err_auth_401) else own(error) ?: UiText.res(R.string.hermes_err_auth)
                HermesErrorKind.FORBIDDEN -> UiText.res(R.string.hermes_err_forbidden)
                HermesErrorKind.NOT_FOUND -> UiText.res(R.string.hermes_err_not_found)
                HermesErrorKind.TLS -> UiText.res(R.string.hermes_err_tls)
                HermesErrorKind.TIMEOUT -> UiText.res(R.string.hermes_err_timeout)
                HermesErrorKind.UNKNOWN_HOST -> UiText.res(R.string.hermes_err_unknown_host)
                HermesErrorKind.UNREACHABLE -> UiText.res(R.string.hermes_err_unreachable)
                HermesErrorKind.RATE_LIMITED -> UiText.res(R.string.hermes_err_rate_limited)
                HermesErrorKind.SERVER -> UiText.res(R.string.hermes_err_server, status)
                HermesErrorKind.INTEGRITY, HermesErrorKind.OTHER -> own(error) ?: UiText.Plain(error.javaClass.simpleName)
            }
        return HermesProblem(kind, text)
    }

    private fun own(error: Throwable): UiText? =
        (error as? UserFacing)?.uiText ?: error.message?.takeIf { it.isNotBlank() }?.let { UiText.Plain(it) }

    /** Hermes sits behind a case-sensitive reverse-proxy path; uppercase letters there are almost always a typo. */
    fun pathHasUppercase(url: String): Boolean {
        val afterScheme = url.substringAfter("://", "")
        val slash = afterScheme.indexOf('/')
        return slash >= 0 && afterScheme.substring(slash).any { it.isUpperCase() }
    }
}
