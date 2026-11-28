/* Lightbox side card: turns PhotoSwipe's caption into a scrollable info card. */
(function () {
  function syncChip() {
    var pswp = document.querySelector('.pswp');
    var chip = pswp && pswp.querySelector('.lz-caption-chip');
    if (!chip) return;
    var open = pswp.classList.contains('lz-caption-open');
    chip.setAttribute('aria-expanded', open ? 'true' : 'false');
    chip.querySelector('.lz-caption-chip-icon').textContent = open ? '\u00D7' : 'i';
    chip.querySelector('.lz-caption-chip-label').textContent = open ? 'Close' : 'Info';
  }

  // Portrait artwork gets the floating side card, landscape gets the bottom card.
  // The counter shows 1-based "N / M"; data-photoswipe-index is 0-based.
  function classifyOrientation(pswp) {
    var counter = pswp.querySelector('.pswp__counter');
    var idx = counter ? parseInt(counter.textContent, 10) : NaN;
    if (isNaN(idx) || idx < 1) {
      pswp.classList.remove('lz-orient-portrait', 'lz-orient-landscape');
      return;
    }
    var img = document.querySelector('[data-photoswipe-image][data-photoswipe-index="' + (idx - 1) + '"] img');
    if (!img || !img.naturalWidth) {
      pswp.classList.remove('lz-orient-portrait', 'lz-orient-landscape');
      return;
    }
    var portrait = img.naturalHeight > img.naturalWidth;
    pswp.classList.toggle('lz-orient-portrait', portrait);
    pswp.classList.toggle('lz-orient-landscape', !portrait);
  }

  // While the lightbox is open, the mouse wheel switches images instead of
  // scrolling (or closing) anything in the page behind it. Scrolling inside
  // the info card still works, and a zoomed-in image still pans.
  function makeWheelHandler() {
    var lastSwitch = 0;
    return function (e) {
      var pswp = document.querySelector('.pswp.pswp--open');
      if (!pswp) return;
      if (e.target && e.target.closest && e.target.closest('.pswp__caption')) return;
      if (pswp.classList.contains('pswp--zoomed-in')) return;
      if (e.cancelable) e.preventDefault();
      e.stopImmediatePropagation();
      var scale = e.deltaMode === 1 ? 18 : 1;
      var d = Math.abs(e.deltaY) > Math.abs(e.deltaX) ? e.deltaY : e.deltaX;
      d *= scale;
      var now = Date.now();
      if (now - lastSwitch < 500 || Math.abs(d) < 20) return;
      lastSwitch = now;
      var btn = pswp.querySelector(d > 0 ? '.pswp__button--arrow--right' : '.pswp__button--arrow--left');
      if (btn) btn.click();
    };
  }

  function setup() {
    var pswp = document.querySelector('.pswp');
    if (!pswp || pswp.dataset.lzReady) return !!pswp;
    pswp.dataset.lzReady = '1';
    pswp.classList.add('pswp--lz');
    setTimeout(function () { window.dispatchEvent(new Event('resize')); }, 0);
    var caption = pswp.querySelector('.pswp__caption:not(.pswp__caption--fake)');
    if (caption) {
      // Clicks, drags and scrolls inside the card must not close or swipe the lightbox.
      ['pointerdown', 'mousedown', 'touchstart', 'click', 'wheel'].forEach(function (type) {
        caption.addEventListener(type, function (e) { e.stopPropagation(); }, { passive: true });
      });
      // Start every new slide's card at the top, and place the card where it
      // hurts the artwork least: side card for portrait art, bottom for landscape.
      var center = caption.querySelector('.pswp__caption__center');
      if (center && window.MutationObserver) {
        new MutationObserver(function () {
          caption.scrollTop = 0;
          classifyOrientation(pswp);
        }).observe(center, { childList: true });
      }
      // Chip pinned to the bottom-right corner: expands/collapses the details card on mobile.
      var chip = document.createElement('button');
      chip.type = 'button';
      chip.className = 'lz-caption-chip';
      chip.setAttribute('aria-expanded', 'false');
      chip.innerHTML = '<span class="lz-caption-chip-icon">i</span><span class="lz-caption-chip-label">Info</span>';
      ['pointerdown', 'mousedown', 'touchstart', 'click'].forEach(function (type) {
        chip.addEventListener(type, function (e) { e.stopPropagation(); });
      });
      chip.addEventListener('click', function () {
        pswp.classList.toggle('lz-caption-open');
        syncChip();
      });
      pswp.appendChild(chip);
      // While open, lock the page behind the lightbox and enable wheel
      // navigation (attached only while open so normal scrolling on the page
      // keeps the browser's fast path); collapse the card on close.
      if (window.MutationObserver) {
        var wheelHandler = null;
        new MutationObserver(function () {
          var open = pswp.classList.contains('pswp--open');
          document.documentElement.classList.toggle('lz-lightbox-open', open);
          if (open && !wheelHandler) {
            wheelHandler = makeWheelHandler();
            window.addEventListener('wheel', wheelHandler, { capture: true, passive: false });
          } else if (!open && wheelHandler) {
            window.removeEventListener('wheel', wheelHandler, { capture: true });
            wheelHandler = null;
          }
          if (!open && pswp.classList.contains('lz-caption-open')) {
            pswp.classList.remove('lz-caption-open');
            syncChip();
          }
        }).observe(pswp, { attributes: true, attributeFilter: ['class'] });
      }
    }
    return true;
  }
  if (!setup()) {
    // PhotoSwipe adds its template on first open: watch for it.
    var obs = new MutationObserver(function () { if (setup()) obs.disconnect(); });
    obs.observe(document.body, { childList: true, subtree: true });
  }
})();
