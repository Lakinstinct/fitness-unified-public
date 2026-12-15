# Wearables: three routes, what each costs

He named Wear OS, Garmin, Fitbit and Xiaomi. They are not one piece of work. In the order that
gives him the most for the least:

## 1. Health Connect: covers Fitbit, Xiaomi, Samsung and most Android watches

Health Connect is Android's own health store. A vendor's app writes into it (Fitbit's app does,
Mi Fitness does on recent versions, Samsung Health does), and any app with permission reads the
same data. **The phone side is already ported**: openGym's `HealthConnectPlugin`, `HealthRead` and
`HealthWrite` are in the shell, with the manifest permissions for exercise sessions and segments,
active calories, basal metabolic rate, body fat, body water, bone mass, lean body mass, weight,
heart rate, resting heart rate, heart rate variability, sleep sessions and steps.

- **Cost:** nothing native. What remains is showing that data in the app, which is screen work in
  the SPA, plus one verification pass on a phone that has Health Connect.
- **Needs from him:** the vendor's own app installed and its Health Connect sync switched on, and
  the permissions allowed once. No account of ours, no fee, no review.
- **Caveat to state plainly:** this route carries whatever the vendor chooses to write. A brand
  that does not write to Health Connect cannot be covered this way, and nothing here can force it.

## 2. Wear OS: openGym's watch app, ported

openGym ships a real Wear OS app in `frontend/android/wear`: 39 Kotlin files, Compose, its own APK
signed with the phone's key, and it follows the workout the phone runs.

- **Cost:** two to three days of my time. The module needs its package renamed, its version rules
  aligned with ours, and the phone-side `WatchBridgePlugin` and `WatchListenerService` wired in.
  That is mechanical but it is the largest single native piece left.
- **Needs from him:** a Wear OS watch. He has none today, and without one the port cannot be
  tested, only compiled. That is the real blocker, not the code.
- **Distribution, and this is the awkward part:** the watch app is a separate install. The Play
  route needs a developer account, a one-off fee and review, and it runs into the same licence wall
  as the phone app: openGym's store exception covers only builds it publishes itself, not forks.
  The free route is sideloading the watch APK with adb from a computer, which works but is manual
  every time.
- **Recommendation:** do not start until a watch is on his wrist.

## 3. Garmin: two honest routes, and the watch app is the wrong one for a fork

openGym does have a Garmin app: `frontend/garmin`, written in Monkey C, in the Connect IQ Store
since November 2026, with the phone link through Garmin's closed-source Connect IQ Mobile SDK
(`com.garmin.connectiq:ciq-companion-app-sdk`). But the store listing is openGym's, not ours, and a
fork cannot publish into it.

- **Route A, phone-side link only:** port `src/ciq` and the SDK dependency, about a day. It gives
  nothing on its own: the link needs a watch app to talk to, and that app would have to be built
  and published under our own Connect IQ developer account, or sideloaded to the watch with our own
  developer key. Sideloading is free and manual; a store listing means review and terms I have not
  verified, so treat fees and review rules there as unknown until someone checks Garmin's current
  terms.
- **Route B, Garmin Connect through the backend (recommended):** no watch app at all. Garmin's
  watches already sync to Garmin Connect, and Endurain's backend has a Garmin module with
  `garminconnect` to pull activities from it. So his runs and rides arrive in the merged product
  the same way they arrive in Endurain today.
- **Cost:** phone side nothing, backend side the existing Endurain module wired to the merged
  accounts.
- **Needs from him:** a Garmin Connect account, and access to Garmin's Connect developer programme,
  which is granted after an application and review. That approval is the gate, and it is not
  something I can obtain on his behalf.

## What I need before starting any of it

1. Which of these he actually owns today: a Wear OS watch, a Garmin, a Fitbit, a Xiaomi band.
2. For Wear OS, a watch to test on.
3. For Garmin, whether he wants the watch app experience at all, or is content with his activities
   arriving from Garmin Connect.
