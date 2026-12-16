package com.aaronhktan.cantonesedictionary.logic.database

import android.content.Context
import android.net.Uri
import android.util.Log
import com.aaronhktan.cantonesedictionary.logic.utils.columnIndices
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.File
import kotlin.io.copyTo
import kotlin.io.outputStream
import kotlin.use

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
    private var _onDatabaseStateChange: (String) -> Unit

    private var _reason: SQLError? = null
    private var _onDatabaseErrorChange: (String) -> Unit
    private var _onConflictingSourcesFound: (List<ConflictingSource>) -> Unit

    constructor(
        manager: DatabaseManager,
        onDatabaseStateChange: (String) -> Unit,
        onDatabaseErrorChange: (String) -> Unit,
        onConflictingSourcesFound: (List<ConflictingSource>) -> Unit
    ) {
        _manager = manager
        _onDatabaseStateChange = onDatabaseStateChange
        _onDatabaseErrorChange = onDatabaseErrorChange
        _onConflictingSourcesFound = onConflictingSourcesFound
    }

    suspend fun dropIndices(): Boolean = withContext(Dispatchers.IO) {
        _onDatabaseStateChange(State.DROPPING_INDICES.descriptionString())

        try {
            _manager.writeWithoutTransaction { conn ->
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
        _onDatabaseStateChange(State.REBUILDING_INDICES.descriptionString())

        try {
            _manager.writeWithoutTransaction { conn ->
                conn.prepare(
                    sql = """
                        INSERT INTO main.entries_fts (rowid, pinyin, jyutping) 
                        SELECT rowid, pinyin, jyutping FROM entries
                    """
                ).use { statement ->
                    statement.step()
                }
                conn.prepare(
                    sql = """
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
        _onDatabaseStateChange(State.REMOVING_ENTRIES.descriptionString())

        try {
            _manager.writeWithoutTransaction { conn ->
                conn.prepare(
                    sql = """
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
        _onDatabaseStateChange(State.REMOVING_EXAMPLES.descriptionString())

        try {
            _manager.writeWithoutTransaction { conn ->
                conn.prepare(
                    sql = """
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

                conn.prepare(
                    sql = """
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

    suspend fun removeFailCleanup() = withContext(Dispatchers.IO) {
        Log.e(LOG_TAG, "Cleaning up after error: ${_reason?.descriptionString()}")
        try {
            _manager.writeWithoutTransaction { conn ->
                conn.prepare("ROLLBACK").use { statement ->
                    statement.step()
                }
            }
        } catch (t: Throwable) {
            Log.e(LOG_TAG, "Failed to roll back, error: ${t.message}")
        }

        // Turn off foreign keys, since the only place where we write is in this file
        // and we don't need it for any of the reads
        try {
            _manager.writeWithoutTransaction { conn ->
                conn.prepare("PRAGMA foreign_keys = OFF").use { statement ->
                    statement.step()
                }
            }
        } catch (t: Throwable) {
            Log.e(LOG_TAG, "Failed to disabled foreign keys, error: ${t.message}")
        }
    }

    suspend fun removeSources(sources: List<String>, skipCleanup: Boolean): Boolean =
        withContext(Dispatchers.IO) {
            if (sources.isEmpty()) {
                Log.w(LOG_TAG, "Attempted to remove zero sources!")
                return@withContext false
            }

            try {
                _onDatabaseStateChange(State.REMOVING_SOURCE.descriptionString())

                // Turn on foreign keys so the CASCADE triggers work correctly
                _manager.writeWithoutTransaction { conn ->
                    conn.prepare("PRAGMA foreign_keys = ON").use { statement ->
                        statement.step()
                    }
                    conn.prepare("SAVEPOINT source_deletion").use { statement ->
                        statement.step()
                    }
                }

                val types: MutableSet<String> = mutableSetOf()
                for (s in sources) {
                    _manager.read { conn ->
                        conn.prepare("SELECT other FROM sources WHERE sourcename = ?")
                            .use { statement ->
                                statement.bindText(1, s)
                                statement.step()
                                val other = statement.getText(0)
                                if (other.isEmpty()) {
                                    types.add("words")
                                }
                                for (type in other.split(",")) {
                                    types.add(type)
                                }
                            }
                    }

                    try {
                        _manager.writeWithoutTransaction { conn ->
                            conn.prepare("DELETE FROM sources WHERE sourcename = ?")
                                .use { statement ->
                                    statement.bindText(1, s)
                                    statement.step()
                                }
                        }
                    } catch (t: Throwable) {
                        Log.e(LOG_TAG, "Couldn't delete source, error: ${t.message}")
                        _reason = SQLError.SOURCE_DELETION_FAILURE
                        _onDatabaseErrorChange(_reason?.descriptionString() ?: "")
                        throw Throwable(_reason?.descriptionString())
                    }
                }

                try {
                    _manager.writeWithoutTransaction { conn ->
                        conn.prepare("RELEASE source_deletion").use { statement ->
                            statement.step()
                        }
                    }
                } catch (t: Throwable) {
                    Log.e(
                        LOG_TAG,
                        "Couldn't release source_deletion savepoint, error: ${t.message}"
                    )
                    _reason = SQLError.SAVEPOINT_RELEASE_FAILURE
                    _onDatabaseErrorChange(_reason?.descriptionString() ?: "")
                    throw Throwable(_reason?.descriptionString())
                }

                try {
                    _manager.writeWithoutTransaction { conn ->
                        conn.prepare("PRAGMA foreign_keys = OFF").use { statement ->
                            statement.step()
                        }
                        conn.prepare("SAVEPOINT source_removal").use { statement ->
                            statement.step()
                        }
                    }
                } catch (t: Throwable) {
                    Log.e(LOG_TAG, "Couldn't create source_removal savepoint, error: ${t.message}")
                    _reason = SQLError.SAVEPOINT_CREATE_FAILURE
                    _onDatabaseErrorChange(_reason?.descriptionString() ?: "")
                    throw Throwable(_reason?.descriptionString())
                }

                if (!dropIndices()) {
                    _reason = SQLError.INDEX_DROP_FAILURE
                    _onDatabaseErrorChange(_reason?.descriptionString() ?: "")
                    throw Throwable(_reason?.descriptionString())
                }

                if (types.isEmpty() || types.contains("words")) {
                    if (!removeEntries()) {
                        _reason = SQLError.ENTRY_REMOVE_FAILURE
                        _onDatabaseErrorChange(_reason?.descriptionString() ?: "")
                        throw Throwable(_reason?.descriptionString())
                    }
                }
                if (types.contains("examples")) {
                    if (!removeExamples()) {
                        _reason = SQLError.EXAMPLE_REMOVE_FAILURE
                        _onDatabaseErrorChange(_reason?.descriptionString() ?: "")
                        throw Throwable(_reason?.descriptionString())
                    }
                }

                if (!skipCleanup && !rebuildIndices()) {
                    _reason = SQLError.INDEX_REBUILD_FAILURE
                    _onDatabaseErrorChange(_reason?.descriptionString() ?: "")
                    throw Throwable(_reason?.descriptionString())
                }

                try {
                    _manager.writeWithoutTransaction { conn ->
                        conn.prepare("RELEASE source_removal").use { statement ->
                            statement.step()
                        }
                    }
                } catch (t: Throwable) {
                    Log.e(LOG_TAG, "Couldn't release source_removal savepoint, error: ${t.message}")
                    _reason = SQLError.SAVEPOINT_RELEASE_FAILURE
                    _onDatabaseErrorChange(_reason?.descriptionString() ?: "")
                    throw Throwable(_reason?.descriptionString())
                }

                if (!skipCleanup) {
                    _onDatabaseStateChange(State.CLEANING_UP.descriptionString())
                    try {
                        _manager.writeWithoutTransaction { conn ->
                            conn.prepare("VACUUM").use { statement ->
                                statement.step()
                            }
                        }
                    } catch (t: Throwable) {
                        Log.w(
                            LOG_TAG,
                            "Non-fatal error: could not vacuum after removing sources, error: ${t.message}"
                        )
                    }
                }
            } catch (_: Throwable) {
                removeFailCleanup()
                _onDatabaseStateChange(State.REMOVE_SOURCE_FAILED.descriptionString())
                return@withContext false
            }

            _onDatabaseStateChange(State.REMOVE_SOURCE_SUCCEEDED.descriptionString())
            return@withContext true
        }

    suspend fun insertSources(existingSources: Map<String, Int>): Boolean =
        withContext(Dispatchers.IO) {
            try {
                _manager.readWithoutTransaction { conn ->
                    conn.prepare(
                        sql = """
                            SELECT sourcename, sourceshortname, version, description, legal, 
                              link, update_url, other 
                              FROM db.sources
                        """
                    ).use { statement ->
                        val columnIndices = statement.columnIndices()
                        val sourceNameIdx = columnIndices["sourcename"]!!
                        val sourceShortNameIdx = columnIndices["sourceshortname"]!!
                        val versionIdx = columnIndices["version"]!!
                        val descriptionIdx = columnIndices["description"]!!
                        val legalIdx = columnIndices["legal"]!!
                        val linkIdx = columnIndices["link"]!!
                        val updateURLIdx = columnIndices["update_url"]!!
                        val otherIdx = columnIndices["other"]!!
                        while (statement.step()) {
                            val sourcename = statement.getText(sourceNameIdx)
                            val sourceShortName = statement.getText(sourceShortNameIdx)
                            val version = statement.getText(versionIdx)
                            val description = statement.getText(descriptionIdx)
                            val legal = statement.getText(legalIdx)
                            val link = statement.getText(linkIdx)
                            val updateURL = statement.getText(updateURLIdx)
                            val other = statement.getText(otherIdx)
                            if (existingSources.contains(sourcename)) {
                                _manager.writeWithoutTransaction { conn ->
                                    conn.prepare(
                                        sql = """
                                            INSERT INTO sources 
                                              (source_id, sourcename, sourceshortname, 
                                               version, description, legal, link, 
                                               update_url, other) 
                                               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                                        """
                                    ).use { statement ->
                                        statement.bindInt(1, existingSources[sourcename]!!)
                                        statement.bindText(2, sourcename)
                                        statement.bindText(3, sourceShortName)
                                        statement.bindText(4, version)
                                        statement.bindText(5, description)
                                        statement.bindText(6, legal)
                                        statement.bindText(7, link)
                                        statement.bindText(8, updateURL)
                                        statement.bindText(9, other)
                                        statement.step()
                                    }
                                }
                            } else {
                                _manager.writeWithoutTransaction { conn ->
                                    conn.prepare(
                                        sql = """
                                            INSERT INTO sources 
                                              (sourcename, sourceshortname, 
                                               version, description, legal, link, 
                                               update_url, other) 
                                               VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                                        """
                                    ).use { statement ->
                                        statement.bindText(1, sourcename)
                                        statement.bindText(2, sourceShortName)
                                        statement.bindText(3, version)
                                        statement.bindText(4, description)
                                        statement.bindText(5, legal)
                                        statement.bindText(6, link)
                                        statement.bindText(7, updateURL)
                                        statement.bindText(8, other)
                                        statement.step()
                                    }
                                }
                            }
                        }
                    }
                }
            } catch (t: Throwable) {
                Log.e(LOG_TAG, "Failed to insert sources, error: ${t.message}")
                return@withContext false
            }

            return@withContext true
        }

    suspend fun insertEntries(): Boolean = withContext(Dispatchers.IO) {
        _onDatabaseStateChange(State.INSERTING_ENTRIES.descriptionString())

        try {
            _manager.writeWithoutTransaction { conn ->
                conn.prepare(
                    sql = """
                        INSERT INTO entries(traditional, simplified, pinyin, jyutping, frequency)
                          SELECT traditional, simplified, pinyin, jyutping, frequency 
                          FROM db.entries
                    """
                ).use { statement ->
                    statement.step()
                }
            }
        } catch (t: Throwable) {
            Log.e(LOG_TAG, "Failed to insert entries, error: ${t.message}")
            return@withContext false
        }

        return@withContext true
    }

    suspend fun insertDefinitions(): Boolean = withContext(Dispatchers.IO) {
        _onDatabaseStateChange(State.INSERTING_DEFINITIONS.descriptionString())

        try {
            _manager.writeWithoutTransaction { conn ->
                conn.prepare(
                    sql = """
                        WITH definitions_tmp AS ( 
                          SELECT entries.traditional AS traditional, 
                            entries.simplified AS simplified, 
                            entries.pinyin AS pinyin, entries.jyutping AS jyutping, 
                            sources.sourcename AS sourcename, 
                            definitions.definition AS definition, 
                            definitions.label AS label 
                          FROM db.entries, db.definitions, db.sources 
                          WHERE db.definitions.fk_entry_id = db.entries.entry_id 
                          AND db.definitions.fk_source_id = db.sources.source_id 
                          ) 
                         
                        INSERT INTO definitions(definition, label, fk_entry_id, 
                        fk_source_id) 
                          SELECT d.definition, d.label, e.entry_id, s.source_id 
                          FROM definitions_tmp AS d, sources AS s, entries AS e 
                          WHERE d.sourcename = s.sourcename 
                            AND d.traditional = e.traditional 
                            AND d.simplified = e.simplified 
                            AND d.pinyin = e.pinyin 
                            AND d.jyutping = e.jyutping
                    """
                ).use { statement ->
                    statement.step()
                }
            }
        } catch (t: Throwable) {
            Log.e(LOG_TAG, "Failed to insert definitions, error: ${t.message}")
            return@withContext false
        }

        return@withContext true
    }

    suspend fun insertExamples(): Boolean = withContext(Dispatchers.IO) {
        _onDatabaseStateChange(State.INSERTING_EXAMPLES.descriptionString())

        try {
            _manager.writeWithoutTransaction { conn ->
                conn.prepare(
                    sql = """
                        INSERT INTO examples 
                            (example_id, traditional, simplified, pinyin, jyutping, language) 
                          SELECT example_id, traditional, simplified, pinyin, jyutping, language 
                          FROM db.examples
                    """
                ).use { statement ->
                    statement.step()
                }

                conn.prepare(
                    sql = """
                        INSERT INTO example_translations(example_translation_id, translation, language) 
                          SELECT example_translation_id, translation, language 
                          FROM db.example_translations
                    """
                ).use { statement ->
                    statement.step()
                }

                conn.prepare(
                    sql = """
                        WITH example_links_with_source AS ( 
                          SELECT example_links.fk_example_id as fk_csi, 
                            example_links.fk_example_translation_id as fk_eti, 
                            sources.sourcename AS sourcename, 
                            example_links.direct as direct 
                          FROM db.example_links, db.sources 
                          WHERE db.example_links.fk_source_id = db.sources.source_id 
                          ), 
                         
                        example_links_with_foreign_key AS ( 
                          SELECT traditional, simplified, pinyin, jyutping, language, 
                            fk_eti, direct, sourcename 
                          FROM example_links_with_source as elws, 
                            db.examples AS e 
                          WHERE elws.fk_csi = e.example_id 
                          ) 
                         
                        INSERT INTO example_links( 
                          fk_example_id, fk_example_translation_id, 
                          fk_source_id, direct) 
                          SELECT e.example_id, elwfk.fk_eti, 
                          s.source_id, elwfk.direct 
                          FROM example_links_with_foreign_key AS elwfk, sources as s, 
                          examples AS e 
                          WHERE s.sourcename = elwfk.sourcename 
                          AND e.traditional = elwfk.traditional 
                          AND e.simplified = elwfk.simplified 
                          AND e.pinyin = elwfk.pinyin 
                          AND e.jyutping = elwfk.jyutping 
                          AND e.language = elwfk.language 
                    """
                ).use { statement ->
                    statement.step()
                }

                conn.prepare(
                    sql = """
                        WITH entry_and_definitions AS ( 
                          SELECT entries.traditional AS traditional, 
                            entries.simplified AS simplified, 
                            entries.pinyin AS pinyin, 
                            entries.jyutping AS jyutping, 
                            definitions.definition AS definition, 
                            definitions.label AS label, 
                            definitions.definition_id AS definition_id, 
                            sources.sourcename AS source 
                          FROM db.entries, db.definitions, db.sources 
                          WHERE db.definitions.fk_entry_id = db.entries.entry_id 
                            AND db.definitions.fk_source_id = db.sources.source_id 
                            ), 
                         
                        defs_e_links_tmp AS ( 
                          SELECT 
                            e.traditional AS sentence_traditional, 
                            e.simplified AS sentence_simplified, 
                            e.pinyin AS sentence_pinyin, 
                            e.jyutping AS sentence_jyutping, 
                            e.language AS sentence_language, 
                            ed.definition AS definition, 
                            ed.label AS label, 
                            ed.traditional AS traditional, 
                            ed.simplified AS simplified, 
                            ed.pinyin AS pinyin, 
                            ed.jyutping AS jyutping, 
                            ed.source AS source 
                          FROM db.definitions_examples_links AS dsl, 
                            db.examples AS e, 
                            entry_and_definitions AS ed 
                          WHERE dsl.fk_definition_id = ed.definition_id 
                            AND dsl.fk_example_id = e.example_id 
                            ), 
                         
                        new_entry_and_definitions AS ( 
                          SELECT entries.traditional AS traditional, 
                            entries.simplified AS simplified, 
                            entries.pinyin AS pinyin, 
                            entries.jyutping AS jyutping, 
                            definitions.definition AS definition, 
                            definitions.label AS label, 
                            definitions.definition_id AS definition_id, 
                            sources.sourcename AS source 
                          FROM entries, definitions, sources 
                          WHERE definitions.fk_entry_id = entries.entry_id 
                            AND definitions.fk_source_id = sources.source_id 
                            ) 
                         
                        INSERT INTO definitions_examples_links( 
                          fk_definition_id, fk_example_id) 
                          SELECT ned.definition_id, e.example_id 
                        FROM defs_e_links_tmp AS dsl, 
                          new_entry_and_definitions AS ned, 
                          examples AS e 
                          WHERE dsl.sentence_traditional = e.traditional 
                          AND dsl.sentence_simplified = e.simplified 
                          AND dsl.sentence_pinyin = e.pinyin 
                          AND dsl.sentence_jyutping = e.jyutping 
                          AND dsl.sentence_language = e.language 
                          AND dsl.definition = ned.definition 
                          AND dsl.label = ned.label 
                          AND dsl.traditional = ned.traditional 
                          AND dsl.simplified = ned.simplified 
                          AND dsl.pinyin = ned.pinyin 
                          AND dsl.jyutping = ned.jyutping 
                          AND dsl.source = ned.source
                    """
                ).use { statement ->
                    statement.step()
                }
            }
        } catch (t: Throwable) {
            Log.e(LOG_TAG, "Failed to insert examples, error: ${t.message}")
            return@withContext false
        }

        return@withContext true
    }

    suspend fun addFailCleanup() = withContext(Dispatchers.IO) {
        Log.e(LOG_TAG, "Cleaning up after failing to add database, ${_reason?.descriptionString()}")
        try {
            _manager.writeWithoutTransaction { conn ->
                conn.prepare("ROLLBACK").use { statement ->
                    statement.step()
                }
            }
        } catch (t: Throwable) {
            Log.e(LOG_TAG, "Failed to roll back, error: ${t.message}")
        }

        try {
            _manager.detachDatabase()
        } catch (t: Throwable) {
            Log.e(LOG_TAG, "Failed to detach database, error: ${t.message}")
        }

        try {
            _manager.writeWithoutTransaction { conn ->
                conn.prepare("PRAGMA foreign_keys = OFF").use { statement ->
                    statement.step()
                }
            }
        } catch (t: Throwable) {
            Log.e(LOG_TAG, "Failed to disabled foreign keys, error: ${t.message}")
        }
    }

    suspend fun addSource(context: Context, path: Uri, overwriteConflictingSource: Boolean) =
        withContext(Dispatchers.IO) {
            _onDatabaseStateChange(State.ADDING_SOURCE.descriptionString())

            val tmp = File(context.cacheDir, "db.tmp")
            try {
                try {
                    context.contentResolver.openInputStream(path).use { inputStream ->
                        tmp.outputStream().use { tmpOutputStream ->
                            inputStream?.copyTo(tmpOutputStream)
                        }
                    }

                    _manager.attachDatabase(tmp.path)
                } catch (t: Throwable) {
                    Log.e(LOG_TAG, "Couldn't attach database from file: error: ${t.message}")
                    _reason = SQLError.DATABASE_ATTACH_FAILURE
                    _onDatabaseErrorChange(_reason?.descriptionString() ?: "")
                    throw Throwable(_reason?.descriptionString())
                }

                var version = 0
                try {
                    _manager.read { conn ->
                        conn.prepare("PRAGMA db.user_version").use { statement ->
                            statement.step()
                            version = statement.getInt(0)
                        }
                    }
                } catch (t: Throwable) {
                    Log.e(LOG_TAG, "Couldn't read attached database's version: ${t.message}")
                    _reason = SQLError.VERSION_READ_FAILURE
                    _onDatabaseErrorChange(_reason?.descriptionString() ?: "")
                    throw Throwable(_reason?.descriptionString())
                }
                if (version != DATABASE_VERSION) {
                    _reason = SQLError.VERSION_INVALID
                    _onDatabaseErrorChange(_reason?.descriptionString() ?: "")
                    throw Throwable(_reason?.descriptionString())
                }

                val existingSources: MutableMap<String, Int> = mutableMapOf()
                if (overwriteConflictingSource) {
                    val sourcesToRemove: MutableList<String> = mutableListOf()
                    try {
                        _manager.read { conn ->
                            conn.prepare(
                                sql = """
                                SELECT source_id, sourcename 
                                    FROM sources WHERE sourcename IN 
                                      (SELECT sourcename FROM db.sources)
                            """
                            ).use { statement ->
                                while (statement.step()) {
                                    sourcesToRemove.add(statement.getText(1))
                                    existingSources[statement.getText(1)] = statement.getInt(0)
                                }
                            }
                        }
                    } catch (_: Throwable) {
                        _reason = SQLError.DATABASE_SOURCE_INVALID
                        _onDatabaseErrorChange(_reason?.descriptionString() ?: "")
                        throw Throwable(_reason?.descriptionString())
                    }

                    try {
                        removeSources(sourcesToRemove, skipCleanup = true)
                    } catch (_: Throwable) {
                        _reason = SQLError.SOURCE_DELETION_FAILURE
                        _onDatabaseErrorChange(_reason?.descriptionString() ?: "")
                        throw Throwable(_reason?.descriptionString())
                    }
                } else {
                    val conflictingSources: MutableList<ConflictingSource> = mutableListOf()
                    _manager.read { conn ->
                        conn.prepare(
                            sql = """
                            SELECT s.sourcename, s.version AS in_database_version, 
                              dbs.version AS new_file_version 
                              FROM sources AS s, db.sources AS dbs 
                            WHERE s.sourcename IN 
                              (SELECT sourcename FROM db.sources) 
                              AND s.sourcename = dbs.sourcename
                        """
                        ).use { statement ->
                            while (statement.step()) {
                                conflictingSources.add(
                                    ConflictingSource(
                                        name = statement.getText(0),
                                        existingVersion = statement.getText(1),
                                        newVersion = statement.getText(2)
                                    )
                                )
                            }
                        }
                    }

                    if (conflictingSources.isNotEmpty()) {
                        _onConflictingSourcesFound(conflictingSources.toList())
                        _reason = SQLError.DATABASE_SOURCE_CONFLICT
                        _onDatabaseErrorChange(_reason?.descriptionString() ?: "")
                        throw Throwable(_reason?.descriptionString())
                    }
                }

                if (!dropIndices()) {
                    _reason = SQLError.INDEX_DROP_FAILURE
                    _onDatabaseErrorChange(_reason?.descriptionString() ?: "")
                    throw Throwable(_reason?.descriptionString())
                }

                try {
                    _manager.writeWithoutTransaction { conn ->
                        conn.prepare("SAVEPOINT source_addition").use { statement ->
                            statement.step()
                        }
                    }
                } catch (_: Throwable) {
                    _reason = SQLError.SAVEPOINT_CREATE_FAILURE
                    _onDatabaseErrorChange(_reason?.descriptionString() ?: "")
                    throw Throwable(_reason?.descriptionString())
                }

                if (!insertSources(existingSources)) {
                    _reason = SQLError.SOURCE_INSERTION_FAILURE
                    _onDatabaseErrorChange(_reason?.descriptionString() ?: "")
                    throw Throwable(_reason?.descriptionString())
                }

                if (!insertEntries()) {
                    _reason = SQLError.ENTRY_INSERT_FAILURE
                    _onDatabaseErrorChange(_reason?.descriptionString() ?: "")
                    throw Throwable(_reason?.descriptionString())
                }

                if (!insertDefinitions()) {
                    _reason = SQLError.DEFINITION_INSERT_FAILURE
                    _onDatabaseErrorChange(_reason?.descriptionString() ?: "")
                    throw Throwable(_reason?.descriptionString())
                }

                if (!insertExamples()) {
                    _reason = SQLError.EXAMPLE_INSERT_FAILURE
                    _onDatabaseErrorChange(_reason?.descriptionString() ?: "")
                    throw Throwable(_reason?.descriptionString())
                }

                try {
                    _manager.writeWithoutTransaction { conn ->
                        conn.prepare("RELEASE source_addition").use { statement ->
                            statement.step()
                        }
                    }
                } catch (_: Throwable) {
                    _reason = SQLError.SAVEPOINT_RELEASE_FAILURE
                    _onDatabaseErrorChange(_reason?.descriptionString() ?: "")
                    throw Throwable(_reason?.descriptionString())
                }

                if (!rebuildIndices()) {
                    _reason = SQLError.INDEX_REBUILD_FAILURE
                    _onDatabaseErrorChange(_reason?.descriptionString() ?: "")
                    throw Throwable(_reason?.descriptionString())
                }

                try {
                    _manager.detachDatabase()
                } catch (t: Throwable) {
                    Log.w(
                        LOG_TAG,
                        "Non-fatal error: Could not detach database after adding source, error: ${t.message}"
                    )
                }
            } catch (_: Throwable) {
                addFailCleanup()
                _onDatabaseStateChange(State.ADD_SOURCE_FAILED.descriptionString())
                return@withContext false
            } finally {
                tmp.delete()
            }

            _onDatabaseStateChange(State.ADD_SOURCE_SUCCEEDED.descriptionString())
            return@withContext true
        }
}
