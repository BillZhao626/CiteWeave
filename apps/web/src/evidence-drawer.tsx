import { useEffect, useRef, useState, type ReactNode } from "react";
import { X, PanelRightClose } from "lucide-react";

// A non-modal complementary reader: the answer remains keyboard-accessible.
export function EvidenceDrawer({
  label,
  onClose,
  children,
  returnFocusLabel,
}: {
  label: string;
  onClose: () => void;
  children: ReactNode;
  returnFocusLabel?: string;
}) {
  const panel = useRef<HTMLElement>(null);
  const dragging = useRef(false);
  const [width, setWidth] = useState(400);
  function resize(requested: number) {
    const columns = panel.current?.closest<HTMLElement>(".work-columns");
    if (!columns || !panel.current || window.innerWidth <= 900) return;
    const next = Math.round(
      Math.min(
        Math.max(320, columns.clientWidth - 320),
        Math.max(320, requested),
      ),
    );
    columns.style.setProperty("--evidence-width", `${next}px`);
    setWidth(next);
  }
  const close = useRef(onClose);
  const focusLabel = useRef(returnFocusLabel);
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
      requestAnimationFrame(() => {
        const origin = focusLabel.current
          ? Array.from(
              document.querySelectorAll<HTMLButtonElement>(
                "button[aria-label]",
              ),
            ).find(
              (button) =>
                button.getAttribute("aria-label") === focusLabel.current,
            )
          : trigger;
        if (origin?.isConnected) origin.focus({ preventScroll: true });
      });
    };
  }, []);
  return (
    <aside
      ref={panel}
      tabIndex={-1}
      className="evidence-panel research-evidence"
      aria-label={label}
    >
      <div
        className="evidence-resize-handle"
        role="separator"
        aria-label="调整证据面板宽度"
        aria-orientation="vertical"
        aria-valuemin={320}
        aria-valuenow={width}
        tabIndex={0}
        title="拖动或用左右方向键调整宽度，双击重置"
        onPointerDown={(event) => {
          dragging.current = true;
          event.currentTarget.setPointerCapture(event.pointerId);
        }}
        onPointerMove={(event) => {
          if (!dragging.current) return;
          const columns = panel.current?.closest<HTMLElement>(".work-columns");
          if (columns)
            resize(columns.getBoundingClientRect().right - event.clientX);
        }}
        onPointerUp={() => {
          dragging.current = false;
        }}
        onLostPointerCapture={() => {
          dragging.current = false;
        }}
        onKeyDown={(event) => {
          if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
          event.preventDefault();
          resize(
            (panel.current?.clientWidth ?? width) +
              (event.key === "ArrowLeft" ? 32 : -32),
          );
        }}
        onDoubleClick={() => {
          panel.current
            ?.closest<HTMLElement>(".work-columns")
            ?.style.removeProperty("--evidence-width");
          setWidth(panel.current?.clientWidth ?? 400);
        }}
      />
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
