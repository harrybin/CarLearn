plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.compose)
    alias(libs.plugins.roborazzi)
}

val ciVersionCode =
    providers.environmentVariable("CARLEARN_VERSION_CODE").orNull?.toIntOrNull()
        ?: providers.environmentVariable("GITHUB_RUN_NUMBER").orNull?.toIntOrNull()
val ciVersionName =
    providers
        .environmentVariable("CARLEARN_VERSION_NAME")
        .orNull
        ?.takeIf { it.isNotBlank() }
        ?.removePrefix("v")
        ?: providers
            .environmentVariable("GITHUB_REF_NAME")
            .orNull
            ?.takeIf { it.startsWith("v") }
            ?.removePrefix("v")

android {
    namespace = "de.harrybin.carlearn"
    compileSdk {
        version = release(37) { minorApiLevel = 1 }
    }

    defaultConfig {
        applicationId = "harrybin.carlearn"
        minSdk = 26
        targetSdk = 36
        versionCode = ciVersionCode ?: 1
        versionName = ciVersionName ?: "0.1.0-dev"
        testInstrumentationRunner = "de.harrybin.carlearn.LiveStudioInstrumentation"
    }

    signingConfigs {
        create("release") {
            val storePath = System.getenv("CARLEARN_KEYSTORE_PATH")
            if (storePath != null) {
                storeFile = file(storePath)
                // Upload key is a PKCS#12 store (.p12); JKS only if explicitly requested.
                storeType = System.getenv("CARLEARN_KEYSTORE_TYPE") ?: "pkcs12"
                storePassword = System.getenv("CARLEARN_KEYSTORE_PASSWORD")
                keyAlias = System.getenv("CARLEARN_KEY_ALIAS")
                keyPassword = System.getenv("CARLEARN_KEY_PASSWORD")
            }
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
            if (System.getenv("CARLEARN_KEYSTORE_PATH") != null) {
                signingConfig = signingConfigs.getByName("release")
            }
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    buildFeatures { compose = true }
    androidResources { noCompress += "clpkg" }
    testOptions { unitTests.isIncludeAndroidResources = true }
}

dependencies {
    implementation(project(":core:designsystem"))
    implementation(project(":core:playback"))
    implementation(project(":core:hermes"))
    implementation(project(":core:studio"))
    implementation(libs.androidx.work.runtime)
    implementation(libs.play.services.code.scanner)
    implementation(project(":feature:library"))
    implementation(project(":feature:player"))
    implementation(libs.androidx.activity.compose)
    implementation(libs.androidx.lifecycle.runtime.compose)
    implementation(libs.androidx.lifecycle.viewmodel.compose)
    implementation(libs.kotlinx.coroutines.android)
    debugImplementation(libs.androidx.compose.ui.tooling)
    debugImplementation(platform(libs.androidx.compose.bom))
    debugImplementation(libs.androidx.compose.ui.test.manifest)

    // JVM screenshot tests (Robolectric + Roborazzi): ./gradlew :app:recordRoborazziDebug
    testImplementation(project(":core:model"))
    testImplementation(project(":core:data"))
    testImplementation(platform(libs.androidx.compose.bom))
    testImplementation(libs.androidx.compose.ui.test.junit4)
    testImplementation(libs.junit4)
    testImplementation(libs.robolectric)
    testImplementation(libs.roborazzi)
    testImplementation(libs.roborazzi.compose)
    testImplementation(platform(libs.junit.bom))
    testRuntimeOnly(libs.junit.vintage.engine)
    testRuntimeOnly(libs.junit.platform.launcher)
}

roborazzi {
    outputDir.set(file("src/test/screenshots"))
}
