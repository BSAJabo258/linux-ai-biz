plugins {
    // the same Android Gradle plugin as :app (its notes there)
    id("com.android.library")
}

// What Career and Studio share on Android (docs/ANDROID-APPS.md): keys kept encrypted with the
// Android Keystore, reminders through AlarmManager, and the screen helpers.
android {
    namespace = "bau.kit"
    compileSdk = 36
    defaultConfig { minSdk = 26 }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}
