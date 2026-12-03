# Android APK Signing Setup (Windows + GitHub Actions)

This guide documents how to create an Android signing keystore, store
its credentials safely in GitHub Actions, and prepare the repository for
signed APK builds.

It is written for the **SmartOrganizer** Android project, using:

-   Windows PowerShell
-   A new Java keystore named `smartorganizer.jks`
-   Key alias: `smartorganizer`
-   GitHub Actions repository secrets
-   Release APK output (`.apk`)

> **Important:** Creating the keystore and adding GitHub secrets does
> not, by itself, sign an APK. The Gradle build configuration and GitHub
> Actions workflow must also load the keystore and use the signing
> configuration. That final integration depends on the project's
> existing Gradle files and workflow.

------------------------------------------------------------------------

## 1. Why Android APK signing is necessary

Android requires APKs to be digitally signed before they can be
installed. A signing key establishes the app's signing identity.

Signing is important because it:

1.  **Verifies app identity and integrity.** Android can verify that an
    APK was signed by the holder of the relevant private key and that
    the package has not been modified after signing.
2.  **Allows trusted updates.** Android normally requires an update to
    use the same signing identity as the installed app. If the signing
    key is lost or replaced, users may be unable to install an update
    over the existing app.
3.  **Enables release distribution.** A release APK intended for
    distribution should be signed with a release key, not a
    development/debug key.
4.  **Supports automated builds.** GitHub Actions can build and sign the
    APK without storing passwords or the private keystore in the
    repository.

### Keystore and key terminology

-   **Keystore (`.jks`):** A password-protected file that stores the
    signing key and certificate.
-   **Key alias:** The name identifying the key entry inside the
    keystore. This guide uses `smartorganizer`.
-   **Keystore password:** Protects access to the keystore file.
-   **Key password:** Protects the private key entry. It may be the same
    as the keystore password, but it is a separate setting.
-   **Base64:** A text representation of the binary keystore file. It
    makes it practical to store the file contents in a GitHub Actions
    secret and reconstruct the original file during a workflow run.
    Base64 is encoding, **not encryption**; the GitHub secret must still
    be protected.

------------------------------------------------------------------------

## 2. Prerequisites

On the Windows machine used to create the signing key:

-   Java JDK installed, with `keytool` available in PowerShell.
-   Access to the GitHub repository.
-   Permission to add repository Actions secrets.
-   A secure password manager or another secure way to preserve the
    passwords.
-   A secure backup location outside the project/repository.

Check that `keytool` is available:

``` powershell
keytool -help
```

If PowerShell reports that `keytool` is not recognized, install a JDK
compatible with the project's Android build tools and add the JDK `bin`
directory to `PATH`. Open a new PowerShell window and retry.

------------------------------------------------------------------------

## 3. Create a secure folder

Open PowerShell and run:

``` powershell
New-Item -ItemType Directory -Force -Path "C:\AndroidSigning"
Set-Location "C:\AndroidSigning"
```

**Why:** Keeping the keystore outside the project directory reduces the
chance of accidentally committing it to source control.

------------------------------------------------------------------------

## 4. Generate the keystore

Run:

``` powershell
keytool -genkeypair `
  -v `
  -keystore smartorganizer.jks `
  -alias smartorganizer `
  -keyalg RSA `
  -keysize 2048 `
  -validity 10000
```

During the prompts:

1.  Enter a strong keystore password and save it securely.
2.  Enter the requested certificate identity information. Use accurate
    details; do not enter sensitive personal information unless required
    by your distribution process.
3.  When prompted for the key password, either enter a separate strong
    password or use the keystore password if you intentionally want them
    to match.
4.  Save both passwords in a password manager.

The generated file should be:

``` text
C:\AndroidSigning\smartorganizer.jks
```

**Why these options:**

-   `-keystore` chooses the keystore file.
-   `-alias` sets the key entry name expected by the build
    configuration.
-   `-keyalg RSA` and `-keysize 2048` create an RSA signing key.
-   `-validity 10000` sets the certificate validity period in days. Keep
    track of the certificate's validity and your app distribution
    requirements.

Do not generate a new key just because a build fails. First diagnose the
build configuration. Keep the original key for future releases.

------------------------------------------------------------------------

## 5. Verify the keystore and alias

Check that the file exists:

``` powershell
Get-Item "C:\AndroidSigning\smartorganizer.jks"
```

Inspect the key entry:

``` powershell
keytool -list -v `
  -keystore "C:\AndroidSigning\smartorganizer.jks" `
  -alias "smartorganizer"
```

Enter the keystore password when prompted.

