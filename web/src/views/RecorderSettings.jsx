// Settings → Recording (phone app): how the recorder behaves while it records a run, ride, walk or
// hike. All three things here are done by the native service, not by this page - Android freezes
// the WebView within seconds of the screen going off, which is why the recording, the auto-pause,
// the announcements and the countdown are native (docs/mobile/capability-contract.md). So this page
// only decides, and Record hands the answers over when a recording starts
// (lib/recorder-settings.js).
//
// Built from openGym's own parts - Section, Row, Switch, Segmented, Button - so it reads as part of
// the app rather than as a second design.
import { useState } from 'react'
import { t } from '../lib/i18n.js'
import { Button, Row, Section, Segmented, Switch } from '../components/ui.jsx'
import { previewAnnouncement } from '../lib/announcements.js'
import { recorder } from '../lib/cardio.js'
import { readRecorderSettings, writeRecorderSettings } from '../lib/recorder-settings.js'
import { useStore } from '../store/useStore.js'

const PAUSE_AFTER = [3, 5, 10, 15, 30]
const COUNTDOWNS = [0, 3, 5, 10, 15]

const seconds = n => t('{0} s', n)

/** The distance choices, in the units the rest of the app is in. */
function distanceOptions(imperial) {
  if (imperial) {
    return [
      { value: 805, label: t('{0} mi', '0.5') },
      { value: 1609, label: t('{0} mi', '1') },
      { value: 3219, label: t('{0} mi', '2') },
      { value: 5000, label: t('{0} mi', '3') },
    ]
  }
  return [
    { value: 500, label: t('{0} m', 500) },
    { value: 1000, label: t('{0} km', 1) },
    { value: 2000, label: t('{0} km', 2) },
    { value: 5000, label: t('{0} km', 5) },
  ]
}

const TIME_OPTIONS = [
  { value: 60, label: t('{0} min', 1) },
  { value: 300, label: t('{0} min', 5) },
  { value: 600, label: t('{0} min', 10) },
  { value: 900, label: t('{0} min', 15) },
  { value: 1800, label: t('{0} min', 30) },
]

/** The nearest choice to a stored distance, so a value from another version still lands on one. */
const nearest = (options, value) => options.reduce(
  (best, o) => (Math.abs(o.value - value) < Math.abs(best - value) ? o.value : best),
  options[0].value,
)

