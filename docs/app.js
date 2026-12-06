(function () {
  const root = document.documentElement;
  const themeBtn = document.getElementById("themeToggle");
  if (localStorage.getItem("site-theme") === "dark") root.setAttribute("data-theme", "dark");
  function syncTheme() {
    if (!themeBtn) return;
    themeBtn.textContent = root.getAttribute("data-theme") === "dark" ? "☀️ Light" : "🌙 Dark";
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

  const finderMap = {
    research: {
      title: "🔍 Perplexity + ChatGPT Workflow",
      desc: "Start with Perplexity for cited live facts, then use ChatGPT to structure your summary.",
      url: "/daily-ai-stack/posts/perplexity-vs-chatgpt-for-research.html"
    },
    writing: {
      title: "✍️ Human-Tone Writing & Resume Prompts",
      desc: "Copy-paste prompts to tailor resumes and strip out robotic AI buzzwords.",
      url: "/daily-ai-stack/posts/best-ai-writing-tools-without-robotic-tone.html"
    },
    study: {
      title: "🎓 Google NotebookLM + Flashcard Prompts",
      desc: "Upload class PDFs for grounded Q&A and instant study flashcards—100% free.",
      url: "/daily-ai-stack/posts/ai-tools-for-students-studying.html"
    },
    automation: {
      title: "⚡ Make.com No-Code Workflows",
      desc: "Connect Gmail, Google Drive, and Sheets in 10 minutes on the free tier.",
      url: "/daily-ai-stack/posts/automate-gmail-and-sheets-with-ai.html"
    }
  };

  document.querySelectorAll(".f-btn[data-goal]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      document.querySelectorAll(".f-btn[data-goal]").forEach(function (b) { b.classList.remove("active-dark"); });
      btn.classList.add("active-dark");
      const res = finderMap[btn.getAttribute("data-goal") || "research"];
      if (res) {
        document.getElementById("finderTitle").textContent = res.title;
        document.getElementById("finderDesc").textContent = res.desc;
        document.getElementById("finderLink").setAttribute("href", res.url);
      }
    });
  });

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

  document.querySelectorAll(".faq-q").forEach(function (qBtn) {
    qBtn.addEventListener("click", function () {
      qBtn.parentElement.classList.toggle("open");
    });
  });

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

  // Interactive Prompt Builder
  const pbTask = document.getElementById("pbTask");
  const pbTone = document.getElementById("pbTone");
  const pbInput = document.getElementById("pbInput");
  const pbOut = document.getElementById("pbOutText");
  const pbCopy = document.getElementById("pbCopyBtn");
  function updatePrompt() {
    if (!pbTask || !pbTone || !pbInput || !pbOut) return;
    const task = pbTask.value;
    const tone = pbTone.value;
    const ctx = pbInput.value.trim() || "[paste your topic or rough notes here]";
    const templates = {
      email: "Write a " + tone + " email reply about: " + ctx + ". Keep it under 120 words, skip corporate fluff, and end with one clear next step.",
      resume: "Rewrite this into 3 crisp, action-oriented resume bullets: " + ctx + ". Use strong verbs and mark missing numbers as [Add Metric].",
      summary: "Summarize this in 5 plain-English bullet points with key takeaways and action items: " + ctx + ". Tone: " + tone + ".",
      excel: "Give me the exact Excel / Google Sheets formula for: " + ctx + ". Explain how it works in 2 short sentences."
    };
    pbOut.textContent = (templates[task] || templates.email) + "\n\nAvoid buzzwords like delve, elevate, or game-changer.";
  }
  if (pbTask && pbTone && pbInput) {
    pbTask.addEventListener("change", updatePrompt);
    pbTone.addEventListener("change", updatePrompt);
    pbInput.addEventListener("input", updatePrompt);
    updatePrompt();
  }
  if (pbCopy && pbOut) {
    pbCopy.addEventListener("click", function () {
      if (navigator.clipboard) {
        navigator.clipboard.writeText(pbOut.textContent);
        pbCopy.textContent = "Copied!";
        setTimeout(function () { pbCopy.textContent = "Copy Prompt"; }, 1600);
      }
    });
  }
})();
