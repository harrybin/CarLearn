package de.harrybin.learnontheroad.core.hermes

import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertNull
import org.junit.jupiter.api.Assertions.assertThrows
import org.junit.jupiter.api.Test
import org.junit.jupiter.api.io.TempDir
import java.io.File

class PackageSignatureVerifierTest {
    @TempDir
    lateinit var dir: File

    private val key = TestKey()

    private fun write(bytes: ByteArray) = File(dir, "p.clpkg").apply { writeBytes(bytes) }

    @Test
    fun `accepts a package signed by the pinned key`() {
        PackageSignatureVerifier.verify(write(signedPackage(key)), key.publicB64)
        assertEquals(key.fingerprint, PackageSignatureVerifier.fingerprint(key.publicB64))
    }

    @Test
    fun `rejects other keys, tampered manifests and missing signatures`() {
        assertThrows(HermesIntegrityException::class.java) {
            PackageSignatureVerifier.verify(write(signedPackage(key)), TestKey().publicB64)
        }
        assertThrows(HermesIntegrityException::class.java) {
            PackageSignatureVerifier.verify(write(signedPackage(key, mutateManifest = { it + ' '.code.toByte() })), key.publicB64)
        }
        assertThrows(HermesIntegrityException::class.java) {
            PackageSignatureVerifier.verify(write(signedPackage(key, withSignature = false)), key.publicB64)
        }
        assertThrows(HermesIntegrityException::class.java) { PackageSignatureVerifier.verify(write("no zip".toByteArray()), key.publicB64) }
    }

    @Test
    fun `rejects malformed keys`() {
        assertThrows(HermesIntegrityException::class.java) { PackageSignatureVerifier.fingerprint("AAAA") }
        assertThrows(HermesIntegrityException::class.java) { PackageSignatureVerifier.fingerprint("not base64!") }
    }

    @Test
    fun `language comes from the Microsoft Learn locale or must be chosen`() {
        assertEquals("de", HermesLanguages.detect("https://learn.microsoft.com/de-de/training/paths/x/"))
        assertEquals("en", HermesLanguages.detect("https://learn.microsoft.com/EN-US/credentials/"))
        assertNull(HermesLanguages.detect("https://learn.microsoft.com/fr-fr/training/"))
        assertNull(HermesLanguages.detect("https://learn.microsoft.com/training/"))
        assertNull(HermesLanguages.detect("not a url with spaces"))
    }
}