export default function RecorderSettingsPage() {
  const unit = useStore(s => s.S?.unit) || 'kg'
  const [settings, setSettings] = useState(readRecorderSettings)
  const [sample, setSample] = useState(null)
  const [asking, setAsking] = useState(false)
  const imperial = unit !== 'kg'

  // Every change is saved as it is made: there is no Save button in the app's settings, and a
  // recording started straight after leaving this page has to see the change.
  const set = patch => setSettings(writeRecorderSettings(patch))

  const distances = distanceOptions(imperial)
  const byDistance = settings.intervalUnit !== 'time'
  const howOften = byDistance ? distances : TIME_OPTIONS
  const interval = byDistance
    ? nearest(distances, settings.distanceIntervalMeters)
    : nearest(TIME_OPTIONS, settings.timeIntervalSeconds)

  async function play() {
    setAsking(true)
    setSample(null)
    try {
      const plugin = await recorder()
      if (!plugin) {
        setSample(t('Announcements are spoken by the phone while it records, so there is nothing to hear here.'))
        return
      }
      const text = await previewAnnouncement(plugin, { ...settings, useImperialUnits: imperial })
      setSample(text || t('The phone did not say anything.'))
    } catch (problem) {
      setSample(problem?.message || t('The phone did not say anything.'))
    } finally {
      setAsking(false)
    }
  }

  return (
    <>
      <Section
        title={t('Auto-pause')}
        footer={t('The phone stops the clock by itself when you stand still and starts it again when you move, so a wait at the lights is not part of your time.')}
      >
        <Row
          icon="pause"
          iconTint="var(--orange)"
          title={t('Auto-pause')}
          subtitle={t('Stops the clock when you stand still.')}
        >
          <Switch
            aria-label={t('Auto-pause')}
            checked={settings.autoPauseEnabled === true}
            onChange={v => set({ autoPauseEnabled: v })}
          />
        </Row>
        <Row
          icon="timer"
          iconTint="var(--grey)"
          title={t('Pause after')}
          subtitle={t('How long you have to stand still.')}
        >
          <Segmented
            className="seg-inline"
            ariaLabelledby={t('Pause after')}
            options={PAUSE_AFTER.map(n => ({ value: n, label: seconds(n) }))}
            value={nearest(PAUSE_AFTER.map(n => ({ value: n })), settings.autoPauseDelaySeconds)}
            onChange={v => set({ autoPauseDelaySeconds: v })}
          />
        </Row>
      </Section>

      <Section
        title={t('Spoken announcements')}
        footer={t('The phone says these while it records, with the screen off and the app in your pocket. The numbers use the units you set for the rest of the app.')}
      >
        <Row
          icon="speaker"
          iconTint="var(--pink)"
          title={t('Announce progress')}
          subtitle={t('Distance, pace and time, out loud, as you go.')}
        >
          <Switch
            aria-label={t('Announce progress')}
            checked={settings.enabled === true}
            onChange={v => set({ enabled: v })}
          />
        </Row>
        <Row
          icon="clock"
          iconTint="var(--grey)"
          title={t('Every')}
          subtitle={t('By distance or by time.')}
        >
          <Segmented
            className="seg-inline"
            ariaLabelledby={t('Every')}
            options={[{ value: 'distance', label: t('Distance') }, { value: 'time', label: t('Time') }]}
            value={byDistance ? 'distance' : 'time'}
            onChange={v => set({ intervalUnit: v })}
          />
        </Row>
        <Row
          icon="mapPin"
          iconTint="var(--grey)"
          title={t('How often')}
          subtitle={byDistance ? t('Each time you cover this much.') : t('Each time this much time has passed.')}
        >
          <Segmented
            className="seg-inline"
            ariaLabelledby={t('How often')}
            options={howOften}
            value={interval}
            onChange={v => set(byDistance ? { distanceIntervalMeters: v } : { timeIntervalSeconds: v })}
          />
        </Row>
        <Row
          icon="gauge"
          iconTint="var(--purple)"
          title={t('Read out')}
          subtitle={t('Pace is minutes per kilometre or mile; speed is how fast you are going.')}
        >
          <Segmented
            className="seg-inline"
            ariaLabelledby={t('Read out')}
            options={[{ value: 'pace', label: t('Pace') }, { value: 'speed', label: t('Speed') }]}
            value={settings.metric === 'speed' ? 'speed' : 'pace'}
            onChange={v => set({ metric: v })}
          />
        </Row>
        <Row
          icon="speaker"
          iconTint="var(--teal)"
          title={t('Lower other audio')}
          subtitle={t('Quiets your music for a moment so the announcement is heard.')}
        >
          <Switch
            aria-label={t('Lower other audio')}
            checked={settings.duckOtherAudio !== false}
            onChange={v => set({ duckOtherAudio: v })}
          />
        </Row>
        <Row
          icon="play"
          iconTint="var(--green)"
          title={t('Hear a sample')}
          subtitle={sample || t('The sentence a real announcement would say.')}
        >
          <Button onClick={play} disabled={asking}>
            {asking ? t('Playing…') : t('Play')}
          </Button>
        </Row>
      </Section>

      <Section
        title={t('Start countdown')}
        footer={t('The countdown runs on the phone, so it keeps counting with the screen off, and the recording clock starts when it ends.')}
      >
        <Row
          icon="timer"
          iconTint="var(--blue)"
          title={t('Start countdown')}
          subtitle={t('Time to get ready before the recording begins.')}
        >
          <Segmented
            className="seg-inline"
            ariaLabelledby={t('Start countdown')}
            options={COUNTDOWNS.map(n => ({ value: n, label: n === 0 ? t('Off') : seconds(n) }))}
            value={nearest(COUNTDOWNS.map(n => ({ value: n })), settings.countdownSeconds)}
            onChange={v => set({ countdownSeconds: v })}
          />
        </Row>
      </Section>
    </>
  )
}
