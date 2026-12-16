(function () {
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };

  // Mega menus: click or hover (with intent delay) on desktop, accordion on mobile
  var scrim = $('.nav-scrim');
  var desktop = function () { return window.matchMedia('(min-width: 1041px)').matches; };
  function closeAll(except) {
    $$('.nav li.open').forEach(function (o) {
      if (o === except) return;
      o.classList.remove('open'); $('[data-drop]', o).setAttribute('aria-expanded', 'false');
    });
    if (scrim) scrim.hidden = !$('.nav li.open:not(.sm)');
  }
  function setNavTop() {
    var h = document.querySelector('.site-header');
    if (h) document.documentElement.style.setProperty('--navtop', Math.max(0, h.getBoundingClientRect().bottom) + 'px');
  }
  function openItem(li) {
    setNavTop();
    closeAll(li);
    li.classList.add('open'); $('[data-drop]', li).setAttribute('aria-expanded', 'true');
    if (scrim) scrim.hidden = !desktop() || li.classList.contains('sm');
  }
  $$('.nav li.has-mega').forEach(function (li) {
    var btn = $('[data-drop]', li), tIn, tOut;
    btn.addEventListener('click', function () { li.classList.contains('open') ? closeAll() : openItem(li); });
    li.addEventListener('mouseenter', function () {
      if (!desktop()) return; clearTimeout(tOut);
      tIn = setTimeout(function () { openItem(li); }, $('.nav li.open') ? 0 : 140);
    });
    li.addEventListener('mouseleave', function () {
      if (!desktop()) return; clearTimeout(tIn);
      tOut = setTimeout(function () { if (li.classList.contains('open')) closeAll(); }, 220);
    });
  });
  if (scrim) scrim.addEventListener('click', function () { closeAll(); });
  document.addEventListener('click', function (e) { if (!e.target.closest('.nav')) closeAll(); });
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape') {
      var open = $('.nav li.open'); closeAll(); closeSearch();
      if (open) $('[data-drop]', open).focus();
    }
  });
  // Brand tabs inside the brands mega menu
  var tabs = $$('.mg-rail .bt');
  function selectTab(t, focus) {
    tabs.forEach(function (x) {
      var on = x === t;
      x.setAttribute('aria-selected', on ? 'true' : 'false'); x.tabIndex = on ? 0 : -1;
      document.getElementById(x.getAttribute('aria-controls')).hidden = !on;
    });
    if (focus) t.focus();
  }
  tabs.forEach(function (t, i) {
    t.addEventListener('click', function () { selectTab(t); });
    t.addEventListener('mouseenter', function () { if (desktop()) selectTab(t); });
    t.addEventListener('keydown', function (e) {
      var k = e.key, n = null;
      if (k === 'ArrowDown' || k === 'ArrowRight') n = tabs[(i + 1) % tabs.length];
      if (k === 'ArrowUp' || k === 'ArrowLeft') n = tabs[(i - 1 + tabs.length) % tabs.length];
      if (k === 'Home') n = tabs[0];
      if (k === 'End') n = tabs[tabs.length - 1];
      if (n) { e.preventDefault(); selectTab(n, true); }
    });
  });
  var mt = $('.menu-toggle');
  if (mt) mt.addEventListener('click', function () {
    setNavTop();
    var n = $('.nav'); var s = n.classList.toggle('show'); mt.setAttribute('aria-expanded', s ? 'true' : 'false');
    document.documentElement.classList.toggle('menu-lock', s);
    $$('[data-mbar-menu]').forEach(function (x) { x.classList.toggle('on', s); x.setAttribute('aria-expanded', s ? 'true' : 'false'); });
    mt.setAttribute('aria-label', s ? 'Close menu' : 'Menu');
  });

  // Site search (pages, products, documents)
  var pop = $('.search-pop'), idx = null;
  function closeSearch() { if (pop) pop.classList.remove('show'); }
  $$('[data-search-open]').forEach(function (b) {
    b.addEventListener('click', function () {
      pop.classList.add('show'); $('input', pop).focus();
      if (!idx) fetch('/search.json').then(function (r) { return r.json(); }).then(function (j) { idx = j; run(); });
    });
  });
  if (pop) {
    pop.addEventListener('click', function (e) { if (e.target === pop) closeSearch(); });
    $('input', pop).addEventListener('input', run);
  }
  function run() {
    if (!idx) return;
    var q = $('input', pop).value.trim().toLowerCase(), ul = $('ul', pop);
    if (q.length < 2) { ul.innerHTML = '<li class="note">Type at least 2 letters to search pages, products and documents.</li>'; return; }
    var hits = idx.filter(function (i) { return (i.t + ' ' + i.k).toLowerCase().indexOf(q) > -1; }).slice(0, 40);
    ul.innerHTML = hits.length ? hits.map(function (h) {
      return '<li><a href="' + h.u + '">' + h.t + '<small>' + h.k + '</small></a></li>';
    }).join('') : '<li class="note">No results for "' + q.replace(/</g, '') + '". Try a brand or product name.</li>';
  }

  // Filter chips (products and documents)
  $$('[data-filter-group]').forEach(function (group) {
    var target = $(group.getAttribute('data-filter-group'));
    var count = group.querySelector('.count');
    $$('.chip', group).forEach(function (chip) {
      chip.addEventListener('click', function () {
        $$('.chip', group).forEach(function (c) { c.setAttribute('aria-pressed', 'false'); });
        chip.setAttribute('aria-pressed', 'true');
        var v = chip.getAttribute('data-value'), shown = 0;
        $$('[data-tag]', target).forEach(function (el) {
          var ok = v === 'all' || el.getAttribute('data-tag') === v;
          el.hidden = !ok; if (ok) shown++;
        });
        if (count) count.textContent = shown + (shown === 1 ? ' item' : ' items');
      });
    });
  });

  // Long product lists: first 12, then "Show all" (any filter shows everything that matches)
  $$('[data-show-all]').forEach(function (btn) {
    var grid = $(btn.getAttribute('data-show-all'));
    function open() { if (grid) grid.classList.remove('clamped'); btn.parentNode.hidden = true; }
    btn.addEventListener('click', open);
    $$('[data-filter-group="' + btn.getAttribute('data-show-all') + '"] .chip').forEach(function (c) { c.addEventListener('click', open); });
  });

  // Product sliders: arrows only when the cards do not fit in one row
  $$('[data-slider]').forEach(function (sl) {
    var track = $('.ps-track', sl), btns = $$('.ps-btn', sl), nav = $('.pslider-nav', sl);
    function update() {
      var over = track.scrollWidth > track.clientWidth + 4;
      ($('.pslider', sl) || sl).classList.toggle('scrolls', over);
      nav.hidden = !over;
      btns[0].disabled = track.scrollLeft <= 4;
      btns[1].disabled = track.scrollLeft + track.clientWidth >= track.scrollWidth - 4;
    }
    btns.forEach(function (b) {
      b.addEventListener('click', function () {
        var card = track.firstElementChild, step = card ? card.getBoundingClientRect().width + 18 : track.clientWidth;
        track.scrollBy({ left: step * Number(b.getAttribute('data-dir')) * Math.max(1, Math.floor(track.clientWidth / step)), behavior: 'smooth' });
      });
    });
    track.addEventListener('scroll', update, { passive: true });
    addEventListener('resize', update);
    addEventListener('load', update);
    update();
  });

  // Document library: one section at a time, latest year first, search across all
  var docs = $('.docs.tabbed'), hits = $('.doc-hits');
  function showSec(id, focus) {
    var g = id && document.getElementById(id);
    if (!g || !g.classList.contains('doc-group')) { g = $('.doc-group'); id = g && g.id; }
    $$('.doc-group').forEach(function (x) { x.hidden = !!docs && x !== g; });
    $$('.docs nav a').forEach(function (a) { var on = a.getAttribute('href') === '#' + id; a.classList.toggle('on', on); if (on) a.setAttribute('aria-current', 'true'); else a.removeAttribute('aria-current'); });
    if (focus && g) { var top = docs.getBoundingClientRect().top + scrollY - 90; if (scrollY > top) scrollTo(0, top); }
  }
  if (docs) {
    $$('.docs nav a').forEach(function (a) {
      a.addEventListener('click', function (e) {
        e.preventDefault(); var id = a.getAttribute('href').slice(1);
        var s = $('.doc-search'); if (s && s.value) { s.value = ''; s.dispatchEvent(new Event('input')); }
        showSec(id, true); history.replaceState(null, '', '#' + id);
        if (innerWidth < 900) a.scrollIntoView({ block: 'nearest', inline: 'center' });
      });
    });
    showSec(location.hash.slice(1));
  }
  // long lists open on the latest year
  $$('.fy.toolbar').forEach(function (tb) {
    var list = $(tb.getAttribute('data-filter-group')), first = $$('.chip', tb)[1];
    if (list && first && $$('li', list).length > 10) first.click();
  });
  $$('.doc-search').forEach(function (inp) {
    var lib = $('.docs');
    inp.addEventListener('input', function () {
      var q = inp.value.trim().toLowerCase(), n = 0;
      if (lib) lib.classList.toggle('searching', !!q);
      $$('.doc-list li').forEach(function (li) {
        var ok = !q || li.textContent.toLowerCase().indexOf(q) > -1;
        li.classList.toggle('nomatch', !ok); if (q && ok) n++;
      });
      $$('.doc-group').forEach(function (g) {
        g.classList.toggle('nomatch', !!q && !$$('.doc-list li', g).some(function (li) { return !li.classList.contains('nomatch'); }));
      });
      if (hits) hits.textContent = q ? (n ? n + ' document' + (n === 1 ? '' : 's') + ' match “' + inp.value.trim() + '”' : 'No documents match “' + inp.value.trim() + '”. Try a year or a report name.') : '';
    });
  });

  // Lite YouTube embeds
  $$('.video button').forEach(function (b) {
    b.addEventListener('click', function () {
      var f = document.createElement('iframe');
      f.src = 'https://www.youtube-nocookie.com/embed/' + b.getAttribute('data-id') + '?autoplay=1';
      f.title = b.getAttribute('aria-label'); f.allow = 'autoplay; encrypted-media'; f.allowFullscreen = true;
      b.replaceWith(f);
    });
  });

  // Dialogs: on mobile they slide up as bottom sheets and slide back down on close
  var sheetMQ = matchMedia('(max-width:760px)'), calm = matchMedia('(prefers-reduced-motion: reduce)');
  function closeDlg(d) {
    if (!d || !d.open || d.classList.contains('closing')) return;
    if (!sheetMQ.matches || calm.matches) { d.close(); return; }
    d.classList.add('closing');
    var done = false, fin = function () { if (done) return; done = true; d.classList.remove('closing'); d.close(); };
    d.addEventListener('animationend', fin, { once: true });
    setTimeout(fin, 400);
  }
  $$('dialog').forEach(function (d) {
    d.addEventListener('cancel', function (e) { e.preventDefault(); closeDlg(d); });
    d.addEventListener('click', function (e) { if (e.target === d) closeDlg(d); });
    // swipe the sheet down to close (mobile)
    var y0 = null;
    d.addEventListener('touchstart', function (e) { y0 = d.scrollTop <= 0 ? e.touches[0].clientY : null; }, { passive: true });
    d.addEventListener('touchmove', function (e) {
      if (y0 === null || !sheetMQ.matches) return;
      var dy = e.touches[0].clientY - y0; if (dy > 0) d.style.transform = 'translateY(' + dy + 'px)';
    }, { passive: true });
    d.addEventListener('touchend', function (e) {
      if (y0 === null) return;
      var dy = e.changedTouches[0].clientY - y0; y0 = null; d.style.transform = '';
      if (dy > 90 && sheetMQ.matches) closeDlg(d);
    });
  });

  // Mobile bottom bar
  $$('[data-mbar-menu]').forEach(function (b) {
    b.addEventListener('click', function () {
      var t = $('.menu-toggle'); if (t) t.click();
    });
  });
  $$('[data-brands-open]').forEach(function (b) {
    b.addEventListener('click', function () {
      var nav = $('.nav'); if (nav && nav.classList.contains('show')) { var t = $('.menu-toggle'); if (t) t.click(); }
      var d = document.getElementById('brands-sheet'); if (d && d.showModal) d.showModal();
    });
  });

  // Copy page link
  $$('[data-copy-link]').forEach(function (b) {
    b.addEventListener('click', function () {
      var ok = b.parentNode.querySelector('.copy-ok'), url = location.href.split('#')[0];
      function done(t) { if (ok) ok.textContent = t; }
      if (navigator.clipboard) navigator.clipboard.writeText(url).then(function () { done('Link copied.'); }, function () { done(url); });
      else done(url);
    });
  });

  // Leadership bios and CSR stories
  $$('[data-bio]').forEach(function (b) {
    b.addEventListener('click', function () { var d = document.getElementById(b.getAttribute('data-bio')); if (d && d.showModal) d.showModal(); });
  });
  $$('dialog.bio .close').forEach(function (c) { c.addEventListener('click', function () { closeDlg(c.closest('dialog')); }); });

  // Enquiry pop-up: any [data-enquire] link opens it (falls back to /contact-us/ without JS)
  var dlg = document.getElementById('enquire');
  $$('[data-enquire]').forEach(function (a) {
    a.addEventListener('click', function (e) {
      if (!dlg || !dlg.showModal) return;
      e.preventDefault(); closeAll();
      var nv = $('.nav'); if (nv && nv.classList.contains('show')) { var tg = $('.menu-toggle'); if (tg) tg.click(); }
      var t = a.getAttribute('data-type'), sel = document.getElementById('q-type');
      if (sel && t) sel.value = t;
      dlg.showModal();
      if (window.dataLayer) window.dataLayer.push({ event: 'enquiry_open', source: a.textContent.trim() });
    });
  });
  if (dlg) {
    $$('[data-close]', dlg).forEach(function (b) { b.addEventListener('click', function () { closeDlg(dlg); }); });
  }

  // Prefill enquiry form from the URL (?type=trade&product=...)
  var params = new URLSearchParams(location.search);
  var typeSel = $('#enquiry-type');
  if (typeSel && params.get('type')) typeSel.value = params.get('type');
  var msg = $('#message');
  if (msg && params.get('product')) msg.value = 'Enquiry about: ' + params.get('product') + '\n';

  // Forms: inline validation and confirmation (demo forms are not connected to a mailbox yet)
  $$('form[data-demo]').forEach(function (form) {
    form.addEventListener('submit', function (e) {
      e.preventDefault();
      var ok = true;
      $$('[required]', form).forEach(function (f) {
        var bad = f.type === 'checkbox' ? !f.checked : !f.value.trim() || (f.type === 'email' && !/^\S+@\S+\.\S+$/.test(f.value));
        f.setAttribute('aria-invalid', bad ? 'true' : 'false');
        if (bad && ok) { f.focus(); ok = false; }
      });
      if (!ok) return;
      form.hidden = true;
      var s = document.getElementById(form.getAttribute('data-success'));
      if (s) { s.classList.add('show'); s.focus(); }
      if (window.dataLayer) window.dataLayer.push({ event: 'generate_lead', form_type: form.getAttribute('data-form-type') });
    });
  });

  // Outbound "Buy on Amazon" tracking hook
  $$('[data-where-to-buy]').forEach(function (a) {
    a.addEventListener('click', function () {
      if (window.dataLayer) window.dataLayer.push({ event: 'where_to_buy_click', brand: a.getAttribute('data-brand'), marketplace: 'amazon' });
    });
  });
})();
