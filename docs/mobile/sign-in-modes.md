# Sign-in modes on Android: what works, what does not, and why

He asked for email and password, passkeys, or every mode openGym and Endurain offer, on the phone
as well. This is the honest map. Nothing here has run on a device yet; it is written from the
platform rules and from the code that is now in the app.

## The constraint everything turns on

A passkey belongs to a **domain**. Android hands a passkey only to a caller that the domain's
`/.well-known/assetlinks.json` names, or to the browser, which is the domain's own client.

Inside the app the page runs at `https://localhost` (Capacitor's WebView origin). That is a secure
context, so the WebCrypto that builds a PKCE verifier works, but it is not the server's domain, so
the WebView can never answer a WebAuthn challenge for that server. This is exactly why openGym
invented its pairing code and why Endurain built a separate mobile flow.

## The modes, and where each one runs

| Mode | Runs in | Native work needed | State |
|---|---|---|---|
| Email and password | the app's own screens | none beyond HTTP | Contract written (`mobile-signin-spec.md`); the SPA builds the screens |
| Passkey | the system browser, in a Custom Tab | `SignInBrowser.open({ url })` | Native side in the app. Needs the backend to allowlist our return scheme and to serve a sign-in page that offers passkeys |
| SSO / OIDC (Authentik, Keycloak, Authelia, PocketID, Casdoor) | the system browser, in a Custom Tab | `OidcBrowser.open({ url })` (ported from openGym) | Native side in the app; same backend allowlist |
| MFA code (TOTP, backup code) | the app's own screens | none | Part of the password flow's `next_step` handling |
| Device lock before the app opens | the app | `DeviceAuthPlugin` (ported, `USE_BIOMETRIC`) | In the app |

`SignInBrowser.modes()` answers what a given phone can do, so the SPA shows only buttons that will
work: whether a browser exists, whether it can host a Custom Tab, whether the phone has a screen
lock (passkeys are unlocked by it, so a phone with no lock has none to offer), and whether Android's
Credential Manager exists.

## Why passkeys go through the browser, and not Credential Manager

Android 14's Credential Manager can answer WebAuthn natively, which would keep the user inside the
app. It requires two things this project does not have:

1. **A stable signing key.** The app must be named in the server's `assetlinks.json` by package and
   signing-certificate fingerprint. A debug build's certificate is generated per machine and per CI
   run, so the file would be wrong by the next build. Pinning a keystore is possible, but it puts a
   private key in the repository, which is a decision about his secrets, not mine.
2. **The server serving that file**, which it can, since it is his own Endurain behind a real
   certificate.

So native passkeys are **parked, not impossible**. Reversal: pin a keystore, have the backend serve
`assetlinks.json` with our package and that certificate, then bridge Credential Manager's
`GetPublicKeyCredentialOption` and `CreatePublicKeyCredentialOption`. About two days, and it needs
the device to prove it.

The browser route works today, with no domain of ours, no signing key and no server change beyond a
redirect allowlist, because the passkey stays with the browser, which already has the credential for
the server's domain.

## What the backend has to do for the browser route

1. Allow our redirect: `fitnessunified:/auth/callback`. Endurain already keeps an allowlist
   (`ALLOWED_REDIRECT_URIS`) whose default is the Endurain app's own scheme; ours goes in beside it.
2. Serve the sign-in page at an address the app can open, offering every mode the account has:
   password, passkey, and the configured identity providers.
3. Accept the return, issue the session, and let the app exchange it for tokens (the same PKCE
   exchange the password flow uses, so there is one token path, not two).

## What must not be claimed

None of this is proven until it runs on his phone. The specific things to check there: that the
Custom Tab opens, that the passkey prompt appears for the server's domain, that the return lands in
the app rather than in the browser, and that the app then has a session.
