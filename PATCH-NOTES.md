# Handoff v0.3, applies on top of android/v0.1-shell after v0.2

Commit message:

    android: port openGym's sideload plugins and record real parity status

    - InstallPlugin and UpdateFile: the in-app updater. It installs only a file the app itself
      downloaded into its cache, named opengym-update*.apk, and only when its SHA-256 matches, and
      REQUEST_INSTALL_PACKAGES is declared for it. This is how a sideloaded build updates itself.
    - AnimationPacksPlugin (the sideload answer: no Play asset packs) and FlavorPlugins, with the
      registrations in MainActivity restored.
    - docs/mobile/parity-mobile.md rewritten with honest statuses: what is done, what is partial
      and what is not started, with the class or file that proves each one.

Still not ported: the Wear OS bridge and its module, and the Garmin Connect IQ link.
