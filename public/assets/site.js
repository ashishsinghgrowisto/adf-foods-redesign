(function () {
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };

  // Navigation dropdowns (click + keyboard), mobile menu
  $$('.nav [data-drop]').forEach(function (btn) {
    btn.addEventListener('click', function () {
      var li = btn.parentElement, open = !li.classList.contains('open');
      $$('.nav li.open').forEach(function (o) { o.classList.remove('open'); $('[data-drop]', o).setAttribute('aria-expanded', 'false'); });
      if (open) { li.classList.add('open'); btn.setAttribute('aria-expanded', 'true'); }
    });
  });
  document.addEventListener('click', function (e) {
    if (!e.target.closest('.nav')) $$('.nav li.open').forEach(function (o) { o.classList.remove('open'); $('[data-drop]', o).setAttribute('aria-expanded', 'false'); });
  });
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape') {
      $$('.nav li.open').forEach(function (o) { o.classList.remove('open'); });
      closeSearch();
    }
  });
  var mt = $('.menu-toggle');
  if (mt) mt.addEventListener('click', function () {
    var n = $('.nav'); var s = n.classList.toggle('show'); mt.setAttribute('aria-expanded', s ? 'true' : 'false');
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

  // Document search
  $$('.doc-search').forEach(function (inp) {
    inp.addEventListener('input', function () {
      var q = inp.value.trim().toLowerCase();
      $$('.doc-list li').forEach(function (li) { li.style.display = !q || li.textContent.toLowerCase().indexOf(q) > -1 ? '' : 'none'; });
      $$('.doc-group').forEach(function (g) {
        var any = $$('.doc-list li', g).some(function (li) { return li.style.display !== 'none'; });
        g.style.display = any ? '' : 'none';
      });
    });
  });
  // Highlight current docs section
  var docNav = $$('.docs nav a');
  if (docNav.length && 'IntersectionObserver' in window) {
    var io = new IntersectionObserver(function (es) {
      es.forEach(function (e) {
        if (e.isIntersecting) docNav.forEach(function (a) { a.classList.toggle('on', a.getAttribute('href') === '#' + e.target.id); });
      });
    }, { rootMargin: '-30% 0px -60% 0px' });
    $$('.doc-group').forEach(function (g) { io.observe(g); });
  }

  // Lite YouTube embeds
  $$('.video button').forEach(function (b) {
    b.addEventListener('click', function () {
      var f = document.createElement('iframe');
      f.src = 'https://www.youtube-nocookie.com/embed/' + b.getAttribute('data-id') + '?autoplay=1';
      f.title = b.getAttribute('aria-label'); f.allow = 'autoplay; encrypted-media'; f.allowFullscreen = true;
      b.replaceWith(f);
    });
  });

  // Leadership bios
  $$('[data-bio]').forEach(function (b) {
    b.addEventListener('click', function () { var d = document.getElementById(b.getAttribute('data-bio')); if (d && d.showModal) d.showModal(); });
  });
  $$('dialog.bio .close').forEach(function (c) { c.addEventListener('click', function () { c.closest('dialog').close(); }); });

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
