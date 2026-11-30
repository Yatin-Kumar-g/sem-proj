import React, { useState, useEffect } from "react";
import { createRoot } from "react-dom/client";
import { api, Brand } from "./common.jsx";
import { Access } from "./Access.jsx";
import { Workspace } from "./Workspace.jsx";

function App() {
  const [user, setUser] = useState(undefined),
    [initial, setInitial] = useState(null);
  useEffect(() => {
    api("/me")
      .then(setUser)
      .catch(() => setUser(null));
  }, []);
  return user === undefined ? (
    <div className="boot">
      <Brand />
    </div>
  ) : user ? (
    <Workspace
      user={user}
      initial={initial}
      leave={() => {
        setInitial(null);
        setUser(null);
      }}
    />
  ) : (
    <Access
      enter={(u, p) => {
        setInitial(p || null);
        setUser(u);
      }}
    />
  );
}
createRoot(document.getElementById("root")).render(<App />);
