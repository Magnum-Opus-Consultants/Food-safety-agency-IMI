import java.io.FileInputStream
import java.util.Properties

plugins {
    id("com.android.application")
    // The Flutter Gradle Plugin must be applied after the Android and Kotlin Gradle plugins.
    id("dev.flutter.flutter-gradle-plugin")
}

// Release signing: ../../../imi-signing/key.properties (outside the project; IMI_KEY_PROPERTIES may point elsewhere).
// It holds storePassword, keyPassword, keyAlias, storeFile. Without it a RELEASE build fails: it is never signed with the debug key.
val keyPropertiesFile: File = System.getenv("IMI_KEY_PROPERTIES")?.let { file(it) }
    ?: rootProject.file("../../imi-signing/key.properties")
val keyProperties = Properties().apply {
    if (keyPropertiesFile.isFile) FileInputStream(keyPropertiesFile).use { load(it) }
}
val hasReleaseKey = listOf("storePassword", "keyPassword", "keyAlias", "storeFile").all { !keyProperties.getProperty(it).isNullOrBlank() }

android {
    namespace = "za.co.fsapty.imi_inspector"
    buildFeatures { resValues = true }   // needed for the imi_secure_window switch below
    compileSdk = flutter.compileSdkVersion
    ndkVersion = flutter.ndkVersion

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    defaultConfig {
        // TODO: Specify your own unique Application ID (https://developer.android.com/studio/build/application-id.html).
        applicationId = "za.co.fsapty.imi_inspector"
        // You can update the following values to match your application needs.
        // For more information, see: https://flutter.dev/to/review-gradle-config.
        minSdk = flutter.minSdkVersion
        targetSdk = flutter.targetSdkVersion
        // Uses the version code from pubspec.yaml. When using split APKs, 1000 * ABI_VERSION
        // is added automatically by Flutter. (https://developer.android.com/studio/build/configure-apk-splits#configure-APK-versions)
        // You can force using the value of versionCode by specifying the `-P force-version-code-ignoring-abi=true`
        // flag during build.
        versionCode = flutter.versionCode
        versionName = flutter.versionName
    }

    signingConfigs {
        if (hasReleaseKey) {
            create("release") {
                storeFile = file(keyProperties.getProperty("storeFile"))
                storePassword = keyProperties.getProperty("storePassword")
                keyAlias = keyProperties.getProperty("keyAlias")
                keyPassword = keyProperties.getProperty("keyPassword")
            }
        }
    }

    buildTypes {
        release {
            if (hasReleaseKey) signingConfig = signingConfigs.getByName("release")
            // R8: shrink and obfuscate the Java/Kotlin side (the Dart side is obfuscated by --obfuscate, see build_release.ps1).
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
        }
        all {
            // Screenshot block (FLAG_SECURE) is ON unless the build is made with IMI_QA_SCREENSHOTS=1 (internal test builds only,
            // so testers can capture screens). Normal and release builds never set it.
            val qaScreens = System.getenv("IMI_QA_SCREENSHOTS") == "1"
            resValue("bool", "imi_secure_window", if (qaScreens) "false" else "true")
        }
    }
}

kotlin {
    compilerOptions {
        jvmTarget = org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17
    }
}

flutter {
    source = "../.."
}

dependencies {
    // FileProvider: hands the downloaded app update to Android's installer (MainActivity.kt, AndroidManifest.xml).
    implementation("androidx.core:core:1.13.1")
}

// Fail closed: a release build without the release key stops here instead of being signed with the debug key.
gradle.taskGraph.whenReady {
    val wantsRelease = allTasks.any { it.project == project && it.name.contains("Release") && (it.name.startsWith("assemble") || it.name.startsWith("bundle") || it.name.startsWith("package")) }
    if (wantsRelease && !hasReleaseKey) {
        throw GradleException("Release signing key not found: expected key.properties at ${keyPropertiesFile.absolutePath} (or set IMI_KEY_PROPERTIES). A release build is never signed with the debug key.")
    }
}
