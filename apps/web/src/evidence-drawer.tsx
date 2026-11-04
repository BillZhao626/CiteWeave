import { useEffect, useRef, type ReactNode } from "react";
import { X, PanelRightClose } from "lucide-react";

// A non-modal complementary reader: the answer remains keyboard-accessible.
export function EvidenceDrawer({
  label,
  onClose,
  children,
}: {
  label: string;
  onClose: () => void;
  children: ReactNode;
}) {
  const panel = useRef<HTMLElement>(null);
  const close = useRef(onClose);
  useEffect(() => {
    close.current = onClose;
  }, [onClose]);
  useEffect(() => {
    const trigger =
      document.activeElement instanceof HTMLElement
        ? document.activeElement
        : null;
    panel.current?.focus({ preventScroll: true });
    function escape(event: KeyboardEvent) {
      if (event.key === "Escape") {
        event.preventDefault();
        close.current();
      }
    }
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("keydown", escape);
      if (trigger?.isConnected) trigger.focus({ preventScroll: true });
    };
  }, []);
  return (
    <aside
      ref={panel}
      tabIndex={-1}
      className="evidence-panel research-evidence"
      aria-label={label}
    >
      <div className="section-heading">
        <div>
          <PanelRightClose size={16} />
          <h3>{label}</h3>
        </div>
        <button
          className="icon-button"
          aria-label="关闭证据，返回答案"
          onClick={onClose}
        >
          <X size={17} />
        </button>
      </div>
      <p className="evidence-reader-note">
        不可变来源 · 精确片段 <kbd>Esc</kbd>
      </p>
      {children}
    </aside>
  );
}
