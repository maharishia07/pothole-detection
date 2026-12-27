// Values from app.json, plus one switch: plain http only when the app is built for a server on the local network.
const local = (process.env.EXPO_PUBLIC_API_URL ?? '').startsWith('http://');

module.exports = ({ config }) => ({
  ...config,
  plugins: [...config.plugins, ['expo-build-properties', { android: { usesCleartextTraffic: local } }]],
});
