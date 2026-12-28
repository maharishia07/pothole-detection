import * as ImagePicker from 'expo-image-picker';
import { useEffect, useRef, useState } from 'react';
import { Alert, Image, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { Body, Button, colors } from '../components/ui';
import { useMonitor } from '../hooks/use-monitor';
import { addDraft, drafts, opened, removeDraft, whereAmI } from '../utils/draft-store';
import type { Draft } from '../utils/drafts';
import { sendReport } from '../utils/server';
import type { Report } from '../utils/sync';

const WAYS = [
  { name: 'Take a photo', fresh: true, open: () => ImagePicker.launchCameraAsync({ mediaTypes: ['images'], quality: 0.9 }) },
  { name: 'Record a video', fresh: true, open: () => ImagePicker.launchCameraAsync({ mediaTypes: ['videos'], videoMaxDuration: 30 }) },
  { name: 'Choose a file', fresh: false, open: () => ImagePicker.launchImageLibraryAsync({ mediaTypes: ['images', 'videos'], quality: 0.9 }) },
];

/** One photo or a short video of one pothole. Its location is saved right away, so it can be sent later from anywhere. */
export default function ReportScreen() {
  const { userId } = useMonitor();
  const [list, setList] = useState<Draft[]>([]);
  const [fresh, setFresh] = useState<string | null>(null); // the draft that was taken just now
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sent, setSent] = useState<Report[]>([]);

  const add = async (result: ImagePicker.ImagePickerResult, justTaken: boolean) => {
    const asset = result.canceled ? null : result.assets[0];
    if (!asset) return;
    const draft = await addDraft(userId, asset);
    if (justTaken) setFresh(draft.id);
    setList((now) => [draft, ...now]);
  };

  useEffect(() => {
    void (async () => {
      try {
        await opened;
        setList(await drafts.of(userId));
        // Android may close the app while the camera is open, and hands over the picture afterwards.
        const late = await ImagePicker.getPendingResultAsync();
        if (late && 'assets' in late) await add(late, false);
      } catch (e) {
        console.warn(e);
        setError('Saved reports could not be read. Check that the phone has free storage.');
      }
    })();
    // Once, when the screen opens
  }, [userId]);

  const pick = async (way: (typeof WAYS)[number]) => {
    setError(null);
    setSent([]);
    setBusy(true);
    try {
      await add(await way.open(), way.fresh);
    } catch (e) {
      console.warn(e);
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const change = (draft: Draft) => setList((now) => now.map((d) => (d.id === draft.id ? draft : d)));
  const drop = async (draft: Draft) => {
    setList((now) => now.filter((d) => d.id !== draft.id));
    await removeDraft(draft).catch(console.warn);
  };

  return (
    <ScrollView contentContainerStyle={styles.page}>
      <Body>Stand at the pothole and let it fill most of the picture. Your location is saved with it, so you can send the report later.</Body>
      {WAYS.map((way) => (
        <Button key={way.name} title={way.name} disabled={busy} onPress={() => void pick(way)} />
      ))}
      {busy && <Body quiet>Reading the picture…</Body>}
      {error && <Body warn>{error}</Body>}
      {sent.map((r) => (
        <Body key={r.complaint_id}>{`${r.is_new ? 'Reported as' : 'Already known. Your picture was added to'} ${r.complaint_number}`}</Body>
      ))}
      {list.map((d) => (
        <Card
          key={d.id}
          draft={d}
          justTaken={d.id === fresh}
          onChange={change}
          onDelete={() => void drop(d)}
          onSent={(reports) => {
            setSent(reports);
            void drop(d);
          }}
        />
      ))}
    </ScrollView>
  );
}

interface CardProps {
  draft: Draft;
  justTaken: boolean;
  onChange: (draft: Draft) => void;
  onDelete: () => void;
  onSent: (reports: Report[]) => void;
}

function Card({ draft, justTaken, onChange, onDelete, onSent }: CardProps) {
  const { place, pictures } = draft;
  const [step, setStep] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [here, setHere] = useState(false);
  const [unrecognised, setUnrecognised] = useState(false);
  const started = useRef(false);

  const locate = async () => {
    setError(null);
    setStep('Stay here. Saving your location…');
    try {
      const found = await whereAmI();
      await drafts.locate(draft.id, found);
      onChange({ ...draft, place: found });
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setStep(null);
    }
  };
  useEffect(() => {
    if (!justTaken || place || started.current) return;
    started.current = true;
    void locate();
  });

  const send = async () => {
    setError(null);
    setStep('Looking for the pothole…');
    try {
      const answer = await sendReport(draft, unrecognised);
      if (answer.status === 'reported') return onSent(answer.reports);
      setUnrecognised(true);
    } catch (e) {
      setError(`${(e as Error).message}. The report is safe on this phone.`.replace('..', '.'));
    }
    setStep(null);
  };

  const remove = () =>
    Alert.alert('Delete this report?', 'It was not sent. This cannot be undone.', [
      { text: 'Cancel', style: 'cancel' },
      { text: 'Delete', style: 'destructive', onPress: onDelete },
    ]);

  return (
    <View style={styles.card}>
      <Image source={{ uri: pictures[0] }} style={styles.photo} resizeMode="contain" accessibilityLabel="What will be sent" />
      {pictures.length > 1 && <Body quiet>{pictures.length} pictures from the video will be checked.</Body>}
      {place && <Body>{`Location saved ${when(place.at)}, accurate to ${Math.round(place.accuracy)} m. Send it now or later.`}</Body>}
      {!place && !step && (
        <>
          <Pressable accessibilityRole="checkbox" accessibilityState={{ checked: here }} style={styles.tick} onPress={() => setHere(!here)}>
            <Text style={styles.box}>{here ? '☑' : '☐'}</Text>
            <View style={{ flex: 1 }}>
              <Body>This picture has no location yet. I am standing at this pothole now.</Body>
            </View>
          </Pressable>
          <Button title="Save my location" disabled={!here} onPress={() => void locate()} />
        </>
      )}
      {step && <Body quiet>{step}</Body>}
      {error && <Body warn>{error}</Body>}
      {unrecognised && <Body warn>No pothole was recognised. Try a closer picture, or send it for a person to check.</Body>}
      {place && <Button kind={unrecognised ? 'plain' : 'main'} busy={!!step} title={unrecognised ? 'Send to staff anyway' : 'Send report'} onPress={() => void send()} />}
      <Button title="Delete" disabled={!!step} onPress={remove} />
    </View>
  );
}

const when = (iso: string) => new Date(iso).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' });

const styles = StyleSheet.create({
  page: { padding: 16, gap: 14 },
  card: { gap: 12, padding: 14, borderRadius: 12, backgroundColor: colors.raised },
  photo: { width: '100%', height: 240, borderRadius: 8, backgroundColor: colors.ground },
  tick: { flexDirection: 'row', gap: 12, alignItems: 'center', minHeight: 48 },
  box: { color: colors.text, fontSize: 28 },
});
