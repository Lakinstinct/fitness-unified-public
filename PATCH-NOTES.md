# Handoff v0.1.1, applies on top of android/v0.1-shell

Commit message:

    android: harden the shell for a self-hosted server and add the capability contract

    - network security config trusts user CAs and allows cleartext, so a home server behind a
      private CA or on plain http works inside the app (openGym's #213 and #428 policy).
    - backup rules keep fu-media/ out of cloud backup (25 MB cap) and keep the session file out
      of both cloud backup and device transfer.
    - windowLayoutInDisplayCutoutMode shortEdges, so env(safe-area-inset-top) is real and
      openGym's sheets stay clear of a notch.
    - capacitor.config.json allows mixed content, as openGym's app does, for a plain http server.
    - docs/mobile/capability-contract.md: which plugins exist, what the SPA may call, the exact
      storage names the backup rules depend on, and what is planned but not written.

Unzip at the repo root; it contains only the files that changed since v0.1.
