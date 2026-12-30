import { useState } from "react";
import { Folk } from "./Meadow";

type Props = { locked: boolean; offline: boolean; error: string; onSignIn: () => void };

export function WorkspaceLogin({ locked, offline, error, onSignIn }: Props) {
  const [token, enter] = useState("");
  return (
    <main className="login">
      <Folk />
      <h1>Cloudfolk</h1>
      {locked ? (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            sessionStorage.setItem("cf-token", token.trim());
            enter("");
            onSignIn();
          }}
        >
          <input
            aria-label="Access token"
            type="password"
            required
            placeholder="Access token"
            value={token}
            onChange={(e) => enter(e.target.value)}
          />
          {error && <small role="status">{error}</small>}
          <button className="solid">Sign in</button>
        </form>
      ) : (
        <p>{error || (offline ? "Connection lost. Retrying…" : "Opening your workspace…")}</p>
      )}
    </main>
  );
}
