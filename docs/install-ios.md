# Setting up the iOS companion (owner's guide, MOUL-63)

This page lists what the **owner** does by hand for the iOS companion: the Apple account, App Store Connect, TestFlight, Cloudflare, and which keys go where. The team never sees these keys: the owner pastes them himself. Every value below is a placeholder (`<LIKE_THIS>`): never write a real value in this repository, in a work file or in a chat.

Status: Sprint 0 closed, architecture approved by the owner on 2026-11-28. **Nothing needs to be done yet** except creating the Apple Developer account and checking your Apple Account recovery (step 6). The app is meant for a recent iPhone with 8 GB of memory. Steps 2 onwards are needed only when the team reaches the sprint named in each heading (see [architecture §4](architecture/ios-companion.md#4-sprint-plan-after-approval)).

## 1. Apple Developer account (now)

1. Enrol in the **Apple Developer Program** (individual, or as a company if you prefer the company's name to show as the developer). It costs a yearly fee and can take up to 48 hours to be approved.
2. Turn on **two-factor authentication** on the Apple Account used (Apple requires it).
3. When approved, note your **Team ID** (Membership details page, 10 characters). It is not a secret, but it identifies you: keep it out of the repository.

## 2. The app's identity (before Sprint 1 on a real iPhone)

1. In **Certificates, Identifiers & Profiles → Identifiers**, register an **App ID** of type App, with an explicit bundle identifier of your choice, for example `<REVERSED_DOMAIN>.mouflon.companion`. Capabilities: none needed at first (background audio and location are declared in the app, not here).
2. On your Mac, in the repository: copy `ios/Config/Local.xcconfig.example` to `ios/Config/Local.xcconfig` and fill in `<BUNDLE_ID>` and `<TEAM_ID>`. Git ignores that file.
3. Building on your Mac (when a sprint asks you to try it):
   - install Xcode from the Mac App Store, then XcodeGen (`brew install xcodegen`);
   - in `ios/`: `./scripts/sync-shared-data.sh`, then `xcodegen generate`, then open `MouflonCompanion.xcodeproj`;
   - select your iPhone, sign in with your Apple Account in Xcode's settings, and press Run. Xcode manages the signing certificate itself ("Automatically manage signing").

## 3. App Store Connect and TestFlight (Sprint 5)

1. In **App Store Connect → Apps → +**, create a **new app**: platform iOS, a name (only you see it), primary language **French** (the default interface language; the app will also offer English), the bundle id from step 2, a SKU of your choice. You will **not** submit it to the App Store.
2. **TestFlight → Internal Testing:** create a group (for example "Moi") and add yourself. Internal testing needs no Apple review; builds stay available for 90 days. Do **not** create an external group or a public link.
3. Install the **TestFlight** app on your iPhone and accept the invitation.
4. **Export compliance:** the app uses only Apple's standard encryption (for the journal sync), which is exempt; the project already declares it, so TestFlight will not ask for each build.

## 4. Keys for the automatic TestFlight upload (Sprint 5)

The manual "iOS companion" workflow will build, sign and upload a build to TestFlight. It needs one App Store Connect API key:

1. **App Store Connect → Users and Access → Integrations → App Store Connect API → Team Keys → +**. Name: "Mouflon CI". Access: **App Manager** (not Admin).
2. Download the `.p8` file (possible **once only**), and note the **Key ID** and the **Issuer ID** shown on the page.
3. In GitHub: repository **Settings → Environments → New environment** named `testflight`. Turn on **Required reviewers** and choose yourself, and limit it to the `staging` and `main` branches. Each upload will then wait for your approval.
4. In that environment, add these **secrets** (paste them yourself):

| Secret | Value |
|---|---|
| `ASC_KEY_ID` | `<KEY_ID>` |
| `ASC_ISSUER_ID` | `<ISSUER_ID>` |
| `ASC_PRIVATE_KEY` | the whole content of the `.p8` file |
| `APPLE_TEAM_ID` | `<TEAM_ID>` |
| `IOS_BUNDLE_ID` | `<BUNDLE_ID>` |

5. Keep the `.p8` file in your password manager, then delete the downloaded copy. If it ever leaks, revoke the key on the same App Store Connect page and create a new one.

## 5. Cloudflare for the journal sync (Sprint 4)

Only the walk journal goes to Cloudflare, **encrypted on the phone**: Cloudflare stores unreadable data. The garden App on the Pi does not use Cloudflare.

1. In your Cloudflare account: **R2 → Create bucket**, name `<BUCKET_NAME>`, no public access, no custom domain.
2. **Zero Trust → Access → Service Auth → Service Tokens → Create**: name "Mouflon iPhone". Note the **Client ID** and the **Client Secret** (shown once).
3. **Zero Trust → Access → Applications → Add a self-hosted application** for the Worker's address, with a policy "Service Auth" that allows only that service token.
4. **My Profile → API Tokens → Create token** with only: Account · Workers Scripts · Edit, and Account · Workers R2 Storage · Edit, on your account only; set an expiry date.
5. In GitHub: environment `cloudflare` (required reviewer: you), secrets:

| Secret | Value |
|---|---|
| `CLOUDFLARE_API_TOKEN` | `<CLOUDFLARE_API_TOKEN>` (step 4) |
| `CLOUDFLARE_ACCOUNT_ID` | `<ACCOUNT_ID>` |
| `ACCESS_CLIENT_ID` | `<ACCESS_CLIENT_ID>` (step 2; the Worker checks it again) |

6. On the iPhone, in the app's settings ("Synchronisation"), paste the Worker's address, `<ACCESS_CLIENT_ID>` and `<ACCESS_CLIENT_SECRET>`. The app keeps them in the iPhone's Keychain, on this iPhone only.
7. **Lost phone or leaked secret:** in Zero Trust, revoke the service token; create a new one and paste it again.

## 6. Apple Account recovery: the key to your synced journal (now)

The app encrypts the journal with a key it keeps in **iCloud Keychain**, so a new iPhone signed in to the same Apple Account gets it automatically. The other side of this: **if you lose access to your Apple Account, nobody (not you, not the team, not Cloudflare) can ever decrypt the synced journal.** The pages still on your iPhone stay readable.

1. On your iPhone: **Settings → your name → Sign-In & Security**. Check that your **trusted phone number** is current.
2. Set up **Account Recovery** (a recovery contact you trust) or a **Recovery Key** (write it down and keep it somewhere safe, not in a photo on the phone).
3. Make sure **iCloud Keychain** is on (**Settings → your name → iCloud → Passwords and Keychain**).

## 7. "My garden": linking your garden (optional, Sprint 3)

The app works fully without Home Assistant: each walk page then shows "Nouveau pour moi" ("New for me"). If you want "Nouveau pour le jardin" ("New for the garden") too, link your garden. The app will only **read** the list of species your garden has heard, through your existing Home Assistant remote access.

1. In Home Assistant: **Settings → People → Users → Add user**. Name it for example "Mouflon iPhone". Leave **Administrator** off, and leave "Can only log in from the local network" off (the phone connects from outside).
2. Log in as that user once (for example in a private browser window), open its **profile → Security → Long-lived access tokens → Create token**, name it "Mouflon iPhone", and copy `<HA_TOKEN>` (shown once).
3. In the app: **Settings → "Mon jardin" ("My garden")**, paste your Home Assistant remote address and `<HA_TOKEN>`. The app keeps the token in the iPhone's Keychain, on this iPhone only, and only ever reads the garden species list.
4. **To unlink or if the phone is lost:** delete the token (or the whole "Mouflon iPhone" user) in Home Assistant; it stops working at once. "Unlink garden" in the app deletes its copy.

Home Assistant cannot limit a token to one list, so the token can see what that user can see. That is why it belongs to a separate, non-administrator user.

## 8. What the team will never ask

- Your Apple Account password or recovery key, the `.p8` file's content, the Cloudflare tokens, the Access client secret or the Home Assistant token, in a chat, an email, a Jira card or a commit.
- To make the TestFlight build public, add external testers or submit to the App Store. Every part of the app is chosen to stay compatible with a possible free App Store release later ([architecture §3.10](architecture/ios-companion.md#310-licences-everything-compatible-with-a-possible-free-app-store-release)), but that release would be your new decision, after a final licence review.
