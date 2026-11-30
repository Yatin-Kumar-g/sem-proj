import React, { useEffect, useRef } from "react";
import { FileSearch, Layers3, X } from "lucide-react";

async function api(path, body) {
  const response = await fetch(
    "/api" + path,
    body === undefined
      ? {}
      : {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        },
  );
  const data = await response.json();
  if (!response.ok)
    throw new Error(
      typeof data.detail === "string"
        ? data.detail
        : data.detail?.[0]?.msg || "Request failed.",
    );
  return data;
}
const date = (s) =>
  new Date(s).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
function Brand() {
  return (
    <div className="brand">
      <span className="mark">
        <Layers3 size={22} />
      </span>
      NeuralForge
    </div>
  );
}
function Badge({ value }) {
  return (
    <span className={"badge " + value.toLowerCase()}>
      <i />
      {value}
    </span>
  );
}
function Empty({ icon: Icon = FileSearch, title, children }) {
  return (
    <div className="empty">
      <Icon size={28} />
      <h3>{title}</h3>
      {children}
    </div>
  );
}
function Btn({ children, kind = "", ...rest }) {
  return (
    <button className={"btn " + kind} {...rest}>
      {children}
    </button>
  );
}
function Modal({ title, close, children, wide = false }) {
  const ref = useRef(null);
  useEffect(() => {
    const previous = document.activeElement;
    const dialog = ref.current;
    dialog.showModal();
    return () => {
      dialog.close();
      previous?.focus();
    };
  }, []);
  return (
    <dialog
      ref={ref}
      className={wide ? "wide" : ""}
      onCancel={(e) => {
        e.preventDefault();
        close();
      }}
    >
      <div className="modal-head">
        <h2>{title}</h2>
        <button className="icon" aria-label="Close" onClick={close}>
          <X />
        </button>
      </div>
      {children}
    </dialog>
  );
}

export { api, date, Brand, Badge, Empty, Btn, Modal };
