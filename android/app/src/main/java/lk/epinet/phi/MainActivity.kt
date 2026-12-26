package lk.epinet.phi

import android.content.pm.ApplicationInfo
import android.os.Bundle
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import lk.epinet.phi.ui.PhiRoot
import lk.epinet.phi.ui.theme.EPINETPHITheme

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // Release builds: no screenshots and no preview in the recent-apps list, because the
        // screens show case details. Debug builds allow them, for testing and report figures.
        if (applicationInfo.flags and ApplicationInfo.FLAG_DEBUGGABLE == 0) {
            window.setFlags(WindowManager.LayoutParams.FLAG_SECURE, WindowManager.LayoutParams.FLAG_SECURE)
        }
        enableEdgeToEdge()
        setContent {
            EPINETPHITheme {
                PhiRoot(application as PhiApp)
            }
        }
    }
}
