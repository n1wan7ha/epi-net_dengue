import java.util.Properties

plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.compose)
    alias(libs.plugins.kotlin.serialization)
}

android {
    namespace = "lk.epinet.dengue"
    // People can switch language inside the app, so every phone needs all three.
    bundle {
        language { enableSplit = false }
    }
    compileSdk {
        version = release(37) {
            minorApiLevel = 2
        }
    }

    defaultConfig {
        applicationId = "lk.epinet.dengue"
        minSdk = 26
        targetSdk = 37
        versionCode = 2
        versionName = "0.2.0"
    }

    // The hospital list and the district borders are the website's own files, so there is only one copy to update.
    sourceSets["main"].assets.directories += "../../web/public/data"
    androidResources {
        // Libraries bring about 80 languages, and test ones that "en" would match before plain English.
        localeFilters += listOf("en", "si", "ta")
        // Old local forecasts must never ship: the app downloads the newest one.
        ignoreAssetsPatterns += listOf("latest.json", "alerts.json")
    }

    // The key is private and never in the repo. Without it the release build is simply unsigned.
    val keyFile = providers.gradleProperty("epinet.signing").orNull
    if (keyFile != null) {
        val key = Properties().apply { file(keyFile).inputStream().use(::load) }
        signingConfigs.create("release") {
            storeFile = file(key.getProperty("storeFile"))
            storePassword = key.getProperty("storePassword")
            keyAlias = key.getProperty("keyAlias")
            keyPassword = key.getProperty("keyPassword")
        }
    }

    buildTypes {
        release {
            signingConfig = signingConfigs.findByName("release")
            optimization {
                enable = true
                packageScope = setOf("androidx.**", "kotlin.**", "kotlinx.**")
            }
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    buildFeatures {
        compose = true
    }
}

dependencies {
    implementation(platform(libs.androidx.compose.bom))
    implementation(libs.androidx.activity.compose)
    implementation(libs.androidx.compose.material3)
    implementation(libs.androidx.compose.ui)
    implementation(libs.androidx.compose.ui.graphics)
    implementation(libs.androidx.core.ktx)
    implementation(libs.androidx.lifecycle.runtime.ktx)
    implementation(libs.androidx.lifecycle.runtime.compose)
    implementation(libs.work.runtime.ktx)
    implementation(libs.kotlinx.serialization.json)

    testImplementation(libs.junit)
}
