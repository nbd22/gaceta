plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "es.gille.gaceta"
    compileSdk = 35
    defaultConfig {
        applicationId = "es.gille.gaceta"
        minSdk = 26
        targetSdk = 35
        versionCode = 1
        versionName = "1.0"
    }
    signingConfigs {
        create("gaceta") {
            storeFile = file("gaceta.keystore")
            storePassword = "gaceta123"
            keyAlias = "gaceta"
            keyPassword = "gaceta123"
        }
    }
    buildTypes {
        release {
            isMinifyEnabled = false
            signingConfig = signingConfigs.getByName("gaceta")
        }
        debug { signingConfig = signingConfigs.getByName("gaceta") }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
}

// Copia la interfaz web (../../web) dentro de la APK antes de compilar
val copiarWeb by tasks.registering(Copy::class) {
    from("../../web") { exclude("noticias.json") }
    into("src/main/assets/web")
}
tasks.named("preBuild") { dependsOn(copiarWeb) }

dependencies {
    implementation("androidx.core:core-ktx:1.13.1")
    implementation("androidx.activity:activity-ktx:1.9.3")
    implementation("androidx.webkit:webkit:1.12.1")
    implementation("androidx.work:work-runtime-ktx:2.9.1")
}
