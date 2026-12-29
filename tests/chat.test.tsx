import assert from "node:assert/strict";
import test from "node:test";
import { renderToStaticMarkup } from "react-dom/server";
import {
  combine,
  conversations,
  currentThread,
  type Job,
  MAIN,
  personalCommand,
  quote,
  title,
} from "../src/chat";
import { RichText } from "../src/RichText";

const render = (text: string) => renderToStaticMarkup(<RichText text={text} />);
const side = "8976caae-fb67-4861-bd46-7efea269fa89";
const job: Job = {
  id: "one",
  thread: side,
  prompt: "First\nquestion",
  status: "queued",
  created: 123,
};

test("main chat is stable and existing thread links still open the original session", () => {
  assert.equal(currentThread(""), MAIN);
  assert.equal(currentThread("#invalid"), MAIN);
  assert.equal(currentThread("#" + side.toUpperCase()), side);
  assert.equal(title(MAIN, job), "Main chat");
});
test("a server acknowledgement supersedes only the matching optimistic message", () => {
  const completed: Job = { ...job, status: "done", answer: "Answer" };
  const sending: Job = { ...job, id: "two", status: "sending" };
  assert.deepEqual(combine([completed], [job, sending]), [completed, sending]);
});
test("recents order by activity, preserve the original title and exclude Main chat", () => {
  const { recent, pending, first } = conversations([
    { ...job, status: "done" },
    { ...job, thread: "other", id: "two", status: "done" },
    { ...job, id: "three", prompt: "Follow up" },
    { ...job, id: "four", thread: MAIN },
  ]);
  assert.deepEqual(recent, [side, "other"]);
  assert.equal(title(side, first.get(side)), "First question");
  assert.deepEqual([...pending], [side, MAIN]);
});
test("multiline quote keeps a paragraph break for the follow-up", () => {
  assert.equal(quote("第一行\n\nSecond"), "> 第一行\n> \n> Second\n\n");
});
test("answers render GFM, code highlighting, safe links and a code copy control", () => {
  const html = render(
    "## 结果\n\n|a|b|\n|---|---|\n|1|2|\n\n- [x] Checked\n\n[Link](https://example.org)\n\n~~~python\nprint('ok')\n~~~",
  );
  for (const expected of [
    "<h2>结果</h2>",
    "<table>",
    "<td>2</td>",
    'type="checkbox"',
    'rel="noopener noreferrer"',
    "hljs-built_in",
    'aria-label="Copy code"',
  ])
    assert.ok(html.includes(expected), expected);
});
test("text from an agent cannot embed remote images or executable markup", () => {
  const html = render(
    '![diagram](https://example.org/pixel)\n\n[link](javascript:alert)\n\n<script>alert()</script>\n\n~~~html\n<script>alert()</script>\n~~~\n\n~~~unknown\n<img src="test">\n~~~',
  );
  assert.doesNotMatch(html, /<img|<script|javascript:|example\.org/);
  assert.match(html, /diagram/);
  assert.match(html.replace(/<[^>]+>/g, ""), /&lt;script&gt;alert\(\)&lt;\/script&gt;/);
  assert.match(html, /&lt;img/);
});

test("local commands open editable drafts and leave ordinary chat alone", () => {
  assert.deepEqual(personalCommand("/watch https://example.org/faq Close date"), {
    source: "web",
    url: "https://example.org/faq",
    query: "Close date",
  });
  assert.deepEqual(personalCommand("/gmail from:foo newer_than:7d"), {
    source: "gmail",
    query: "from:foo newer_than:7d",
    url: "",
  });
  assert.deepEqual(personalCommand("/calendar"), { source: "calendar", query: "", url: "" });
  assert.deepEqual(personalCommand("记住：我住在上海"), { note: "我住在上海" });
  assert.deepEqual(personalCommand("/remember A\nB"), { note: "A\nB" });
  assert.equal(personalCommand("How do I use /watch?"), undefined);
  assert.equal(personalCommand("/watchlist"), undefined);
});
