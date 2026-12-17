import { registerTool } from "../assets/webmcp.mjs";

let dataset;
function loadPolicies() {
  dataset ??= fetch(new URL("./data/policies.json", import.meta.url))
    .then(response => {
      if (!response.ok) throw new Error("施策データを取得できませんでした");
      return response.json();
    })
    .catch(error => {
      dataset = undefined;
      throw error;
    });
  return dataset;
}

function normalize(text) {
  return String(text ?? "").normalize("NFKC").toLowerCase()
    .replace(/[ァ-ヶ]/g, ch => String.fromCharCode(ch.charCodeAt(0) - 0x60));
}

function compact(text) {
  return normalize(text).replace(/[\s・･‐‑–—()（）「」『』【】\[\].,、。:：;；/／]+/g, "");
}

const annotations = { readOnlyHint: true, untrustedContentHint: true };

const read = registerTool({
  name: "read_policy",
  annotations,
  description: "Get the complete official structured record for one of the 381 priority policies from local site JSON without external Web search. Omit id while viewing a policy page (policy-X-Y.html) to read the current policy; otherwise pass id such as '1-14'. Returns lead and related agencies, overview, structured goals with timelines and quantities, and notes.",
  inputSchema: {
    type: "object",
    properties: {
      id: { type: "string", minLength: 3, maxLength: 16, description: "Policy ID such as '1-14'. Omit when viewing a policy page." },
    },
    additionalProperties: false,
  },
  async execute({ id } = {}) {
    const targetId = id ?? location.pathname.match(/\/policy-([1-8]-[1-9][0-9]*)\.html$/)?.[1];
    if (!targetId) {
      return { error: "施策IDを指定してください（例: 1-14）。施策を探すには list_policies を使ってください。" };
    }
    if (!/^[1-8]-[1-9][0-9]*$/.test(targetId)) {
      return { error: "Invalid policy ID format (expected e.g. 1-14)" };
    }
    const { edition, source, policies } = await loadPolicies();
    const item = policies.find(policy => policy.id === targetId);
    return item ? { edition, source, ...item, url: new URL(item.url, document.baseURI).href }
      : { error: "該当する施策IDがありません" };
  },
});

const list = registerTool({
  name: "list_policies",
  annotations,
  description: "Filter and search all 381 priority policies locally without external Web search by keyword, pillar (1-8), ministry/agency (lead, related, or any), and target year. Use read_policy for full details, timelines, and notes of a specific policy.",
  inputSchema: {
    type: "object",
    properties: {
      query: { type: "string", maxLength: 200, description: "Keyword to match across policy title, overview, goals, notes, and agencies (width, spaces, middle dots, and Japanese kana normalized)." },
      pillar: { type: "integer", minimum: 1, maximum: 8, description: "Policy pillar number from 1 to 8." },
      agency: { type: "string", description: "Substring of a Japanese ministry or agency name." },
      role: { type: "string", enum: ["any", "lead", "related"], default: "any", description: "Agency role filter: 'any' (default, lead or related), 'lead', or 'related'." },
      year: { type: "integer", description: "Calendar year or fiscal year start (e.g. 2026)." },
      offset: { type: "integer", minimum: 0, description: "Pagination offset from next_offset." },
      limit: { type: "integer", minimum: 1, maximum: 50, default: 25, description: "Maximum number of policies to return (1-50, default 25)." },
    },
    additionalProperties: false,
  },
  async execute({ query, pillar, agency, role = "any", year, offset = 0, limit = 25 } = {}) {
    const { edition, policies } = await loadPolicies();
    const agencyNorm = agency ? normalize(agency) : "";
    const agencyCompact = agency ? compact(agency) : "";
    const qTerms = query ? normalize(query).split(/[\s、。・，．:：;；()（）「」『』]+/).filter(Boolean) : [];
    const qCompact = query ? compact(query) : "";

    const matchesAgency = (list) => list.some(name => {
      const n = normalize(name);
      const c = compact(name);
      return n.includes(agencyNorm) || (agencyCompact.length >= 2 && c.includes(agencyCompact));
    });

    const matching = policies.filter(item => {
      if (pillar !== undefined && item.pillar !== pillar) return false;
      if (agencyNorm) {
        const inLead = matchesAgency(item.lead_agencies);
        const inRelated = matchesAgency(item.related_agencies);
        if (role === "lead" && !inLead) return false;
        if (role === "related" && !inRelated) return false;
        if (role === "any" && !inLead && !inRelated) return false;
      }
      if (year !== undefined && !item.goals.some(goal => goal.time_expressions.some(period => period.year === year))) {
        return false;
      }
      if (qTerms.length > 0) {
        const hayRaw = [
          item.id, item.title,
          ...(Array.isArray(item.overview) ? item.overview : [item.overview]),
          ...(Array.isArray(item.notes) ? item.notes : [item.notes]),
          ...item.lead_agencies, ...item.related_agencies,
          ...item.goals.map(g => g.text),
        ].join(" ");
        const hayNorm = normalize(hayRaw);
        const hayCompact = compact(hayRaw);
        const allTermsMatch = qTerms.every(term => {
          const tc = compact(term);
          return hayNorm.includes(term) || (tc.length >= 2 && hayCompact.includes(tc));
        });
        const fullCompactMatch = qCompact.length >= 2 && hayCompact.includes(qCompact);
        if (!allTermsMatch && !fullCompactMatch) return false;
      }
      return true;
    });

    const pageSize = Math.min(Math.max(1, limit), 50);
    const results = matching.slice(offset, offset + pageSize).map(item => {
      const overview = (Array.isArray(item.overview) ? item.overview.join(" ") : String(item.overview || ""))
        .replace(/\s+/g, " ")
        .trim();
      return {
        id: item.id,
        title: item.title,
        pillar: item.pillar,
        lead_agencies: item.lead_agencies,
        related_agencies: item.related_agencies,
        overview_excerpt: overview.length > 140 ? overview.slice(0, 140) + "…" : overview,
        goal_count: item.goals.length,
        url: new URL(item.url, document.baseURI).href,
      };
    });
    return {
      edition,
      total: matching.length,
      next_offset: offset + pageSize < matching.length ? offset + pageSize : null,
      results,
    };
  },
});

if (read && list) document.modelContext?.waitForToolsUntil?.(Promise.all([read, list]));
