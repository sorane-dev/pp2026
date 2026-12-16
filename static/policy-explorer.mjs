const heading = document.getElementById("施策を絞り込む");
const pageSize = 15;
const japanese = new Intl.Collator("ja");
const number = new Intl.NumberFormat("ja");
const periodKey = ({calendar, year}) => `${calendar}:${year}`;
const normalize = text => text.normalize("NFKC").toLowerCase();

function periodLabel(key) {
  const [calendar, year] = key.split(":");
  const reiwa = Number(year) - 2018;
  return `令和${reiwa === 1 ? "元" : reiwa}${calendar === "fiscal" ? "年度" : "年"}`;
}

function makeBars(container, groups, onSelect) {
  return groups.map(group => {
    const row = document.createElement("li");
    const button = document.createElement("button");
    button.type = "button";
    button.className = "pp-bar-button";
    const label = document.createElement("span");
    label.textContent = group.title;
    const count = document.createElement("span");
    const bar = document.createElement("meter");
    bar.setAttribute("aria-hidden", "true");
    button.append(label, count, bar);
    button.addEventListener("click", () => onSelect(group.value));
    row.append(button);
    container.append(row);
    return {...group, button, bar, count};
  });
}

function updateBars(bars, counts, selected, total) {
  for (const {value, button, bar, count} of bars) {
    const amount = counts.get(value) ?? 0;
    count.textContent = `${number.format(amount)}件`;
    bar.max = Math.max(1, total);
    bar.value = amount;
    button.setAttribute("aria-pressed", String(value === selected));
  }
}

function policyLink(item) {
  const link = document.createElement("a");
  link.href = item.url;
  link.textContent = `${item.id} ${item.title}`;
  return link;
}

async function showExplorer() {
  const status = document.createElement("p");
  status.setAttribute("role", "status");
  status.textContent = "施策を読み込んでいます。";
  (heading.nextElementSibling?.matches("p") ? heading.nextElementSibling : heading).after(status);
  try {
    const response = await fetch(new URL("data/policies.json", import.meta.url));
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const {edition, pillars, policies} = await response.json();
    const corpus = policies.map(item => ({
      item,
      text: normalize([item.id, item.title, ...item.overview, ...item.goals.map(goal => goal.text)].join(" ")),
      periods: new Set(item.goals.flatMap(goal => goal.time_expressions.map(periodKey))),
    }));
    status.replaceWith(buildExplorer(edition, pillars, corpus));
  } catch (error) {
    status.textContent = "施策を読み込めませんでした。ページを再読み込みするか、重点政策一覧をご覧ください。";
    console.error("Could not open the policy explorer", error);
  }
}

