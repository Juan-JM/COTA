import {
  useEffect,
  useId,
  useRef,
  useState,
  createContext,
  type ReactNode,
} from "react";
import { createPortal } from "react-dom";
import { X } from "lucide-react";
import "./workflow.css";

export const FinishDialog = createContext<(() => void) | undefined>(undefined);
export function Modal({
  title,
  description,
  onClose,
  children,
}: {
  title: string;
  description?: string;
  onClose: () => void;
  children: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const heading = useId();
  useEffect(() => {
    const d = ref.current!;
    d.showModal();
    return () => d.close();
  }, []);
  return createPortal(
    <dialog
      className="work-dialog"
      ref={ref}
      aria-labelledby={heading}
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      onClick={(e) => e.stopPropagation()}
    >
      <header>
        <div>
          <h2 id={heading}>{title}</h2>
          {description && <p>{description}</p>}
        </div>
        <button
          className="secondary"
          type="button"
          aria-label="Cerrar ventana"
          onClick={onClose}
        >
          <X size={19} />
        </button>
      </header>
      <div className="work-body">{children}</div>
    </dialog>,
    document.body,
  );
}
export function Editor({
  title,
  children,
}: {
  title: string;
  children: ReactNode;
}) {
  const [open, set] = useState(false);
  return (
    <>
      <button
        type="button"
        className="secondary editor-trigger"
        onClick={() => set(true)}
      >
        {title}
      </button>
      {open && (
        <Modal title={title} onClose={() => set(false)}>
          <FinishDialog.Provider value={() => set(false)}>
            {children}
          </FinishDialog.Provider>
        </Modal>
      )}
    </>
  );
}
