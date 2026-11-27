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

  function setup() {
    var pswp = document.querySelector('.pswp');
    if (!pswp || pswp.dataset.lzReady) return !!pswp;
    pswp.dataset.lzReady = '1';
    pswp.classList.add('pswp--lz');
    // If PhotoSwipe already measured the full-width viewport, make it re-measure with the card in place.
    setTimeout(function () { window.dispatchEvent(new Event('resize')); }, 0);
    var caption = pswp.querySelector('.pswp__caption:not(.pswp__caption--fake)');
    if (caption) {
      // Clicks, drags and scrolls inside the card must not close or swipe the lightbox.
      ['pointerdown', 'mousedown', 'touchstart', 'click', 'wheel'].forEach(function (type) {
        caption.addEventListener(type, function (e) { e.stopPropagation(); }, { passive: true });
      });
      // Start every new slide's card at the top.
      var center = caption.querySelector('.pswp__caption__center');
      if (center && window.MutationObserver) {
        new MutationObserver(function () { caption.scrollTop = 0; }).observe(center, { childList: true });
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
      // Collapse the card again whenever the lightbox is closed.
      if (window.MutationObserver) {
        new MutationObserver(function () {
          if (!pswp.classList.contains('pswp--open') && pswp.classList.contains('lz-caption-open')) {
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
