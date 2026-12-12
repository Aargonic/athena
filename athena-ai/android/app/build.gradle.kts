import java.util.Properties

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

// Her address on your tailnet comes from local.properties (athena.url=https://...ts.net),
// so it isn't in git. The app can also change it: long-press "ATHENA" at the top.
val local = Properties().apply {
    val f = rootProject.file("local.properties")
    if (f.exists()) f.inputStream().use { load(it) }
}

android {
    namespace = "ai.athena.phone"
    compileSdk = 34

    defaultConfig {
        applicationId = "ai.athena.phone"
        minSdk = 26
        targetSdk = 34
        versionCode = 8
        versionName = "1.5.1"
        buildConfigField("String", "ATHENA_URL", "\"${local.getProperty("athena.url", "")}\"")
    }
    buildFeatures { buildConfig = true }
    buildTypes {
        release { isMinifyEnabled = false }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
}

dependencies {
    implementation("org.jetbrains.kotlin:kotlin-stdlib:1.9.24")
}
