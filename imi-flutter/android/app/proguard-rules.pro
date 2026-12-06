# R8 keep rules for the release build.
# Flutter's own rules are added by the Flutter Gradle plugin; the plugins below ship consumer rules too. These are belt and braces
# for the parts reached through JNI or reflection.

# SQLCipher (net.zetetic:sqlcipher-android): native code calls back into these classes by name.
-keep class net.zetetic.database.** { *; }
-keep class net.zetetic.database.sqlcipher.** { *; }
-dontwarn net.zetetic.database.**
-keep class androidx.sqlite.** { *; }

# sqflite_sqlcipher plugin.
-keep class com.davidmartos96.sqflite_sqlcipher.** { *; }

# flutter_secure_storage (Android Keystore / Tink / androidx.security).
-keep class com.it_nomads.fluttersecurestorage.** { *; }
-keep class com.google.crypto.tink.** { *; }
-dontwarn com.google.crypto.tink.**
-dontwarn com.google.errorprone.annotations.**
-dontwarn javax.annotation.**

# Play Core (referenced by the Flutter embedding for deferred components, not used here).
-dontwarn com.google.android.play.core.**
