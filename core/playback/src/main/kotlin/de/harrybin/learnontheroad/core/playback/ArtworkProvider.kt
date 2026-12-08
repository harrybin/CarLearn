package de.harrybin.learnontheroad.core.playback

import android.content.ContentProvider
import android.content.ContentValues
import android.database.Cursor
import android.database.MatrixCursor
import android.net.Uri
import android.os.ParcelFileDescriptor
import android.provider.OpenableColumns
import java.io.FileNotFoundException

/**
 * Read-only provider for course images: `content://<pkg>.artwork/<courseId>/<path>`.
 *
 * Android Auto and the system media UI load artwork only via content URIs. Only files listed
 * in the course manifest with an image extension are served; everything else is rejected.
 */
class ArtworkProvider : ContentProvider() {
    override fun onCreate(): Boolean = true

    override fun openFile(
        uri: Uri,
        mode: String,
    ): ParcelFileDescriptor {
        if (mode != "r") throw SecurityException("read-only")
        val file = resolve(uri) ?: throw FileNotFoundException(uri.toString())
        return ParcelFileDescriptor.open(file, ParcelFileDescriptor.MODE_READ_ONLY)
    }

    override fun getType(uri: Uri): String? =
        when (uri.lastPathSegment?.substringAfterLast('.')?.lowercase()) {
            "png" -> "image/png"
            "webp" -> "image/webp"
            "jpg", "jpeg" -> "image/jpeg"
            else -> null
        }

    override fun query(
        uri: Uri,
        projection: Array<out String>?,
        selection: String?,
        selectionArgs: Array<out String>?,
        sortOrder: String?,
    ): Cursor? {
        val file = resolve(uri) ?: return null
        return MatrixCursor(arrayOf(OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE)).apply {
            addRow(arrayOf<Any>(file.name, file.length()))
        }
    }

    private fun resolve(uri: Uri): java.io.File? {
        val segments = uri.pathSegments
        if (segments.size < 2) return null
        val path = segments.drop(1).joinToString("/")
        if (getType(uri) == null) return null
        val context = context ?: return null
        return LearnOnTheRoadGraph.get(context).repository.resolve(segments[0], path)
    }

    override fun insert(
        uri: Uri,
        values: ContentValues?,
    ): Uri? = throw UnsupportedOperationException()

    override fun delete(
        uri: Uri,
        selection: String?,
        selectionArgs: Array<out String>?,
    ): Int = throw UnsupportedOperationException()

    override fun update(
        uri: Uri,
        values: ContentValues?,
        selection: String?,
        selectionArgs: Array<out String>?,
    ): Int = throw UnsupportedOperationException()

    companion object {
        fun uri(
            authority: String,
            courseId: String,
            path: String,
        ): Uri =
            Uri
                .Builder()
                .scheme("content")
                .authority(authority)
                .appendPath(courseId)
                .apply { path.split('/').forEach(::appendPath) }
                .build()
    }
}
