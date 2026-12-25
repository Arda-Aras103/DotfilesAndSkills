(() => {
  const BLOCKED_TITLES = [
    /^uzun parçalar$/i,
    /^sizin için seçilen trend şarkılar$/i,
    /^yeni çıkanlar$/i,
    /^topluluktan$/i,
    /^sizin için öne çıkan oynatma listeleri$/i,
    /^şarkı mix'leri$/i,
    /^unutulan favoriler$/i,
    /^202\d['’]?(?:te|ta|de|da)\s+müzik$/i,
  ];

  function cleanShelves() {
    const shelves = document.querySelectorAll(
      "ytmusic-carousel-shelf-renderer, ytmusic-shelf-renderer"
    );
    for (const shelf of shelves) {
      if (shelf.dataset.ytmCleaned === "1") continue;
      const titleEl = shelf.querySelector(
        "ytmusic-carousel-shelf-basic-header-renderer .title, h2.title, .title.ytmusic-shelf-renderer"
      );
      const text = (titleEl?.textContent || "").trim();
      if (!text) continue;
      if (BLOCKED_TITLES.some((re) => re.test(text))) {
        shelf.style.setProperty("display", "none", "important");
        shelf.dataset.ytmCleaned = "1";
      }
    }
  }

  let scheduled = false;
  function scheduleClean() {
    if (scheduled) return;
    scheduled = true;
    requestAnimationFrame(() => {
      scheduled = false;
      cleanShelves();
    });
  }

  cleanShelves();
  const observer = new MutationObserver(scheduleClean);
  observer.observe(document.documentElement, { childList: true, subtree: true });
})();
