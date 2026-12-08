package de.harrybin.learnontheroad.core.hermes

/**
 * Persistence for the Hermes connection. The Android implementation ([AndroidHermesStore]) encrypts the
 * password and tokens with a non-exportable Android Keystore key; tests use [InMemoryHermesStore].
 */
interface HermesStore {
    var account: HermesAccount?
    var tokens: HermesTokens?
    var pinnedKey: PinnedKey?

    fun clear() {
        account = null
        tokens = null
        pinnedKey = null
    }
}

class InMemoryHermesStore(
    override var account: HermesAccount? = null,
    override var tokens: HermesTokens? = null,
    override var pinnedKey: PinnedKey? = null,
) : HermesStore
