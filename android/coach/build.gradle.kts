plugins {
    // the same Android Gradle plugin as :app (its notes there)
    id("com.android.application")
}

// Career Coach (docs/COACH-APP.md): the owner's career agent with its own AI on the tablet.
// llama.cpp (MIT, pinned by fetch-llama.sh) runs the model on the tablet's processor; nothing
// is sent anywhere.
android {
    namespace = "bau.coach"
    compileSdk = 36
    // NDK and CMake as llama.cpp's own Android example uses them (examples/llama.android)
    ndkVersion = "29.0.13113456"
    defaultConfig {
        applicationId = "bau.coach"
        minSdk = 28
        targetSdk = 36
        versionCode = 1
        versionName = "1.0"
        // the tablet is arm64; x86_64 lets the app run on a laptop emulator too
        ndk { abiFilters += listOf("arm64-v8a", "x86_64") }
        externalNativeBuild { cmake { arguments += listOf("-DCMAKE_BUILD_TYPE=Release") } }
    }
    externalNativeBuild {
        cmake {
            path = file("src/main/cpp/CMakeLists.txt")
            version = "3.31.6"
        }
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
    // BAU Team draws the assistants from the laptop's own sprite sheet (one copy, in the package)
    sourceSets { getByName("main") { assets.srcDir("../../src/bau/ui/world") } }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

dependencies {
    implementation(project(":appcore"))
    implementation(project(":kit"))
}
