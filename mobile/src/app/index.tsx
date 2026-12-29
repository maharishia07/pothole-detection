import { CameraView, useCameraPermissions } from 'expo-camera';
import { useKeepAwake } from 'expo-keep-awake';
import * as Location from 'expo-location';
import { router, useFocusEffect } from 'expo-router';
import { use, useCallback, useState } from 'react';
import { Linking, Pressable, StyleSheet, Text, useWindowDimensions, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { MarkedPhoto } from '../components/marked-photo';
import { Body, Button, colors, Title } from '../components/ui';
import { CameraContext, useMonitor } from '../hooks/use-monitor';
import type { SourceType } from '../utils/queue';

const MODES: { source: SourceType; name: string; help: string }[] = [
  { source: 'smartphone', name: 'On foot', help: 'Point the phone at the road and hold it still for two seconds.' },
  { source: 'vehicle', name: 'In a vehicle', help: 'Fix the phone to the windscreen, facing the road, before you drive.' },
];

export default function Drive() {
  const [camera, askCamera] = useCameraPermissions();
  const [location, askLocation] = Location.useForegroundPermissions();
  if (!camera || !location) return null;
  // Precise location matters: an approximate one is off by kilometres.
  const precise = location.granted && location.android?.accuracy !== 'coarse';
  if (camera.granted && precise) return <Recorder />;

  const refused = (!camera.granted && !camera.canAskAgain) || (!precise && !location.canAskAgain);
  return (
    <SafeAreaView style={[styles.screen, styles.ask]}>
      <Title>Two permissions first</Title>
      <Body>Camera: to take pictures of the road.</Body>
      <Body>Precise location: to record where each pothole is.</Body>
      <Body quiet>Pictures and positions are saved only while you record.</Body>
      <Button
        kind="main"
        title={refused ? 'Open settings' : 'Allow'}
        onPress={async () => {
          if (refused) return void Linking.openSettings();
          if (!camera.granted) await askCamera();
          if (!precise) await askLocation();
        }}
      />
    </SafeAreaView>
  );
}

function Recorder() {
  const m = useMonitor();
  const camera = use(CameraContext);
  const [source, setSource] = useState<SourceType>('smartphone');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [tooFew, setTooFew] = useState(false);
  const { width, height } = useWindowDimensions();
  const { setReady } = m;
  useFocusEffect(
    useCallback(() => {
      setReady(true);
      return () => setReady(false);
    }, [setReady]),
  );
  const wide = width > height;
  const mode = MODES.find((x) => x.source === (m.recording ?? source))!;

  const toggle = async () => {
    setBusy(true);
    setError(null);
    setTooFew(!!m.recording && m.taken < 2);
    try {
      await (m.recording ? m.stop() : m.start(source));
    } catch (e) {
      console.warn(e);
      setError('Could not start. Check that the phone has free storage.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <SafeAreaView style={[styles.screen, wide && { flexDirection: 'row' }]}>
      {m.recording && <StayAwake />}
      <View style={styles.view}>
        <CameraView ref={camera} style={StyleSheet.absoluteFill} facing="back" animateShutter={false} onMountError={() => setError('The camera could not start. Close other camera apps.')} />
        <View style={styles.strip}>
          <Text style={styles.stripText} accessibilityLiveRegion="polite">
            {`${m.recording ? (m.blocked ? 'Waiting' : 'Recording') : 'Not recording'} · ${m.fix ? `GPS ±${Math.round(m.fix.accuracy)} m` : 'finding GPS'}`}
          </Text>
          <Pressable accessibilityRole="button" accessibilityLabel="My reports" hitSlop={12} onPress={() => router.push('/reports')}>
            <Text style={[styles.stripText, { textDecorationLine: 'underline' }]}>My reports{m.rejected.length ? ` (${m.rejected.length})` : ''}</Text>
          </Pressable>
        </View>
        {m.seen && (
          <View style={styles.seen}>
            <MarkedPhoto uri={m.seen.photo} detections={m.seen.detections} height={wide ? 110 : 150} />
            <View style={{ flexShrink: 1 }}>
              <Text style={styles.stripText} accessibilityLiveRegion="polite">
                {m.seen.report ? `${m.seen.report.is_new ? 'Reported' : 'Already known'}: ${m.seen.report.complaint_number}` : 'Pothole seen'}
              </Text>
              {(m.seen.report || m.seen.note) && <Body quiet>{m.seen.report ? `Severity ${m.seen.report.severity} (estimated)` : m.seen.note}</Body>}
            </View>
          </View>
        )}
      </View>

      <View style={[styles.panel, wide && { width: 300 }]}>
        <View style={styles.counts}>
          <Count n={m.taken} name="Pictures" />
          <Count n={m.reported} name="Reports" />
          <Count n={m.waiting} name="To send" />
        </View>
        {m.recording && m.blocked && (
          <View accessibilityLiveRegion="polite">
            <Body warn>{`No pictures now. ${m.blocked}`}</Body>
          </View>
        )}
        {!m.recording && tooFew && <Body warn>That was too short: a pothole must be in two pictures. Keep recording until Pictures goes up.</Body>}
        {(error || m.problem) && <Body warn>{error ?? (m.waiting ? `${m.problem}. ${m.waiting} pictures are safe on this phone.` : m.problem)}</Body>}
        {!m.recording && (
          <>
            <View style={styles.modes} accessibilityRole="radiogroup">
              {MODES.map((x) => (
                <Pressable
                  key={x.source}
                  accessibilityRole="radio"
                  accessibilityState={{ checked: x.source === source }}
                  onPress={() => setSource(x.source)}
                  style={[styles.mode, x.source === source && { backgroundColor: colors.text }]}
                >
                  <Text style={[styles.modeText, x.source === source && { color: colors.ground }]}>{x.name}</Text>
                </Pressable>
              ))}
            </View>
            <Body quiet>{mode.help}</Body>
          </>
        )}
        <Button big busy={busy} kind={m.recording ? 'stop' : 'main'} title={m.recording ? 'Stop' : 'Start recording'} onPress={toggle} />
        {!m.recording && <Button title="Photo or video" disabled={busy} onPress={() => router.push('/report')} />}
      </View>
    </SafeAreaView>
  );
}

function StayAwake() {
  useKeepAwake();
  return null;
}

const Count = ({ n, name }: { n: number; name: string }) => (
  <View accessible accessibilityLabel={`${name}: ${n}`} style={{ flex: 1 }}>
    <Text style={styles.number}>{n}</Text>
    <Text style={styles.countName}>{name}</Text>
  </View>
);

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.ground },
  ask: { padding: 24, gap: 14, justifyContent: 'center' },
  view: { flex: 1, overflow: 'hidden', backgroundColor: '#000', justifyContent: 'space-between' },
  strip: { flexDirection: 'row', justifyContent: 'space-between', gap: 12, padding: 12, backgroundColor: 'rgba(27,34,37,0.8)' },
  stripText: { color: colors.text, fontSize: 15, fontWeight: '700', flexShrink: 1 },
  seen: { flexDirection: 'row', gap: 12, alignItems: 'flex-end', padding: 12, backgroundColor: 'rgba(27,34,37,0.8)' },
  panel: { padding: 16, gap: 14, justifyContent: 'flex-end', borderColor: colors.lane, borderTopWidth: 4 },
  counts: { flexDirection: 'row' },
  number: { color: colors.text, fontSize: 28, fontWeight: '800', fontVariant: ['tabular-nums'] },
  countName: { color: colors.quiet, fontSize: 13 },
  modes: { flexDirection: 'row', borderRadius: 10, borderWidth: 1, borderColor: colors.line, overflow: 'hidden' },
  mode: { flex: 1, minHeight: 48, alignItems: 'center', justifyContent: 'center' },
  modeText: { color: colors.text, fontSize: 16, fontWeight: '700' },
});
