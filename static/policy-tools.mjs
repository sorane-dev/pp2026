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

const annotations = { readOnlyHint: true, untrustedContentHint: true };

const read = registerTool({
  name: "read_policy",
  annotations,
  description: "施策IDから重点計画の構造化レコードを取得する。例は 1-14。担当府省庁、取組概要、目標と取組期限を返す。",
  inputSchema: {
    type: "object",
    required: ["id"],
    properties: { id: { type: "string", pattern: "^[1-8]-[1-9][0-9]*$" } },
    additionalProperties: false,
  },
  async execute({ id }) {
    const { edition, source, policies } = await loadPolicies();
    const item = policies.find(policy => policy.id === id);
    return item ? { edition, source, ...item, url: new URL(item.url, document.baseURI).href }
      : { error: "該当する施策IDがありません" };
  },
});
const list = registerTool({
  name: "list_policies",
  annotations,
  description: "重点計画の施策を柱・主担当府省庁・目標文に現れる年度や年で絞る。年は期限に限らない。個別の詳しい内容は read_policy で取得する。",
  inputSchema: {
    type: "object",
    properties: {
      pillar: { type: "integer", minimum: 1, maximum: 8 },
      agency: { type: "string" },
      year: { type: "integer", description: "西暦年または年度の開始年。例は2026。" },
      offset: { type: "integer", minimum: 0 },
    },
    additionalProperties: false,
  },
  async execute({ pillar, agency, year, offset = 0 } = {}) {
    const { edition, policies } = await loadPolicies();
    const matching = policies.filter(item =>
      (pillar === undefined || item.pillar === pillar)
      && (agency === undefined || item.lead_agencies.includes(agency))
      && (year === undefined || item.goals.some(goal => goal.time_expressions.some(period => period.year === year)))
    );
    const results = matching.slice(offset, offset + 25).map(item => ({
      id: item.id, title: item.title, pillar: item.pillar, lead_agencies: item.lead_agencies,
      url: new URL(item.url, document.baseURI).href,
    }));
    return { edition, total: matching.length, next_offset: offset + 25 < matching.length ? offset + 25 : null, results };
  },
});
if (read && list) document.modelContext.waitForToolsUntil?.(Promise.all([read, list]));
