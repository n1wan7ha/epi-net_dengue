package lk.epinet.phi

import android.content.Context
import android.content.pm.ApplicationInfo
import android.os.Bundle
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.SystemBarStyle
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.ui.Modifier
import lk.epinet.phi.ui.Language
import lk.epinet.phi.ui.PhiRoot
import lk.epinet.phi.ui.theme.EPINETPHITheme

class MainActivity : ComponentActivity() {
    // English, Sinhala or Tamil, as the PHI chose (see Language).
    override fun attachBaseContext(newBase: Context) {
        super.attachBaseContext(Language.wrap(newBase))
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // Release builds: no screenshots and no preview in the recent-apps list, because the
        // screens show case details. Debug builds allow them, for testing and report figures.
        if (applicationInfo.flags and ApplicationInfo.FLAG_DEBUGGABLE == 0) {
            window.setFlags(WindowManager.LayoutParams.FLAG_SECURE, WindowManager.LayoutParams.FLAG_SECURE)
        }
        // White status-bar icons always: they sit on the red demo notice in both modes.
        enableEdgeToEdge(statusBarStyle = SystemBarStyle.dark(android.graphics.Color.TRANSPARENT))
        setContent {
            EPINETPHITheme(resources.configuration.locales[0].language) {
                // The Surface paints the page in the theme's background colour and sets the
                // text colour to match. Without it a phone in dark mode got light text on the
                // window's white background (found on the Note 10+).
                Surface(Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background) {
                    PhiRoot(application as PhiApp)
                }
            }
        }
    }
}
