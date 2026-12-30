import { useEffect, useRef } from "react";
import { useLang } from "../lang";

// <dialog> du navigateur : la touche Échap et le clavier fonctionnent sans code en plus
export default function Dialog({ title, onClose, children, wide }) {
  const ref = useRef();
  const { t } = useLang();
  useEffect(() => {
    const dialog = ref.current;
    if (!dialog.open) dialog.showModal();
    return () => dialog.close();
  }, []);
  return (
    <dialog ref={ref} className={wide ? "wide" : ""} aria-label={title} onCancel={(e) => { e.preventDefault(); onClose(); }}
            onMouseDown={(e) => e.target === ref.current && onClose()}>
      <div className="dialog-body">
        <header>
          <h2>{title}</h2>
          <button type="button" className="quiet" onClick={onClose}>{t("Fermer", "Close")}</button>
        </header>
        {children}
      </div>
    </dialog>
  );
}
