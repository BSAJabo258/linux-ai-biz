// The Android Gradle plugin, declared once for every app here (BAU Watch, Career, Studio) and
// the shared kit, so all load the same copy. 9.5.0 (October 2026): Gradle 9.6.0, JDK 17,
// build tools 36.0.0, API levels up to 37
// (developer.android.com/build/releases/agp-9-5-0-release-notes, read 2026-11-24).
plugins {
    id("com.android.application") version "9.5.0" apply false
    id("com.android.library") version "9.5.0" apply false
}
