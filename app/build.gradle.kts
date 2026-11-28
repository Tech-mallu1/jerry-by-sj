plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("com.chaquo.python")
}

android {
    namespace = "com.techmallu.jerry"
    compileSdk = 34

    defaultConfig {
        applicationId = "com.techmallu.jerry"
        minSdk = 24
        targetSdk = 34
        versionCode = 3
        versionName = "0.3.0"

        ndk {
            // Chaquopy 17 + Python 3.12 only ships 64-bit ABIs (no armeabi-v7a).
            abiFilters += listOf("arm64-v8a", "x86_64")
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = false
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions {
        jvmTarget = "17"
    }
    sourceSets["main"].java.srcDir("src/main/kotlin")
}

chaquopy {
    defaultConfig {
        version = "3.12"
        // No pip packages: the brain uses only the Python standard library.
    }
}

dependencies {
    implementation("androidx.core:core-ktx:1.13.1")
    implementation("androidx.appcompat:appcompat:1.7.0")
    implementation("androidx.work:work-runtime-ktx:2.9.1")
    // Jerry's own camera (photo, selfie, switch, video)
    implementation("androidx.camera:camera-core:1.3.4")
    implementation("androidx.camera:camera-camera2:1.3.4")
    implementation("androidx.camera:camera-lifecycle:1.3.4")
    implementation("androidx.camera:camera-video:1.3.4")
    implementation("androidx.camera:camera-view:1.3.4")
}
