import { useRef, useState, type PointerEvent } from "react"

const startingFen = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
const squares = [..."87654321"].flatMap((rank) =>
  [..."abcdefgh"].map((file) => `${file}${rank}`)
)
const pieceNames: Record<string, string> = {
  p: "pawn",
  n: "knight",
  b: "bishop",
  r: "rook",
  q: "queen",
  k: "king",
}
const moveError = "Could not move the piece. Try again."

type PointerGesture = {
  id: number
  square: string
  piece: string | undefined
  startX: number
  startY: number
  size: number
  dragging: boolean
}

function pieceColor(piece: string) {
  return piece === piece.toUpperCase() ? "White" : "Black"
}

export function Chessboard() {
  const [fen, setFen] = useState(startingFen)
  const [selectedSquare, setSelectedSquare] = useState<string | null>(null)
  const [drag, setDrag] = useState<{ square: string; piece: string } | null>(
    null
  )
  const [moving, setMoving] = useState(false)
  const [error, setError] = useState("")
  const gesture = useRef<PointerGesture | null>(null)
  const preview = useRef<HTMLImageElement>(null)

  const pieces = fen
    .split(" ", 1)[0]
    .replaceAll("/", "")
    .replace(/[1-8]/g, (count) => ".".repeat(Number(count)))

  async function movePiece(source: string, destination: string) {
    setMoving(true)
    setError("")

    try {
      const response = await fetch("/api/move", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ fen, source, destination }),
      })
      const result: { fen?: string; detail?: unknown } = await response.json()

      if (!response.ok || typeof result.fen !== "string") {
        setError(typeof result.detail === "string" ? result.detail : moveError)
        return
      }

      setFen(result.fen)
      setSelectedSquare(null)
    } catch {
      setError(moveError)
    } finally {
      setMoving(false)
    }
  }

  function selectSquare(square: string, piece: string | undefined) {
    if (moving) return

    setError("")
    if (square === selectedSquare) {
      setSelectedSquare(null)
      return
    }

    if (selectedSquare) {
      const selectedPiece = pieces[squares.indexOf(selectedSquare)]
      if (!piece || pieceColor(piece) !== pieceColor(selectedPiece)) {
        void movePiece(selectedSquare, square)
        return
      }
    }

    if (piece) setSelectedSquare(square)
  }

  function startPointer(
    event: PointerEvent<HTMLButtonElement>,
    square: string,
    piece: string | undefined
  ) {
    if (moving || gesture.current || !event.isPrimary || event.button !== 0)
      return

    event.currentTarget.setPointerCapture(event.pointerId)
    gesture.current = {
      id: event.pointerId,
      square,
      piece,
      startX: event.clientX,
      startY: event.clientY,
      size: event.currentTarget.getBoundingClientRect().width,
      dragging: false,
    }
  }

  function updatePointer(event: PointerEvent<HTMLDivElement>) {
    const active = gesture.current
    const image = preview.current
    if (!active?.piece || active.id !== event.pointerId || !image) return

    if (!active.dragging) {
      const distance = Math.hypot(
        event.clientX - active.startX,
        event.clientY - active.startY
      )
      if (distance < 5) return

      active.dragging = true
      image.style.width = `${active.size}px`
      setSelectedSquare(null)
      setError("")
      setDrag({ square: active.square, piece: active.piece })
    }

    image.style.left = `${event.clientX}px`
    image.style.top = `${event.clientY}px`
  }

  function cancelPointer(event: PointerEvent<HTMLDivElement>) {
    if (gesture.current?.id !== event.pointerId) return

    gesture.current = null
    setDrag(null)
  }

  function finishPointer(event: PointerEvent<HTMLDivElement>) {
    const active = gesture.current
    if (!active || active.id !== event.pointerId) return

    cancelPointer(event)
    // The captured event still targets the source button. Look under the pointer for the drop square.
    const target = document
      .elementFromPoint(event.clientX, event.clientY)
      ?.closest<HTMLElement>("[data-square]")
    const destination = target?.dataset.square
    if (!target || !destination || !event.currentTarget.contains(target)) return

    if (active.dragging && destination !== active.square) {
      void movePiece(active.square, destination)
    } else if (!active.dragging && destination === active.square) {
      selectSquare(active.square, active.piece)
    }
  }

  return (
    <div className="w-full max-w-[480px]">
      <div
        aria-label="Chessboard"
        aria-busy={moving}
        role="group"
        className="relative aspect-square touch-none select-none"
        onPointerMove={updatePointer}
        onPointerUp={finishPointer}
        onPointerCancel={cancelPointer}
        onLostPointerCapture={cancelPointer}
      >
        <img
          src="/api/board.svg?pieces=false"
          alt=""
          width={480}
          height={480}
          draggable={false}
          className="pointer-events-none h-full w-full"
        />
        {/* The SVG reserves 15 of its 390 units on each edge for coordinate labels. */}
        <div className="absolute inset-[calc(100%/26)] grid grid-cols-8 grid-rows-8">
          {squares.map((square, index) => {
            const piece = pieces[index] === "." ? undefined : pieces[index]
            const selected = square === selectedSquare

            return (
              <button
                key={square}
                type="button"
                data-square={square}
                aria-label={
                  piece
                    ? `${square}, ${pieceColor(piece)} ${pieceNames[piece.toLowerCase()]}`
                    : `${square}, empty`
                }
                aria-pressed={selected}
                aria-disabled={moving}
                className="relative min-h-0 min-w-0 cursor-pointer focus-visible:z-10 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-blue-700 aria-pressed:bg-blue-500/30"
                onPointerDown={(event) => startPointer(event, square, piece)}
                onClick={(event) => {
                  // Pointer clicks are handled on release. This also lets the buttons work from the keyboard.
                  if (event.detail === 0 && !gesture.current)
                    selectSquare(square, piece)
                }}
              >
                {piece && drag?.square !== square ? (
                  <img
                    src={`/api/pieces/${piece}.svg`}
                    alt=""
                    draggable={false}
                    className="pointer-events-none h-full w-full"
                  />
                ) : null}
              </button>
            )
          })}
        </div>
        <img
          ref={preview}
          src={drag ? `/api/pieces/${drag.piece}.svg` : undefined}
          alt=""
          draggable={false}
          hidden={!drag}
          className="pointer-events-none fixed z-20 aspect-square -translate-1/2"
        />
      </div>
      {error ? (
        <p role="alert" className="mt-2 text-sm text-destructive">
          {error}
        </p>
      ) : null}
    </div>
  )
}
