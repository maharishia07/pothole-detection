import type { CameraView } from 'expo-camera';
import { Stack } from 'expo-router';
import { StatusBar } from 'expo-status-bar';
import { useEffect, useRef, useState } from 'react';
import { colors } from '../components/ui';
import { CameraContext, MonitorProvider } from '../hooks/use-monitor';
import { watchUser } from '../utils/server';

export default function Layout() {
  const [userId, setUserId] = useState<string | null | undefined>(undefined);
  const camera = useRef<CameraView>(null);
  useEffect(() => watchUser(setUserId), []);
  if (userId === undefined) return null;

  const screens = (
    <Stack
      screenOptions={{
        headerStyle: { backgroundColor: colors.ground },
        headerTintColor: colors.text,
        headerShadowVisible: false,
        contentStyle: { backgroundColor: colors.ground },
      }}
    >
      <Stack.Protected guard={!!userId}>
        <Stack.Screen name="index" options={{ headerShown: false }} />
        <Stack.Screen name="report" options={{ title: 'Photo or video' }} />
        <Stack.Screen name="reports" options={{ title: 'My reports' }} />
      </Stack.Protected>
      <Stack.Protected guard={!userId}>
        <Stack.Screen name="sign-in" options={{ headerShown: false }} />
      </Stack.Protected>
    </Stack>
  );
  return (
    <>
      <StatusBar style="light" />
      {userId ? (
        <CameraContext value={camera}>
          <MonitorProvider key={userId} userId={userId} camera={camera}>
            {screens}
          </MonitorProvider>
        </CameraContext>
      ) : (
        screens
      )}
    </>
  );
}
