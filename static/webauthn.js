/* MIM ATTENDENCE - WebAuthn/passkey helpers (no external dependency). */
(function () {
  function base64urlToBuffer(v) {
    const padded = v.replace(/-/g, '+').replace(/_/g, '/') + '='.repeat((4 - v.length % 4) % 4);
    const bin = atob(padded);
    const out = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i += 1) out[i] = bin.charCodeAt(i);
    return out.buffer;
  }

  function bufferToBase64url(buffer) {
    const bytes = new Uint8Array(buffer);
    let bin = '';
    for (let i = 0; i < bytes.length; i += 1) bin += String.fromCharCode(bytes[i]);
    return btoa(bin).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
  }

  function prepareCreation(options) {
    options.challenge = base64urlToBuffer(options.challenge);
    options.user.id = base64urlToBuffer(options.user.id);
    if (options.excludeCredentials) {
      options.excludeCredentials = options.excludeCredentials.map(function (c) {
        return Object.assign({}, c, { id: base64urlToBuffer(c.id) });
      });
    }
    return options;
  }

  function prepareRequest(options) {
    options.challenge = base64urlToBuffer(options.challenge);
    if (options.allowCredentials) {
      options.allowCredentials = options.allowCredentials.map(function (c) {
        return Object.assign({}, c, { id: base64urlToBuffer(c.id) });
      });
    }
    return options;
  }

  function credentialToJSON(cred) {
    if (!cred) throw new Error('Tiada credential daripada peranti');
    const out = {
      id: cred.id,
      type: cred.type,
      rawId: bufferToBase64url(cred.rawId),
      response: {
        clientDataJSON: bufferToBase64url(cred.response.clientDataJSON),
        authenticatorData: bufferToBase64url(cred.response.authenticatorData),
        signature: bufferToBase64url(cred.response.signature),
      },
    };
    if (cred.response.userHandle) out.response.userHandle = bufferToBase64url(cred.response.userHandle);
    if (cred.response.attestationObject) out.response.attestationObject = bufferToBase64url(cred.response.attestationObject);
    return out;
  }

  async function postJSON(url, body) {
    const res = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      credentials: 'same-origin',
      body: JSON.stringify(body || {}),
    });
    let data = {};
    try { data = await res.json(); } catch (e) { data = {}; }
    if (!res.ok) throw new Error(data.error || ('HTTP ' + res.status));
    return data;
  }

  async function registerPasskey() {
    if (!window.PublicKeyCredential) throw new Error('Peranti/browser ini tidak menyokong passkey');
    const options = await postJSON('/passkey/register/options', {});
    const cred = await navigator.credentials.create({ publicKey: prepareCreation(options) });
    const result = await postJSON('/passkey/register/verify', credentialToJSON(cred));
    if (!result.ok) throw new Error(result.error || 'Pendaftaran gagal');
    return result;
  }

  async function loginWithPasskey(username) {
    if (!window.PublicKeyCredential) throw new Error('Peranti/browser ini tidak menyokong passkey');
    if (!username) throw new Error('Taip username dulu');
    const options = await postJSON('/passkey/login/options', { username: username });
    const cred = await navigator.credentials.get({ publicKey: prepareRequest(options) });
    const result = await postJSON('/passkey/login/verify', credentialToJSON(cred));
    if (!result.ok) throw new Error(result.error || 'Log masuk gagal');
    return result;
  }

  async function clockinAssertion() {
    if (!window.PublicKeyCredential) throw new Error('Peranti/browser ini tidak menyokong passkey');
    const options = await postJSON('/passkey/clockin/options', {});
    const cred = await navigator.credentials.get({ publicKey: prepareRequest(options) });
    return JSON.stringify(credentialToJSON(cred));
  }

  async function biometricUnlock(reason) {
    const plugin = window.BiometricAuth || (window.Capacitor && window.Capacitor.Plugins && window.Capacitor.Plugins.BiometricAuth);
    if (!plugin) return false;
    if (plugin.checkBiometry) {
      const available = await plugin.checkBiometry();
      if (!available || available.isAvailable === false) return false;
    }
    if (plugin.authenticate) {
      await plugin.authenticate({ reason: reason || 'Sahkan identiti untuk MIM ATTENDENCE' });
    }
    return true;
  }

  window.MIMWebAuthn = {
    registerPasskey: registerPasskey,
    loginWithPasskey: loginWithPasskey,
    clockinAssertion: clockinAssertion,
    biometricUnlock: biometricUnlock,
  };
})();
