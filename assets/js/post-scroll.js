(() => {
  const up = document.querySelector('.post-scroll-up');
  const down = document.querySelector('.post-scroll-down');
  const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');
  const root = document.documentElement;
  let hasScrolled = false;

  function update() {
    if (window.scrollY > 1) hasScrolled = true;
    up.hidden = window.scrollY <= 1;
    down.hidden = !hasScrolled || window.scrollY + root.clientHeight >= root.scrollHeight - 1;
  }

  function jump(top) {
    window.scrollTo({ top, behavior: reducedMotion.matches ? 'instant' : 'smooth' });
  }

  up.addEventListener('click', () => jump(0));
  down.addEventListener('click', () => jump(root.scrollHeight));
  window.addEventListener('scroll', update, { passive: true });
  window.addEventListener('resize', update);
  window.addEventListener('pageshow', update);
  new ResizeObserver(update).observe(document.body);
  update();
})();
