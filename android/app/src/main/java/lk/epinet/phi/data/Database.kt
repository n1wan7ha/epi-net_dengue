package lk.epinet.phi.data

import android.content.Context
import androidx.room.Dao
import androidx.room.Database
import androidx.room.Entity
import androidx.room.Index
import androidx.room.Insert
import androidx.room.PrimaryKey
import androidx.room.Query
import androidx.room.Room
import androidx.room.RoomDatabase
import androidx.room.Transaction
import kotlinx.coroutines.flow.Flow
import net.zetetic.database.sqlcipher.SupportOpenHelperFactory

/** A task the PHI was given, copied from the server so it can be read offline. */
@Entity(tableName = "tasks")
data class TaskRow(
    @PrimaryKey val id: String,
    val username: String, // whose list this is, so two PHIs on one phone never mix
    val priority: String,
    val dueAt: String,
    val status: String,
    val category: String,
    val mohName: String,
    val reports: Int,
    val lat: Double?,
    val lng: Double?,
    val inspectedAt: String?,
)

/**
 * One inspection recorded on the phone: the outbox.
 *
 * [uuid] is made when the PHI presses Save and never changes. Every retry sends the same
 * uuid, and the server keeps one row per uuid, so a record is never stored twice.
 */
@Entity(tableName = "outbox", indices = [Index("username", "state")])
data class OutboxRow(
    @PrimaryKey val uuid: String,
    val username: String,
    val taskId: String,
    val inspectedAt: String, // ISO 8601 with the phone's offset, e.g. 2026-12-26T10:15:00+05:30
    val larvicideG: Double,
    val wetContainers: Int,
    val positiveContainers: Int,
    val notes: String?,
    val state: String = PENDING,
    val reason: String? = null, // why the server refused it
    val savedAtMillis: Long,
    val sentAtMillis: Long? = null,
) {
    companion object {
        const val PENDING = "PENDING"
        const val SENT = "SENT"
        const val REFUSED = "REFUSED"
    }
}

@Dao
interface TaskDao {
    @Query("select * from tasks where username = :username order by status <> 'ASSIGNED', dueAt")
    fun watch(username: String): Flow<List<TaskRow>>

    @Query("delete from tasks where username = :username")
    suspend fun clear(username: String)

    @Insert
    suspend fun insert(rows: List<TaskRow>)

    /** Swap the whole list in one step, so the screen never shows half a list. */
    @Transaction
    suspend fun replace(username: String, rows: List<TaskRow>) {
        clear(username)
        insert(rows)
    }
}

@Dao
interface OutboxDao {
    @Insert
    suspend fun add(row: OutboxRow)

    @Query("select * from outbox where username = :username order by savedAtMillis desc")
    fun watch(username: String): Flow<List<OutboxRow>>

    @Query(
        "select * from outbox where username = :username and state = 'PENDING' " +
            "order by savedAtMillis limit :limit",
    )
    suspend fun pending(username: String, limit: Int): List<OutboxRow>

    @Query("update outbox set state = 'SENT', sentAtMillis = :now where uuid in (:uuids)")
    suspend fun markSent(uuids: List<String>, now: Long)

    @Query("update outbox set state = 'REFUSED', reason = :reason where uuid = :uuid")
    suspend fun markRefused(uuid: String, reason: String)
}

@Database(entities = [TaskRow::class, OutboxRow::class], version = 1)
abstract class PhiDatabase : RoomDatabase() {
    abstract fun tasks(): TaskDao
    abstract fun outbox(): OutboxDao

    companion object {
        /** Opens the database file encrypted with SQLCipher (AES-256), keyed from the [Vault]. */
        fun open(context: Context, vault: Vault): PhiDatabase {
            System.loadLibrary("sqlcipher")
            return Room.databaseBuilder(context, PhiDatabase::class.java, "phi.db")
                .openHelperFactory(SupportOpenHelperFactory(vault.databaseKey()))
                .build()
        }
    }
}
