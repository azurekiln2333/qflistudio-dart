import com.android.build.api.artifact.SingleArtifact
import org.gradle.api.tasks.PathSensitivity

plugins {
    id("com.android.application") version "8.11.1"
}

val generatedRoot = providers.gradleProperty("qfliToolchainGenerated")
    .map { file(it) }
val toolchainVersion = providers.gradleProperty("qfliToolchainVersion")
val toolchainVersionCode = providers.gradleProperty("qfliToolchainVersionCode")
    .map { value ->
        value.toIntOrNull()?.also { require(it > 0) { "Version code must be positive" } }
            ?: error("qfliToolchainVersionCode must be a positive Android integer")
    }

android {
    namespace = "com.azurekiln.qfli.dart.toolchain"
    compileSdk = 36
    buildToolsVersion = "36.0.0"

    defaultConfig {
        applicationId = "com.azurekiln.qfli.dart.toolchain"
        minSdk = 29
        targetSdk = 36
        versionCode = toolchainVersionCode.get()
        versionName = toolchainVersion.get()
        ndk.abiFilters += setOf("arm64-v8a", "x86_64")
    }

    sourceSets.getByName("main") {
        manifest.srcFile(generatedRoot.map { it.resolve("AndroidManifest.xml") })
        assets.setSrcDirs(listOf(generatedRoot.map { it.resolve("assets") }))
        jniLibs.setSrcDirs(listOf(generatedRoot.map { it.resolve("jniLibs") }))
        java.setSrcDirs(emptyList<String>())
        res.setSrcDirs(emptyList<String>())
    }

    buildFeatures {
        buildConfig = false
        resValues = false
    }

    packaging {
        jniLibs.useLegacyPackaging = true
        // Python explicitly strips the two adapters and hashes final native bytes.
        // Do not let AGP mutate pinned SDK or post-strip adapter bytes afterwards.
        jniLibs.keepDebugSymbols += "**/*.so"
    }

    splits {
        abi {
            isEnable = false
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = false
            isShrinkResources = false
            // The producer emits an unsigned package. Common ephemeral signing
            // for the two-APK gate and official central signing happen in CI.
            signingConfig = null
        }
    }
}

val checkPreparedToolchain by tasks.registering {
    inputs.dir(generatedRoot).withPathSensitivity(PathSensitivity.RELATIVE)
    doLast {
        val root = generatedRoot.get()
        check(toolchainVersion.get().matches(Regex("[0-9][A-Za-z0-9._-]{0,63}"))) {
            "qfliToolchainVersion must match the frozen artifact version grammar"
        }
        for (relative in listOf(
            "AndroidManifest.xml",
            "toolchain-prepared.json",
            "assets/qfli-toolchain/manifest.json",
            "assets/qfli-toolchain/capabilities.json",
            "assets/qfli-toolchain/data/dart-sdk-arm64-v8a.zip",
            "assets/qfli-toolchain/data/dart-sdk-x86_64.zip",
        )) {
            check(root.resolve(relative).isFile) { "Run package_android_toolchain.py prepare: missing $relative" }
        }
        for (abi in listOf("arm64-v8a", "x86_64")) {
            for (native in listOf("libqfli_toolchain.so", "libqfli_dart_command.so", "libqfli_dartvm.so")) {
                check(root.resolve("jniLibs/$abi/$native").isFile) {
                    "Universal extension requires $abi/$native"
                }
            }
        }
    }
}

tasks.named("preBuild").configure { dependsOn(checkPreparedToolchain) }

androidComponents.onVariants(androidComponents.selector().withBuildType("release")) { variant ->
    val apkDirectory = variant.artifacts.get(SingleArtifact.APK)
    val loader = variant.artifacts.getBuiltArtifactsLoader()
    val exportedApk = layout.buildDirectory.file("outputs/qfli-toolchain/toolchain-release-unsigned.apk")
    tasks.register("exportReleaseToolchainApk") {
        dependsOn("assembleRelease")
        inputs.dir(apkDirectory).withPathSensitivity(PathSensitivity.RELATIVE)
        outputs.file(exportedApk)
        doLast {
            val artifacts = loader.load(apkDirectory.get())
                ?: error("AGP did not produce an APK artifact inventory")
            check(artifacts.elements.size == 1) {
                "Revision 1 requires exactly one universal APK, not ABI splits"
            }
            val source = file(artifacts.elements.single().outputFile).canonicalFile
            check(source.isFile && source.parentFile == apkDirectory.get().asFile.canonicalFile) {
                "AGP APK output escapes its fixed artifact directory"
            }
            val destination = exportedApk.get().asFile
            destination.parentFile.mkdirs()
            source.copyTo(destination, overwrite = true)
        }
    }
}
