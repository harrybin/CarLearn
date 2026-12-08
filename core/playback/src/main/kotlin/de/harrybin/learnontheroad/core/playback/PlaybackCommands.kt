package de.harrybin.learnontheroad.core.playback

/** Custom session commands shared between the playback service and controllers (phone UI, Auto). */
object PlaybackCommands {
    // Wire identifiers stay stable for existing media controllers.
    const val BOOKMARK = "de.harrybin.carlearn.BOOKMARK"
    const val REPEAT_PASSAGE = "de.harrybin.carlearn.REPEAT_PASSAGE"
    const val SLEEP_TIMER = "de.harrybin.carlearn.SLEEP_TIMER"

    /** Int extra for [SLEEP_TIMER]: minutes until pause, 0 cancels. */
    const val EXTRA_MINUTES = "minutes"

    const val SEEK_INCREMENT_MS = 15_000L
}
