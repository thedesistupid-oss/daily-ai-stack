(function () {
  // Promo bar close
  const promoClose = document.getElementById("promoClose");
  const promoBar = document.getElementById("promoBar");
  if (promoClose && promoBar) {
    promoClose.addEventListener("click", function () { promoBar.style.display = "none"; });
  }

  // Dark / Light mode
  const root = document.documentElement;
  const themeBtn = document.getElementById("themeToggle");
  if (localStorage.getItem("site-theme") === "dark") root.setAttribute("data-theme", "dark");
  function syncTheme() {
    if (!themeBtn) return;
    themeBtn.textContent = root.getAttribute("data-theme") === "dark" ? "Light" : "Dark";
  }
  syncTheme();
  if (themeBtn) {
    themeBtn.addEventListener("click", function () {
      const next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
      if (next === "dark") root.setAttribute("data-theme", "dark");
      else root.removeAttribute("data-theme");
      localStorage.setItem("site-theme", next);
      syncTheme();
    });
  }

  // Hero Stack Preview Switcher
  const stackData = {
    research: {
      badge: "100% FREE TIER",
      title: "Perplexity + Gemini",
      sub: "Verify specs, prices, and citations in seconds without 10 browser tabs.",
      scope: "Research & Fact-Checking Stack",
      pct: "92%",
      items: ["Live web links on every answer", "Side-by-side product comparisons", "Zero setup required"],
      cta: "Read Research Guide →",
      url: "/daily-ai-stack/posts/perplexity-vs-chatgpt-for-research.html"
    },
    writing: {
      badge: "HUMAN-SOUNDING",
      title: "ChatGPT + Clean Prompts",
      sub: "Turn rough bullet points into clear emails, resumes, and articles.",
      scope: "Writing & Resume Stack",
      pct: "88%",
      items: ["Copy-paste resume & cover letter prompts", "Buzzword-free editing checklist", "Works on free tier"],
      cta: "Open Prompt Guide →",
      url: "/daily-ai-stack/posts/chatgpt-prompts-for-resume-and-cover-letter.html"
    },
    study: {
      badge: "STUDENT PICK",
      title: "NotebookLM Study Hub",
      sub: "Upload your own PDFs and lecture notes—get answers grounded in your syllabus.",
      scope: "Study & Active Recall Stack",
      pct: "95%",
      items: ["Answers strictly from your uploaded PDFs", "Audio overview for commuting", "Instant active-recall flashcards"],
      cta: "Explore Study Stack →",
      url: "/daily-ai-stack/posts/ai-tools-for-students-studying.html"
    },
    auto: {
      badge: "NO-CODE",
      title: "Make.com + Gmail/Sheets",
      sub: "Save attachments, log leads, and send daily digests automatically.",
      scope: "Workflow Automation Stack",
      pct: "90%",
      items: ["1,000 free operations/month", "Visual drag-and-drop builder", "Zero coding needed"],
      cta: "See Automation Guide →",
      url: "/daily-ai-stack/posts/automate-gmail-and-sheets-with-ai.html"
    }
  };

  document.querySelectorAll(".seg-tab").forEach(function (tab) {
    tab.addEventListener("click", function () {
      document.querySelectorAll(".seg-tab").forEach(function (t) { t.classList.remove("active"); });
      tab.classList.add("active");
      const d = stackData[tab.getAttribute("data-stack")];
      if (!d) return;
      document.getElementById("pvBadge").textContent = d.badge;
      document.getElementById("pvTitle").textContent = d.title;
      document.getElementById("pvSub").textContent = d.sub;
      document.getElementById("pvScope").textContent = d.scope;
      document.getElementById("pvFill").style.width = d.pct;
      document.getElementById("pvCta").textContent = d.cta;
      document.getElementById("pvCta").setAttribute("href", d.url);
      const ul = document.getElementById("pvList");
      ul.innerHTML = d.items.map(function (it) {
        return '<li><span class="check-dot">&#10003;</span><span>' + it + '</span></li>';
      }).join("");
    });
  });

  // 15-Second Tool Finder
  let fGoal = "research";
  const finderMap = {
    research: {
      title: "Recommended: Perplexity + ChatGPT Workflow",
      desc: "Start with Perplexity for cited live facts, then use ChatGPT to structure your summary.",
      url: "/daily-ai-stack/posts/perplexity-vs-chatgpt-for-research.html"
    },
    writing: {
      title: "Recommended: Human-Tone Writing & Resume Prompts",
      desc: "Copy-paste prompts to tailor resumes and strip out robotic AI buzzwords.",
      url: "/daily-ai-stack/posts/best-ai-writing-tools-without-robotic-tone.html"
    },
    study: {
      title: "Recommended: Google NotebookLM + Flashcard Prompts",
      desc: "Upload class PDFs for grounded Q&A and instant study flashcards—100% free.",
      url: "/daily-ai-stack/posts/ai-tools-for-students-studying.html"
    },
    automation: {
      title: "Recommended: Make.com No-Code Workflows",
      desc: "Connect Gmail, Google Drive, and Sheets in 10 minutes on the free tier.",
      url: "/daily-ai-stack/posts/automate-gmail-and-sheets-with-ai.html"
    }
  };

  document.querySelectorAll(".f-btn[data-level]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      document.querySelectorAll(".f-btn[data-level]").forEach(function (b) { b.classList.remove("active"); });
      btn.classList.add("active");
    });
  });
  document.querySelectorAll(".f-btn[data-goal]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      document.querySelectorAll(".f-btn[data-goal]").forEach(function (b) { b.classList.remove("active-dark"); });
      btn.classList.add("active-dark");
      fGoal = btn.getAttribute("data-goal") || "research";
      const res = finderMap[fGoal];
      if (res) {
        document.getElementById("finderTitle").textContent = res.title;
        document.getElementById("finderDesc").textContent = res.desc;
        document.getElementById("finderLink").setAttribute("href", res.url);
      }
    });
  });

  // Library Filter & Search
  const searchInput = document.getElementById("postSearch");
  const catBtns = document.querySelectorAll(".cat-pill[data-cat]");
  const cards = document.querySelectorAll("#postGrid .hub-card");
  let activeCat = "all";
  function applyFilters() {
    const q = (searchInput ? searchInput.value : "").trim().toLowerCase();
    let visible = 0;
    cards.forEach(function (card) {
      const cat = (card.getAttribute("data-cat") || "").toLowerCase();
      const text = card.textContent.toLowerCase();
      const show = (activeCat === "all" || cat === activeCat) && (!q || text.includes(q));
      card.style.display = show ? "flex" : "none";
      if (show) visible++;
    });
    const emptyEl = document.getElementById("noResults");
    if (emptyEl) emptyEl.style.display = visible === 0 ? "block" : "none";
  }
  if (searchInput) searchInput.addEventListener("input", applyFilters);
  catBtns.forEach(function (btn) {
    btn.addEventListener("click", function () {
      catBtns.forEach(function (b) { b.classList.remove("active"); });
      btn.classList.add("active");
      activeCat = btn.getAttribute("data-cat") || "all";
      applyFilters();
    });
  });

  // FAQ Accordion
  document.querySelectorAll(".faq-q").forEach(function (qBtn) {
    qBtn.addEventListener("click", function () {
      qBtn.parentElement.classList.toggle("open");
    });
  });

  // Scroll progress & Back to Top
  const progressBar = document.getElementById("readProgress");
  const topBtn = document.getElementById("backToTop");
  window.addEventListener("scroll", function () {
    const y = window.scrollY;
    if (topBtn) topBtn.style.display = y > 280 ? "block" : "none";
    if (progressBar) {
      const h = document.documentElement.scrollHeight - window.innerHeight;
      progressBar.style.width = h > 0 ? Math.min(100, (y / h) * 100) + "%" : "0%";
    }
  });
  if (topBtn) {
    topBtn.addEventListener("click", function () { window.scrollTo({ top: 0, behavior: "smooth" }); });
  }

  // Share & Copy buttons
  const shareBtn = document.getElementById("shareLinkBtn");
  if (shareBtn) {
    shareBtn.addEventListener("click", function () {
      if (navigator.clipboard) {
        navigator.clipboard.writeText(window.location.href);
        shareBtn.textContent = "Copied!";
        setTimeout(function () { shareBtn.textContent = "Copy Link"; }, 1600);
      }
    });
  }
  document.querySelectorAll(".copy-code-btn").forEach(function (btn) {
    btn.addEventListener("click", function () {
      const code = btn.parentElement.querySelector("code");
      if (code && navigator.clipboard) {
        navigator.clipboard.writeText(code.textContent);
        btn.textContent = "Copied!";
        setTimeout(function () { btn.textContent = "Copy"; }, 1600);
      }
    });
  });

  // Registry form feedback
  const regForm = document.getElementById("registryForm");
  if (regForm) {
    regForm.addEventListener("submit", function (e) {
      e.preventDefault();
      document.getElementById("registryMsg").textContent = "Registered! Bookmark this page or subscribe via RSS for new releases.";
      regForm.reset();
    });
  }
})();
