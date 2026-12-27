import { useState } from 'react';
import { KeyboardAvoidingView, ScrollView, StyleSheet, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { WebView } from 'react-native-webview';
import { Body, Button, colors, Field, Title } from '../components/ui';
import { register, signIn } from '../utils/server';

/** The dashboard's captcha.html with the public site key. Empty while the robot check is off. */
const CAPTCHA = process.env.EXPO_PUBLIC_CAPTCHA_URL ?? '';

export default function SignIn() {
  const [creating, setCreating] = useState(false);
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [captcha, setCaptcha] = useState<string | null>(null);
  const [round, setRound] = useState(0); // a token works once, so each try needs a fresh check
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  const submit = async () => {
    if (creating && !name.trim()) return setMessage('Enter your name.');
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email.trim())) return setMessage('Enter your e-mail address.');
    if (!password) return setMessage('Enter your password.');
    if (creating && password.length < 10) return setMessage('Use at least 10 characters for the password.');
    if (CAPTCHA && !captcha) return setMessage('Wait for the robot check to finish.');
    setBusy(true);
    setMessage(null);
    try {
      if (!creating) await signIn(email.trim(), password, captcha);
      else if (!(await register(name.trim(), email.trim(), password, captcha))) {
        setCreating(false);
        setMessage('Account created. Open the link in your e-mail, then sign in.');
      }
    } catch (error) {
      setMessage(error instanceof Error ? error.message : 'Something went wrong. Try again.');
    } finally {
      setBusy(false);
      setCaptcha(null);
      setRound((n) => n + 1);
    }
  };

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: colors.ground }}>
      <KeyboardAvoidingView behavior="padding" style={{ flex: 1 }}>
        <ScrollView contentContainerStyle={styles.page} keyboardShouldPersistTaps="handled">
          <View style={styles.lane} />
          <Title>Road Watch</Title>
          <Body quiet>Record the road. Potholes are found and reported for you.</Body>
          {creating && <Field label="Name" value={name} onChangeText={setName} autoComplete="name" maxLength={120} />}
          <Field label="E-mail" value={email} onChangeText={setEmail} autoCapitalize="none" autoComplete="email" keyboardType="email-address" maxLength={254} />
          <Field label="Password" value={password} onChangeText={setPassword} secureTextEntry autoComplete={creating ? 'new-password' : 'current-password'} maxLength={72} onSubmitEditing={submit} />
          {!!CAPTCHA && (
            <WebView key={round} source={{ uri: CAPTCHA }} style={styles.captcha} onMessage={(e) => setCaptcha(e.nativeEvent.data || null)} />
          )}
          {message && <Body warn>{message}</Body>}
          <Button big kind="main" busy={busy} title={creating ? 'Create account' : 'Sign in'} onPress={submit} />
          <Button
            title={creating ? 'I have an account' : 'Create an account'}
            onPress={() => {
              setCreating(!creating);
              setMessage(null);
            }}
          />
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  page: { flexGrow: 1, justifyContent: 'center', padding: 24, gap: 16, width: '100%', maxWidth: 480, alignSelf: 'center' },
  lane: { width: 56, height: 8, borderRadius: 2, backgroundColor: colors.lane },
  captcha: { height: 80, backgroundColor: 'transparent' },
});
