import type { ClientQuestion, ProjectBrief } from "../types";

export function formatBriefForCopy(
  brief: ProjectBrief,
  projectType: string,
  checkedDeliverableIds: Set<string>,
): string {
  const lines: string[] = [];
  lines.push(`${brief.title}`);
  lines.push(`Status: ${brief.status} | Project Type: ${projectType}`);
  lines.push("");
  lines.push("Overview");
  lines.push(brief.overview.trim());
  lines.push("");

  if (brief.sections.length > 0) {
    lines.push("Brief Sections");
    for (const sec of brief.sections) {
      const refs = sec.source_ids.length > 0 ? ` [${sec.source_ids.join(", ")}]` : "";
      lines.push(`- ${sec.heading}${refs}: ${sec.content.trim()}`);
    }
    lines.push("");
  }

  lines.push("Deliverables Checklist");
  if (brief.deliverables.length === 0) {
    lines.push("- To be confirmed");
  } else {
    for (const item of brief.deliverables) {
      const mark = checkedDeliverableIds.has(item.id) ? "x" : " ";
      const refs = item.source_ids.length > 0 ? ` [${item.source_ids.join(", ")}]` : "";
      lines.push(`- [${mark}] (${item.status}) ${item.title}${refs}: ${item.details}`);
    }
  }

  return lines.join("\n");
}

export function formatQuestionsForCopy(questions: ClientQuestion[]): string {
  if (questions.length === 0) {
    return "No open client questions — all extracted requirements were confirmed.";
  }

  const lines: string[] = ["Client Clarification Questions", ""];
  for (const priority of ["High", "Medium", "Low"] as const) {
    const group = questions.filter((q) => q.priority === priority);
    if (group.length === 0) continue;
    lines.push(`${priority} Priority`);
    for (const q of group) {
      const linked = q.linked_item_ids.join(", ");
      lines.push(`- [${q.id} | Linked: ${linked}] ${q.question}`);
    }
    lines.push("");
  }
  return lines.join("\n").trim();
}
