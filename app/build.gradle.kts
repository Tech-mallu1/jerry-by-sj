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
        versionCode = 107
        versionName = "1.48.0"

        ndk {
            // Chaquopy 17 + Python 3.12 only ships 64-bit ABIs (no armeabi-v7a).
            abiFilters += listOf("arm64-v8a", "x86_64")
        }
    }

    // Signing: the same key on every build, so updates install over the old app. The key comes from GitHub secrets
    // (see SIGNING.md). Without them (local or pull-request builds) Gradle falls back to its own debug key.
    val ksPath = System.getenv("JERRY_KEYSTORE")
    if (ksPath != null && file(ksPath).exists()) {
        signingConfigs {
            create("jerry") {
                storeFile = file(ksPath)
                storePassword = System.getenv("JERRY_PASS")
                keyAlias = System.getenv("JERRY_KEY_ALIAS") ?: "jerry"
                keyPassword = System.getenv("JERRY_PASS")
            }
        }
    }
    buildTypes {
        debug {
            signingConfigs.findByName("jerry")?.let { signingConfig = it }
        }
        release {
            isMinifyEnabled = false
            signingConfigs.findByName("jerry")?.let { signingConfig = it }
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

    // "Hey Jerry": small offline speech model that only listens for that phrase (the model itself is downloaded on first use)
    implementation("net.java.dev.jna:jna:5.13.0@aar")
    implementation("com.alphacephei:vosk-android:0.3.47")
    // reading words off a screenshot (offline): Latin and Devanagari
    implementation("com.google.mlkit:text-recognition:16.0.1")
    // Teach-by-drawing cutout + "my life timeline" face finding (all on the phone)
    implementation("com.google.android.gms:play-services-mlkit-subject-segmentation:16.0.0-beta1")
    implementation("com.google.mlkit:face-detection:16.1.6")
    implementation("com.google.mlkit:text-recognition-devanagari:16.0.1")
}
