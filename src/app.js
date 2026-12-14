"use strict";

const config = JSON.parse(document.querySelector("#reader-config").textContent);
const $ = (selector) => document.querySelector(selector);

function remember(key, value) {
  try { localStorage.setItem(key, value); } catch {}
}

for (const link of document.querySelectorAll("[data-lang]")) {
  link.addEventListener("click", () => remember("reader-language", link.dataset.lang));
}

const systemTheme = matchMedia("(prefers-color-scheme: dark)");
const themeToggle = $("#theme-toggle");
function darkTheme() {
  const override = document.documentElement.dataset.theme;
  return override ? override === "dark" : systemTheme.matches;
}
function syncThemeToggle() {
  themeToggle.setAttribute("aria-pressed", String(darkTheme()));
}
themeToggle.addEventListener("click", () => {
  const next = darkTheme() ? "light" : "dark";
  document.documentElement.dataset.theme = next;
  remember("reader-theme", next);
  syncThemeToggle();
});
systemTheme.addEventListener("change", syncThemeToggle);
syncThemeToggle();

const topbar = $(".topbar");
new ResizeObserver(() => {
  document.documentElement.style.setProperty("--topbar-height", topbar.offsetHeight + "px");
}).observe(topbar);

const desktop = matchMedia("(min-width: 960px)");
function syncDisclosures() {
  for (const disclosure of document.querySelectorAll("[data-responsive]")) {
    disclosure.open = desktop.matches;
  }
}
desktop.addEventListener("change", syncDisclosures);
syncDisclosures();

const tocLinks = [...document.querySelectorAll(".toc a")];
const tocTargets = tocLinks.map((link) => document.getElementById(decodeURIComponent(link.hash.slice(1))));
let tocFrame;
function refreshToc() {
  let current = 0;
  const margin = desktop.matches ? topbar.offsetHeight + 40 : 72;
  for (const [index, element] of tocTargets.entries()) {
    if (element && element.getBoundingClientRect().top <= margin) current = index;
  }
  for (const [index, link] of tocLinks.entries()) {
    if (index === current) link.setAttribute("aria-current", "location");
    else link.removeAttribute("aria-current");
  }
}
if (tocLinks.length) {
  refreshToc();
  addEventListener("scroll", () => {
    cancelAnimationFrame(tocFrame);
    tocFrame = requestAnimationFrame(refreshToc);
  }, { passive: true });
}

const indexRequests = new Map();
function loadIndex(key) {
  if (!indexRequests.has(key)) {
    const base = config[key];
    const loading = location.protocol === "file:"
      ? new Promise((resolve, reject) => {
          const script = document.createElement("script");
          script.src = base + ".js";
          script.onload = () => resolve(window.readerIndexes[key]);
          script.onerror = reject;
          document.head.append(script);
        })
      : fetch(base + ".json").then((response) => {
          if (!response.ok) throw Error(String(response.status));
          return response.json();
        });
    indexRequests.set(key, loading);
  }
  return indexRequests.get(key);
}

function normalized(value) {
  return String(value).normalize("NFKC").toLocaleLowerCase();
}
function queryTerms(value) {
  return normalized(value).trim().split(/\s+/).filter(Boolean);
}
function element(tag, text, href) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (href !== undefined) node.href = href;
  return node;
}

const search = $("#book-search");
const searchInput = $("#search-input");
const searchResults = $("#search-results");
let searchVersion = 0;
function showSearch(show) {
  searchResults.hidden = !show;
  searchInput.setAttribute("aria-expanded", String(show));
}
async function updateSearch() {
  const version = ++searchVersion;
  const terms = queryTerms(searchInput.value);
  if (!terms.length) {
    showSearch(false);
    return;
  }
  try {
    const index = await loadIndex("search");
    if (version !== searchVersion) return;
    const titleMatches = [];
    const textMatches = [];
    for (const [path, title, text] of index) {
      const lead = normalized(title + " " + path);
      if (terms.every((term) => lead.includes(term))) titleMatches.push([path, title]);
      else {
        const haystack = lead + " " + normalized(text);
        if (terms.every((term) => haystack.includes(term))) textMatches.push([path, title]);
      }
    }
    const matches = titleMatches.concat(textMatches).slice(0, 12);
    if (matches.length) {
      const list = element("ul");
      for (const [path, title] of matches) {
        const item = element("li");
        item.append(element("a", title, "./" + path));
        list.append(item);
      }
      searchResults.replaceChildren(list);
    } else {
      const status = element("p", config.ui.no_matches);
      status.setAttribute("role", "status");
      searchResults.replaceChildren(status);
    }
  } catch {
    if (version !== searchVersion) return;
    searchResults.replaceChildren(element("p", config.ui.load_error));
  }
  showSearch(true);
}
searchInput.addEventListener("input", updateSearch);
searchInput.addEventListener("focus", () => {
  if (searchInput.value) updateSearch();
});
search.addEventListener("keydown", (event) => {
  if (event.key === "Escape") {
    ++searchVersion;
    searchInput.focus();
    showSearch(false);
  }
  const firstResult = searchResults.querySelector("a");
  if (event.target === searchInput && !searchResults.hidden && firstResult) {
    if (event.key === "ArrowDown") {
      event.preventDefault();
      firstResult.focus();
    }
    if (event.key === "Enter") firstResult.click();
  }
});
search.addEventListener("focusout", (event) => {
  if (!search.contains(event.relatedTarget)) {
    ++searchVersion;
    showSearch(false);
  }
});
document.addEventListener("click", (event) => {
  if (!search.contains(event.target)) {
    ++searchVersion;
    showSearch(false);
  }
});

