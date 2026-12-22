(function () {
  const demos = Array.isArray(window.BASIC_OPS) ? window.BASIC_OPS : [];
  const $ = (id) => document.getElementById(id);
  const tabs = $("tabs");
  const panel = $("lab-panel");
  const stage = $("stage");
  const beforeImg = $("before");
  const afterImg = $("after");
  const badge = $("badge");
  const progress = $("progress");
  const caption = $("caption");
  const title = $("title");
  const keycap = $("keycap");
  const meaning = $("meaning");
  const tokenList = $("tokens");
  const status = $("status");
  const resetBtn = $("reset");

  let current = 0;
  let tokenIndex = 0;
  let charIndex = 0;
  let wheelTicks = 0;
  let done = false;

  function demo() { return demos[current]; }
  function tokens() { return demo() ? demo().tokens : []; }
  function expected() { return tokens()[tokenIndex] || null; }

  function setStatus(text, tone) {
    status.textContent = text;
    status.className = "status" + (tone ? " " + tone : "");
  }

  function labelFor(tok) {
    return tok ? tok.label : "";
  }

  function buildTabs() {
    tabs.replaceChildren();
    demos.forEach((d, i) => {
      const button = document.createElement("button");
      button.type = "button";
      button.id = `lab-tab-${i}`;
      button.setAttribute("role", "tab");
      button.setAttribute("aria-controls", "lab-panel");
      button.setAttribute("aria-selected", i === current ? "true" : "false");
      button.tabIndex = i === current ? 0 : -1;
      button.textContent = `${d.key} ${d.label}`;
      button.addEventListener("click", () => selectDemo(i));
      tabs.appendChild(button);
    });
    tabs.addEventListener("keydown", (event) => {
      const keys = ["ArrowLeft", "ArrowRight", "Home", "End"];
      if (!keys.includes(event.key)) return;
      event.preventDefault();
      const count = demos.length;
      let next = current;
      if (event.key === "ArrowLeft") next = (current - 1 + count) % count;
      else if (event.key === "ArrowRight") next = (current + 1) % count;
      else if (event.key === "Home") next = 0;
      else if (event.key === "End") next = count - 1;
      selectDemo(next);
      tabs.children[next].focus();
    });
  }

  function renderTokens() {
    tokenList.replaceChildren();
    const list = tokens();
    list.forEach((tok, i) => {
      const li = document.createElement("li");
      const el = document.createElement(tok.click ? "button" : "span");
      el.className = "token";
      const complete = i < tokenIndex || done;
      const active = !done && i === tokenIndex;
      if (complete) {
        const mark = document.createElement("span");
        mark.className = "mark";
        mark.setAttribute("aria-hidden", "true");
        mark.textContent = "✓";
        el.appendChild(mark);
        el.appendChild(document.createTextNode(tok.label));
        el.setAttribute("aria-label", `${tok.label}，已完成`);
      } else {
        el.textContent = tok.label;
        if (active) {
          el.classList.add("current");
          el.setAttribute("aria-current", "step");
          el.setAttribute("aria-label", `${tok.label}，当前步骤`);
        }
      }
      if (complete) el.classList.add("done");
      if (tok.click) {
        el.type = "button";
        el.addEventListener("click", () => {
          if (i === tokenIndex && !done) advance();
          else if (!done) setStatus(`先按「${labelFor(expected())}」。`, "err");
          el.blur();
        });
      }
      li.appendChild(el);
      if (i < list.length - 1) {
        const arrow = document.createElement("span");
        arrow.className = "arrow";
        arrow.textContent = "→";
        arrow.setAttribute("aria-hidden", "true");
        li.appendChild(arrow);
      }
      tokenList.appendChild(li);
    });
  }

  function updateProgress() {
    const list = tokens();
    const shown = done ? list.length : tokenIndex;
    progress.textContent = `${shown} / ${list.length}`;
  }

  function promptFor(tok) {
    if (!tok) return "";
    if (tok.click) {
      if (tok.label.indexOf("滚轮") === 0) return `滚轮两下到 2 段，或点击「${tok.label}」。`;
      return `点击「${tok.label}」。`;
    }
    if (tok.chars) {
      if (charIndex > 0) return `继续输入「${tok.label}」：已输入 ${tok.label.slice(0, charIndex)}。`;
      return `依次输入「${tok.label}」，然后按回车。`;
    }
    if (tok.label === "回车" || tok.label === "Enter") return "按回车确认。";
    if (/^Ctrl\+/.test(tok.label)) return `按住 Ctrl 再按 ${tok.label.slice(5)}。`;
    return `按 ${tok.label} 键。`;
  }

  function refreshPrompt() {
    if (done) return;
    setStatus(promptFor(expected()));
  }

  function selectDemo(i) {
    current = i;
    resetState();
    const d = demo();
    if (!d) return;
    [...tabs.children].forEach((b, k) => {
      b.setAttribute("aria-selected", k === i ? "true" : "false");
      b.tabIndex = k === i ? 0 : -1;
    });
    panel.setAttribute("aria-labelledby", `lab-tab-${i}`);
    beforeImg.src = d.before;
    afterImg.src = d.after;
    beforeImg.alt = `${d.label}操作前的立方体`;
    afterImg.alt = `${d.label}操作后的立方体`;
    beforeImg.removeAttribute("aria-hidden");
    afterImg.setAttribute("aria-hidden", "true");
    title.textContent = `${d.label}（${d.key}）`;
    keycap.textContent = d.key;
    meaning.textContent = d.meaning;
    renderTokens();
    refreshPrompt();
  }

  function resetState() {
    tokenIndex = 0;
    charIndex = 0;
    wheelTicks = 0;
    done = false;
    stage.classList.remove("done");
    beforeImg.removeAttribute("aria-hidden");
    afterImg.setAttribute("aria-hidden", "true");
    badge.textContent = "准备";
    caption.textContent = "操作前：默认立方体，目标已选好。";
    progress.textContent = `0 / ${tokens().length}`;
    status.className = "status";
    renderTokens();
    updateProgress();
    refreshPrompt();
  }

  function advance() {
    const tok = expected();
    if (!tok) return;
    if (tok.chars && charIndex < tok.label.length) {
      charIndex += 1;
      if (charIndex < tok.label.length) {
        setStatus(`继续输入「${tok.label}」：已输入 ${tok.label.slice(0, charIndex)}。`);
        return;
      }
    }
    tokenIndex += 1;
    charIndex = 0;
    wheelTicks = 0;
    if (tokenIndex >= tokens().length) {
      finish();
      return;
    }
    renderTokens();
    updateProgress();
    refreshPrompt();
  }

  function finish() {
    done = true;
    stage.classList.add("done");
    beforeImg.setAttribute("aria-hidden", "true");
    afterImg.removeAttribute("aria-hidden");
    badge.textContent = "完成";
    caption.textContent = "完成后：形状已经按这个基础按键发生变化。";
    renderTokens();
    updateProgress();
    setStatus(`完成！${demo().label} 做对了。按「重来」可以再练一遍。`, "ok");
  }

  function matchToken(tok, event) {
    const key = event.key;
    if (tok.label === "回车" || tok.label === "Enter") {
      return key === "Enter" && !event.ctrlKey && !event.altKey && !event.metaKey;
    }
    const combo = /^Ctrl\+([A-Za-z])$/.exec(tok.label);
    if (combo) {
      return event.ctrlKey && !event.altKey && !event.metaKey &&
        key.toLowerCase() === combo[1].toLowerCase();
    }
    if (tok.chars) {
      return !event.ctrlKey && !event.altKey && !event.metaKey && key === tok.label[charIndex];
    }
    if (/^[A-Za-z]$/.test(tok.label)) {
      return !event.ctrlKey && !event.altKey && !event.metaKey &&
        key.toLowerCase() === tok.label.toLowerCase();
    }
    return false;
  }

  function wrongHint(tok, event) {
    const combo = /^Ctrl\+([A-Za-z])$/.exec(tok.label);
    if (combo) {
      if (event.key.toLowerCase() === combo[1].toLowerCase() && !event.ctrlKey) {
        return `缺了 Ctrl：要按 ${tok.label}。`;
      }
      return `要按 ${tok.label}。`;
    }
    if (tok.chars) {
      return `需要输入「${tok.label}」的第 ${charIndex + 1} 个字符「${tok.label[charIndex]}」。`;
    }
    if (tok.label === "回车" || tok.label === "Enter") return "按回车确认这一步。";
    return `要按「${tok.label}」。`;
  }

  function handleKey(event) {
    if (event.isComposing || event.key === "Tab") return;
    const target = event.target;
    const busy = target && target.closest &&
      target.closest("input:not([type=radio]):not([type=checkbox]),textarea,select,[contenteditable='true']");
    if (busy) return;
    const nativeControl = target && target.closest && target.closest("a[href],button,summary");
    if (nativeControl && (event.key === "Enter" || event.key === " ")) return;

    const comboKey = (event.ctrlKey || event.metaKey) && ["r", "b"].includes(event.key.toLowerCase());
    if (comboKey) event.preventDefault();

    const tok = expected();
    if (!tok) return;
    const printable = event.key.length === 1 && event.key !== " ";
    if (tok.click) {
      if (!event.ctrlKey && !event.altKey && !event.metaKey && (printable || event.key === "Enter")) {
        event.preventDefault();
        const how = tok.label.indexOf("滚轮") === 0 ? `用滚轮或点击「${tok.label}」` : `点击「${tok.label}」`;
        setStatus(`这一步用鼠标：${how}。`, "err");
      }
      return;
    }
    if (matchToken(tok, event)) {
      event.preventDefault();
      advance();
    } else if (printable || event.key === "Enter") {
      event.preventDefault();
      setStatus(wrongHint(tok, event), "err");
    }
  }

  function labVisible() {
    try {
      const frame = window.frameElement;
      if (frame && (!frame.offsetParent || !frame.getClientRects().length)) return false;
    } catch (error) { /* cross-origin file:// fallback: keys work after clicking inside */ }
    return true;
  }

  window.addEventListener("keydown", handleKey, true);
  // When embedded in the knowledge center, capture keys even if focus stayed on the
  // parent tab label (the iframe stays same-origin and script-free on the parent side).
  try {
    if (window.parent && window.parent !== window) {
      window.parent.addEventListener("keydown", (event) => {
        if (!labVisible()) return;
        const target = event.target;
        if (target && target.closest && target.closest("a[href],button,summary")) return;
        handleKey(event);
      }, true);
    }
  } catch (error) { /* file:// iframe cannot reach parent; click the lab first */ }

  window.addEventListener("wheel", (event) => {
    const tok = expected();
    if (done || !tok || !tok.click || tok.label.indexOf("滚轮") !== 0) return;
    event.preventDefault();
    wheelTicks += 1;
    if (wheelTicks >= 2) advance();
    else setStatus(`滚轮 ${wheelTicks} / 2 段，再滚一下到 2 段。`);
  }, { passive: false });

  resetBtn.addEventListener("click", () => {
    resetState();
    resetBtn.blur();
  });

  if (demos.length) {
    buildTabs();
    selectDemo(0);
  } else {
    setStatus("没有找到练习数据。", "err");
  }
})();