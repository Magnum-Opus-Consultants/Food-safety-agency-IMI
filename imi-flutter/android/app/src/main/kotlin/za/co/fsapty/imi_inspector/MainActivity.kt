package za.co.fsapty.imi_inspector

import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.view.WindowManager
import androidx.core.content.FileProvider
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel
import java.io.File

class MainActivity : FlutterActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        // FLAG_SECURE: no screenshots, no screen recording or casting of the app, and a blank thumbnail in the recent-apps view.
        // Set before the content is drawn.
        // Always on, except in internal test builds made with IMI_QA_SCREENSHOTS=1 (see build.gradle.kts).
        if (resources.getBoolean(R.bool.imi_secure_window)) {
            window.setFlags(WindowManager.LayoutParams.FLAG_SECURE, WindowManager.LayoutParams.FLAG_SECURE)
        }
        super.onCreate(savedInstanceState)
    }

    // The app update (lib/update/update_platform.dart). The Dart side downloads the APK into <cache>/updates/ and checks its size and
    // SHA-256; here it is only handed to Android's installer, which asks the person to confirm. Nothing is installed silently.
    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, UPDATE_CHANNEL).setMethodCallHandler { call, result ->
            try {
                when (call.method) {
                    "versionCode" -> result.success(installedVersionCode())
                    "canInstall" -> result.success(canInstallUpdates())
                    "openInstallSettings" -> result.success(openInstallSettings())
                    "install" -> result.success(install(call.argument<String>("path")))
                    else -> result.notImplemented()
                }
            } catch (e: Exception) {
                result.error("update_failed", e.message, null)
            }
        }
    }

    @Suppress("DEPRECATION")
    private fun installedVersionCode(): Long {
        val info = packageManager.getPackageInfo(packageName, 0)
        return if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) info.longVersionCode else info.versionCode.toLong()
    }

    /** Android 8+: "Allow from this source" for this app (asked once). Older Android asks inside its installer. */
    private fun canInstallUpdates(): Boolean =
        Build.VERSION.SDK_INT < Build.VERSION_CODES.O || packageManager.canRequestPackageInstalls()

    private fun openInstallSettings(): Boolean = try {
        val intent = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:$packageName"))
        } else {
            Intent(Settings.ACTION_SECURITY_SETTINGS)
        }
        startActivity(intent)
        true
    } catch (e: Exception) {
        false
    }

    /** Opens Android's installer for [path], which must be an .apk directly in <cache>/updates/ (nothing else is ever shared). */
    private fun install(path: String?): Boolean {
        if (path.isNullOrEmpty()) return false
        val dir = File(cacheDir, "updates").canonicalFile
        val apk = File(path).canonicalFile
        if (apk.parentFile != dir || !apk.isFile || !apk.name.endsWith(".apk")) return false
        return try {
            val uri = FileProvider.getUriForFile(this, "$packageName.updates", apk)
            val intent = Intent(Intent.ACTION_VIEW)
                .setDataAndType(uri, "application/vnd.android.package-archive")
                .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            startActivity(intent)
            true
        } catch (e: Exception) {
            false
        }
    }

    companion object {
        private const val UPDATE_CHANNEL = "za.co.fsapty.imi_inspector/updates"
    }
}
