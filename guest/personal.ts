import { readSync, writeSync } from "node:fs";
import { Type } from "@earendil-works/pi-ai";
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";

export default function (pi: ExtensionAPI) {
  pi.registerTool({
    name: "cloudfolk",
    label: "Cloudfolk",
    description:
      "Perform personal tasks using the trusted Cloudfolk service. For replies to a specific email call watch_replies with a Gmail search query that identifies the conversation (even sent mail). No need to search first. watch_gmail is only for new matching messages generally. Use calendar_list or watch_calendar for upcoming events. watch_web tracks public HTML text. All watch actions actually schedule ongoing checks. Use remember only for explicit user requests. List watches before stopping one by id.",
    parameters: Type.Object({
      action: Type.Union(
        [
          "watch_replies",
          "gmail_search",
          "calendar_list",
          "watch_gmail",
          "watch_calendar",
          "watch_web",
          "list_watches",
          "stop_watch",
          "remember",
        ].map((k) => Type.Literal(k)),
      ),
      query: Type.Optional(
        Type.String({
          description:
            'Gmail query e.g. subject:"Interview" or calendar keyword or a web page text filter.',
        }),
      ),
      url: Type.Optional(Type.String({ description: "Public HTTPS URL for watch_web" })),
      text: Type.Optional(Type.String({ description: "Note to remember, up to 600 characters" })),
      pinned: Type.Optional(Type.Boolean({ description: "Include preference every turn" })),
      id: Type.Optional(Type.String({ description: "Existing watch ID to stop" })),
    }),
    async execute(_id, params) {
      // A separate descriptor carries only replies from the supervising worker.
      writeSync(1, JSON.stringify({ type: "cloudfolk_call", params }) + "\n");
      const chunks: Buffer[] = [];
      let total = 0;
      while (total < 65536) {
        const part = Buffer.alloc(4096);
        const count = readSync(Number(process.env.CF_REPLY_FD), part, 0, part.length, null);
        if (!count) throw new Error("Worker disconnected");
        chunks.push(part.subarray(0, count));
        total += count;
        if (part[count - 1] === 10) break;
      }
      const result = JSON.parse(Buffer.concat(chunks).toString("utf8"));
      if (result.error) throw new Error(result.error);
      return { content: [{ type: "text", text: JSON.stringify(result) }], details: {} };
    },
  });
}
