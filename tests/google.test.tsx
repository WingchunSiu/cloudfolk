import assert from "node:assert/strict";
import test from "node:test";
import { renderToStaticMarkup } from "react-dom/server";
import type { State } from "../src/chat";
import { GoogleLink } from "../src/Personal";

function dialog(googleConfigured: boolean) {
  const state: State = {
    jobs: [],
    routines: [],
    agent: "Pi",
    demo: false,
    hasHome: false,
    googleConfigured,
    googleRedirect: "https://example.org/google/callback",
  };
  return renderToStaticMarkup(
    <GoogleLink
      state={state}
      request={async () => {
        throw new Error("Unexpected request");
      }}
      refresh={async () => {}}
      done={() => {}}
      job="task"
    />,
  );
}
test("OAuth consent does not ask for developer credentials", () => {
  const connected = dialog(true),
    missing = dialog(false);
  assert.match(connected, /Continue with Google/);
  assert.match(connected, /continue your request/);
  assert.match(missing, /unavailable in this workspace/);
  assert.doesNotMatch(missing, /Continue with Google/);
  assert.doesNotMatch(connected + missing, /<input|client secret|upload|json|google cloud/i);
});
