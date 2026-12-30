import { createContext, useCallback, useContext, useRef, useState } from "react";

const ToastContext = createContext(() => {});

// Confirme une action : toast("Fiche créée"). toast(message, true) pour une erreur.
export function ToastProvider({ children }) {
  const [toast, setToast] = useState(null);
  const timer = useRef();
  const show = useCallback((message, bad = false) => {
    clearTimeout(timer.current);
    setToast({ message, bad });
    timer.current = setTimeout(() => setToast(null), bad ? 7000 : 3500);
  }, []);
  return (
    <ToastContext.Provider value={show}>
      {children}
      <div className="toast-area" role="status" aria-live="polite">
        {toast && <div className={`toast ${toast.bad ? "bad" : ""}`}>{toast.message}</div>}
      </div>
    </ToastContext.Provider>
  );
}

export const useToast = () => useContext(ToastContext);
