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
        versionCode = 20
        versionName = "1.9.0"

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
    androidResources { noCompress += "task" }     // the hand model is read straight from the APK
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

    // Air hand mode: front camera + on-device hand tracking (no network, nothing leaves the phone)
    implementation("androidx.camera:camera-core:1.3.4")
    implementation("androidx.camera:camera-camera2:1.3.4")
    implementation("androidx.camera:camera-lifecycle:1.3.4")
    implementation("androidx.lifecycle:lifecycle-service:2.8.4")
    implementation("com.google.mediapipe:tasks-vision:0.10.14")
}
