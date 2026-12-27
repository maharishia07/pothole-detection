import { Image, StyleSheet, Text, View } from 'react-native';
import type { Detection } from '../utils/sync';
import { useState } from 'react';
import { colors } from './ui';

/** The picture that was checked, with the boxes the model found in it. Boxes are fractions of the picture. */
export function MarkedPhoto({ uri, detections, height }: { uri: string; detections: Detection[]; height: number }) {
  const [ratio, setRatio] = useState(3 / 4);
  const best = detections.length ? Math.max(...detections.map((d) => d.confidence)) : 0;
  return (
    <View
      accessible
      accessibilityLabel={`Pothole found, ${Math.round(best * 100)} percent confident`}
      style={{ height, aspectRatio: ratio, borderRadius: 8, overflow: 'hidden' }}
    >
      <Image
        source={{ uri }}
        style={StyleSheet.absoluteFill}
        onLoad={({ nativeEvent: { source } }) => source.width && source.height && setRatio(source.width / source.height)}
      />
      {detections.map(({ box: [x1, y1, x2, y2], confidence }, i) => (
        <View
          key={i}
          style={[styles.box, { left: `${x1 * 100}%`, top: `${y1 * 100}%`, width: `${(x2 - x1) * 100}%`, height: `${(y2 - y1) * 100}%` }]}
        >
          <Text style={styles.score}>{Math.round(confidence * 100)}%</Text>
        </View>
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  box: { position: 'absolute', borderWidth: 2, borderColor: colors.lane },
  score: { position: 'absolute', bottom: '100%', left: -2, backgroundColor: colors.lane, color: colors.onLane, fontSize: 11, fontWeight: '700', paddingHorizontal: 3 },
});
