package com.aaronhktan.cantonesedictionary.logic.database

import android.util.Log
import com.aaronhktan.cantonesedictionary.logic.entry.Entry
import com.aaronhktan.cantonesedictionary.logic.utils.InputMethod
import com.aaronhktan.cantonesedictionary.logic.utils.parseReturnedEntryRecords
import com.aaronhktan.cantonesedictionary.logic.utils.parseReturnedSearchHistoryRecords
import kotlin.uuid.Uuid

private const val LOG_TAG = "SQLUserHistory"

private const val addSearchSQL: String = """
      INSERT INTO user.search_history
        (search_text, search_options, timestamp)
      VALUES
        (?, ?, datetime('now'))
  """

private const val removeSearchSQL: String = """
      DELETE FROM user.search_history
      WHERE search_text = ? AND search_options = ? AND timestamp = ?
  """

private const val addViewSQL: String = """
      INSERT INTO user.view_history
        (traditional, simplified, jyutping, pinyin, timestamp)
      VALUES
        (?, ?, ?, ?, datetime('now'))
  """

private const val removeViewSQL: String = """
      DELETE FROM user.view_history
      WHERE traditional = ? AND simplified = ? AND jyutping = ? AND pinyin = ?
  """

private const val fetchSearchesSQL: String = """
      SELECT search_text as text, search_options AS options, timestamp
      FROM user.search_history
      ORDER BY timestamp DESC
      LIMIT 1000
  """

private const val fetchMostRecentSearchSQL: String = """
      SELECT search_text as text, search_options AS options, timestamp
      FROM user.search_history
      ORDER BY timestamp DESC
      LIMIT 1
  """

private const val fetchViewsSQL: String = """
      WITH matching_entry_ids AS (
        SELECT entry_id, timestamp
        FROM user.view_history as vh
        LEFT JOIN entries as e
        ON
          vh.traditional = e.traditional
          AND vh.simplified = e.simplified
          AND vh.pinyin = e.pinyin
          AND vh.jyutping = e.jyutping
        ORDER BY timestamp DESC
        LIMIT 1000
      ),

      matching_definition_ids AS (
        SELECT definition_id, definition FROM definitions WHERE fk_entry_id
          IN (
            SELECT entry_id FROM matching_entry_ids
          )
      ),

      matching_definitions AS (
        SELECT definition_id, fk_entry_id, fk_source_id, definition,
          label
        FROM definitions
        WHERE definitions.definition_id IN (
          SELECT definition_id FROM matching_definition_ids
        )
      ),

      matching_definition_groups AS (
        SELECT fk_entry_id,
          json_object('source', sourcename,
                      'definitions',
                      json_group_array(json_object(
                        'definition', definition))) AS definitions
        FROM matching_definitions AS md
        LEFT JOIN sources ON sources.source_id = md.fk_source_id
        GROUP BY fk_entry_id, fk_source_id
      ),

      matching_entries AS (
        SELECT entries.entry_id, simplified, traditional, jyutping, pinyin,
          json_group_array(json(definitions)) AS definitions
        FROM matching_definition_groups AS mdg
        LEFT JOIN entries ON entries.entry_id = mdg.fk_entry_id
        LEFT JOIN matching_entry_ids AS mei on mei.entry_id = mdg.fk_entry_id
        GROUP BY entries.entry_id
        ORDER BY max(timestamp) DESC
      )

      SELECT entry_id, traditional, simplified, jyutping, pinyin, definitions FROM
        matching_entries
  """

data class SearchHistoryItem(
    val id: Uuid = Uuid.random(),
    val searchTerm: String,
    val inputMethod: InputMethod,
    val timestamp: String
)

class SQLUserHistory {
    private var _manager: DatabaseManager

    constructor(manager: DatabaseManager) {
        _manager = manager
    }

    suspend fun addSearchToHistory(searchTerm: String, option: InputMethod) {
        Log.d(LOG_TAG, "Adding to search history: $searchTerm, $option")
        _manager.write { conn ->
            conn.prepare(addSearchSQL).use { statement ->
                statement.bindText(1, searchTerm)
                statement.bindInt(2, option.idx)
                statement.step()
            }
        }
    }

    suspend fun removeSearchFromHistory(search: SearchHistoryItem) {
        _manager.write { conn ->
            conn.prepare(removeSearchSQL).use { statement ->
                statement.bindText(1, search.searchTerm)
                statement.bindInt(2, search.inputMethod.idx)
                statement.bindText(3, search.timestamp)
                statement.step()
            }
        }
    }

    suspend fun addViewToHistory(entry: Entry) {
        _manager.write { conn ->
            conn.prepare(addViewSQL).use { statement ->
                statement.bindText(1, entry.traditional)
                statement.bindText(2, entry.simplified)
                statement.bindText(3, entry.jyutping)
                statement.bindText(4, entry.pinyin)
                statement.step()
            }
        }
    }

    suspend fun removeViewFromHistory(entry: Entry) {
        _manager.write { conn ->
            conn.prepare(removeViewSQL).use { statement ->
                statement.bindText(1, entry.traditional)
                statement.bindText(2, entry.simplified)
                statement.bindText(3, entry.jyutping)
                statement.bindText(4, entry.pinyin)
                statement.step()
            }
        }
    }

    suspend fun fetchSearchHistory(): List<SearchHistoryItem> {
        var results: List<SearchHistoryItem> = listOf()
        _manager.read { conn ->
            conn.prepare(fetchSearchesSQL).use { statement ->
                results = parseReturnedSearchHistoryRecords(statement)
            }
        }

        Log.d(LOG_TAG, "Results: $results")
        return results
    }

    suspend fun fetchMostRecentSearch(): SearchHistoryItem? {
        var results: List<SearchHistoryItem> = listOf()
        _manager.read { conn ->
            conn.prepare(fetchMostRecentSearchSQL).use { statement ->
                results = parseReturnedSearchHistoryRecords(statement)
            }
        }

        return results.firstOrNull()
    }

    suspend fun fetchViewHistory(): List<Entry> {
        var results: List<Entry> = listOf()
        _manager.read { conn ->
            conn.prepare(fetchViewsSQL).use { statement ->
                results = parseReturnedEntryRecords(statement)
            }
        }

        return results
    }
}