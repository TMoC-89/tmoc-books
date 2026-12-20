/* The Library — book reader.
   One script for every book. Book-specific facts come from the JSON in #book-data,
   which tools/build.py writes into each page. No dependencies. */
(() => {
  'use strict';

  const root = document.documentElement;
  const body = document.body;
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const book = JSON.parse($('#book-data').textContent);
  const store = {
    get(k) { try { return localStorage.getItem(k); } catch { return null; } },
    set(k, v) { try { localStorage.setItem(k, v); } catch {} },
    del(k) { try { localStorage.removeItem(k); } catch {} },
    json(k) { try { return JSON.parse(localStorage.getItem(k) || 'null'); } catch { return null; } },
  };
  const KEYS = {
    theme: 'minimal-library-theme',
    size: 'minimal-library-reader-size',
    lang: book.langKey,
    progress: `library-progress:${book.slug}`,
    recent: 'library-recent',
    sidebar: 'library-sidebar-collapsed',
  };
  const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');
  const mobile = matchMedia('(max-width: 960px)');
  const bar = () => $('.topbar').getBoundingClientRect().height;
  const escapeHtml = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  let lang = book.languages.includes(root.dataset.lang) ? root.dataset.lang : book.languages[0];

  /* ---------------------------------------------------------------- theme & text size */
  const themeButtons = $$('[data-theme-choice]');
  function applyTheme(choice) {
    const system = matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
    root.dataset.theme = choice === 'auto' ? system : choice;
    themeButtons.forEach(b => b.setAttribute('aria-pressed', String(b.dataset.themeChoice === choice)));
    const meta = $('meta[name="theme-color"]');
    if (meta) meta.content = root.dataset.theme === 'dark' ? '#171916' : '#f5f2eb';
  }
  let themeChoice = store.get(KEYS.theme) || 'auto';
  applyTheme(themeChoice);
  themeButtons.forEach(b => b.addEventListener('click', () => {
    themeChoice = b.dataset.themeChoice;
    if (themeChoice === 'auto') store.del(KEYS.theme); else store.set(KEYS.theme, themeChoice);
    applyTheme(themeChoice);
  }));
  matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => { if (themeChoice === 'auto') applyTheme('auto'); });

  const SIZE_MIN = 15, SIZE_MAX = 28, SIZE_DEFAULT = 19;
  const sizeRange = $('#size-range'), sizeValue = $('#size-value');
  let size = Number(store.get(KEYS.size)) || SIZE_DEFAULT;
  function applySize(next, save) {
    size = Math.max(SIZE_MIN, Math.min(SIZE_MAX, Math.round(next)));
    root.style.setProperty('--reader-size', size + 'px');
    if (sizeRange) sizeRange.value = String(size);
    if (sizeValue) sizeValue.textContent = String(size);
    if (save) { if (size === SIZE_DEFAULT) store.del(KEYS.size); else store.set(KEYS.size, size); }
  }
  /* Changing the size re-flows the whole book, so at most one change is applied per frame
     (the slider fires many events) and the reading position is restored once, after the last. */
  let sizeAnchor = null, sizeTarget = size, sizeFrame = 0, sizeIdle = 0;
  function resizeKeepingPlace(next) {
    if (!sizeAnchor) sizeAnchor = readingAnchor() || { none: true };
    sizeTarget = Math.max(SIZE_MIN, Math.min(SIZE_MAX, Math.round(next)));
    if (!sizeFrame) sizeFrame = requestAnimationFrame(() => { sizeFrame = 0; applySize(sizeTarget, true); });
    clearTimeout(sizeIdle);
    sizeIdle = setTimeout(() => {
      const anchor = sizeAnchor;
      sizeAnchor = null;
      if (anchor && !anchor.none) restoreAnchor(anchor);
    }, 160);
  }
  applySize(size, false);
  $('#size-down')?.addEventListener('click', () => resizeKeepingPlace(sizeTarget - 1));
  $('#size-up')?.addEventListener('click', () => resizeKeepingPlace(sizeTarget + 1));
  // While the slider is being dragged only the number changes; the text re-flows when the thumb rests.
  let dragIdle = 0;
  sizeRange?.addEventListener('input', () => {
    if (sizeValue) sizeValue.textContent = sizeRange.value;
    clearTimeout(dragIdle);
    dragIdle = setTimeout(() => resizeKeepingPlace(Number(sizeRange.value)), 250);
  });
  sizeRange?.addEventListener('change', () => { clearTimeout(dragIdle); resizeKeepingPlace(Number(sizeRange.value)); });

  /* Settings popover */
  const settingsBtn = $('#settings-toggle'), settings = $('#settings');
  function closeSettings(focus) {
    if (!settings || settings.hidden) return;
    settings.hidden = true; settingsBtn.setAttribute('aria-expanded', 'false');
    if (focus) settingsBtn.focus();
  }
  settingsBtn?.addEventListener('click', e => {
    e.stopPropagation();
    const open = settings.hidden;
    settings.hidden = !open; settingsBtn.setAttribute('aria-expanded', String(open));
    if (open) (settings.querySelector('[aria-pressed="true"]') || settings.querySelector('button'))?.focus();
  });
  document.addEventListener('click', e => { if (settings && !settings.hidden && !settings.contains(e.target) && !settingsBtn.contains(e.target)) closeSettings(false); });

  /* ---------------------------------------------------------------- sections */
  const views = new Map($$('.language-view').filter(v => book.languages.includes(v.dataset.lang)).map(v => [v.dataset.lang, v]));
  const sectionCache = new Map();
  function sections(l = lang) {
    if (!sectionCache.has(l)) {
      const view = views.get(l);
      const list = view ? $$(':scope > .book-section', view).map((el, i) => ({ el, key: el.dataset.key || el.id, title: el.dataset.title || '', index: i })) : [];
      let total = 0;
      for (const s of list) { s.chars = Math.max(1, Number(s.el.dataset.chars) || s.el.textContent.length); s.before = total; total += s.chars; }
      list.total = total || 1;
      sectionCache.set(l, list);
    }
    return sectionCache.get(l);
  }


  /* ---------------------------------------------------------------- table of contents */
  let navIndex = null;
  function buildNavIndex() {
    const idx = new Map();
    for (const toc of $$('.toc')) {
      const bySection = new Map(), sectionLinks = new Map();
      for (const a of $$('a[href^="#"]', toc)) {
        const target = document.getElementById(decodeURIComponent(a.hash.slice(1)));
        const sec = target?.closest('.book-section');
        if (!sec) continue;
        if (target === sec || target === sec.firstElementChild) { if (!sectionLinks.has(sec)) sectionLinks.set(sec, a); continue; }
        if (!bySection.has(sec)) bySection.set(sec, new Map());
        bySection.get(sec).set(target, a); // a later (deeper) link to the same target wins
      }
      // Old section keys can remain as invisible continuity boundaries, without
      // promoting their paragraphs to contents headings or losing saved places.
      for (const sec of $$(`.language-view[data-lang="${toc.dataset.l}"] .book-section[data-contents-parent]`)) {
        const a = $$('a[href^="#"]', toc).find(a => a.hash.slice(1) === sec.dataset.contentsParent);
        if (a) sectionLinks.set(sec, a);
      }
      idx.set(toc.dataset.l, { bySection, sectionLinks });
    }
    return idx;
  }
  function setExpanded(li, open) {
    const btn = li.querySelector(':scope > .toc-row > .toc-toggle');
    const list = li.querySelector(':scope > ol');
    if (!btn || !list) return;
    btn.setAttribute('aria-expanded', String(open));
    list.hidden = !open;
  }
  $$('.toc-toggle').forEach(btn => btn.addEventListener('click', () => {
    const li = btn.closest('li');
    delete li.dataset.autoOpen;
    setExpanded(li, btn.getAttribute('aria-expanded') !== 'true');
  }));

  /* The arrows follow every contents link, including headings nested within a
     book-section. Never infer the next destination from top-level sections. */
  const prevSection = $('#section-prev'), nextSection = $('#section-next');
  const currentSection = $('#current-section');
  const stepCache = new Map();
  const stepWords = {
    en: ['Previous section', 'Next section', 'Go to start of'],
    ar: ['القسم السابق', 'القسم التالي', 'الانتقال إلى بداية'],
    tr: ['Önceki bölüm', 'Sonraki bölüm', 'Bölümün başına git'],
    es: ['Sección anterior', 'Sección siguiente', 'Ir al inicio de'],
    fr: ['Section précédente', 'Section suivante', 'Aller au début de'],
    zh: ['上一节', '下一节', '跳转到开头'],
  };
  function contentsSteps(l = lang) {
    if (!stepCache.has(l)) {
      const view = views.get(l);
      const toc = $$('.toc').find(t => t.dataset.l === l);
      stepCache.set(l, toc && view ? $$('a[href^="#"]', toc).map(a => ({
        a, id: decodeURIComponent(a.hash.slice(1)),
        title: a.dataset.title || a.textContent.trim(),
      })).filter(item => view.contains(document.getElementById(item.id))) : []);
    }
    return stepCache.get(l);
  }
  let activeLink = null;
  function updateSectionControls() {
    const steps = contentsSteps();
    const at = steps.findIndex(item => item.a === activeLink);
    const prev = at > 0 ? steps[at - 1] : null;
    const next = at < 0 ? steps[0] : (steps[at + 1] || null);
    const words = stepWords[lang] || stepWords.en;
    for (const [button, step, label] of [[prevSection, prev, words[0]], [nextSection, next, words[1]]]) {
      if (!button) continue;
      button.disabled = !step;
      const description = step ? `${label}: ${step.title}` : label;
      button.title = description;
      button.setAttribute('aria-label', description);
    }
    if (currentSection) {
      const step = at >= 0 ? steps[at] : null;
      currentSection.disabled = !step;
      const label = step ? `${words[2]}: ${step.title}` : words[2];
      currentSection.title = label;
      currentSection.setAttribute('aria-label', label);
    }
  }
  prevSection?.addEventListener('click', () => jumpByContents(-1));
  nextSection?.addEventListener('click', () => jumpByContents(1));
  updateSectionControls();
  currentSection?.addEventListener('click', () => {
    if (body.classList.contains('review-mode')) return;
    const step = contentsSteps().find(item => item.a === activeLink);
    if (step) goTo(step.id);
  });
  function jumpByContents(direction) {
    if (body.classList.contains('review-mode')) return;
    const steps = contentsSteps();
    const at = steps.findIndex(item => item.a === activeLink);
    const destination = direction < 0 ? steps[at - 1] : steps[at + 1];
    // On the cover, the forward arrow begins at the first contents entry.
    const step = destination || (direction > 0 && at < 0 ? steps[0] : null);
    if (step && goTo(step.id)) markActive(step.a);
  }
  function markActive(a) {
    if (a === activeLink) return;
    for (const x of $$('.toc a.active')) { x.classList.remove('active'); x.removeAttribute('aria-current'); }
    for (const x of $$('.toc li.has-active')) x.classList.remove('has-active');
    activeLink = a;
    updateSectionControls();
    if (!a) return;
    a.classList.add('active');
    a.setAttribute('aria-current', 'location');
    let li = a.closest('li')?.parentElement?.closest('li');
    if (li?.classList.contains('toc-group') && !lookup?.value) {
      for (const group of $$('.toc-group', a.closest('.toc'))) {
        if (group !== li && group.dataset.autoOpen) {
          setExpanded(group, false);
          delete group.dataset.autoOpen;
        }
      }
      if ($('ol', li).hidden) li.dataset.autoOpen = 'true';
    }
    while (li) { li.classList.add('has-active'); setExpanded(li, true); li = li.parentElement?.closest('li'); }
    if (lookup?.value) return;
    if (sidebar && (!mobile.matches || body.classList.contains('nav-open'))) {
      const r = a.getBoundingClientRect(), s = sidebar.getBoundingClientRect();
      if (r.top < s.top + 60 || r.bottom > s.bottom - 40) sidebar.scrollTop += r.top - s.top - s.height * .35;
    }
  }

  /* ---------------------------------------------------------------- scroll spy & progress */
  const current = $('.bar-title .current');
  const progressBar = $('#progress');
  let spyFrame = 0, lastSaved = 0;

  const marker = () => bar() + 36;
  // In a continuous translation the page wrappers have no layout box.
  // Use the first real line, including a line that starts mid-sentence.
  function firstLine(el) {
    return el?.matches('.print-page[lang="en"], .print-page[lang="en"] > .edition-page')
      ? el.querySelector('p,h2,h3') || el : el;
  }
  function pageRect(el) {
    const start = firstLine(el);
    if (start === el) return el.getBoundingClientRect();
    const top = start.getBoundingClientRect().top;
    const next = firstLine(el.nextElementSibling);
    return { top, height: (next || el.parentElement).getBoundingClientRect()[next ? 'top' : 'bottom'] - top };
  }
  function locate() {
    const secs = sections();
    const m = marker();
    if (!secs.length || firstLine(secs[0].el).getBoundingClientRect().top > m) return null;
    let lo = 0, hi = secs.length - 1;
    while (lo < hi) {
      const mid = (lo + hi + 1) >> 1;
      if (firstLine(secs[mid].el).getBoundingClientRect().top <= m) lo = mid; else hi = mid - 1;
    }
    const s = secs[lo];
    const r = pageRect(s.el);
    return { s, frac: Math.max(0, Math.min(1, (m - r.top) / Math.max(1, r.height))) };
  }
  function spy() {
    spyFrame = 0;
    if (body.classList.contains('review-mode')) return;
    const hit = locate();
    if (scanButton) scanButton.disabled = hit?.s.key === 'references';
    const secs = sections();
    if (!hit) {
      markActive(null);
      setCurrent('');
      if (progressBar) progressBar.style.transform = 'scaleX(0)';
      return;
    }
    navIndex ||= buildNavIndex();
    const nav = navIndex.get(lang) || navIndex.get('en');
    let link = nav?.sectionLinks.get(hit.s.el) || null, sub = null;
    const inner = nav?.bySection.get(hit.s.el);
    if (inner) {
      const m = marker();
      for (const [target, a] of inner) { if (target.getBoundingClientRect().top <= m) sub = a; else break; }
    }
    if (!link && !sub) for (let i = hit.s.index - 1; i >= 0 && !link; i--) link = nav?.sectionLinks.get(secs[i].el) || null;
    markActive(sub || link);
    const secTitle = (lookup && link?.textContent.trim()) || hit.s.title || link?.textContent.trim() || '';
    const subTitle = sub ? (sub.dataset.title || sub.textContent.trim()) : '';
    setCurrent(subTitle && subTitle !== secTitle ? `${secTitle} · ${subTitle}` : secTitle);
    const doc = document.documentElement;
    const atEnd = doc.scrollTop + innerHeight >= doc.scrollHeight - 4;
    const p = atEnd ? 1 : (hit.s.before + hit.frac * hit.s.chars) / secs.total;
    if (progressBar) progressBar.style.transform = `scaleX(${p.toFixed(4)})`;
    const now = Date.now();
    if (now - lastSaved > 1500) { lastSaved = now; saveProgress(hit, p); }
  }
  function setCurrent(text) {
    if (!current || current.textContent === text) return;
    current.textContent = text;
    current.title = text;
    current.dir = lang === 'ar' && text ? 'rtl' : 'ltr';
  }
  const scheduleSpy = () => { if (!spyFrame) spyFrame = requestAnimationFrame(spy); };
  addEventListener('scroll', scheduleSpy, { passive: true });
  addEventListener('resize', scheduleSpy);

  /* ---------------------------------------------------------------- reading position */
  function readingAnchor() {
    const hit = locate();
    if (!hit) return null;
    // The last element with an id whose top is above the marker (ids follow reading order).
    const m = marker();
    const els = hit.s.el.querySelectorAll('[id]:not(.edition-page)');
    let lo = 0, hi = els.length - 1, el = null;
    while (lo <= hi) {
      const mid = (lo + hi) >> 1;
      const top = els[mid].getBoundingClientRect().top;
      if (top <= m + 2 && els[mid].offsetParent !== null) { el = els[mid]; lo = mid + 1; } else hi = mid - 1;
    }
    const offset = el ? el.getBoundingClientRect().top - m : 0;
    return { key: hit.s.key, frac: hit.frac, id: el?.id || null, offset, lang };
  }
  /* Blocks far from the viewport render lazily, so their real heights only settle after they
     are on screen. Place an element, then keep correcting for a few frames until it holds still. */
  let settleId = 0;
  function settle(el, desiredTop) {
    el = firstLine(el);
    const id = ++settleId;
    let frames = 0, still = 0;
    el.scrollIntoView({ block: 'start' });
    const step = () => {
      if (id !== settleId) return;
      const delta = el.getBoundingClientRect().top - desiredTop();
      if (Math.abs(delta) > 1) { scrollTo({ top: scrollY + delta, behavior: 'auto' }); still = 0; } else still++;
      if (++frames < 30 && still < 3) requestAnimationFrame(step); else scheduleSpy();
    };
    requestAnimationFrame(step);
  }
  addEventListener('wheel', () => settleId++, { passive: true });
  addEventListener('touchstart', () => settleId++, { passive: true });
  addEventListener('keydown', e => { if (/^(Arrow|Page|Home|End| )/.test(e.key)) settleId++; });

  function restoreAnchor(a) {
    const target = a.id && document.getElementById(a.id);
    if (target && views.get(lang)?.contains(target)) {
      const details = target.closest('details');
      if (details) details.open = true;
      settle(target, () => marker() + (a.offset || 0));
      return;
    }
    const s = sections().find(x => x.key === a.key);
    if (!s) return;
    // Bring the chapter on screen so it renders, then place the reader at the same fraction of it.
    scrollTo({ top: scrollY + pageRect(s.el).top - bar(), behavior: 'auto' });
    requestAnimationFrame(() => requestAnimationFrame(() => {
      const r = pageRect(s.el);
      const y = r.top + a.frac * r.height;
      const probe = [...(firstLine(s.el) === s.el ? s.el : s.el.firstElementChild).children].find(c => c.getBoundingClientRect().bottom > y) || firstLine(s.el);
      const off = probe.getBoundingClientRect().top - y;
      settle(probe, () => marker() + off);
    }));
  }
  function saveProgress(hit, pct) {
    if (body.classList.contains('review-mode')) return;
    const anchor = readingAnchor();
    if (!anchor) return;
    const record = { ...anchor, title: hit.s.title, pct: Math.round(pct * 1000) / 10, t: Date.now() };
    store.set(KEYS.progress, JSON.stringify(record));
    const recent = (store.json(KEYS.recent) || []).filter(r => r && r.slug !== book.slug);
    recent.unshift({ slug: book.slug, path: book.path, title: book.shortTitle, section: hit.s.title, lang, pct: record.pct, t: record.t });
    store.set(KEYS.recent, JSON.stringify(recent.slice(0, 8)));
  }

  /* Cover: offer to continue where the reader left off. */
  function setupResume() {
    const btn = $('#resume-btn');
    const saved = store.json(KEYS.progress);
    if (!btn || !saved || !saved.key || (saved.pct || 0) < .2) return;
    btn.hidden = false;
    $('.where', btn).textContent = saved.title || '';
    btn.title = `${saved.title || ''} · ${Math.round(saved.pct)}%`;
    const resume = () => {
      if (saved.lang && saved.lang !== lang && book.languages.includes(saved.lang)) applyLang(saved.lang, false);
      restoreAnchor(saved);
    };
    btn.addEventListener('click', e => { e.preventDefault(); resume(); });
    if (location.hash === '#resume') {
      try { history.replaceState(null, '', location.pathname + location.search); } catch {}
      requestAnimationFrame(resume);
    }
  }

  /* ---------------------------------------------------------------- language switch */
  const langBtn = $('#lang-toggle');
  function applyLang(next, keepPlace) {
    if (!book.languages.includes(next)) return;
    const place = keepPlace ? readingAnchor() : null;
    const y = scrollY;
    lang = next;
    resetLookup();
    root.dataset.lang = next;
    root.lang = next;
    store.set(KEYS.lang, next);
    if (langBtn) {
      const other = book.languages.find(l => l !== next);
      const labels = { en: 'Read the English translation', ar: 'Read the Arabic original', es: 'Read the Spanish original', tr: 'Read the Turkish original', fr: 'Read the French original', zh: 'Read the Chinese original' };
      const label = labels[other] || 'Switch language';
      langBtn.setAttribute('aria-label', label);
      langBtn.title = label;
    }
    if (current) current.dataset.fallback = book.titles[next] || book.titles.en;
    document.title = book.documentTitles[next] || book.documentTitles.en;
    activeLink = null;
    navIndex = null;
    updateSectionControls();
    // Explicit pairs can follow the actual page or paragraph despite differences in length.
    if (place && book.review?.sourceMapping) {
      const section = sections().find(s => s.key === place.key)?.el;
      const unit = document.getElementById(place.id)?.closest('[data-source-key]');
      const pair = unit && section?.querySelector('[data-source-key="' + CSS.escape(unit.dataset.sourceKey) + '"]');
      const dest = section?.classList.contains('print-page') ? section : (pair || section);
      if (dest) {
        settle(dest, () => bar() + 16);
        const url = new URL(location.href);
        url.hash = dest.id;
        url.searchParams.delete('passage');
        url.searchParams.delete('lang');
        history.replaceState(null, '', url);
      }
    } else if (place) restoreAnchor({ key: place.key, frac: place.frac });
    else if (keepPlace) scrollTo({ top: y, behavior: 'auto' });
    scheduleSpy();
  }
  langBtn?.addEventListener('click', () => {
    closeSettings(false); closeNav();
    applyLang(book.languages.find(l => l !== lang) || 'en', true);
    showToast(({ ar: 'النص العربي الأصلي', es: 'Original en español', tr: 'Türkçe aslı', fr: 'Texte français original', zh: '中文原文', en: 'English translation' })[lang] || lang);
  });

  /* ---------------------------------------------------------------- sidebar */
  const menuBtn = $('#menu-toggle'), backdrop = $('.sidebar-backdrop');
  function sidebarOpen() { return mobile.matches ? body.classList.contains('nav-open') : !root.classList.contains('sidebar-collapsed'); }
  function syncSidebarA11y() {
    const open = sidebarOpen();
    menuBtn?.setAttribute('aria-expanded', String(open));
    menuBtn?.setAttribute('aria-label', open ? 'Hide contents' : 'Show contents');
    if (menuBtn) menuBtn.title = menuBtn.getAttribute('aria-label');
  }
  function openNav(byKeyboard) {
    if (mobile.matches) {
      body.classList.add('nav-open');
      requestAnimationFrame(() => {
        const a = sidebar.querySelector('.toc a.active');
        if (a) sidebar.scrollTop = a.offsetTop - sidebar.clientHeight * .3;
        // Move focus into the drawer only for keyboard users; on touch it just costs time.
        if (byKeyboard) (a || sidebar.querySelector('a'))?.focus({ preventScroll: true });
      });
    } else { root.classList.remove('sidebar-collapsed'); store.del(KEYS.sidebar); }
    syncSidebarA11y();
  }
  function closeNav(returnFocus) {
    if (mobile.matches && body.classList.contains('nav-open')) {
      body.classList.remove('nav-open');
      if (returnFocus) menuBtn?.focus();
    }
    syncSidebarA11y();
  }
  menuBtn?.addEventListener('click', e => {
    if (sidebarOpen()) {
      if (mobile.matches) closeNav(true);
      else { root.classList.add('sidebar-collapsed'); store.set(KEYS.sidebar, '1'); syncSidebarA11y(); }
    } else openNav(e.detail === 0);
  });
  backdrop?.addEventListener('click', () => closeNav(true));
  mobile.addEventListener('change', () => { body.classList.remove('nav-open'); syncSidebarA11y(); });
  syncSidebarA11y();

  /* In-page links: smooth for short hops, instant for long jumps; switch language if needed. */
  // The same field accepts a heading or a printed page. Keep all links in
  // document order so the previous and next buttons still follow the book.
  const lookup = $('#page-number');
  const scanButton = $('#scan-current');
  const foldHeading = text => text.toLowerCase().normalize('NFD').replace(/\p{M}/gu, '').replace(/ı/g, 'i').replace(/[’'ʿ]/g, '');
  function filterContents() {
    if (!lookup) return;
    const query = foldHeading(lookup.value.trim());
    const numeric = /^\d+$/.test(query);
    const form = lookup.form, max = Number(form.dataset.max);
    const tr = lang === 'tr';
    lookup.placeholder = (tr ? 'Bölüm veya sayfa' : 'Section or page') + ' (1–' + max + ')';
    lookup.setAttribute('aria-label', lookup.placeholder);
    const status = $('#toc-status');
    const valid = numeric && Number(query) > 0 && Number(query) <= max;
    $('button', form).hidden = !valid;
    const toc = $('.toc[data-l="' + lang + '"]');
    let matches = 0;
    for (const group of $$(':scope > ol > li', toc)) {
      const title = $('.toc-toggle span', group)?.textContent || '';
      const all = numeric || !query || foldHeading(title).includes(query);
      let count = 0;
      for (const link of $$('a', group)) {
        const hit = all || foldHeading(link.textContent + ' ' + link.dataset.title).includes(query);
        link.closest('li').hidden = !hit;
        if (hit) count++;
      }
      group.hidden = count === 0;
      matches += count;
      if (!group.classList.contains('toc-group')) continue;
      $('small', group).textContent = count;
      if (!numeric && query) {
        group.dataset.wasOpen ??= $('.toc-toggle', group).getAttribute('aria-expanded');
        setExpanded(group, count > 0);
      } else if (group.dataset.wasOpen != null) {
        setExpanded(group, group.dataset.wasOpen === 'true' || !!$('a.active', group));
        delete group.dataset.wasOpen;
      }
    }
    status.hidden = numeric ? valid : matches > 0;
    status.textContent = status.hidden ? '' : numeric ? (tr ? 'Sayfa ' : 'Enter a page from ') + '1–' + max : tr ? 'Bölüm bulunamadı.' : 'No matching sections.';
  }
  function resetLookup() {
    if (!lookup) return;
    lookup.value = '';
    filterContents();
  }
  lookup?.addEventListener('input', filterContents);
  lookup?.addEventListener('keydown', e => {
    if (e.key === 'Escape' && lookup.value) { e.stopPropagation(); e.preventDefault(); resetLookup(); }
  });
  lookup?.form.addEventListener('submit', e => {
    e.preventDefault();
    const text = lookup.value.trim();
    if (!text || !$('#toc-status').hidden) return;
    if (!/^\d+$/.test(text)) {
      $('.toc[data-l="' + lang + '"] li:not([hidden]) > .toc-row a')?.click();
      return;
    }
    const id = lang + '-page-' + Number(text);
    resetLookup();
    if (document.getElementById(id)?.classList.contains('blank-leaf')) {
      document.querySelector('#tr-page-' + Number(text) + ' .facsimile-zoom')?.click();
    } else if (goTo(id)) closeNav();
  });
  if (lookup) {
    for (const toc of $$('.toc')) toc.addEventListener('click', e => {
      if (lookup.value && e.target.closest('a')) resetLookup();
    });
    $('#review-enter')?.addEventListener('click', resetLookup, true);
  }
  function goTo(id, opts = {}) {
    const target = firstLine(document.getElementById(id));
    if (!target) return false;
    const view = target.closest('.language-view');
    if (view && view.dataset.lang !== lang && book.languages.includes(view.dataset.lang)) applyLang(view.dataset.lang, false);
    const details = target.closest('details');
    if (details) details.open = true;
    const top = () => scrollY + target.getBoundingClientRect().top - bar() - 16;
    const far = Math.abs(top() - scrollY) > innerHeight * 3;
    if (far || reducedMotion.matches || opts.instant) settle(target, () => bar() + 16);
    else scrollTo({ top: top(), behavior: 'smooth' });
    if (opts.focus !== false) {
      if (!target.hasAttribute('tabindex')) target.setAttribute('tabindex', '-1');
      target.focus({ preventScroll: true });
    }
    if (opts.history !== false) try { history.pushState(null, '', '#' + id); } catch {}
    return true;
  }
  document.addEventListener('click', e => {
    if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    const a = e.target.closest('a[href^="#"]');
    if (!a || a.closest('.note-pop')) return;
    const id = decodeURIComponent(a.hash.slice(1));
    if (!id) return;
    if (isNoteRef(a) && openNote(a)) { e.preventDefault(); return; }
    if (id === 'top') {
      e.preventDefault(); closeNav();
      scrollTo({ top: 0, behavior: reducedMotion.matches ? 'auto' : 'smooth' });
      try { history.pushState(null, '', location.pathname + location.search); } catch {}
      return;
    }
    if (goTo(id)) { e.preventDefault(); closeNote(); if (a.closest('.sidebar')) closeNav(); }
  });
  addEventListener('popstate', () => {
    const id = decodeURIComponent(location.hash.slice(1));
    if (id) goTo(id, { history: false, focus: false });
  });

  /* ---------------------------------------------------------------- note previews */
  let notePop = null, noteRef = null;
  function isNoteRef(a) {
    if (a.matches('.backref, .footnote-back, [role="doc-backlink"]')) return false;
    return !!a.closest('sup, .note-ref, .footnote-ref') || a.getAttribute('role') === 'doc-noteref';
  }
  function openNote(a) {
    const target = document.getElementById(decodeURIComponent(a.hash.slice(1)));
    if (!target) return false;
    if (noteRef === a && notePop) { closeNote(); return true; }
    closeNote();
    const holder = target.closest('li, .gloss-footnote, .footnote') || target;
    const clone = holder.cloneNode(true);
    clone.querySelectorAll('.backref, .footnote-back, [role="doc-backlink"], .note-number, .gloss-footnote-number').forEach(n => n.remove());
    clone.querySelectorAll('[id]').forEach(n => n.removeAttribute('id'));
    const noteLanguage = target.closest('.language-view')?.dataset.lang;
    const rtl = noteLanguage === 'ar';
    const n = a.textContent.trim();
    notePop = document.createElement('div');
    notePop.className = 'note-pop';
    notePop.setAttribute('role', 'dialog');
    notePop.setAttribute('aria-label', rtl ? `حاشية ${n}` : `Note ${n}`);
    notePop.dir = rtl ? 'rtl' : 'ltr';
    const jumpLabel = rtl ? 'انتقل إلى الحواشي' : noteLanguage === 'es' ? 'Ir a la nota' : noteLanguage === 'tr' ? 'Nota git' : noteLanguage === 'fr' ? 'Voir la note' : 'Go to note';
    notePop.innerHTML = `<div class="note-pop-head"><span>${rtl ? 'حاشية' : noteLanguage === 'es' ? 'Nota' : 'Note'} ${escapeHtml(n)}</span><a class="note-jump" href="#${escapeHtml(holder.id || target.id)}">${jumpLabel}</a></div><div class="note-pop-body">${clone.innerHTML}</div>`;
    body.append(notePop);
    noteRef = a;
    a.setAttribute('aria-expanded', 'true');
    positionNote();
    notePop.tabIndex = -1;
    notePop.focus({ preventScroll: true });
    return true;
  }
  function positionNote() {
    if (!notePop || !noteRef || matchMedia('(max-width: 640px)').matches) return;
    const r = noteRef.getBoundingClientRect(), w = notePop.offsetWidth, h = notePop.offsetHeight;
    const left = Math.min(innerWidth - w - 12, Math.max(12, r.left + r.width / 2 - w / 2));
    let top = r.bottom + 10;
    if (top + h > innerHeight - 12 && r.top - h - 10 > bar()) top = r.top - h - 10;
    notePop.style.left = left + scrollX + 'px';
    notePop.style.top = top + scrollY + 'px';
  }
  function closeNote() {
    if (!notePop) return null;
    notePop.remove(); notePop = null;
    const ref = noteRef; noteRef = null;
    ref?.removeAttribute('aria-expanded');
    return ref;
  }
  document.addEventListener('click', e => {
    if (!notePop) return;
    if (notePop.contains(e.target)) {
      const jump = e.target.closest('.note-jump');
      if (jump) { e.preventDefault(); const id = decodeURIComponent(jump.hash.slice(1)); closeNote(); goTo(id); }
      return;
    }
    if (!e.target.closest('sup, .note-ref, .footnote-ref')) closeNote();
  }, true);
  addEventListener('resize', positionNote);

  /* ---------------------------------------------------------------- facsimile lightbox */
  document.addEventListener('click', e => {
    const b = e.target.closest('.facsimile-zoom, #scan-current');
    if (!b) return;
    e.preventDefault();
    let source = b;
    if (b.id === 'scan-current') {
      const key = locate()?.s.key || 'opening';
      source = document.getElementById('tr-' + key)?.querySelector('.facsimile-zoom');
      if (!source) return;
    }
    const scans = source.closest('.print-page') ? $$('.language-view[data-lang="tr"] .print-page .facsimile-zoom') : [];
    let index = scans.indexOf(source);
    const box = document.createElement('dialog');
    box.className = 'lightbox';
    box.innerHTML = '<figure><button class="icon-btn" type="button" aria-label="Close"><svg class="i" aria-hidden="true"><use href="#i-close"/></svg></button><img alt=""><figcaption><span aria-live="polite"></span></figcaption></figure>';
    const image = $('img', box), caption = $('figcaption', box);
    const step = (delta, label, symbol) => {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.setAttribute('aria-label', label);
      btn.textContent = symbol;
      btn.onclick = () => show(index + delta);
      return btn;
    };
    const prev = step(-1, lang === 'tr' ? 'Önceki sayfa' : 'Previous scan', '←');
    const next = step(1, lang === 'tr' ? 'Sonraki sayfa' : 'Next scan', '→');
    if (index >= 0) { caption.prepend(prev); caption.append(next); }
    function show(i) {
      if (index >= 0 && !scans[i]) return;
      index = i;
      const button = scans[i] || source;
      const label = button.dataset.facsimileCaption || 'Facsimile';
      box.setAttribute('aria-label', label);
      image.src = button.dataset.facsimileSrc || $('img', button).src;
      image.alt = label;
      $('span', caption).textContent = label;
      prev.disabled = i <= 0;
      next.disabled = i >= scans.length - 1;
    }
    show(index);
    box.addEventListener('close', () => {
      box.remove();
      body.style.overflow = '';
      if (b.offsetParent) b.focus({ preventScroll: true });
      else lookup?.focus({ preventScroll: true });
    });
    box.addEventListener('keydown', ev => {
      ev.stopPropagation();
      if (ev.key === 'ArrowRight') next.click();
      if (ev.key === 'ArrowLeft') prev.click();
    });
    box.addEventListener('click', ev => { if (ev.target === box || ev.target.closest('.icon-btn')) box.close(); });
    body.append(box);
    body.style.overflow = 'hidden';
    box.showModal();
  });
  /* ---------------------------------------------------------------- keyboard */
  document.addEventListener('keydown', e => {
    if (e.key !== 'Escape') return;
    if (notePop) { closeNote()?.focus(); return; }
    if (settings && !settings.hidden) { closeSettings(true); return; }
    if (body.classList.contains('nav-open')) closeNav(true);
  });

  /* ---------------------------------------------------------------- toast */
  let toastTimer = 0;
  function showToast(text) {
    let t = $('.toast');
    if (!t) { t = document.createElement('div'); t.className = 'toast'; t.setAttribute('role', 'status'); body.append(t); }
    t.textContent = text;
    t.dir = /[\u0600-\u06ff]/.test(text) ? 'rtl' : 'ltr';
    requestAnimationFrame(() => t.classList.add('show'));
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => t.classList.remove('show'), 1600);
  }

  /* ---------------------------------------------------------------- reviewer (loaded on demand) */
  const readerApi = {
    get lang() { return lang; },
    setLang: l => applyLang(l, false),
    setCurrent,
    closeNav,
    toast: showToast,
    saveAnchor: () => readingAnchor(),
    restore: a => restoreAnchor(a),
    afterExit() { navIndex = null; activeLink = null; scheduleSpy(); },
  };
  async function enterReview(opts) {
    const btn = $('#review-enter');
    btn?.setAttribute('aria-busy', 'true');
    try {
      const R = window.LibraryReviewer;
      if (!R) throw new Error('Reviewer Mode could not load. Please reload the page.');
      await R.enter(Object.assign({ book, api: readerApi }, opts || {}));
    } catch (err) { showToast(err.message || 'Reviewer Mode could not load.'); }
    finally { btn?.removeAttribute('aria-busy'); }
  }
  $('#review-enter')?.addEventListener('click', () => enterReview());

  /* ---------------------------------------------------------------- arriving from search */
  // Same normalisation as the search index (tools/search_index.py), so highlights match results.
  const AR_PREFIXES = ['وبال', 'وكال', 'وفال', 'ولل', 'فبال', 'فال', 'وال', 'بال', 'كال', 'لل', 'ال', 'و', 'ف', 'ب', 'ل', 'ك'];
  const stem = w => { if (/[\u0600-\u06ff]/.test(w)) for (const p of AR_PREFIXES) if (w.startsWith(p) && w.length - p.length >= 3) return w.slice(p.length); return w; };
  const fold = s => stem(s.normalize('NFKD').replace(/\p{M}/gu, '').replace(/\u0640/g, '').replace(/[أإآٱ]/g, 'ا')
    .replace(/ى/g, 'ي').replace(/ة/g, 'ه').replace(/ؤ/g, 'و').replace(/ئ/g, 'ي').toLowerCase().replace(/ı/g, 'i'));
  function highlightTerms(el, query) {
    const terms = [...new Set((query || '').match(/[\p{L}\p{N}\p{M}]{2,}/gu) || [])].map(fold).filter(t => t.length >= 2);
    if (!terms.length) return;
    const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    const nodes = [];
    while (walker.nextNode()) nodes.push(walker.currentNode);
    for (const node of nodes) {
      const text = node.data;
      const hits = [...text.matchAll(/[\p{L}\p{N}\p{M}\u0640]+/gu)].filter(m => {
        const w = fold(m[0]);
        return terms.some(t => w === t || (t.length >= 4 && w.startsWith(t)));
      });
      if (!hits.length) continue;
      const frag = document.createDocumentFragment();
      let pos = 0;
      for (const m of hits) {
        frag.append(text.slice(pos, m.index));
        const mark = document.createElement('mark');
        mark.className = 'search-hit';
        mark.textContent = m[0];
        frag.append(mark);
        pos = m.index + m[0].length;
      }
      frag.append(text.slice(pos));
      node.replaceWith(frag);
    }
  }
  function fromSearch() {
    const params = new URLSearchParams(location.search);
    const passage = params.get('passage'), l = params.get('lang'), q = params.get('q');
    if (!passage) return false;
    const back = $('#search-return');
    if (back) {
      const url = new URL(book.root + 'search/', location.href);
      if (q) url.searchParams.set('q', q);
      back.href = url.href;
      back.hidden = false;
    }
    if (l && !book.languages.includes(l)) { enterReview({ revealSource: passage }); return true; }
    if (l && l !== lang) applyLang(l, false);
    const target = document.getElementById(passage);
    if (!target) return false;
    requestAnimationFrame(() => {
      goTo(passage, { instant: true, history: false });
      target.classList.add('search-destination');
      if (q) highlightTerms(target, q);
      // Some originals contain very long paragraphs. Put the first match on screen
      // while keeping the stable passage anchor used by search and reviews.
      const hit = target.querySelector('mark.search-hit');
      if (hit && target.getBoundingClientRect().height > innerHeight) settle(hit, () => bar() + 48);
    });
    return true;
  }

  /* ---------------------------------------------------------------- start */
  applyLang(lang, false);
  setupResume();
  const params = new URLSearchParams(location.search);
  if (params.get('review') === '1') enterReview();
  else if (!fromSearch()) {
    const id = decodeURIComponent(location.hash.slice(1));
    if (id && id !== 'top' && id !== 'resume' && document.getElementById(id)) requestAnimationFrame(() => goTo(id, { instant: true, history: false, focus: false }));
  }
  scheduleSpy();
})();
