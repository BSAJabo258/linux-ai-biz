plugins {
    // Android Gradle plugin 9.5.0 (October 2026): Gradle 9.6.0, JDK 17, build tools 36.0.0,
    // API levels up to 37 (developer.android.com/build/releases/agp-9-5-0-release-notes,
    // read 2026-11-24)
    id("com.android.application")      // version: android/build.gradle.kts
}

android {
    namespace = "bau.watch"
    compileSdk = 36
    defaultConfig {
        applicationId = "bau.watch"
        minSdk = 26
        targetSdk = 36
        versionCode = 1
        versionName = "1.0"
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
    }
    // One permanent key (the owner, 2026-12-20): each CI build used to sign with a new
    // throwaway debug key, so the tablet refused every update ("signatures do not match")
    // until the app was removed and paired again. CI hands the key over from the
    // repository's secrets; without it (a local build) the usual debug key signs.
    val keystore = System.getenv("BAU_WATCH_KEYSTORE")
    if (keystore != null && file(keystore).exists()) {
        signingConfigs {
            getByName("debug") {
                storeFile = file(keystore)
                storeType = "pkcs12"
                storePassword = System.getenv("BAU_WATCH_KEY_PASSWORD")
                keyAlias = "bauwatch"
                keyPassword = System.getenv("BAU_WATCH_KEY_PASSWORD")
            }
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

dependencies {
    implementation(project(":tunnel"))
    // The on-device test only (not in the app): stable releases on Google's Maven, read
    // 2026-11-29 (newer ones are alphas)
    androidTestImplementation("androidx.test:runner:1.7.0")
    androidTestImplementation("androidx.test:core:1.7.0")
    androidTestImplementation("androidx.test.ext:junit:1.3.0")
}
