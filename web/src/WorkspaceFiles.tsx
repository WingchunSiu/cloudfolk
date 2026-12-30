import {
  ArrowLeft,
  ChevronRight,
  Download,
  FilePlus2,
  FileText,
  Folder,
  FolderOpen,
  LoaderCircle,
  RefreshCw,
  Save,
  Upload,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { RichText } from "./RichText";
import type { useWorkspace } from "./workspace";
import "./files.css";

type Entry = { name: string; folder: boolean; size: number };
type Contents = { data: string; revision: string | null };
type Document = Contents & { path: string; text: string | null; draft: string };
type Listing = { entries: Entry[]; truncated: boolean };
type Props = {
  visible: boolean;
  busy: boolean;
  demo: boolean;
  request: ReturnType<typeof useWorkspace>["request"];
};

const maxBytes = 1024 * 1024;
const join = (dir: string, name: string) => (dir ? dir + "/" + name : name);
const parent = (path: string) => path.split("/").slice(0, -1).join("/");
const filename = (path: string) => path.split("/").at(-1)!;
const size = (bytes: number) => (bytes < 1024 ? bytes + " B" : Math.ceil(bytes / 1024) + " KB");

function encode(bytes: Uint8Array) {
  if (bytes.length > maxBytes) throw new Error("Choose a file up to 1 MiB.");
  let result = "";
  for (let i = 0; i < bytes.length; i += 8192)
    result += String.fromCharCode(...bytes.subarray(i, i + 8192));
  return btoa(result);
}
function decode(path: string, file: Contents): Document {
  let text = null;
  const bytes = Uint8Array.from(atob(file.data), (c) => c.charCodeAt(0));
  if (!bytes.includes(0)) {
    try {
      text = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(bytes);
    } catch {
      /* Keep non-UTF-8 files byte-for-byte for download. */
    }
  }
  return { ...file, path, text, draft: text ?? "" };
}

function imageType(data: string) {
  if (data.startsWith("iVBORw0KGgo")) return "png";
  if (data.startsWith("/9j/")) return "jpeg";
  if (data.startsWith("R0lGOD")) return "gif";
  return null;
}

export default function WorkspaceFiles({ visible, busy, demo, request }: Props) {
  const [dir, navigate] = useState("");
  const [list, setList] = useState<Listing>();
  const [file, edit] = useState<Document>();
  const [error, fail] = useState("");
  const [preview, showPreview] = useState(false);
  const [loading, setLoading] = useState(false);
  const [retry, refresh] = useState(0);
  const [compare, review] = useState<Document>();
  const api = useRef(request);
  api.current = request;
  const input = useRef<HTMLInputElement>(null);
  const dirty =
    !!file && (file.revision === null || (file.text !== null && file.draft !== file.text));
  const browsing = !file;
  useEffect(() => {
    if (!visible || !browsing) return;
    let current = true;
    fail("");
    setList(undefined);
    api
      .current("files/list", { path: dir })
      .then((value: Listing) => {
        if (current) setList(value);
      })
      .catch((e: Error) => {
        if (current) fail(e.message);
      });
    return () => {
      current = false;
    };
  }, [dir, visible, browsing, retry, busy]);

  useEffect(() => {
    if (!dirty) return;
    function warn(e: BeforeUnloadEvent) {
      e.preventDefault();
      e.returnValue = true;
    }
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);

  if (!visible) return null;
  function select(value?: Document) {
    edit(value);
    fail("");
    review(undefined);
    showPreview(false);
  }
  async function run(action: () => Promise<void>) {
    if (loading) return;
    setLoading(true);
    fail("");
    try {
      await action();
    } catch (e) {
      fail(e instanceof Error ? e.message : "Workspace unavailable. Please retry.");
    } finally {
      setLoading(false);
    }
  }
  function read(path: string) {
    void run(async () => {
      const latest = decode(path, await request("files/read", { path }));
      if (dirty) {
        if (file?.revision === latest.revision)
          fail("The saved version is unchanged. Your draft is still open.");
        else review(latest);
      } else select(latest);
    });
  }
  function save() {
    if (!file || busy || loading || !dirty || !file.path.trim()) return;
    void run(async () => {
      const text = file.text === null ? null : file.draft;
      const data = text === null ? file.data : encode(new TextEncoder().encode(text));
      const saved = await request("files/save", { path: file.path, revision: file.revision, data });
      navigate(parent(file.path));
      select({ ...file, text, data, revision: saved.revision });
    });
  }
  function back() {
    if (!dirty || window.confirm("Discard the unsaved draft?")) select();
  }
  const image = file && imageType(file.data);
  const markdown = file?.path.toLowerCase().endsWith(".md");
  const newFile = file?.revision === null;
  const status = busy
    ? "Latest synced files · Save after the agent finishes or review is resolved."
    : demo
      ? "Local demo · Stored on this device"
      : "Home Volume · Saving pauses an idle Sandbox and stops background processes.";
  return (
    <div className="pc-scroll workspace-files">
      {!file ? (
        <>
          <div className="wf-bar">
            {dir && (
              <button
                className="icon"
                disabled={loading}
                title="Parent folder"
                onClick={() => navigate(parent(dir))}
              >
                <ArrowLeft />
              </button>
            )}
            <strong title={join("~/workspace", dir)}>{dir ? filename(dir) : "Workspace"}</strong>
            <button
              className="icon"
              title="Refresh folder"
              disabled={loading}
              onClick={() => refresh(retry + 1)}
            >
              <RefreshCw />
            </button>
            <button
              className="icon"
              title="Upload file"
              disabled={loading}
              onClick={() => input.current?.click()}
            >
              <Upload />
            </button>
            <input
              hidden
              type="file"
              ref={input}
              onChange={(e) => {
                const upload = e.target.files?.[0];
                e.target.value = "";
                if (upload)
                  void run(async () => {
                    if (upload.size > maxBytes) throw new Error("Choose a file up to 1 MiB.");
                    select(
                      decode(join(dir, upload.name), {
                        data: encode(new Uint8Array(await upload.arrayBuffer())),
                        revision: null,
                      }),
                    );
                  });
              }}
            />
            <button
              className="wf-new"
              disabled={loading}
              onClick={() => select(decode(join(dir, ""), { data: "", revision: null }))}
            >
              <FilePlus2 />
              New file
            </button>
          </div>
          <p className="wf-hint" dir="auto">
            {dir ? "~/workspace/" + dir : status}
          </p>
          {error && (
            <p className="wf-error" role="alert">
              {error}
            </p>
          )}
          {!list && !error && (
            <p className="wf-center">
              <LoaderCircle className="rotating" /> Loading files…
            </p>
          )}
          {list &&
            (list.entries.length === 0 ? (
              <div className="wf-blank">
                <FolderOpen />
                <strong>No files here yet</strong>
                <p>Create a note or upload a file for your next conversation.</p>
              </div>
            ) : (
              <div className="wf-list">
                {list.entries.map((item) => (
                  <button
                    key={item.name}
                    title={item.name}
                    disabled={loading}
                    onClick={() => {
                      const path = join(dir, item.name);
                      if (item.folder) navigate(path);
                      else read(path);
                    }}
                  >
                    {item.folder ? <Folder /> : <FileText />}
                    <span>{item.name}</span>
                    {item.folder ? <ChevronRight /> : <small>{size(item.size)}</small>}
                  </button>
                ))}
              </div>
            ))}
          {list?.truncated && (
            <p className="wf-hint">Showing the first 500 items in this folder.</p>
          )}
          <p className="wf-hint">Shared across chats · Up to 1 MiB per file</p>
        </>
      ) : (
        <>
          <div className="wf-bar">
            <button className="icon" title="Back to files" disabled={loading} onClick={back}>
              <ArrowLeft />
            </button>
            <strong title={file.path}>{newFile ? "New file" : filename(file.path)}</strong>
            {!newFile && !dirty && (
              <button
                className="icon"
                title="Reload file"
                disabled={loading}
                onClick={() => read(file.path)}
              >
                <RefreshCw />
              </button>
            )}
            {!newFile && (
              <a
                className="icon"
                title="Download saved file"
                download={filename(file.path)}
                href={"data:application/octet-stream;base64," + file.data}
              >
                <Download />
              </a>
            )}
            {(file.text !== null || newFile) && (
              <button
                className="solid"
                disabled={busy || loading || !dirty || !file.path.trim() || file.path.endsWith("/")}
                onClick={save}
              >
                {loading ? <LoaderCircle className="rotating" /> : <Save />}Save
              </button>
            )}
          </div>
          {newFile && (
            <input
              className="wf-path"
              aria-label="Workspace path"
              placeholder="Folder or file path, e.g. trips/plan.md"
              autoFocus
              value={file.path}
              disabled={loading}
              onChange={(e) => {
                review(undefined);
                fail("");
                edit({ ...file, path: e.target.value });
              }}
            />
          )}
          <p className="wf-hint">{status}</p>
          {error && (
            <p role="alert" className="wf-error">
              {error}
            </p>
          )}
          {dirty && (
            <div className="wf-draft">
              <span>Unsaved draft</span>
              <button disabled={loading || !file.path} onClick={() => read(file.path)}>
                View latest
              </button>
              {!newFile && (
                <button
                  disabled={loading}
                  onClick={() =>
                    select({
                      ...file,
                      revision: null,
                      path: file.path.replace(/(\.[^./]+)?$/, "-copy$1"),
                    })
                  }
                >
                  Save a copy
                </button>
              )}
            </div>
          )}
          {compare && (
            <div className="wf-compare">
              <strong>Latest saved version</strong>
              <pre>{compare.text ?? "Binary file"}</pre>
              <button onClick={() => review(undefined)}>Keep draft</button>
              <button
                disabled={loading}
                onClick={() => {
                  if (confirm("Discard your draft and open the saved version?")) select(compare);
                }}
              >
                Discard draft
              </button>
            </div>
          )}
          {file.text !== null ? (
            <div className="wf-editor">
              <div className="wf-editor-bar">
                <span>
                  {file.draft.includes("\n") ? file.draft.split("\n").length + " lines" : "1 line"}
                </span>
                {!dirty && <span>Saved</span>}
                {markdown && (
                  <button onClick={() => showPreview(!preview)}>
                    {preview ? "Edit" : "Preview"}
                  </button>
                )}
              </div>
              {preview && markdown ? (
                <div className="wf-preview">
                  <RichText text={file.draft} />
                </div>
              ) : (
                <textarea
                  aria-label="File content"
                  spellCheck={false}
                  readOnly={loading}
                  value={file.draft}
                  placeholder="Write something…"
                  onChange={(e) => edit({ ...file, draft: e.target.value })}
                  onKeyDown={(e) => {
                    if ((e.metaKey || e.ctrlKey) && e.key === "s") {
                      e.preventDefault();
                      save();
                    }
                  }}
                />
              )}
            </div>
          ) : image ? (
            <img
              className="wf-image"
              src={"data:image/" + image + ";base64," + file.data}
              alt={file.path}
            />
          ) : (
            <p className="wf-hint">Binary file · No text preview available</p>
          )}
        </>
      )}
    </div>
  );
}
