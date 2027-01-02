// SPDX-License-Identifier: MIT OR Apache-2.0

export const periodKey = ({ calendar, year }) => `${calendar}:${year}`;

export function normalize(text) {
  return String(text ?? "").normalize("NFKC").toLowerCase()
    .replace(/[ァ-ヶ]/g, (ch) => String.fromCharCode(ch.charCodeAt(0) - 0x60));
}

export function compact(text) {
  return normalize(text).replace(/[\s・･‐‑–—()（）「」『』【】\[\].,、。:：;；/／]+/g, "");
}

export function parseQuery(query) {
  const raw = String(query ?? "").trim();
  if (!raw) return { terms: [], compact: "" };
  const terms = normalize(raw)
    .split(/[\s、。・，．:：;；()（）「」『』]+/)
    .filter(Boolean)
    .map((term) => ({ norm: term, compact: compact(term) }));
  return { terms, compact: compact(raw) };
}

export function matchesQuery(record, parsed) {
  if (!parsed.terms.length) return true;
  const allTermsMatch = parsed.terms.every(({ norm, compact: tc }) =>
    record.searchNorm.includes(norm) || (tc.length >= 2 && record.searchCompact.includes(tc)));
  return allTermsMatch || (parsed.compact.length >= 2 && record.searchCompact.includes(parsed.compact));
}

export function matchesAgencyTerm(agencies, agencyNorm, agencyCompact) {
  return agencies.some(({ norm, compact: c }) =>
    norm.includes(agencyNorm) || (agencyCompact.length >= 2 && c.includes(agencyCompact)));
}

export function preparePolicyDataset(data) {
  const policies = data.policies ?? [];
  const byId = new Map();
  const records = policies.map((item) => {
    byId.set(item.id, item);
    const overview = Array.isArray(item.overview) ? item.overview : (item.overview ? [item.overview] : []);
    const notes = Array.isArray(item.notes) ? item.notes : (item.notes ? [item.notes] : []);
    const lead = item.lead_agencies ?? [];
    const related = item.related_agencies ?? [];
    const goals = item.goals ?? [];
    const hayRaw = [
      item.id,
      item.title,
      ...overview,
      ...notes,
      ...lead,
      ...related,
      ...goals.map((g) => g.text),
    ].join(" ");
    const periods = new Set();
    const years = new Set();
    for (const goal of goals) {
      for (const expr of goal.time_expressions ?? []) {
        periods.add(periodKey(expr));
        years.add(expr.year);
      }
    }
    return {
      item,
      searchNorm: normalize(hayRaw),
      searchCompact: compact(hayRaw),
      periods,
      years,
      leadAgencies: lead.map((name) => ({ norm: normalize(name), compact: compact(name) })),
      relatedAgencies: related.map((name) => ({ norm: normalize(name), compact: compact(name) })),
    };
  });
  return { ...data, byId, records };
}

let datasetPromise;

export function loadPolicyData() {
  datasetPromise ??= fetch(new URL("./data/policies.json", import.meta.url))
    .then(async (response) => {
      if (!response.ok) throw new Error(`施策データを取得できませんでした (HTTP ${response.status})`);
      return preparePolicyDataset(await response.json());
    })
    .catch((error) => {
      datasetPromise = undefined;
      throw error;
    });
  return datasetPromise;
}

export function resetPolicyDataCache() {
  datasetPromise = undefined;
}
