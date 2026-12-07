package com.aaronhktan.cantonesedictionary.logic.database

import android.content.Context
import android.net.Uri
import android.util.Log
import androidx.sqlite.SQLiteConnection
import androidx.sqlite.driver.bundled.BundledSQLiteDriver
import androidx.sqlite.execSQL
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.InternalCoroutinesApi
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.job
import kotlinx.coroutines.launch
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import java.io.File
import java.io.IOException
import kotlin.concurrent.atomics.AtomicBoolean
import kotlin.concurrent.atomics.ExperimentalAtomicApi
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException
import kotlin.io.path.Path
import kotlin.io.path.inputStream
import kotlin.use

private const val LOG_TAG = "DatabaseManager"

class DatabaseManager {
    private val _dbFileName = "dict.db"
    lateinit var localFilePath: String
    private val _userFileName = "user.db"
    lateinit var localUserFilePath: String

    private lateinit var _driver: BundledSQLiteDriver
    private lateinit var _writer: SQLiteConnection
    private val mutex = Mutex()
    private lateinit var _readers: List<SQLiteConnection>
    private lateinit var _readerChannel: Channel<SQLiteConnection>

    suspend fun copyDatabaseFromBundle(context: Context) = withContext(Dispatchers.IO) {
        val localFile = File(context.filesDir, "dictionaries/$_dbFileName")
        localFilePath = localFile.absolutePath
        if (localFile.exists()) {
            return@withContext
        }

        localFile.parentFile?.mkdirs()
        val tmp = File(localFile.parentFile, "$_dbFileName.tmp")

        try {
            context.assets.open(_dbFileName).use { inputStream ->
                tmp.outputStream().use { tmpOutputStream ->
                    inputStream.copyTo(tmpOutputStream)
                }
            }
            if (!tmp.renameTo(localFile)) {
                throw IOException("Failed to rename $tmp to $_dbFileName!")
            }
        } finally {
            tmp.delete()
        }
    }

    suspend fun copyUserDatabaseFromBundle(context: Context) = withContext(Dispatchers.IO) {
        val localFile = File(context.filesDir, "dictionaries/$_userFileName")
        localUserFilePath = localFile.absolutePath
        if (localFile.exists()) {
            return@withContext
        }

        localFile.parentFile?.mkdirs()
        val tmp = File(localFile.parentFile, "$_userFileName.tmp")

        try {
            context.assets.open(_userFileName).use { inputStream ->
                tmp.outputStream().use { tmpOutputStream ->
                    inputStream.copyTo(tmpOutputStream)
                }
            }
            if (!tmp.renameTo(localFile)) {
                throw IOException("Failed to rename $tmp to $_userFileName!")
            }
        } finally {
            tmp.delete()
        }
    }

    suspend fun checkpointDatabase() = withContext(Dispatchers.IO) {
        write { conn ->
            conn.prepare("PRAGMA wal_checkpoint(TRUNCATE)").use { statement ->
                statement.step()
            }
        }
    }

    suspend fun deleteDatabase(context: Context): Boolean = withContext(Dispatchers.IO) {
        close()

        for (suffix in listOf("", "-wal", "-shm", "-journal")) {
            val file = File(context.filesDir, "dictionaries/$_dbFileName$suffix")
            if (file.exists()) {
                file.delete()
            }
        }

        return@withContext true
    }

    suspend fun importDatabase(from: Uri, context: Context): Boolean =
        withContext(Dispatchers.IO) {
            val localFile = File(context.filesDir, "dictionaries/$_dbFileName")
            localFilePath = localFile.absolutePath
            if (localFile.exists()) {
                Log.e(LOG_TAG, "Attempted to import database when local database already exists!")
                return@withContext false
            }

            localFile.parentFile?.mkdirs()
            val tmp = File(localFile.parentFile, "$_dbFileName.tmp")

            try {
                context.contentResolver.openInputStream(from).use { inputStream ->
                    tmp.outputStream().use { tmpOutputStream ->
                        inputStream?.copyTo(tmpOutputStream)
                    }
                }
                if (!tmp.renameTo(localFile)) {
                    throw IOException("Failed to rename $tmp to $_dbFileName!")
                }
            } finally {
                tmp.delete()
            }

            return@withContext true
        }