async function setupArchive() {
  const year = $("#archive-year");
  const category = $("#archive-category");
  const keyword = $("#archive-keyword");
  const bookOnly = $("#archive-book-only");
  const results = $("#archive-results");
  const status = $("#archive-status");
  const pagination = $("#archive-pagination");
  const previous = $("#archive-prev");
  const next = $("#archive-next");
  const pageSize = 100;
  const language = document.documentElement.lang;
  const format = new Intl.NumberFormat(language);
  const collator = new Intl.Collator(language);
  const categoryMap = config.categoryMap ?? {};
  const categoryLabel = (name) => Object.hasOwn(categoryMap, name) ? categoryMap[name] : name;
  let page = 1;
  try {
    const index = await loadIndex("archive");
    const entries = index.map((row) => ({
      row, search: normalized([...row.slice(0, 4), categoryLabel(row[2])].join(" ")),
    }));
    const categories = [...new Set(index.map((row) => row[2]).filter(Boolean))];
    categories.sort((a, b) => collator.compare(categoryLabel(a), categoryLabel(b)));
    for (const name of categories) category.add(new Option(categoryLabel(name), name));

    function render() {
      const terms = queryTerms(keyword.value);
      const matches = entries.filter(({ row, search }) =>
        (!year.value || row[1].startsWith(year.value)) &&
        (!category.value || row[2] === category.value) &&
        (!bookOnly.checked || row[5]) &&
        terms.every((term) => search.includes(term)));
      const pages = Math.max(1, Math.ceil(matches.length / pageSize));
      page = Math.min(page, pages);
      const start = (page - 1) * pageSize;
      const visible = document.createDocumentFragment();
      for (const { row: [id, date, group, title, comments, volume] } of matches.slice(start, start + pageSize)) {
        const item = element("li");
        item.dataset.entryId = id;
        item.dataset.year = date.slice(0, 4);
        item.dataset.category = group;
        const href = volume ? `./entry-${id}.html` : `${config.fc2}blog-entry-${id}.html`;
        item.append(element("a", title, href));
        const details = element("p");
        details.className = "metadata";
        const meta = [date, categoryLabel(group), `${config.ui.meta_comments} ${format.format(comments)}`].filter(Boolean);
        if (volume) meta.push(config.ui.badge_in_book);
        details.textContent = meta.join(" · ");
        item.append(details);
        visible.append(item);
      }
      results.replaceChildren(visible);
      status.textContent = matches.length
        ? config.ui.results.replace("{count}", format.format(matches.length)).replace("{page}", page).replace("{pages}", pages)
        : config.ui.no_matches;
      pagination.hidden = pages <= 1;
      previous.disabled = page <= 1;
      next.disabled = page >= pages;
    }

    for (const [control, event] of [[year, "change"], [category, "change"], [keyword, "input"], [bookOnly, "change"]]) {
      control.addEventListener(event, () => {
        page = 1;
        render();
      });
    }
    for (const [button, direction] of [[previous, -1], [next, 1]]) {
      button.addEventListener("click", () => {
        page += direction;
        render();
        status.scrollIntoView({ block: "start" });
      });
    }
    render();
  } catch {
    status.textContent = config.ui.load_error;
  }
}
if ($("#archive-filters")) setupArchive();

const chart = $("#wealth-chart");
if (chart) {
  const tooltip = element("div");
  tooltip.className = "chart-tooltip";
  tooltip.setAttribute("aria-hidden", "true");
  tooltip.hidden = true;
  chart.append(tooltip);

  for (const point of chart.querySelectorAll(".chart-point")) {
    function showTooltip() {
      tooltip.textContent = point.getAttribute("aria-label");
      tooltip.hidden = false;
      const chartBox = chart.getBoundingClientRect();
      const pointBox = point.getBoundingClientRect();
      const left = pointBox.left - chartBox.left + pointBox.width / 2 - tooltip.offsetWidth / 2;
      tooltip.style.left = Math.max(8, Math.min(left, chart.clientWidth - tooltip.offsetWidth - 8)) + "px";
      const top = pointBox.top - chartBox.top - tooltip.offsetHeight - 8;
      tooltip.style.top = (top > 0 ? top : pointBox.bottom - chartBox.top + 8) + "px";
    }
    const hideTooltip = () => { tooltip.hidden = true; };
    point.addEventListener("pointerenter", showTooltip);
    point.addEventListener("focus", showTooltip);
    point.addEventListener("pointerleave", hideTooltip);
    point.addEventListener("blur", hideTooltip);
  }
}
