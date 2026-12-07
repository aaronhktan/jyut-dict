package com.aaronhktan.cantonesedictionary.logic.database

import android.net.Uri
import android.util.Log
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

private const val LOG_TAG = "SQLDatabaseUtils"

class SQLDatabaseUtils {
    data class ConflictingSource(
        val name: String, val existingVersion: String, val newVersion: String
    )

    enum class State {
        IDLE, REMOVING_SOURCE, ADDING_SOURCE, DROPPING_INDICES, REBUILDING_INDICES, REMOVING_ENTRIES, INSERTING_ENTRIES, INSERTING_DEFINITIONS, REMOVING_EXAMPLES, INSERTING_EXAMPLES, CLEANING_UP, REMOVE_SOURCE_FAILED, REMOVE_SOURCE_SUCCEEDED, ADD_SOURCE_FAILED, ADD_SOURCE_SUCCEEDED;

        fun descriptionString(): String {
            return when (this) {
                IDLE -> {
                    "Idle"
                }

                REMOVING_SOURCE -> {
                    "Removing source..."
                }

                ADDING_SOURCE -> {
                    "Adding source..."
                }

                DROPPING_INDICES -> {
                    "Dropping indices..."
                }

                REBUILDING_INDICES -> {
                    "Rebuilding indices..."
                }

                REMOVING_ENTRIES -> {
                    "Removing entries..."
                }

                INSERTING_ENTRIES -> {
                    "Inserting entries..."
                }

                INSERTING_DEFINITIONS -> {
                    "Inserting definitions..."
                }

                REMOVING_EXAMPLES -> {
                    "Removing examples..."
                }

                INSERTING_EXAMPLES -> {
                    "Inserting examples..."
                }

                CLEANING_UP -> {
                    "Cleaning up..."
                }

                REMOVE_SOURCE_FAILED -> {
                    "Failed to remove source!"
                }

                REMOVE_SOURCE_SUCCEEDED -> {
                    "Source successfully removed!"
                }

                ADD_SOURCE_FAILED -> {
                    "Failed to add source!"
                }

                ADD_SOURCE_SUCCEEDED -> {
                    "Source successfully added!"
                }
            }
        }
    }

    enum class SQLError {
        SOURCE_CONTENTS_INVALID, SOURCE_DELETION_FAILURE, SOURCE_INSERTION_FAILURE, SAVEPOINT_RELEASE_FAILURE, SAVEPOINT_CREATE_FAILURE, INDEX_DROP_FAILURE, INDEX_REBUILD_FAILURE, ENTRY_REMOVE_FAILURE, ENTRY_INSERT_FAILURE, DEFINITION_INSERT_FAILURE, EXAMPLE_REMOVE_FAILURE, EXAMPLE_INSERT_FAILURE, VERSION_READ_FAILURE, VERSION_INVALID, DATABASE_DETACH_FAILURE, DATABASE_ATTACH_FAILURE, DATABASE_SOURCE_INVALID, DATABASE_SOURCE_CONFLICT;

        fun descriptionString(): String {
            return when (this) {
                SOURCE_CONTENTS_INVALID -> {
                    "Could not get source types from database!"
                }

                SOURCE_DELETION_FAILURE -> {
                    "Failed to remove source!"
                }

                SOURCE_INSERTION_FAILURE -> {
                    "Failed to insert source!"
                }

                SAVEPOINT_RELEASE_FAILURE -> {
                    "Could not release savepoint!"
                }

                SAVEPOINT_CREATE_FAILURE -> {
                    "Could not create savepoint!"
                }

                INDEX_DROP_FAILURE -> {
                    "Could not drop search indices!"
                }

                INDEX_REBUILD_FAILURE -> {
                    "Could not rebuild search indices!"
                }

                ENTRY_REMOVE_FAILURE -> {
                    "Could not remove entries!"
                }

                ENTRY_INSERT_FAILURE -> {
                    "Could not insert entries!"
                }

                DEFINITION_INSERT_FAILURE -> {
                    "Could not insert definitions!"
                }

                EXAMPLE_REMOVE_FAILURE -> {
                    "Could not remove examples!"
                }

                EXAMPLE_INSERT_FAILURE -> {
                    "Could not insert examples!"
                }

                VERSION_READ_FAILURE -> {
                    "Could not read version of attached database!"
                }

                VERSION_INVALID -> {
                    "Dictionary version is not supported!"
                }

                DATABASE_DETACH_FAILURE -> {
                    "Could not detach database!"
                }

                DATABASE_ATTACH_FAILURE -> {
                    "Could not attach database from file!"
                }

                DATABASE_SOURCE_INVALID -> {
                    "Attached database's sources were invalid!"
                }

                DATABASE_SOURCE_CONFLICT -> {
                    "At least one source you tried to add already exists!"
                }
            }

        }
    }

    private var _manager: DatabaseManager
    private var _state = State.IDLE
    private var _reason: SQLError? = null
    private var _uri: Uri? = null
    private var _conflictingSources: List<ConflictingSource> = listOf()

    constructor(manager: DatabaseManager) {
        _manager = manager
    }

