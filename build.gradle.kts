plugins {
    alias(libs.plugins.android.application) apply false
    alias(libs.plugins.android.library) apply false
    alias(libs.plugins.kotlin.jvm) apply false
    alias(libs.plugins.kotlin.compose) apply false
    alias(libs.plugins.kotlin.serialization) apply false
    alias(libs.plugins.ktlint) apply false
    alias(libs.plugins.roborazzi) apply false
    alias(libs.plugins.kover)
}

subprojects {
    apply(plugin = "org.jlleitschuh.gradle.ktlint")
    apply(plugin = "org.jetbrains.kotlinx.kover")

    tasks.withType<Test>().configureEach {
        useJUnitPlatform()
    }
}

dependencies {
    kover(project(":core:model"))
    kover(project(":core:data"))
    kover(project(":core:playback"))
    kover(project(":core:hermes"))
}

kover {
    reports {
        filters {
            excludes {
                // Android framework glue is covered by instrumented/DHU tests, not JVM unit tests.
                classes("*.LearnOnTheRoadPlaybackService*", "*.ArtworkProvider*", "*.LearnOnTheRoadGraph*", "*.AndroidHermesStore*", "*.KeystoreCipher*", "*.BuildConfig", "*.R", "*.R\$*")
            }
        }
        verify {
            rule("core coverage") {
                minBound(80)
            }
        }
    }
}
