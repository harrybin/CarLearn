pluginManagement {
    repositories {
        google()
        mavenCentral()
        gradlePluginPortal()
    }
}

dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {
        google()
        mavenCentral()
    }
}

rootProject.name = "LearnOnTheRoad"

include(
    ":app",
    ":core:model",
    ":core:data",
    ":core:playback",
    ":core:designsystem",
    ":core:studio",
    ":core:hermes",
    ":feature:library",
    ":feature:player",
)
