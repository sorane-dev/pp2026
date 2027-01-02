import { registerTool } from "../assets/webmcp.mjs";
import {
  compact,
  loadPolicyData,
  matchesAgencyTerm,
  matchesQuery,
  normalize,
  parseQuery,
} from "./policy-data.mjs";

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
    const { edition, source, byId } = await loadPolicyData();
    const item = byId.get(targetId);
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
    const { edition, records } = await loadPolicyData();
    const agencyNorm = agency ? normalize(agency) : "";
    const agencyCompact = agency ? compact(agency) : "";
    const parsedQuery = parseQuery(query);

    const matching = records.filter((record) => {
      const { item } = record;
      if (pillar !== undefined && item.pillar !== pillar) return false;
      if (agencyNorm) {
        const inLead = matchesAgencyTerm(record.leadAgencies, agencyNorm, agencyCompact);
        const inRelated = matchesAgencyTerm(record.relatedAgencies, agencyNorm, agencyCompact);
        if (role === "lead" && !inLead) return false;
        if (role === "related" && !inRelated) return false;
        if (role === "any" && !inLead && !inRelated) return false;
      }
      if (year !== undefined && !record.years.has(year)) return false;
      if (!matchesQuery(record, parsedQuery)) return false;
      return true;
    });

    const pageSize = Math.min(Math.max(1, limit), 50);
    const results = matching.slice(offset, offset + pageSize).map(({ item }) => {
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