Verify that the output includes:

``` text
Alias name: smartorganizer
Entry type: PrivateKeyEntry
```

If the alias is missing or the entry is not a private-key entry, stop
and resolve that before configuring GitHub Actions.

**Why:** This confirms that the keystore contains the private signing
key and that the alias matches the value that will be configured in
GitHub.

------------------------------------------------------------------------

## 6. Convert the keystore to Base64 on Windows

Run this in PowerShell:

``` powershell
$file = "C:\AndroidSigning\smartorganizer.jks"

$base64 = [Convert]::ToBase64String(
    [IO.File]::ReadAllBytes($file)
)

Set-Clipboard -Value $base64
```

The Base64 text is now on the clipboard. Paste it directly into the
GitHub secret in the next section.

Optional: To create a local Base64 text file instead of using the
clipboard:

``` powershell
[IO.File]::WriteAllText(
    "C:\AndroidSigning\smartorganizer.jks.base64",
    $base64
)
```

Treat that text file as a secret too. Do not commit it, email it, or
upload it to an untrusted location. Delete it securely when it is no
longer needed, according to your organization's data-handling policy.

**Why:** GitHub Actions secrets are text values. Base64 converts the
binary `.jks` file into text so the workflow can reconstruct the exact
file during the build. Base64 does not hide or encrypt the keystore.

------------------------------------------------------------------------

## 7. Add the four GitHub repository secrets

In GitHub:

1.  Open the project repository.
2.  Select **Settings**.
3.  In the left sidebar, open **Secrets and variables → Actions**.
4.  Under **Repository secrets**, select **New repository secret**.
5.  Add each secret separately.

Create these exact names:

  -----------------------------------------------------------------------
  Secret name                         Value to enter
  ----------------------------------- -----------------------------------
  `ANDROID_KEYSTORE_B64`              The complete Base64 text copied in
                                      Step 6

  `ANDROID_KEYSTORE_PASSWORD`         The keystore password entered in
                                      Step 4

  `ANDROID_KEY_ALIAS`                 `smartorganizer`

  `ANDROID_KEY_PASSWORD`              The key password entered in Step 4
  -----------------------------------------------------------------------

Save each secret before creating the next one.

### Why four separate secrets?

-   `ANDROID_KEYSTORE_B64` supplies the keystore file to the workflow.
-   `ANDROID_KEYSTORE_PASSWORD` lets the build tools open the keystore.
-   `ANDROID_KEY_ALIAS` tells the build which key entry to use.
-   `ANDROID_KEY_PASSWORD` lets the build tools access that private key
    entry.

The two password values may be identical if that is how the keystore was
created. Do not assume they are identical; enter the values actually
used.

GitHub does not show the saved secret value again. If a value was
entered incorrectly, create/update the secret with the correct value.

------------------------------------------------------------------------

## 8. Prevent accidental commits

In the repository's `.gitignore`, add:

``` gitignore
# Android signing credentials
*.jks
*.keystore
*.jks.base64
```

Check the repository's Git status:

``` powershell
git status --short
```

If a keystore was already staged or tracked, `.gitignore` alone will not
remove it from Git tracking. Do not push it. Unstage it or remove it
from tracking as appropriate, and rotate the key if it has already been
exposed.

**Why:** The keystore contains a private signing key. Anyone who obtains
it and its passwords may be able to sign APKs as the app's signing
identity. It must not be committed to the repository.

------------------------------------------------------------------------

## 9. Back up the keystore

Keep secure backups of all of the following:

-   `smartorganizer.jks`
-   Keystore password
-   Key password
-   Alias (`smartorganizer`)
-   Certificate details/fingerprint

Store the backup in an access-controlled, encrypted backup location.
Keep more than one secure backup if your backup policy requires it.

**Why:** GitHub Secrets are intended to provide credentials to
workflows; they are not a complete backup strategy. Losing the keystore
can prevent you from signing compatible updates, depending on your app
distribution and Play App Signing arrangement.

Do not upload the keystore to a public repository, issue, pull request,
chat, or untrusted file-sharing service.

------------------------------------------------------------------------

## 10. Connect the secrets to the GitHub Actions workflow

The repository secrets must be referenced by the workflow and Gradle
signing configuration. The workflow typically needs to:

1.  Check out the source code and set up the required JDK/Android build
    environment.
2.  Decode `ANDROID_KEYSTORE_B64` into a temporary `.jks` file on the
    runner.
3.  Pass the keystore path, alias, and passwords to the Android Gradle
    signing configuration.
4.  Run the project's release APK build task.
5.  Upload the resulting signed APK as a workflow artifact.

