/*
 * Google One Tap de Uonify: el aviso «Iniciar sesión en Uonify con Google» arriba a la derecha.
 * Mismo fichero para la app (ai-dev) y la web pública (uonify.com, dev.uonify.com):
 *   <script src="https://ai-dev.uonify.com/one-tap.js" defer></script>
 * La API es el origen de este fichero. El servidor da un nonce de un uso ligado a este navegador,
 * Google devuelve un ID token y aquí se envía en un formulario de nivel superior a la API, que valida
 * firma, aud, iss, exp y nonce, abre la sesión de siempre y lleva a la app.
 */
(function () {
  'use strict';
  var script = document.currentScript;
  if (!script || window.top !== window.self) return;
  var api = new URL(script.src).origin;

  function loadGoogle() {
    return new Promise(function (resolve, reject) {
      if (window.google && window.google.accounts && window.google.accounts.id) return resolve();
      var tag = document.createElement('script');
      tag.src = 'https://accounts.google.com/gsi/client?hl=es';
      tag.async = true;
      tag.onload = function () { resolve(); };
      tag.onerror = reject;
      document.head.appendChild(tag);
    });
  }

  function submit(credential, state) {
    var form = document.createElement('form');
    form.method = 'POST';
    form.action = api + '/api/auth/google/one-tap';
    form.style.display = 'none';
    [['credential', credential], ['state', state]].forEach(function (pair) {
      var input = document.createElement('input');
      input.type = 'hidden';
      input.name = pair[0];
      input.value = pair[1];
      form.appendChild(input);
    });
    document.body.appendChild(form);
    form.submit();
  }

  function start() {
    fetch(api + '/api/auth/google/one-tap/start', { credentials: 'include', cache: 'no-store' })
      .then(function (response) { return response.ok ? response.json() : null; })
      .then(function (data) {
        if (!data || !data.enabled) return;
        return loadGoogle().then(function () {
          window.google.accounts.id.initialize({
            client_id: data.clientId,
            nonce: data.nonce,
            context: 'signin',
            auto_select: false,
            cancel_on_tap_outside: false,
            itp_support: true,
            use_fedcm_for_prompt: true,
            callback: function (answer) {
              if (answer && answer.credential) submit(answer.credential, data.state);
            },
          });
          window.google.accounts.id.prompt();
        });
      })
      .catch(function () { /* Sin One Tap: queda el botón «Continuar con Google». */ });
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();
})();
