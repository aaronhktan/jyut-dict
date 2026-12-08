package com.aaronhktan.cantonesedictionary.logic.source

import android.util.Log
import com.aaronhktan.cantonesedictionary.logic.database.DatabaseManager
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

private const val LOG_TAG = "SQLSourceMetadata"

data class SourceMetadata(
    val name: String,
    val version: String,
    val description: String,
    val legal: String,
    val link: String,
    val updateURL: String,
    val other: String
)

class SQLSourceMetadata {
    private var _manager: DatabaseManager

    constructor(manager: DatabaseManager) {
        _manager = manager
    }

    suspend fun getSources(): List<SourceMetadata> = withContext(Dispatchers.IO) {
        val result: MutableList<SourceMetadata> = mutableListOf()
        try {
            _manager.read { conn ->
                conn.prepare(
                    sql = """
                        SELECT sourcename, version, description, legal, link, update_url, other
                        FROM sources
                    """).use { statement ->
                        while (statement.step()) {
                            result.add(SourceMetadata(
                                name = statement.getText(0),
                                version = statement.getText(1),
                                description = statement.getText(2),
                                legal = statement.getText(3),
                                link = statement.getText(4),
                                updateURL = statement.getText(5),
                                other = statement.getText(6)
                            ))
                        }
                }
            }
        } catch (t: Throwable) {
            Log.e(LOG_TAG, "Error happened when trying to read sources from db: ${t.message}")
        }

        return@withContext result
    }
}