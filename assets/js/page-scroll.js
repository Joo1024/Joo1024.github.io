(() => {
  const up = document.querySelector('.page-scroll-up');
  const down = document.querySelector('.page-scroll-down');
  const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');
  const root = document.documentElement;

  function update() {
    up.hidden = window.scrollY <= 1;
    down.hidden = window.scrollY + root.clientHeight >= root.scrollHeight - 1;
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
