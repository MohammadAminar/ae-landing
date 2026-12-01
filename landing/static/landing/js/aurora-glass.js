/**
 * عصر ارتباط | مبیت (mobit.ir) — Landing Page Interactive Logic
 * Countdown Timer, Sticky Header, Mobile Drawer & Inline Consultation Form
 */

document.addEventListener('DOMContentLoaded', () => {
  // 1. Real end_at countdown timer for Special Offer (never auto-resets)
  const countdownEl = document.getElementById('countdownTimer');
  if (countdownEl) {
    const endAtStr = countdownEl.getAttribute('data-end-at');
    if (endAtStr) {
      const targetTime = new Date(endAtStr).getTime();
      const persianDigits = (num) => {
        const str = String(num).padStart(2, '0');
        const map = { '0': '۰', '1': '۱', '2': '۲', '3': '۳', '4': '۴', '5': '۵', '6': '۶', '7': '۷', '8': '۸', '9': '۹' };
        return str.replace(/[0-9]/g, (d) => map[d] || d);
      };

      const daysEl = document.getElementById('timerDays');
      const hoursEl = document.getElementById('timerHours');
      const minutesEl = document.getElementById('timerMinutes');
      const secondsEl = document.getElementById('timerSeconds');

      const updateCountdown = () => {
        const now = Date.now();
        const diff = targetTime - now;

        if (diff <= 0) {
          if (daysEl) daysEl.textContent = '۰۰';
          if (hoursEl) hoursEl.textContent = '۰۰';
          if (minutesEl) minutesEl.textContent = '۰۰';
          if (secondsEl) secondsEl.textContent = '۰۰';
          return;
        }

        const days = Math.floor(diff / (1000 * 60 * 60 * 24));
        const hours = Math.floor((diff % (1000 * 60 * 60 * 24)) / (1000 * 60 * 60));
        const minutes = Math.floor((diff % (1000 * 60 * 60)) / (1000 * 60));
        const seconds = Math.floor((diff % (1000 * 60)) / 1000);

        if (daysEl) daysEl.textContent = persianDigits(days);
        if (hoursEl) hoursEl.textContent = persianDigits(hours);
        if (minutesEl) minutesEl.textContent = persianDigits(minutes);
        if (secondsEl) secondsEl.textContent = persianDigits(seconds);
      };

      updateCountdown();
      const interval = setInterval(() => {
        updateCountdown();
        if (targetTime - Date.now() <= 0) {
          clearInterval(interval);
        }
      }, 1000);
    }
  }

  // 2. Staff Setup Notice Dismissal
  const dismissBtn = document.getElementById('dismissStaffNoticeBtn');
  if (dismissBtn) {
    dismissBtn.addEventListener('click', () => {
      const notice = document.getElementById('staffSetupNotice');
      if (notice) notice.remove();
    });
  }

  // 3. Sticky Header Scroll State via IntersectionObserver Sentinel
  const sentinel = document.getElementById('header-sentinel');
  const header = document.getElementById('site-header');
  if (sentinel && header) {
    const observer = new IntersectionObserver(([entry]) => {
      header.classList.toggle('header-scrolled', !entry.isIntersecting);
    }, { rootMargin: '0px', threshold: 0 });
    observer.observe(sentinel);
  }

  // 4. Mobile Sticky Bar Visibility via IntersectionObserver
  const heroCTA = document.getElementById('hero-buttons') || document.querySelector('section[aria-label="بخش معرفی"]');
  const mobileBar = document.getElementById('mobileStickyBar');
  if (mobileBar && heroCTA) {
    const observer = new IntersectionObserver(([entry]) => {
      if (entry.isIntersecting) {
        mobileBar.classList.add('mobile-bar-hidden');
        mobileBar.classList.remove('mobile-bar-visible');
      } else {
        mobileBar.classList.remove('mobile-bar-hidden');
        mobileBar.classList.add('mobile-bar-visible');
      }
    }, { rootMargin: '0px', threshold: 0 });
    observer.observe(heroCTA);
  }

  // 5. Mobile Menu Drawer Toggle
  const mobileMenuToggle = document.getElementById('mobileMenuToggle');
  const mobileMenuDrawer = document.getElementById('mobileMenuDrawer');
  const mobileMenuClose = document.getElementById('mobileMenuClose');
  const mobileMenuBackdrop = document.getElementById('mobileMenuBackdrop');

  const openMobileMenu = () => {
    if (mobileMenuDrawer) {
      mobileMenuDrawer.classList.remove('translate-x-full');
      mobileMenuDrawer.classList.add('translate-x-0');
      document.body.classList.add('overflow-hidden');
      if (mobileMenuBackdrop) mobileMenuBackdrop.classList.remove('hidden');
    }
  };

  const closeMobileMenu = () => {
    if (mobileMenuDrawer) {
      mobileMenuDrawer.classList.add('translate-x-full');
      mobileMenuDrawer.classList.remove('translate-x-0');
      document.body.classList.remove('overflow-hidden');
      if (mobileMenuBackdrop) mobileMenuBackdrop.classList.add('hidden');
    }
  };

  if (mobileMenuToggle) mobileMenuToggle.addEventListener('click', openMobileMenu);
  if (mobileMenuClose) mobileMenuClose.addEventListener('click', closeMobileMenu);
  if (mobileMenuBackdrop) mobileMenuBackdrop.addEventListener('click', closeMobileMenu);

  document.querySelectorAll('#mobileMenuDrawer a').forEach((link) => {
    link.addEventListener('click', closeMobileMenu);
  });

  // 6. Inline Consultation Form Ajax Submission & Prefill Support
  const consultationSection = document.getElementById('consultation');
  const consultationForm = document.getElementById('consultationForm');
  const consultationMsg = document.getElementById('consultationFormMessage');

  document.querySelectorAll('.scroll-to-consultation').forEach((btn) => {
    btn.addEventListener('click', (e) => {
      const prodName = btn.getAttribute('data-product-name') || '';
      if (consultationForm && prodName) {
        const prodInput = consultationForm.querySelector('[name="product_interest"]');
        if (prodInput) prodInput.value = prodName;
      }
      if (consultationSection) {
        e.preventDefault();
        closeMobileMenu();
        consultationSection.scrollIntoView({ behavior: 'smooth', block: 'start' });
        const nameInput = consultationForm ? consultationForm.querySelector('[name="full_name"]') : null;
        if (nameInput) {
          setTimeout(() => nameInput.focus(), 350);
        }
      }
    });
  });

  if (consultationForm) {
    consultationForm.addEventListener('submit', (e) => {
      e.preventDefault();
      const submitBtn = consultationForm.querySelector('button[type="submit"]');
      if (submitBtn) submitBtn.disabled = true;

      const formData = new FormData(consultationForm);
      fetch('/consultation/request/', {
        method: 'POST',
        headers: {
          'X-Requested-With': 'XMLHttpRequest',
        },
        body: formData,
      })
        .then(res => res.json().then(data => ({ ok: res.ok, data })))
        .then(({ ok, data }) => {
          if (submitBtn) submitBtn.disabled = false;
          if (consultationMsg) {
            consultationMsg.classList.remove('hidden', 'text-emerald-600', 'text-rose-600', 'bg-emerald-500/10', 'bg-rose-500/10', 'border-emerald-500/30', 'border-rose-500/30');
            if (ok && data.status === 'success') {
              consultationMsg.classList.add('text-emerald-600', 'bg-emerald-500/10', 'border-emerald-500/30');
              consultationMsg.textContent = data.message || 'درخواست مشاوره شما با موفقیت ثبت شد.';
              consultationForm.reset();
            } else {
              consultationMsg.classList.add('text-rose-600', 'bg-rose-500/10', 'border-rose-500/30');
              consultationMsg.textContent = data.message || 'خطا در ثبت درخواست. لطفاً ورودی‌ها را بررسی فرمایید.';
            }
          }
        })
        .catch(() => {
          if (submitBtn) submitBtn.disabled = false;
          if (consultationMsg) {
            consultationMsg.classList.remove('hidden', 'text-emerald-600', 'bg-emerald-500/10', 'border-emerald-500/30');
            consultationMsg.classList.add('text-rose-600', 'bg-rose-500/10', 'border-rose-500/30');
            consultationMsg.textContent = 'خطای ارتباط با سرور. لطفاً اتصال اینترنت خود را بررسی کنید.';
          }
        });
    });
  }

  // Escape key closes mobile menu drawer
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
      closeMobileMenu();
    }
  });

  // Shoply Hero Dock Search -> opens mobit.ir/search?q=...
  const shoplySearchInput = document.getElementById('shoplySearchInput');
  const shoplySearchBtn = document.getElementById('shoplySearchBtn');
  if (shoplySearchInput && shoplySearchBtn) {
    const runMobitSearch = () => {
      const q = (shoplySearchInput.value || '').trim();
      const base = (shoplySearchInput.dataset.searchBase || 'https://www.mobit.ir/search').replace(/\/+$/, '');
      const targetUrl = q ? `${base}?q=${encodeURIComponent(q)}` : base.replace(/\/search$/, '');
      window.open(targetUrl, '_blank', 'noopener,noreferrer');
    };
    shoplySearchBtn.addEventListener('click', runMobitSearch);
    shoplySearchInput.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') {
        e.preventDefault();
        runMobitSearch();
      }
    });
  }
});
