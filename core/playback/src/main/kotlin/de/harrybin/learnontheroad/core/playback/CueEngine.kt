package de.harrybin.learnontheroad.core.playback

import de.harrybin.learnontheroad.core.model.Cue

/**
 * Maps a playback position to the visual that should be shown.
 *
 * Cues are half-open ranges `[startMs, endMs)`. When cues overlap, the cue that started
 * most recently wins, so a new visual always replaces the previous one.
 */
class CueEngine(
    cues: List<Cue>,
) {
    val cues: List<Cue> = cues.filter { it.endMs > it.startMs }.sortedWith(compareBy({ it.startMs }, { it.endMs }))

    /** Start times of all cues, e.g. for timeline markers. */
    val markers: List<Long> get() = cues.map { it.startMs }.distinct()

    fun activeAt(positionMs: Long): Cue? {
        var index = lastStartingAtOrBefore(positionMs)
        while (index >= 0) {
            val cue = cues[index]
            if (positionMs < cue.endMs) return cue
            index--
        }
        return null
    }

    /** Start time of the first cue that begins strictly after [positionMs], or null. */
    fun nextStartAfter(positionMs: Long): Long? = cues.getOrNull(lastStartingAtOrBefore(positionMs) + 1)?.startMs

    /** Start time of the last cue that begins strictly before [positionMs], or null. */
    fun previousStartBefore(positionMs: Long): Long? = cues.lastOrNull { it.startMs < positionMs }?.startMs

    private fun lastStartingAtOrBefore(positionMs: Long): Int {
        var low = 0
        var high = cues.size - 1
        var result = -1
        while (low <= high) {
            val mid = (low + high) ushr 1
            if (cues[mid].startMs <= positionMs) {
                result = mid
                low = mid + 1
            } else {
                high = mid - 1
            }
        }
        return result
    }
}
