import { useCallback, useState } from 'react';
import { useFocusEffect } from 'expo-router';
import { Alert, Image, ScrollView, StyleSheet, View } from 'react-native';
import { Body, Button, colors, Title } from '../components/ui';
import { useMonitor } from '../hooks/use-monitor';
import { get, signOut } from '../utils/server';

interface Drive {
  id: string;
  source_type: 'smartphone' | 'vehicle';
  started_at: string;
  frames_processed: number;
  potholes_reported: number;
}

export default function Reports() {
  const m = useMonitor();
  const [drives, setDrives] = useState<Drive[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    let over = false;
    get<{ items: Drive[] }>('/api/sessions').then(
      ({ items }) => {
        if (over) return;
        setDrives(items);
        setError(null);
      },
      (e: Error) => !over && setError(e.message),
    );
    return () => {
      over = true;
    };
  }, []);
  useFocusEffect(load);

  const leave = () => {
    if (m.recording) return Alert.alert('Stop recording first');
    Alert.alert('Sign out?', m.waiting ? `${m.waiting} pictures are not sent yet. They stay on this phone until you sign in again.` : undefined, [
      { text: 'Cancel', style: 'cancel' },
      { text: 'Sign out', style: 'destructive', onPress: () => void signOut() },
    ]);
  };

  return (
    <ScrollView contentContainerStyle={styles.page}>
      <Body>{m.waiting ? `${m.waiting} pictures are waiting to be sent.` : 'Everything has been sent.'}</Body>
      {m.waiting > 0 && m.problem && <Body warn>{m.problem}</Body>}

      {m.rejected.length > 0 && (
        <View style={styles.group}>
          <Title>Not accepted</Title>
          {m.rejected.map((f) => (
            <View key={f.id} style={styles.row}>
              <Image source={{ uri: f.photo }} style={styles.thumb} accessibilityLabel="The picture that was not accepted" />
              <View style={{ flex: 1, gap: 6 }}>
                <Body>{f.reason}</Body>
                <Body quiet>{when(f.captured_at)}</Body>
                <Button title="Remove" onPress={() => void m.dismiss(f)} />
              </View>
            </View>
          ))}
        </View>
      )}

      <View style={styles.group}>
        <Title>Recordings</Title>
        {error && (
          <>
            <Body warn>{error}</Body>
            <Button title="Try again" onPress={load} />
          </>
        )}
        {drives?.length === 0 && <Body quiet>No recordings yet.</Body>}
        {drives?.map((d) => (
          <View key={d.id} style={styles.drive}>
            <Body>
              {d.potholes_reported} {d.potholes_reported === 1 ? 'pothole' : 'potholes'} in {d.frames_processed} pictures
            </Body>
            <Body quiet>
              {when(d.started_at)}, {d.source_type === 'vehicle' ? 'in a vehicle' : 'on foot'}
            </Body>
          </View>
        ))}
      </View>
      <Button title="Sign out" onPress={leave} />
    </ScrollView>
  );
}

const when = (iso: string) => new Date(iso).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' });

const styles = StyleSheet.create({
  page: { padding: 16, gap: 20 },
  group: { gap: 12 },
  row: { flexDirection: 'row', gap: 12 },
  thumb: { width: 96, height: 128, borderRadius: 8, backgroundColor: colors.raised },
  drive: { borderTopWidth: 1, borderColor: colors.line, paddingTop: 10 },
});
