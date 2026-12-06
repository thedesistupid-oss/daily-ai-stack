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

  // Magic Prompt Builder
  const mpbInput = document.getElementById("mpbInput");
  const mpbBtn = document.getElementById("mpbStarBtn");
  const mpbOut = document.getElementById("pbOutText");
  const pbCopy = document.getElementById("pbCopyBtn");

  function craftMagicPrompt(raw) {
    const text = raw.trim();
    if (!text) {
      return "Type your idea or task in the box above, then click the shining star to generate a clean, ready-to-use prompt.";
    }
    const l = text.toLowerCase();
    if (/(email|mail|reply|boss|client|leave|follow up|apology|cold)/.test(l)) {
      return "Act as an experienced communicator.\n\nTask: Write a clear, natural email for this situation:\n'" + text + "'\n\nRules:\n- Keep it under 130 words\n- Sound polite, direct, and human (no corporate clichés)\n- End with one clear next step\n- Give me 2 subject line options.";
    }
    if (/(resume|cv|cover letter|job|interview|linkedin)/.test(l)) {
      return "Act as a senior hiring manager and career coach.\n\nTask: Help me with this career request:\n'" + text + "'\n\nRules:\n- Focus on measurable outcomes and strong action verbs\n- Never invent fake numbers (use [Add Metric] where needed)\n- Keep language crisp, ATS-friendly, and free of buzzwords.";
    }
    if (/(excel|sheet|formula|python|code|script|sql|html|css|js|bug|debug)/.test(l)) {
      return "Act as a senior software and spreadsheet engineer.\n\nTask: Solve this accurately:\n'" + text + "'\n\nRules:\n- Give the exact working formula or clean code first\n- Explain how it works in 3 short bullet points\n- Point out 1 common edge case or mistake to avoid.";
    }
    if (/(youtube|video|reel|blog|article|script|post|caption|tweet|thread)/.test(l)) {
      return "Act as a sharp content editor.\n\nTask: Create engaging material for:\n'" + text + "'\n\nRules:\n- Start with a strong hook in the very first sentence\n- Use short paragraphs and concrete examples\n- Ban generic AI words (delve, tapestry, elevate, game-changer, unlock).";
    }
    if (/(study|exam|notes|summarize|summary|pdf|learn|explain|homework)/.test(l)) {
      return "Act as a patient, clear tutor.\n\nTask: Teach or summarize this topic:\n'" + text + "'\n\nRules:\n- Explain in plain English with one real-world example\n- Break it into 5 quick bullet takeaways\n- End with 3 short self-test questions so I can check my understanding.";
    }
    return "Act as a practical domain expert.\n\nGoal: '" + text + "'\n\nPlease deliver:\n1. A clear, step-by-step plan or direct answer\n2. Concrete examples I can apply immediately\n3. Any common pitfalls to avoid\n\nStyle: Direct, plain English, zero fluff or generic buzzwords.";
  }

  if (mpbBtn && mpbInput && mpbOut) {
    mpbBtn.addEventListener("click", function () {
      const txt = mpbInput.value;
      mpbOut.textContent = "✨ Crafting your prompt...";
      setTimeout(function () {
        mpbOut.textContent = craftMagicPrompt(txt);
      }, 260);
    });
  }
  if (pbCopy && mpbOut) {
    pbCopy.addEventListener("click", function () {
      if (navigator.clipboard) {
        navigator.clipboard.writeText(mpbOut.textContent);
        pbCopy.textContent = "Copied!";
        setTimeout(function () { pbCopy.textContent = "Copy Prompt"; }, 1600);
      }
    });
  }
})();
