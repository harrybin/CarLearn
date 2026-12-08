package de.harrybin.learnontheroad.core.hermes

import de.harrybin.learnontheroad.core.data.CourseRepository
import de.harrybin.learnontheroad.core.model.UiText
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.StandardTestDispatcher
import kotlinx.coroutines.test.advanceUntilIdle
import kotlinx.coroutines.test.runTest
import mockwebserver3.MockWebServer
import org.junit.jupiter.api.AfterEach
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertFalse
import org.junit.jupiter.api.Assertions.assertNull
import org.junit.jupiter.api.Assertions.assertThrows
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.BeforeEach
import org.junit.jupiter.api.Test
import org.junit.jupiter.api.io.TempDir
import java.io.File

class HermesRepositoryTest {
    @TempDir
    lateinit var dir: File

    private val fake = FakeHermes()
    private val server = MockWebServer()
    private val store = InMemoryHermesStore()
    private lateinit var courses: CourseRepository
    private lateinit var repository: HermesRepository

    @BeforeEach
    fun setUp() {
        server.dispatcher = fake
        server.start()
        courses = CourseRepository(File(dir, "courses"))
        repository = HermesRepository(store, courses, File(dir, "cache"), allowCleartext = true)
    }

    @AfterEach
    fun tearDown() = server.close()

    private fun account(password: String = "secret") = HermesAccount(server.url("/").toString().removeSuffix("/"), "harry", password)

    @Test
    fun `connect pins the signing key and normalizes the address`() {
        val connection = repository.connect(account())
        assertEquals(fake.key.fingerprint, connection.fingerprint)
        assertEquals(PinnedKey(fake.key.publicB64, fake.key.fingerprint), store.pinnedKey)
        assertEquals(server.url("/").toString(), store.account?.baseUrl)
    }

    @Test
    fun `failed connect keeps the previous configuration`() {
        repository.connect(account())
        val before = Triple(store.account, store.tokens, store.pinnedKey)
        assertThrows(HermesAuthException::class.java) { repository.connect(account("wrong")) }
        assertEquals(before, Triple(store.account, store.tokens, store.pinnedKey))
    }

    @Test
    fun `changed signing key needs explicit trust`() {
        repository.connect(account())
        fake.key = TestKey()
        val error = assertThrows(KeyChangedException::class.java) { repository.connect(account()) }
        assertEquals(fake.key.fingerprint, error.newFingerprint)
        assertEquals(fake.key.fingerprint, repository.connect(account(), trustNewKey = true).fingerprint)
        assertEquals(fake.key.fingerprint, store.pinnedKey?.fingerprint)
    }

    @Test
    fun `server announcing an inconsistent fingerprint is rejected`() {
        val other = TestKey()
        fake.key = TestKeyWithFingerprint(other.fingerprint)
        assertThrows(HermesIntegrityException::class.java) { repository.connect(account()) }
        assertNull(store.pinnedKey)
    }

    @Test
    fun `install downloads, verifies and imports`() {
        repository.connect(account())
        val item = repository.packages().single()
        assertFalse(item.installed)
        val course = repository.install(item.remote)
        assertEquals(sampleCourseId(), course.id)
        assertTrue(repository.packages().single().installed)
        assertEquals(0, File(dir, "cache").listFiles()!!.size)
        repository.deleteRemote(item.remote.id)
    }

    @Test
    fun `package signed by another key is not imported`() {
        repository.connect(account())
        fake.packageBytes = signedPackage(TestKey())
        assertThrows(HermesIntegrityException::class.java) { repository.install(repository.packages().single().remote) }
        assertTrue(courses.refresh().isEmpty())
        assertEquals(0, File(dir, "cache").listFiles()!!.size)
    }

    @Test
    fun `install without pinned key is refused`() {
        val remote = RemotePackage(fake.packageId, "c", "t", "de", sha256 = "00")
        assertThrows(HermesIntegrityException::class.java) { repository.install(remote) }
        repository.disconnect()
        assertNull(repository.account)
    }

    @OptIn(ExperimentalCoroutinesApi::class)
    @Test
    fun `controller connects, builds a package and installs it when the job succeeds`() =
        runTest {
            val dispatcher = StandardTestDispatcher(testScheduler)
            val controller = HermesController(repository, this, io = dispatcher, pollIntervalMs = 10)
            controller.connect(server.url("/").toString(), "harry", "secret")
            advanceUntilIdle()
            assertTrue(controller.state.value.connected)
            assertEquals(1, controller.state.value.packages.size)

            controller.createPackage("https://learn.microsoft.com/de-de/training/x", "de")
            advanceUntilIdle()
            val state = controller.state.value
            assertEquals("succeeded", state.activeJob?.state)
            assertTrue(state.packages.single().installed)
            assertEquals(R.string.hermes_installed, (state.message as UiText.Res).id)
            assertFalse(state.busy)

            controller.dismissMessage()
            controller.refresh()
            advanceUntilIdle()
            assertNull(controller.state.value.message)
            controller.disconnect()
            assertFalse(controller.state.value.connected)
        }

    @OptIn(ExperimentalCoroutinesApi::class)
    @Test
    fun `controller reports failed jobs, errors and key changes`() =
        runTest {
            val dispatcher = StandardTestDispatcher(testScheduler)
            val controller = HermesController(repository, this, io = dispatcher, pollIntervalMs = 10)
            controller.connect(server.url("/").toString(), "harry", "wrong")
            advanceUntilIdle()
            val failed = controller.state.value
            assertEquals(HermesErrorKind.AUTH, failed.connectError?.kind)
            assertEquals(UiText.res(R.string.hermes_err_auth_401), failed.connectError!!.text)
            assertEquals(server.url("/").toString(), failed.formUrl)
            assertEquals("harry", failed.formUser)
            assertFalse(failed.connecting)
            assertFalse(failed.connected)

            controller.connect(server.url("/").toString(), "harry", "secret")
            advanceUntilIdle()
            assertNull(controller.state.value.connectError)
            assertEquals(1, controller.state.value.connectionVersion)
            assertEquals("${server.hostName}:${server.port}", controller.state.value.host)
            controller.test()
            advanceUntilIdle()
            assertEquals(UiText.res(R.string.hermes_test_ok), controller.state.value.message)
            fake.jobResult = "failed"
            controller.createPackage("https://learn.microsoft.com/de-de/x", "de")
            advanceUntilIdle()
            assertEquals(UiText.res(R.string.hermes_job_failed, "kaputt"), controller.state.value.message)

            controller.cancelJob()
            advanceUntilIdle()
            assertEquals(
                "cancelled",
                controller.state.value.activeJob
                    ?.state,
            )

            fake.key = TestKey()
            controller.connect(server.url("/").toString(), "harry", "secret")
            advanceUntilIdle()
            assertTrue(controller.state.value.keyChange != null)
            controller.confirmNewKey()
            advanceUntilIdle()
            assertNull(controller.state.value.keyChange)
            assertEquals(fake.key.fingerprint, controller.state.value.fingerprint)
            controller.confirmNewKey()
            advanceUntilIdle()
        }
}

/** Announces a fingerprint that does not belong to its public key. */
class TestKeyWithFingerprint(
    private val announced: String,
) : TestKey() {
    override val fingerprint: String get() = announced
}