The exact implementation depends on whether the project uses
`build.gradle` or `build.gradle.kts`, how signing is currently
configured, and the existing workflow.

**Do not paste secrets directly into YAML or Gradle files.** Reference
them through GitHub's `${{ secrets.SECRET_NAME }}` expressions in the
workflow, and pass them to Gradle using the project's established secure
configuration approach.

At this point, the keystore and GitHub secrets are prepared, but the APK
is **not confirmed signed** until the workflow and Gradle configuration
have been updated and a successful build has been verified.

------------------------------------------------------------------------

## 11. Verify the resulting APK

After the workflow is configured and a release build succeeds:

1.  Download the APK artifact from the completed GitHub Actions run.
2.  Verify the APK signature using Android SDK Build Tools' `apksigner`:

``` powershell
apksigner verify --verbose --print-certs .\app-release.apk
```

Use the actual path and filename of the generated APK.

3.  Confirm the signature verification succeeds and review the signing
    certificate information.
4.  Install and test the APK on a test device before distributing it.
5.  Keep the signing certificate fingerprint so future builds can be
    compared against it.

**Why:** A successful Gradle task alone is not enough to prove that the
intended release key signed the APK. Signature verification checks the
produced artifact.

Never print or log the secret values, Base64 keystore contents, or
passwords in GitHub Actions logs.

------------------------------------------------------------------------

## 12. Troubleshooting

  -----------------------------------------------------------------------
  Problem                             What to check
  ----------------------------------- -----------------------------------
  `keytool` is not recognized         JDK installation and `PATH`; reopen
                                      PowerShell after updating it.

  Alias not found                     Confirm the alias with
                                      `keytool -list -v` and match
                                      `ANDROID_KEY_ALIAS`.

  Keystore password incorrect         Update the GitHub secret with the
                                      actual keystore password.

  Key password incorrect              Update `ANDROID_KEY_PASSWORD` with
                                      the actual private-key password.

  Keystore decode or load fails       Ensure the Base64 secret is
                                      complete and was generated from the
                                      correct `.jks` file.

  APK is unsigned                     Check that the release build
                                      variant uses the release signing
                                      configuration.

  APK signature verification fails    Inspect the Gradle signing
                                      configuration and the artifact
                                      produced by the workflow.

  Existing app cannot be updated      Check application ID and signing
                                      certificate continuity. Do not
                                      create a replacement key without
                                      understanding the distribution
                                      setup.
  -----------------------------------------------------------------------

------------------------------------------------------------------------

## 13. Security checklist

Before distributing the APK, confirm:

-   [ ] The keystore was generated and its alias verified.
-   [ ] Both passwords are stored securely.
-   [ ] The `.jks` file is backed up outside the repository.
-   [ ] All four GitHub repository secrets have been added with the
    exact names.
-   [ ] The keystore and Base64 files are excluded from Git.
-   [ ] No signing credentials are hardcoded in source code or workflow
    files.
-   [ ] The GitHub Actions workflow uses the secrets without printing
    them.
-   [ ] The release APK signature has been verified with `apksigner`.
-   [ ] The APK has been installed and tested on a test device.

------------------------------------------------------------------------

## 14. Important note about Google Play

If the APK will only be distributed directly, you generally sign it with
your release key.

If the app will be published through Google Play, review **Play App
Signing** before deciding how to manage the upload key and app-signing
key. With Play App Signing, Google manages the app-signing key while you
use an upload key to upload releases. The signing arrangement and key
recovery process differ from direct APK distribution.

Official documentation:

-   [Android: Sign your
    app](https://developer.android.com/studio/publish/app-signing)
-   [Android: apksigner](https://developer.android.com/tools/apksigner)
-   [GitHub: Using secrets in GitHub
    Actions](https://docs.github.com/en/actions/security-for-github-actions/security-guides/using-secrets-in-github-actions)
-   [GitHub: Creating and using encrypted
    secrets](https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-secrets)

------------------------------------------------------------------------

## Setup summary

  Item                   Configured value
  ---------------------- ----------------------------------------
  Keystore file          `smartorganizer.jks`
  Keystore location      `C:\AndroidSigning\smartorganizer.jks`
  Key alias              `smartorganizer`
  Key algorithm          RSA
  Key size               2048 bits
  Certificate validity   10,000 days
  Build output target    Release APK
  GitHub secret count    4

**Completion boundary:** Steps 1--9 create and securely store the
signing material. Steps 10--11 integrate it into the project's actual
build and verify the signed APK. Do not consider the automation complete
until those final steps pass.
