# Signing Jerry with your own key

Why: Android only installs an update over an app if both APKs are signed with the same key. GitHub builds without a fixed key use a different one each time, so updates fail. With your own key in GitHub secrets, every build is signed the same way.

## 1. Make the key (once, on your PC, then keep a backup!)
Windows needs a JDK for `keytool` (install with: winget install EclipseAdoptium.Temurin.17.JDK). Open a new terminal:

    keytool -genkeypair -v -keystore jerry.jks -alias jerry -keyalg RSA -keysize 2048 -validity 10000 -storetype PKCS12

Pick a strong password (use the same for the key password when asked). Answer the name questions however you like.
Copy `jerry.jks` somewhere safe (cloud drive plus a pen drive). If you lose it, you can never update the installed app again. Never commit it to the repo.

## 2. Turn it into text
Windows PowerShell:

    [Convert]::ToBase64String([IO.File]::ReadAllBytes("jerry.jks")) | Set-Clipboard

## 3. Add four secrets
Repo -> Settings -> Secrets and variables -> Actions -> New repository secret:
- JERRY_KEYSTORE_B64 : paste the clipboard text
- JERRY_PASS : your password
- JERRY_KEY_ALIAS : jerry

## 4. Build
Run the workflow. The step "Show which key signed the APK" prints the certificate; the SHA-256 should be identical on every build.

## One-time catch
The first APK signed with your key will not install over the one you have now (different key). Use "export memory" in Jerry if you want your notes, uninstall the old Jerry, install the new one. After that, updates install over it, and the auto-update feature works.

## Uploading the project without losing files
GitHub's web "Add files via upload" handles only about 100 files at a time and drops the rest silently, which leaves a mix of old and new files. Use git instead (install once: winget install Git.Git):

    cd C:\path\to\unzipped\Jerry
    git init
    git remote add origin https://github.com/Tech-mallu1/jerry-by-sj.git
    git add -A
    git commit -m "Jerry update"
    git branch -M main
    git push -f origin main

`-f` makes the repo match your folder exactly (it also removes old files). Sign in when asked. Do not keep jerry.jks in that folder.
