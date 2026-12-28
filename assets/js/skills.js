(function () {
  function copyText(text, button) {
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(text).then(function () {
        markCopied(button);
      }).catch(function () {
        fallbackCopy(text, button);
      });
      return;
    }
    fallbackCopy(text, button);
  }

  function fallbackCopy(text, button) {
    var area = document.createElement('textarea');
    area.value = text;
    area.setAttribute('readonly', '');
    area.className = 'skills-sr-only';
    document.body.appendChild(area);
    area.select();
    try {
      document.execCommand('copy');
      markCopied(button);
    } catch (err) {
      console.error('复制技能命令失败:', err);
      button.textContent = '失败';
      setTimeout(function () {
        button.textContent = '复制';
      }, 2000);
    }
    document.body.removeChild(area);
  }

  function markCopied(button) {
    button.classList.add('is-copied');
    button.textContent = '已复制';
    setTimeout(function () {
      button.classList.remove('is-copied');
      button.textContent = '复制';
    }, 2000);
  }

  function initCopyButtons() {
    document.querySelectorAll('[data-copy-text]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        var text = btn.getAttribute('data-copy-text') || '';
        if (text) {
          copyText(text, btn);
        }
      });
    });
  }

  function initCatalogFilters() {
    var list = document.getElementById('skills-catalog-list');
    if (!list) {
      return;
    }
    var tabs = Array.prototype.slice.call(document.querySelectorAll('[data-skill-domain-tab]'));
    var items = Array.prototype.slice.call(list.querySelectorAll('.skill-list-item'));
    var searchInput = document.getElementById('skills-search-input');
    var statusEl = document.getElementById('skills-result-status');
    var emptyEl = document.getElementById('skills-empty-state');
    var activeDomain = 'all';

    function applyFilter() {
      var query = searchInput ? searchInput.value.trim().toLowerCase() : '';
      var visibleCount = 0;
      items.forEach(function (item) {
        var domainMatch = activeDomain === 'all' || item.getAttribute('data-skill-domain') === activeDomain;
        var text = item.getAttribute('data-skill-search') || '';
        var queryMatch = !query || text.indexOf(query) !== -1;
        var visible = domainMatch && queryMatch;
        item.hidden = !visible;
        if (visible) {
          visibleCount += 1;
        }
      });
      if (statusEl) {
        statusEl.textContent = '共显示 ' + visibleCount + ' 个技能';
      }
      if (emptyEl) {
        emptyEl.hidden = visibleCount > 0;
      }
    }

    tabs.forEach(function (tab) {
      tab.addEventListener('click', function () {
        activeDomain = tab.getAttribute('data-skill-domain-tab') || 'all';
        tabs.forEach(function (t) {
          var active = t === tab;
          t.classList.toggle('is-active', active);
          t.setAttribute('aria-selected', String(active));
        });
        applyFilter();
      });
    });

    if (searchInput) {
      searchInput.addEventListener('input', applyFilter);
    }
  }

  document.addEventListener('DOMContentLoaded', function () {
    initCopyButtons();
    initCatalogFilters();
  });
})();