    suspend fun backupDatabase(context: Context) = withContext(Dispatchers.IO) {
        for (i in (2..3).reversed()) {
            val oldFile = File(context.filesDir, "dictionaries/dict_${i - 1}.db")
            val newFile = File(context.filesDir, "dictionaries/dict_$i.db")
            if (newFile.exists()) {
                newFile.delete()
            }
            if (oldFile.exists()) {
                oldFile.renameTo(newFile)
            }
        }

        val localFile = File(context.filesDir, "dictionaries/$_dbFileName")
        val backupFile = File(context.filesDir, "dictionaries/dict_1.db")
        localFile.copyTo(backupFile)
    }

    suspend fun deleteBackups(context: Context) = withContext(Dispatchers.IO) {
        for (i in 1..3) {
            val file = File(context.filesDir, "dictionaries/dict_$i.db")
            if (file.exists()) {
                file.delete()
            }
        }
    }

    suspend fun restoreDatabase(context: Context): Boolean = withContext(Dispatchers.IO) {
        val backupFile = File(context.filesDir, "dictionaries/dict_1.db")
        if (!backupFile.exists()) {
            return@withContext false
        }

        deleteDatabase(context)

        val localFile = File(context.filesDir, "dictionaries/$_dbFileName")
        backupFile.copyTo(localFile)
        return@withContext true
    }

    suspend fun checkpointUserDatabase() = withContext(Dispatchers.IO) {
        write { conn ->
            conn.prepare("PRAGMA user.wal_checkpoint(TRUNCATE)").use { statement ->
                statement.step()
            }
        }
    }

    suspend fun deleteUserDatabase(context: Context): Boolean = withContext(Dispatchers.IO) {
        close()

        for (suffix in listOf("", "-wal", "-shm", "-journal")) {
            val file = File(context.filesDir, "dictionaries/$_userFileName$suffix")
            if (file.exists()) {
                file.delete()
            }
        }

        return@withContext true
    }

    suspend fun importUserDatabase(from: Uri, context: Context): Boolean =
        withContext(Dispatchers.IO) {
            val localUserFile = File(context.filesDir, "dictionaries/$_userFileName")
            localUserFilePath = localUserFile.absolutePath
            if (localUserFile.exists()) {
                Log.e(
                    LOG_TAG,
                    "Attempted to import user database when local user database already exists!"
                )
                return@withContext false
            }

            localUserFile.parentFile?.mkdirs()
            val tmp = File(localUserFile.parentFile, "$_userFileName.tmp")

            try {
                context.contentResolver.openInputStream(from).use { inputStream ->
                    tmp.outputStream().use { tmpOutputStream ->
                        inputStream?.copyTo(tmpOutputStream)
                    }
                }
                if (!tmp.renameTo(localUserFile)) {
                    throw IOException("Failed to rename $tmp to $_userFileName!")
                }
            } finally {
                tmp.delete()
            }

            return@withContext true
        }

    private fun openReader(): SQLiteConnection {
        return _driver.open(localFilePath).apply {
            prepare("ATTACH DATABASE ? AS user").use { statement ->
                statement.bindText(1, localUserFilePath)
                statement.step()
            }
            execSQL("PRAGMA cache_size = -64000")
            execSQL("PRAGMA mmap_size = 268435456")
            execSQL("PRAGMA temp_store = MEMORY")
            execSQL("PRAGMA synchronous = NORMAL")
            execSQL("PRAGMA query_only = ON")
        }
    }