    suspend fun dropIndices(): Boolean = withContext(Dispatchers.IO) {
        _state = State.DROPPING_INDICES

        try {
            _manager.write { conn ->
                conn.prepare("DROP INDEX IF EXISTS main.fk_entry_id_index").use { statement ->
                    statement.step()
                }
                conn.prepare("DROP INDEX IF EXISTS main.entries_simplified_idx").use { statement ->
                    statement.step()
                }
                conn.prepare("DROP INDEX IF EXISTS main.entries_jyutping_idx").use { statement ->
                    statement.step()
                }
                conn.prepare("DROP INDEX IF EXISTS main.entries_pinyin_idx").use { statement ->
                    statement.step()
                }
                conn.prepare("DROP INDEX IF EXISTS main.del_fk_example_idx").use { statement ->
                    statement.step()
                }
                conn.prepare("DROP INDEX IF EXISTS main.example_links_fk_example_translation_idx")
                    .use { statement ->
                        statement.step()
                    }
                conn.prepare("DELETE FROM main.definitions_fts").use { statement ->
                    statement.step()
                }
                conn.prepare("DELETE FROM main.entries_fts").use { statement ->
                    statement.step()
                }
            }
        } catch (t: Throwable) {
            Log.e(LOG_TAG, "Could not drop indices, error: ${t.message}")
            return@withContext false
        }

        return@withContext true
    }

    suspend fun rebuildIndices(): Boolean = withContext(Dispatchers.IO) {
        _state = State.REBUILDING_INDICES

        try {
            _manager.write { conn ->
                conn.prepare(
                    """
          INSERT INTO main.entries_fts (rowid, pinyin, jyutping) 
          SELECT rowid, pinyin, jyutping FROM entries
          """
                ).use { statement ->
                    statement.step()
                }
                conn.prepare(
                    """
          INSERT INTO main.definitions_fts (rowid, fk_entry_id, definition) 
          SELECT rowid, fk_entry_id, definition FROM definitions
          """
                ).use { statement ->
                    statement.step()
                }
                conn.prepare("CREATE INDEX IF NOT EXISTS main.fk_entry_id_index ON definitions(fk_entry_id)")
                    .use { statement ->
                        statement.step()
                    }
                conn.prepare("CREATE INDEX IF NOT EXISTS main.entries_simplified_idx ON entries(simplified)")
                    .use { statement ->
                        statement.step()
                    }
                conn.prepare("CREATE INDEX IF NOT EXISTS main.entries_jyutping_idx ON entries(jyutping)")
                    .use { statement ->
                        statement.step()
                    }
                conn.prepare("CREATE INDEX IF NOT EXISTS main.entries_pinyin_idx ON entries(pinyin)")
                    .use { statement ->
                        statement.step()
                    }
                conn.prepare("CREATE INDEX IF NOT EXISTS main.del_fk_example_idx ON definitions_examples_links(fk_example_id)")
                    .use { statement ->
                        statement.step()
                    }
                conn.prepare("CREATE INDEX IF NOT EXISTS main.example_links_fk_example_translation_idx ON example_links(fk_example_translation_id)")
                    .use { statement ->
                        statement.step()
                    }
            }
        } catch (t: Throwable) {
            Log.e(LOG_TAG, "Could not rebuild indices, error: ${t.message}")
            return@withContext false
        }

        return@withContext true
    }

    suspend fun removeEntries(): Boolean = withContext(Dispatchers.IO) {
        _state = State.REMOVING_ENTRIES

        try {
            _manager.write { conn ->
                conn.prepare(
                    """
          DELETE FROM entries WHERE entry_id IN 
            (SELECT entries.entry_id FROM entries 
              LEFT JOIN definitions 
              ON definitions.fk_entry_id=entries.entry_id 
              WHERE definitions.fk_entry_id IS NULL)
          """
                ).use { statement ->
                    statement.step()
                }
            }
        } catch (t: Throwable) {
            Log.e(LOG_TAG, "Could not remove entries, error: ${t.message}")
            return@withContext false
        }

        return@withContext true
    }

    suspend fun removeExamples(): Boolean = withContext(Dispatchers.IO) {
        _state = State.REMOVING_EXAMPLES

        try {
            _manager.write { conn ->
                conn.prepare(
                    """
          DELETE FROM examples 
          WHERE examples.example_id IN 
          (SELECT examples.example_id 
             FROM examples 
             LEFT JOIN example_links 
               ON examples.example_id = 
                 example_links.fk_example_id 
             LEFT JOIN definitions_examples_links 
               ON examples.example_id = 
                 definitions_examples_links.fk_example_id 
             WHERE example_links.fk_example_id IS NULL 
               AND 
               definitions_examples_links.fk_example_id IS 
              NULL 
              )
          """
                ).use { statement ->
                    statement.step()
                }
            }
            _manager.write { conn ->
                conn.prepare(
                    """
          DELETE FROM example_translations 
          WHERE example_translations.example_translation_id IN 
          (SELECT example_translations.example_translation_id 
             FROM example_translations LEFT JOIN example_links 
             ON example_translations.example_translation_id = 
               example_links.fk_example_translation_id 
             WHERE example_links.fk_example_translation_id IS NULL)
          """
                ).use { statement ->
                    statement.step()
                }
            }
        } catch (t: Throwable) {
            Log.e(LOG_TAG, "Could not remove examples, error: ${t.message}")
            return@withContext false
        }

        return@withContext true
    }
}
