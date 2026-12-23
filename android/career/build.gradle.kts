plugins {
    // the same Android Gradle plugin as :app (its notes there)
    id("com.android.application")
}

android {
    namespace = "bau.career"
    compileSdk = 36
    defaultConfig {
        applicationId = "bau.career"
        minSdk = 26
        targetSdk = 36
        versionCode = 1
        versionName = "1.0"
    }
    // The same permanent key as BAU Watch (:app's notes): each update installs over the last.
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
    implementation(project(":appcore"))
    implementation(project(":kit"))
}
