// BAU Watch, the tablet app (docs/TABLET.md): the app and its tunnel library; Career Coach
// (docs/COACH-APP.md), its shared core and screen kit. -PtunnelOnly builds and tests the plain
// Java libraries alone (no Android tools needed).
pluginManagement {
    repositories {
        google()
        mavenCentral()
        gradlePluginPortal()
    }
}
dependencyResolutionManagement {
    repositories {
        google()
        mavenCentral()
    }
}
rootProject.name = "bau-watch"
include(":tunnel")
include(":appcore")
if (providers.gradleProperty("tunnelOnly").orNull == null) {
    include(":app")
    include(":coach")
    include(":kit")
}
