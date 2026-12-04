import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react"
import { X } from "lucide-react"

type ToastItem = { id: number; message: string }
type ToastContextValue = (message: string) => void

const ToastContext = createContext<ToastContextValue | null>(null)

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [toasts, setToasts] = useState<ToastItem[]>([])
  const nextId = useRef(0)
  const timers = useRef(new Map<number, number>())

  const dismiss = useCallback((id: number) => {
    const timer = timers.current.get(id)
    if (timer !== undefined) window.clearTimeout(timer)
    timers.current.delete(id)
    setToasts((current) => current.filter((toast) => toast.id !== id))
  }, [])

  const showToast = useCallback((message: string) => {
    const id = nextId.current++
    setToasts((current) => [...current.slice(-2), { id, message }])
    timers.current.set(id, window.setTimeout(() => {
      timers.current.delete(id)
      setToasts((current) => current.filter((toast) => toast.id !== id))
    }, 5000))
  }, [])

  useEffect(() => () => {
    for (const timer of timers.current.values()) window.clearTimeout(timer)
  }, [])

  return (
    <ToastContext.Provider value={showToast}>
      {children}
      <div className="pointer-events-none fixed inset-x-4 bottom-[calc(1rem+env(safe-area-inset-bottom))] z-[100] flex flex-col items-end gap-2 sm:left-auto sm:w-[min(24rem,calc(100vw-2rem))]" aria-live="assertive" aria-atomic="false">
        {toasts.map((toast) => (
          <div key={toast.id} role="alert" className="pointer-events-auto flex w-full items-start justify-between gap-4 rounded-lg border border-red-300/20 bg-[#2a1715] px-4 py-3 text-sm text-red-100 shadow-lg shadow-black/30">
            <p className="min-w-0 flex-1">{toast.message}</p>
            <button type="button" aria-label="Dismiss notification" onClick={() => dismiss(toast.id)} className="grid size-6 shrink-0 place-items-center rounded text-red-100/70 hover:bg-white/10 hover:text-white focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-red-100">
              <X size={15} />
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  )
}

export function useToast() {
  const toast = useContext(ToastContext)
  if (!toast) throw new Error("useToast must be used within ToastProvider")
  return toast
}
