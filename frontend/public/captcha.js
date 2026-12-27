function show() {
  const tell = (token) => window.ReactNativeWebView?.postMessage(token);
  window.turnstile.render('#check', {
    sitekey: new URLSearchParams(location.search).get('key'),
    theme: 'dark',
    callback: tell,
    'expired-callback': () => tell(''),
    'error-callback': () => tell(''),
  });
}
