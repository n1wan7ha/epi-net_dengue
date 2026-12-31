package lk.epinet.dengue

import android.Manifest
import android.annotation.SuppressLint
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.location.Location
import android.location.LocationManager
import android.os.Build
import androidx.core.content.ContextCompat
import androidx.core.content.IntentCompat
import androidx.core.location.LocationManagerCompat
import java.time.Duration

/** NONE: not allowed. OPEN: only while the app is open. ALWAYS: also when it is closed. */
enum class HereAllowed { NONE, OPEN, ALWAYS }

/**
 * "Dengue where I am": Android tells this receiver when the phone has moved a few kilometres.
 *
 * Only an approximate position is asked for. It becomes a district name here and is then
 * forgotten: no position is saved, logged or sent.
 */
class Here : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        val at = IntentCompat.getParcelableExtra(intent, LocationManager.KEY_LOCATION_CHANGED, Location::class.java) ?: return
        // A position this rough could be in the wrong district.
        if (at.hasAccuracy() && at.accuracy > 6_000) return
        val store = Store.of(context)
        val code = store.borders.of(at.latitude, at.longitude, store.mine.value.area)
        var found: Arrival? = null
        store.change { mine -> areaCheck(mine, store.site.value, code, today()).also { found = it.first }.second }
        val site = store.site.value
        if (site != null) found?.let { Messages.here(context, it, site) }
    }

    companion object {
        @SuppressLint("InlinedApi") // asked for only when allowed() says OPEN, so from Android 10
        const val BACKGROUND = Manifest.permission.ACCESS_BACKGROUND_LOCATION

        /** The phone's own location switch, which stops it for every app. */
        fun switchedOn(context: Context): Boolean =
            context.getSystemService(LocationManager::class.java)?.let(LocationManagerCompat::isLocationEnabled) == true

        private fun has(context: Context, permission: String) =
            ContextCompat.checkSelfPermission(context, permission) == PackageManager.PERMISSION_GRANTED

        fun allowed(context: Context): HereAllowed = when {
            !has(context, Manifest.permission.ACCESS_COARSE_LOCATION) -> HereAllowed.NONE
            Build.VERSION.SDK_INT < 29 || has(context, BACKGROUND) -> HereAllowed.ALWAYS
            else -> HereAllowed.OPEN
        }

        /**
         * Start or stop listening, as the person chose. Called whenever the app opens and after a
         * restart. Network or fused position only, so the GPS is never switched on for this.
         */
        @SuppressLint("MissingPermission") // checked by allowed()
        fun schedule(context: Context) {
            val places = context.getSystemService(LocationManager::class.java) ?: return
            val call = PendingIntent.getBroadcast(
                context, 0, Intent(context, Here::class.java),
                // Android adds the position to this message, so it must be allowed to change it.
                PendingIntent.FLAG_UPDATE_CURRENT or if (Build.VERSION.SDK_INT >= 31) PendingIntent.FLAG_MUTABLE else 0,
            )
            places.removeUpdates(call)
            if (!Store.of(context).mine.value.here || allowed(context) == HereAllowed.NONE) return
            val wanted = if (Build.VERSION.SDK_INT >= 31) listOf(LocationManager.FUSED_PROVIDER, LocationManager.NETWORK_PROVIDER) else listOf(LocationManager.NETWORK_PROVIDER)
            val provider = wanted.firstOrNull { it in places.allProviders } ?: return
            try {
                places.requestLocationUpdates(provider, Duration.ofMinutes(15).toMillis(), 3_000f, call)
            } catch (_: SecurityException) {
                // permission was taken away a moment ago
            }
        }
    }
}
