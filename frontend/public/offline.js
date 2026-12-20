// Локальные подписи страницы офлайн-режима: язык браузера, только русский и английский;
// остальные языки показывают английский текст, как и письма без перевода.
(() => {
  var TEXT = {
    en: {
      title: "No connection",
      badge: "Offline",
      description:
        "Gorbusha can’t reach the internet right now. Check your connection — the page will open again once it is back.",
      retry: "Try again",
      documentTitle: "No connection — Gorbusha",
    },
    ru: {
      title: "Нет подключения",
      badge: "Офлайн",
      description:
        "Gorbusha сейчас не может связаться с интернетом. Проверьте подключение — страница откроется снова, когда сеть вернётся.",
      retry: "Попробовать снова",
      documentTitle: "Нет подключения — Gorbusha",
    },
  };
  var language = (navigator.language || "en").toLowerCase().indexOf("ru") === 0 ? "ru" : "en";
  var text = TEXT[language];
  document.documentElement.lang = language;
  document.title = text.documentTitle;
  var set = (selector, value) => {
    var node = document.querySelector(selector);
    if (node) node.textContent = value;
  };
  set("[data-badge]", text.badge);
  set("[data-title]", text.title);
  set("[data-description]", text.description);
  set("[data-retry-label]", text.retry);
  var retry = document.querySelector("[data-retry]");
  if (retry) {
    retry.addEventListener("click", () => {
      window.location.reload();
    });
  }
  window.addEventListener("online", () => {
    window.location.reload();
  });
})();