    fun setupDatabase(context: Context) {
        _driver = BundledSQLiteDriver()

        val extensionPath = File(
            context.applicationInfo.nativeLibraryDir,
            "libsqlite3pcre2.so"
        ).absolutePath

        _driver.addExtension(
            extensionPath,
            "sqlite3_extension_init"
        )

        _readerChannel = Channel(Runtime.getRuntime().availableProcessors())

        _writer = _driver.open(localFilePath).apply {
            prepare("ATTACH DATABASE ? AS user").use { statement ->
                statement.bindText(1, localUserFilePath)
                statement.step()
            }
            execSQL("PRAGMA cache_size = -64000")
            execSQL("PRAGMA mmap_size = 268435456")
            execSQL("PRAGMA temp_store = MEMORY")
            execSQL("PRAGMA synchronous = NORMAL")
            execSQL("PRAGMA journal_mode = WAL")
            execSQL("PRAGMA user.journal_mode = WAL")
        }

        _readers = List(Runtime.getRuntime().availableProcessors()) { openReader() }
        _readers.forEach { _readerChannel.trySend(it) }
    }

    suspend fun <T> read(lambda: suspend (SQLiteConnection) -> T): T {
        val reader = _readerChannel.receive()
        try {
            return withContext(Dispatchers.IO) {
                reader.execSQL("BEGIN")
                try {
                    lambda(reader)
                } finally {
                    runCatching {
                        reader.execSQL("ROLLBACK")
                    }
                }
            }
        } finally {
            _readerChannel.trySend(reader)
        }
    }

    @OptIn(ExperimentalAtomicApi::class)
    suspend fun <T> readInterruptible(lambda: suspend (SQLiteConnection) -> T): T {
        val reader = _readerChannel.receive()
        val closed = AtomicBoolean(false)

        val lock = Any()

        return suspendCancellableCoroutine { cont ->
            cont.invokeOnCancellation {
                // This should be called when the coroutine is cancelled, e.g. when .flatMapLatest
                // reports a new query. At that point, we want to close this connection (instead
                // of waiting for the SQL statement to finish)
                closed.store(true)
                _readerScope.launch {
                    synchronized(lock) { runCatching { reader.close() } }
                }
            }

            _readerScope.launch {
                try {
                    val result = withContext(Dispatchers.IO) {
                        reader.execSQL("BEGIN")
                        try {
                            lambda(reader)
                        } finally {
                            runCatching {
                                reader.execSQL("ROLLBACK")
                            }
                        }
                    }
                    if (cont.isActive) {
                        cont.resume(result)
                    }
                } catch (t: Throwable) {
                    if (!closed.load() && cont.isActive) {
                        cont.resumeWithException(t)
                    }
                } finally {
                    synchronized(lock) {
                        if (closed.load()) {
                            // Re-create a reader to replace the one that was closed on cancellation
                            _readerScope.launch {
                                runCatching {
                                    _readerChannel.trySend(openReader())
                                }
                            }
                        } else {
                            _readerChannel.trySend(reader)
                        }
                    }
                }
            }
        }
    }

    suspend fun <T> write(lambda: suspend (SQLiteConnection) -> T): T = mutex.withLock {
        withContext(Dispatchers.IO) {
            _writer.execSQL("BEGIN")
            try {
                lambda(_writer).also { _writer.execSQL("COMMIT") }
            } catch (t: Throwable) {
                runCatching {
                    _writer.execSQL("ROLLBACK")
                }
                throw t
            }
        }
    }

    fun close() {
        _readerChannel.close()
        for (r in _readers) {
            runCatching {
                r.close()
            }
        }
        runCatching { _writer.close() }
    }

    companion object {
        @Volatile
        private var _instance: DatabaseManager? = null
        private val _mutex = Mutex()
        private val _readerScope = CoroutineScope(Dispatchers.IO)

        suspend fun getInstance(context: Context): DatabaseManager {
            _instance?.let { return it }
            return _mutex.withLock {
                _instance ?: create(context.applicationContext).also { _instance = it }
            }
        }

        private suspend fun create(context: Context): DatabaseManager =
            withContext(Dispatchers.IO) {
                val db = DatabaseManager()

                awaitAll(
                    async { db.copyDatabaseFromBundle(context) },
                    async { db.copyUserDatabaseFromBundle(context) }
                )

                db.setupDatabase(context)

                return@withContext db
            }
    }
}