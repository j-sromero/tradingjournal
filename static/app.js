// --- Star Rating (Trade Form / Trade Journal) ---
document.addEventListener('DOMContentLoaded', function () {
  document.querySelectorAll('.trade-form, .journal-form').forEach(form => {
    const stars = form.querySelectorAll('input[name="trade_rating"], input[name="rating"]');
    if (!stars.length) return;
    const updateStars = () => {
      let val = 0;
      stars.forEach((radio, i) => {
        if (radio.checked) val = Number(radio.value) || (i + 1);
      });
      stars.forEach((radio, i) => {
        const star = radio.nextElementSibling;
        if (star) star.style.color = (i < val) ? '#fbbf24' : 'var(--muted)';
      });
    };
    stars.forEach(radio => {
      radio.addEventListener('change', updateStars);
      const star = radio.nextElementSibling;
      if (star) {
        star.addEventListener('click', () => {
          radio.checked = true;
          radio.dispatchEvent(new Event('change', { bubbles: true }));
        });
      }
    });
    updateStars();
  });
});

// --- Generic Modal Helpers ---
function setupModal(modalId, openBtnId, closeBtnId) {
  const modalEl = document.getElementById(modalId);
  if (!modalEl) return null;
  const openModal = (e) => {
    if (e) e.preventDefault();
    modalEl.classList.remove('hidden');
  };
  const closeModal = () => modalEl.classList.add('hidden');

  if (openBtnId) {
    document.getElementById(openBtnId)?.addEventListener('click', openModal);
  }
  if (closeBtnId) {
    document.getElementById(closeBtnId)?.addEventListener('click', closeModal);
  }
  modalEl.addEventListener('click', (e) => {
    if (e.target === modalEl) closeModal();
  });
  return { open: openModal, close: closeModal, el: modalEl };
}

const quickAddModal = setupModal('modal', 'quick-add', 'modal-close');
const addTradeModal = setupModal('add-trade-modal', 'open-add-trade', 'add-trade-close');
const shortcutsModal = setupModal('shortcuts-help', 'shortcut-hint-btn', 'sh-close');

// --- Theme Toggle (dedicated endpoint — preserves all other user settings) ---
document.getElementById('toggle-theme')?.addEventListener('click', async (e) => {
  e.preventDefault();
  const html = document.documentElement;
  const newTheme = html.dataset.theme === 'dark' ? 'light' : 'dark';
  html.dataset.theme = newTheme;
  localStorage.setItem('theme', newTheme);
  try {
    await fetch('/api/theme', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ theme: newTheme }),
    });
  } catch (_) {
    // Non-fatal; localStorage still reflects selection
  }
  location.reload();
});

// --- Keyboard Shortcuts ---
let pendingG = false;
let pendingGTimer = null;

function isTypingTarget(target) {
  if (!target) return false;
  const tag = (target.tagName || '').toUpperCase();
  return tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || target.isContentEditable;
}

document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') {
    quickAddModal?.close();
    addTradeModal?.close();
    shortcutsModal?.close();
    pendingG = false;
    return;
  }

  if (e.ctrlKey || e.metaKey || e.altKey || isTypingTarget(e.target)) {
    return;
  }

  if (e.key === '?') {
    e.preventDefault();
    if (shortcutsModal?.el.classList.contains('hidden')) {
      shortcutsModal.open();
    } else {
      shortcutsModal?.close();
    }
    return;
  }

  if (e.key === '/') {
    const searchEl =
      document.getElementById('search-input') ||
      document.getElementById('group-search') ||
      document.getElementById('ticker-lookup-input');
    if (searchEl) {
      e.preventDefault();
      searchEl.focus();
      searchEl.select?.();
    }
    return;
  }

  if (e.key === 'n' && addTradeModal) {
    e.preventDefault();
    addTradeModal.open();
    return;
  }

  if (pendingG) {
    pendingG = false;
    clearTimeout(pendingGTimer);
    const routes = {
      d: '/',
      m: '/market-groups',
      t: '/v3/trades',
      a: '/analytics',
      c: '/calendar',
      i: '/v3/import',
      s: '/settings',
    };
    const dest = routes[e.key.toLowerCase()];
    if (dest) {
      e.preventDefault();
      window.location.href = dest;
    }
    return;
  }

  if (e.key.toLowerCase() === 'g') {
    pendingG = true;
    clearTimeout(pendingGTimer);
    pendingGTimer = setTimeout(() => { pendingG = false; }, 1200);
  }
});

