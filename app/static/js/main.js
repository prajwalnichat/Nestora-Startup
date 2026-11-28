document.addEventListener('DOMContentLoaded', () => {
  // Mobile nav toggle
  const mobBtn = document.getElementById('mobileMenuBtn');
  const navLinks = document.getElementById('mainNavLinks');
  if (mobBtn && navLinks) {
    mobBtn.addEventListener('click', () => {
      navLinks.classList.toggle('open');
    });
  }

  // Favorite heart toggle
  document.querySelectorAll('[data-fav-toggle]').forEach((btn) => {
    btn.addEventListener('click', async (e) => {
      e.preventDefault();
      e.stopPropagation();
      const propId = btn.getAttribute('data-fav-toggle');
      try {
        const res = await fetch(`/api/favorites/${propId}/toggle`, { method: 'POST' });
        if (res.status === 401) {
          window.location.href = `/login?next=${encodeURIComponent(window.location.pathname)}`;
          return;
        }
        const data = await res.json();
        if (data.ok) {
          btn.classList.toggle('active', data.favorited);
          btn.setAttribute('aria-pressed', String(data.favorited));
          btn.innerHTML = data.favorited ? '♥' : '♡';
        }
      } catch (err) {
        console.error('Favorite toggle error', err);
      }
    });
  });

  // Before/After comparison slider
  document.querySelectorAll('[data-ba-slider]').forEach((wrap) => {
    const range = wrap.querySelector('.ba-range');
    const afterWrap = wrap.querySelector('.ba-after-wrap');
    const afterImg = afterWrap ? afterWrap.querySelector('img') : null;
    if (!range || !afterWrap) return;

    const syncWidth = () => {
      if (afterImg) afterImg.style.width = `${wrap.offsetWidth}px`;
    };
    syncWidth();
    window.addEventListener('resize', syncWidth);

    range.addEventListener('input', () => {
      afterWrap.style.width = `${range.value}%`;
    });
  });

  // Dashboard sidebar tabs
  const dashBtns = document.querySelectorAll('[data-dash-tab]');
  const dashPanels = document.querySelectorAll('[data-dash-panel]');
  if (dashBtns.length) {
    const activateTab = (tabName) => {
      dashBtns.forEach((b) => b.classList.toggle('active', b.getAttribute('data-dash-tab') === tabName));
      dashPanels.forEach((p) => p.classList.toggle('active', p.getAttribute('data-dash-panel') === tabName));
    };
    dashBtns.forEach((btn) => {
      btn.addEventListener('click', () => {
        const target = btn.getAttribute('data-dash-tab');
        activateTab(target);
        history.replaceState(null, '', `#${target}`);
      });
    });
    const hash = window.location.hash.replace('#', '');
    if (hash && document.querySelector(`[data-dash-tab="${hash}"]`)) {
      activateTab(hash);
    }
  }

  // Interior Design Budget Estimator
  const estForm = document.getElementById('interiorEstimator');
  if (estForm) {
    const outEl = document.getElementById('estimatorOutput');
    const hiddenBudget = document.getElementById('estimatedBudgetInput');
    const calcBudget = () => {
      const bhkFactor = parseFloat(document.getElementById('estBhk').value || '1');
      const tierRate = parseFloat(document.getElementById('estTier').value || '220000');
      let scopeMultiplier = 0;
      document.querySelectorAll('.est-scope:checked').forEach((cb) => {
        scopeMultiplier += parseFloat(cb.value || '0.2');
      });
      if (scopeMultiplier === 0) scopeMultiplier = 0.25;
      const total = Math.round(tierRate * bhkFactor * scopeMultiplier);
      const low = Math.round(total * 0.9);
      const high = Math.round(total * 1.12);
      const formatted = `₹${low.toLocaleString('en-IN')} – ₹${high.toLocaleString('en-IN')}`;
      if (outEl) outEl.textContent = formatted;
      if (hiddenBudget) hiddenBudget.value = formatted;
    };
    estForm.addEventListener('change', calcBudget);
    calcBudget();
  }

  // 2D / 3D Design Visualization Toggle
  document.querySelectorAll('[data-viz-btn]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const mode = btn.getAttribute('data-viz-btn');
      document.querySelectorAll('[data-viz-btn]').forEach((b) => b.classList.toggle('active', b === btn));
      document.querySelectorAll('[data-viz-pane]').forEach((p) => {
        p.style.display = p.getAttribute('data-viz-pane') === mode ? 'block' : 'none';
      });
    });
  });
});