function buildExplorer(edition, pillars, corpus) {
  const panel = document.createElement("div");
  panel.className = "pp-policy-explorer";
  panel.innerHTML = `
    <form class="pp-explorer-form" aria-label="施策の絞り込み">
      <div class="pp-explorer-field">
        <label for="pp-keyword">キーワード</label>
        <input id="pp-keyword" type="search" name="q" class="dads-input-text__input" data-size="md" placeholder="施策ID、名称、概要など">
      </div>
      <div class="pp-explorer-field">
        <label for="pp-pillar">柱</label>
        <span class="dads-select pp-select"><span class="dads-select__control">
          <select id="pp-pillar" name="pillar" class="dads-select__select" data-size="md"><option value="">すべて</option></select>
        </span></span>
      </div>
      <div class="pp-explorer-field">
        <label for="pp-agency">主担当府省庁</label>
        <span class="dads-select pp-select"><span class="dads-select__control">
          <select id="pp-agency" name="agency" class="dads-select__select" data-size="md"><option value="">すべて</option></select>
        </span></span>
      </div>
      <div class="pp-explorer-field">
        <label for="pp-period">目標文に登場する年</label>
        <span class="dads-select pp-select"><span class="dads-select__control">
          <select id="pp-period" name="period" class="dads-select__select" data-size="md"><option value="">すべて</option></select>
        </span></span>
      </div>
      <button type="reset" class="dads-button" data-type="outline" data-size="md">条件をクリア</button>
    </form>
    <div class="pp-explorer-summary">
      <p data-results-status role="status" aria-atomic="true"></p>
      <a href="#pp-policy-results">施策一覧へ</a>
    </div>
    <div class="pp-explorer-charts">
      <section aria-labelledby="pp-pillars">
        <h3 id="pp-pillars" class="dads-heading" data-size="24">柱ごとの施策数</h3>
        <ul class="pp-explorer-bars" data-chart="pillars"></ul>
      </section>
      <section aria-labelledby="pp-years">
        <h3 id="pp-years" class="dads-heading" data-size="24">目標文に登場する年度</h3>
        <ul class="pp-explorer-bars" data-chart="years"></ul>
        <p class="pp-explorer-note">言及のある施策を年度ごとに数えます。実績や背景の記述も含まれ、同じ施策が複数の年度に入る場合があります。</p>
      </section>
    </div>
    <section aria-labelledby="pp-policy-results">
      <h3 id="pp-policy-results" class="dads-heading" data-size="24" tabindex="-1">該当する施策</h3>
      <ul class="pp-policy-results" data-results></ul>
      <nav class="pp-explorer-pagination" aria-label="施策一覧のページ移動" hidden>
        <button type="button" class="dads-button" data-type="outline" data-size="sm" data-prev>前へ</button>
        <button type="button" class="dads-button" data-type="outline" data-size="sm" data-next>次へ</button>
      </nav>
    </section>`;

  const form = panel.querySelector("form");
  const {q, pillar, agency, period} = form.elements;
  const controls = [q, pillar, agency, period];
  const addOption = (select, title, value) => select.add(new Option(title, value));
  const pillarGroups = pillars.map(({id, title}) => ({title, value: String(id)}));
  for (const group of pillarGroups) addOption(pillar, group.title, group.value);
  const agencies = [...new Set(corpus.flatMap(({item}) => item.lead_agencies))].sort(japanese.compare);
  for (const title of agencies) addOption(agency, title, title);
  const periods = [...new Set(corpus.flatMap(record => [...record.periods]))];
  periods.sort((a, b) => Number(a.split(":")[1]) - Number(b.split(":")[1]) || japanese.compare(a, b));
  for (const key of periods) addOption(period, periodLabel(key), key);

  const firstYear = Number(edition.slice(0, 4));
  const yearGroups = Array.from({length: 5}, (_, i) => {
    const value = `fiscal:${firstYear + i}`;
    return {value, title: periodLabel(value)};
  }).filter(group => periods.includes(group.value));

  function selectBar(control, value) {
    control.value = control.value === value ? "" : value;
    applyFilters();
  }
  const pillarBars = makeBars(panel.querySelector('[data-chart="pillars"]'), pillarGroups, value => selectBar(pillar, value));
  const yearBars = makeBars(panel.querySelector('[data-chart="years"]'), yearGroups, value => selectBar(period, value));
  const resultHeading = panel.querySelector("#pp-policy-results");
  const resultStatus = panel.querySelector("[data-results-status]");
  const results = panel.querySelector("[data-results]");
  const pagination = panel.querySelector(".pp-explorer-pagination");
  const previous = panel.querySelector("[data-prev]");
  const next = panel.querySelector("[data-next]");
  let page = 0;
  let matching = [];
  let urlTimer;

  function restoreFilters() {
    const params = new URLSearchParams(location.search);
    for (const control of controls) {
      control.value = params.get(control.name) || "";
      // An unknown parameter must not leave a select without a selected option.
      if (control instanceof HTMLSelectElement && control.selectedIndex < 0) control.value = "";
    }
  }

  function renderResults() {
    const start = page * pageSize;
    const end = Math.min(start + pageSize, matching.length);
    resultStatus.textContent = matching.length
      ? `${number.format(matching.length)}件中 ${start + 1}〜${end}件を表示`
      : "条件に一致する施策がありません。";
    results.replaceChildren(...matching.slice(start, end).map(({item}) => {
      const row = document.createElement("li");
      const offices = document.createElement("span");
      offices.textContent = `主担当 ${item.lead_agencies.join("、")}`;
      row.append(policyLink(item), offices);
      return row;
    }));
    pagination.hidden = matching.length <= pageSize;
    previous.disabled = start === 0;
    next.disabled = end >= matching.length;
  }

  function applyFilters({updateUrl = true} = {}) {
    const words = normalize(q.value.trim()).split(/\s+/).filter(Boolean);
    const base = corpus.filter(({item, text}) =>
      (!agency.value || item.lead_agencies.includes(agency.value)) &&
      words.every(word => text.includes(word)));
    const matchesPeriod = record => !period.value || record.periods.has(period.value);
    const matchesPillar = ({item}) => !pillar.value || String(item.pillar) === pillar.value;
    matching = base.filter(record => matchesPillar(record) && matchesPeriod(record));

    const pillarBase = base.filter(matchesPeriod);
    const yearBase = base.filter(matchesPillar);
    const pillarCounts = new Map();
    const yearCounts = new Map();
    for (const {item} of pillarBase) {
      const key = String(item.pillar);
      pillarCounts.set(key, (pillarCounts.get(key) ?? 0) + 1);
    }
    for (const {periods: mentioned} of yearBase) {
      for (const key of mentioned) yearCounts.set(key, (yearCounts.get(key) ?? 0) + 1);
    }
    updateBars(pillarBars, pillarCounts, pillar.value, pillarBase.length);
    updateBars(yearBars, yearCounts, period.value, yearBase.length);

    page = 0;
    renderResults();
    clearTimeout(urlTimer);
    if (updateUrl) urlTimer = setTimeout(() => {
      const url = new URL(location.href);
      for (const control of controls) {
        if (control.value.trim()) url.searchParams.set(control.name, control.value.trim());
        else url.searchParams.delete(control.name);
      }
      history.replaceState(history.state, "", url);
    }, 180);
  }

  q.addEventListener("input", event => { if (!event.isComposing) applyFilters(); });
  q.addEventListener("compositionend", () => applyFilters());
  form.addEventListener("change", event => {
    if (event.target !== q) applyFilters();
  });
  form.addEventListener("submit", event => { event.preventDefault(); applyFilters(); });
  form.addEventListener("reset", () => requestAnimationFrame(() => applyFilters()));
  window.addEventListener("popstate", () => {
    restoreFilters();
    applyFilters({updateUrl: false});
  });
  for (const [button, offset] of [[previous, -1], [next, 1]]) {
    button.addEventListener("click", () => {
      page += offset;
      renderResults();
      resultHeading.focus();
    });
  }

  restoreFilters();
  applyFilters({updateUrl: false});
  return panel;
}

if (heading) void showExplorer();
