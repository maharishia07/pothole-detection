import type { ReactNode } from 'react';
import { ActivityIndicator, Pressable, StyleSheet, Text, TextInput, View, type TextInputProps } from 'react-native';

/** The same colours as the Road Desk dashboard: asphalt, and lane-marking yellow. */
export const colors = {
  ground: '#1b2225',
  raised: '#2b3539',
  line: '#46545a',
  text: '#f4f6f5',
  quiet: '#b3bec2',
  lane: '#f2b705',
  onLane: '#1b2225',
  stop: '#d9483f',
  warn: '#ffd166',
};

export function Button(props: { title: string; onPress: () => void; kind?: 'main' | 'stop' | 'plain'; big?: boolean; busy?: boolean; disabled?: boolean }) {
  const { kind = 'plain', big, busy, disabled } = props;
  const off = busy || disabled;
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={props.title}
      accessibilityState={{ disabled: !!off, busy: !!busy }}
      disabled={off}
      onPress={props.onPress}
      style={({ pressed }) => [styles.button, big && styles.big, styles[kind], (pressed || off) && { opacity: 0.6 }]}
    >
      {busy ? (
        <ActivityIndicator color={kind === 'main' ? colors.onLane : colors.text} />
      ) : (
        <Text style={[styles.buttonText, big && { fontSize: 22 }, kind === 'main' && { color: colors.onLane }]}>{props.title}</Text>
      )}
    </Pressable>
  );
}

export function Field({ label, ...input }: { label: string } & TextInputProps) {
  return (
    <View style={{ gap: 6 }}>
      <Text style={styles.quiet}>{label}</Text>
      <TextInput accessibilityLabel={label} placeholderTextColor={colors.quiet} style={styles.input} {...input} />
    </View>
  );
}

export const Title = ({ children }: { children: ReactNode }) => (
  <Text accessibilityRole="header" style={styles.title}>
    {children}
  </Text>
);
export const Body = ({ children, quiet, warn }: { children: ReactNode; quiet?: boolean; warn?: boolean }) => (
  <Text style={[quiet ? styles.quiet : styles.body, warn && { color: colors.warn, fontWeight: '600' }]}>{children}</Text>
);

const styles = StyleSheet.create({
  button: { minHeight: 48, borderRadius: 10, paddingHorizontal: 18, alignItems: 'center', justifyContent: 'center', borderWidth: 1 },
  big: { minHeight: 72, borderRadius: 14 },
  main: { backgroundColor: colors.lane, borderColor: colors.lane },
  stop: { backgroundColor: colors.stop, borderColor: colors.stop },
  plain: { backgroundColor: colors.raised, borderColor: colors.line },
  buttonText: { color: colors.text, fontSize: 16, fontWeight: '700' },
  input: { minHeight: 48, borderRadius: 10, borderWidth: 1, borderColor: colors.line, backgroundColor: colors.raised, color: colors.text, fontSize: 16, paddingHorizontal: 14 },
  title: { color: colors.text, fontSize: 26, fontWeight: '800' },
  body: { color: colors.text, fontSize: 16, lineHeight: 22 },
  quiet: { color: colors.quiet, fontSize: 14, lineHeight: 20 },
});
