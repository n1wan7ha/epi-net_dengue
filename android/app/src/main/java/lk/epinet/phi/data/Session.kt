package lk.epinet.phi.data

import android.content.Context
import androidx.core.content.edit
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

/** Who is signed in. Passwords are never stored; the token is kept sealed in the [Vault]. */
data class Account(val serverUrl: String, val username: String)

class Session(context: Context, private val vault: Vault) {
    private val prefs = context.getSharedPreferences("session", Context.MODE_PRIVATE)
    private val current = MutableStateFlow(load())

    /** The account on this phone, or null before the first sign-in. */
    val account: StateFlow<Account?> = current.asStateFlow()

    /** Remembered to fill in the sign-in form (not secret). */
    val lastServer: String get() = prefs.getString("server", null) ?: DEFAULT_SERVER
    val lastGateUser: String get() = prefs.getString("gate_user", null) ?: ""

    fun signedIn(account: Account, gateUser: String, token: String, expiresInSeconds: Long) {
        vault.put(TOKEN, token.toByteArray())
        prefs.edit {
            putString("server", account.serverUrl)
            putString("gate_user", gateUser)
            putString("username", account.username)
            putLong("expires_at", System.currentTimeMillis() + expiresInSeconds * 1000)
        }
        current.value = account
    }

    /** The token, or null when it has expired or was never there: then the PHI signs in again. */
    fun token(): String? {
        if (System.currentTimeMillis() >= prefs.getLong("expires_at", 0)) return null
        return runCatching { vault.get(TOKEN)?.decodeToString() }.getOrNull()
    }

    /** The server refused the token: forget it, keep the account and its outbox. */
    fun tokenRejected() {
        vault.remove(TOKEN)
        prefs.edit { remove("expires_at") }
    }

    fun signOut() {
        tokenRejected()
        prefs.edit { remove("username") }
        current.value = null
    }

    private fun load(): Account? {
        val username = prefs.getString("username", null) ?: return null
        return Account(prefs.getString("server", null) ?: DEFAULT_SERVER, username)
    }

    companion object {
        private const val TOKEN = "token"

        /** With `adb reverse tcp:8000 tcp:8000` the phone reaches the laptop's API here. */
        const val DEFAULT_SERVER = "http://127.0.0.1:8000"
    }
}
