// Menü, Einblenden beim Scrollen, Preisanfrage per E-Mail. Kein Versand über die Website.
(function () {
  var btn = document.querySelector('.menu-btn'), nav = document.getElementById('nav');
  if (btn && nav) btn.addEventListener('click', function () {
    var open = nav.classList.toggle('open');
    btn.setAttribute('aria-expanded', open ? 'true' : 'false');
    btn.setAttribute('aria-label', open ? 'Menü schließen' : 'Menü öffnen');
  });

  var items = [].slice.call(document.querySelectorAll('.rv'));
  var show = function (el) { el.classList.add('in'); };
  if ('IntersectionObserver' in window) {
    var io = new IntersectionObserver(function (es) {
      es.forEach(function (e) { if (e.isIntersecting) { show(e.target); io.unobserve(e.target); } });
    }, { rootMargin: '0px 0px -8% 0px' });
    items.forEach(function (el) { io.observe(el); });
    setTimeout(function () { items.forEach(show); }, 4000);
  } else { items.forEach(show); }

  var bar = document.querySelector('.mbar');
  if (bar) {
    var onScroll = function () { bar.classList.toggle('show', window.scrollY > 320); };
    window.addEventListener('scroll', onScroll, { passive: true }); onScroll();
  }

  var form = document.getElementById('anfrage-form');
  if (!form) return;
  var started = Date.now();
  var hint = document.getElementById('form-hint');
  var btn = form.querySelector('button[type=submit]');
  var v = function (n) { var el = form.elements[n]; return el && el.value ? String(el.value).trim() : ''; };
  var checked = function (n) { var el = form.querySelector('input[name=' + n + ']:checked'); return el ? el.value : ''; };
  var mailBody = function () {
    return ['Guten Tag,', '', 'bitte nennen Sie uns Ihren Preis für:', '',
      'Geschäftsart: ' + checked('art'), 'Produkt: ' + v('produkt'), 'Menge: ' + v('menge'), 'Lieferweg: ' + v('bezug'),
      'PLZ Lieferstelle: ' + (v('plz') || '–'), 'Liefertermin/Laufzeit: ' + (v('termin') || '–'), '',
      'Firma: ' + v('firma'), 'Ansprechpartner: ' + (v('name') || '–'), 'Telefon: ' + (v('tel') || '–'), 'E-Mail: ' + (v('email') || '–'),
      v('text') ? '\nAnmerkungen: ' + v('text') : '', '', 'Mit freundlichen Grüßen'].join('\n');
  };
  var say = function (html, bad) { hint.innerHTML = html; hint.style.color = bad ? '#A32A00' : ''; };
  form.addEventListener('submit', function (e) {
    e.preventDefault();
    if (!v('firma') || !v('menge')) { say('Bitte nennen Sie mindestens Firma und Menge.', true); (v('firma') ? form.elements.menge : form.elements.firma).focus(); return; }
    if (!v('tel') && !v('email')) { say('Bitte geben Sie Telefon oder E-Mail an, damit wir Ihnen antworten können.', true); form.elements.tel.focus(); return; }
    if (v('email') && !/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(v('email'))) { say('Bitte prüfen Sie die E-Mail-Adresse.', true); form.elements.email.focus(); return; }
    var data = { art: checked('art'), produkt: v('produkt'), menge: v('menge'), bezug: v('bezug'), plz: v('plz'), termin: v('termin'),
      firma: v('firma'), name: v('name'), tel: v('tel'), email: v('email'), text: v('text'), website: v('website'), dauer: Date.now() - started };
    var mail = form.getAttribute('data-mail');
    var fallback = function () {
      var href = 'mailto:' + mail + '?subject=' + encodeURIComponent('Preisanfrage ' + v('produkt') + ' – ' + v('firma')) + '&body=' + encodeURIComponent(mailBody());
      say('Die Anfrage konnte gerade nicht übertragen werden. Bitte rufen Sie uns an oder <a href="' + href + '">senden Sie sie per E-Mail</a>.', true);
      btn.disabled = false; btn.textContent = 'Anfrage senden';
    };
    if (form.getAttribute('data-preview')) {
      var pv = 'mailto:' + mail + '?subject=' + encodeURIComponent('Preisanfrage ' + v('produkt') + ' – ' + v('firma')) + '&body=' + encodeURIComponent(mailBody());
      say('Vorschau: Der direkte Versand ist erst auf der Live-Website aktiv. Hier können Sie die Anfrage <a href="' + pv + '">per E-Mail senden</a>.', false);
      return;
    }
    btn.disabled = true; btn.textContent = 'Wird gesendet …';
    var ctl = 'AbortController' in window ? new AbortController() : null;
    var timer = setTimeout(function () { if (ctl) ctl.abort(); }, 15000);
    fetch(form.getAttribute('data-endpoint'), { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data), signal: ctl ? ctl.signal : undefined })
      .then(function (r) { clearTimeout(timer); return r.ok ? r.json() : Promise.reject(r.status); })
      .then(function (j) {
        if (!j || !j.ok) return Promise.reject('nok');
        form.innerHTML = '<h2>Vielen Dank</h2><p class="form-done">Ihre Preisanfrage ist bei uns eingegangen. Wir melden uns kurzfristig bei Ihnen.</p>';
        form.scrollIntoView({ behavior: 'smooth', block: 'start' });
      })
      .catch(function () { clearTimeout(timer); fallback(); });
  });
})();
