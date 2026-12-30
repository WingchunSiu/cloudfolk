import { readSync, writeSync } from "node:fs";
import { Type } from "typebox";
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
      const result = call("cloudfolk", params);
      return { content: [{ type: "text", text: JSON.stringify(result) }], details: {} };
    },
  });

  const path = Type.String({ description: "Relative to /home/agent/workspace" });
  const positive = Type.Optional(Type.Integer({ minimum: 1 }));
  function register(name: string, description: string, parameters: ReturnType<typeof Type.Object>) {
    pi.registerTool({
      name,
      label: name,
      description,
      parameters,
      async execute(_id, params) {
        const result = call(name, params);
        return { content: [{ type: "text", text: result.text }], details: {} };
      },
    });
  }
  register(
    "workspace_ls",
    "List a workspace folder without starting Linux.",
    Type.Object({ path: Type.Optional(path) }),
  );
  register(
    "workspace_read",
    "Read UTF-8 text directly. Offset is a one-based line number.",
    Type.Object({ path, offset: positive, limit: positive }),
  );
  register(
    "workspace_write",
    "Create a UTF-8 file or overwrite one read this turn. Creates missing folders.",
    Type.Object({ path, content: Type.String() }),
  );
  register(
    "workspace_edit",
    "Replace one unique literal match in a text file.",
    Type.Object({ path, oldText: Type.String(), newText: Type.String() }),
  );
  register(
    "sandbox_bash",
    "Run bash in the persistent Linux sandbox. Starts in ~/workspace. Use for code, grep, find and show-file. Timeout is in seconds.",
    Type.Object({ command: Type.String(), timeout: positive }),
  );
}

function call(tool: string, params: unknown) {
  // A separate descriptor carries only replies from the supervising worker.
  const request = Buffer.from(JSON.stringify({ type: "cloudfolk_call", tool, params }) + "\n");
  let sent = 0;
  while (sent < request.length) sent += writeSync(1, request, sent);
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
  return result;
}
