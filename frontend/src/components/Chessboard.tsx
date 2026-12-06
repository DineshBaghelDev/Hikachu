import { useEffect, useRef, useState, type PointerEvent } from "react"

import { Button } from "@/components/ui/button"
import { useToast } from "@/components/ui/toast"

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
const illegalMove = "That move is illegal."
const promotionPieces = ["q", "r", "b", "n"] as const

type PromotionPiece = (typeof promotionPieces)[number]
type BotName = "random" | "greedy_dumbo" | "smart_greedy_dumbo" | "jumbo" | "gotham" | "grandpa_gotham" | "sir_castlot" | "auntie_horizon" | "uncle_opposition" | "cousin_hunch" | "granny_know_it_all" | "sister_sixth_sense" | "great_granny_grindstone" | "nephew_nitro" | "brother_switcheroo" | "baby_brainwave"
type Move = { source: string; destination: string }
type Position = {
  fen: string
  legal_moves: string[]
  in_check: boolean
  game_over: boolean
  result: string
  outcome: string | null
}

type PointerGesture = {
  id: number
  square: string
  piece: string | undefined
  startX: number
  startY: number
  size: number
  dragging: boolean
}

type ChessboardProps = {
  gameId: string
  initialHistory?: string[]
  startingFen?: string
  viewPly?: number
  whiteBot?: BotName
  blackBot?: BotName
  onHistoryChange?: (
    history: string[],
    sanMoves: string[],
    captures: Array<string | null>,
    position: Position,
    pgn: string
  ) => void
}

function pieceColor(piece: string) {
  return piece === piece.toUpperCase() ? "White" : "Black"
}

export function Chessboard({
  gameId,
  initialHistory = [],
  startingFen,
  viewPly,
  whiteBot,
  blackBot,
  onHistoryChange,
}: ChessboardProps) {
  const [position, setPosition] = useState<Position | null>(null)
  const [positions, setPositions] = useState<Position[]>([])
  const [history, setHistory] = useState<string[]>(initialHistory)
  const [selectedSquare, setSelectedSquare] = useState<string | null>(null)
  const [drag, setDrag] = useState<{ square: string; piece: string } | null>(
    null
  )
  const [moving, setMoving] = useState(false)
  const [error, setError] = useState("")
  const [promotion, setPromotion] = useState<Move | null>(null)
  const gesture = useRef<PointerGesture | null>(null)
  const preview = useRef<HTMLImageElement>(null)
  const botRequest = useRef(false)
  const toast = useToast()

  const shownPosition =
    typeof viewPly === "number" ? positions[viewPly] ?? position : position
  const [placement = "", sideToMove] = shownPosition?.fen.split(" ") ?? []
  const pieces = placement
    .replaceAll("/", "")
    .replace(/[1-8]/g, (count) => ".".repeat(Number(count)))
  const legalMoves = shownPosition?.legal_moves ?? []
  const activeSquare = drag?.square ?? selectedSquare
  const legalDestinations = new Set(
    activeSquare
      ? legalMoves
          .filter((move) => move.startsWith(activeSquare))
          .map((move) => move.slice(2, 4))
      : []
  )
  const busy = moving || (!shownPosition && !error)
  const currentTurn = position?.fen.split(" ")[1]
  const botName = currentTurn === "w" ? whiteBot : blackBot
  const botTurn = !position?.game_over && botName !== undefined
  const inputDisabled =
    !position || moving || promotion !== null || botTurn ||
    (typeof viewPly === "number" && viewPly < history.length)
  const turn = sideToMove === "w" ? "White" : "Black"

  useEffect(() => {
    const controller = new AbortController()

    async function loadPosition() {
      try {
        const gameResponse = await fetch(`/api/games/${gameId}`, {
          signal: controller.signal,
        })
        if (!gameResponse.ok) throw new Error("Game request failed")
        const savedGame = (await gameResponse.json()) as {
          moves: string[]
          starting_fen: string
          position: Position
        }
        if (controller.signal.aborted) return

        const initialFen = savedGame.starting_fen ?? startingFen
        const startResponse = await fetch(`/api/position?fen=${encodeURIComponent(initialFen ?? "")}`, {
          signal: controller.signal,
        })
        if (!startResponse.ok) throw new Error("Position request failed")
        const initialPosition: Position = await startResponse.json()

        const snapshots = [initialPosition]
        let current = initialPosition
        for (let index = 0; index < savedGame.moves.length; index += 1) {
          const uci = savedGame.moves[index]
          const response = await fetch("/api/move", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            signal: controller.signal,
            body: JSON.stringify({
              fen: current.fen,
              history: savedGame.moves.slice(0, index),
              starting_fen: initialFen,
              source: uci.slice(0, 2),
              destination: uci.slice(2, 4),
              promotion: uci[4],
            }),
          })
          if (!response.ok) throw new Error("Could not restore game")
          current = (await response.json()) as Position
          snapshots.push(current)
        }

        if (!controller.signal.aborted) {
          if (snapshots.length > 0) snapshots[snapshots.length - 1] = savedGame.position
          setPositions(snapshots)
          setPosition(savedGame.position)
          setHistory(savedGame.moves)
        }
      } catch {
        if (!controller.signal.aborted) {
          setError("Could not load the chess position.")
          toast("Could not load this game. Check your connection and try again.")
        }
      }
    }

    void loadPosition()
    return () => controller.abort()
  }, [gameId, startingFen, toast])

  useEffect(() => {
    if (!position || !botName || !botTurn || moving || (typeof viewPly === "number" && viewPly < history.length)) return
    if (botRequest.current) return
    const timer = window.setTimeout(async () => {
      botRequest.current = true
      try {
        const response = await fetch(`/api/bots/${botName}/move`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ fen: position.fen, history, starting_fen: startingFen }),
        })
        const result = (await response.json()) as { move?: string; detail?: unknown }
        if (!response.ok || !result.move || !position.legal_moves.includes(result.move)) {
          throw new Error(typeof result.detail === "string" ? result.detail : moveError)
        }
        botRequest.current = false
        await movePiece(
          { source: result.move.slice(0, 2), destination: result.move.slice(2, 4) },
          result.move[4] as PromotionPiece | undefined
        )
      } catch (caught) {
        const message = caught instanceof Error ? caught.message : moveError
        setError(message)
        toast(message)
      } finally {
        botRequest.current = false
      }
    }, 350)
    return () => window.clearTimeout(timer)
  }, [position, botTurn, botName, moving, viewPly, history, toast, movePiece])

  function canMoveFrom(square: string) {
    return legalMoves.some((move) => move.startsWith(square))
  }

  async function movePiece(move: Move, promoteTo?: PromotionPiece) {
    if (!position || moving) return

    setMoving(true)
    setError("")

    try {
      const response = await fetch(`/api/games/${gameId}/moves`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...move, promotion: promoteTo }),
      })
      const gameResult: {
        position?: Partial<Position>
        moves?: string[]
        san_moves?: string[]
        captures?: Array<string | null>
        pgn?: string
        detail?: unknown
      } = await response.json()
      const result = gameResult.position

      if (
        !response.ok ||
        !result ||
        typeof result.fen !== "string" ||
        !Array.isArray(result.legal_moves) ||
        typeof gameResult.pgn !== "string" ||
        typeof result.in_check !== "boolean" ||
        typeof result.game_over !== "boolean" ||
        typeof result.result !== "string"
      ) {
        const message = typeof gameResult.detail === "string" ? gameResult.detail : moveError
        setError(message)
        toast(message)
        return
      }

      setPosition({
        fen: result.fen,
        legal_moves: result.legal_moves,
        in_check: result.in_check,
        game_over: result.game_over,
        result: result.result,
        outcome: result.outcome ?? null,
      })
      const newHistory = [
        ...history,
        move.source + move.destination + (promoteTo ?? ""),
      ]
      const savedHistory = gameResult.moves ?? newHistory
      setHistory(savedHistory)
      setPositions((current) => [...current, result as Position])
      onHistoryChange?.(
        savedHistory,
        gameResult.san_moves ?? [],
        gameResult.captures ?? [],
        result as Position,
        gameResult.pgn
      )
      setSelectedSquare(null)
    } catch {
      setError(moveError)
      toast(moveError)
    } finally {
      setMoving(false)
    }
  }

  function chooseMove(source: string, destination: string) {
    if (shownPosition?.game_over || inputDisabled) return

    const move = { source, destination }
    const uci = source + destination

    if (legalMoves.includes(uci)) {
      void movePiece(move)
    } else if (legalMoves.some((legal) => legal.startsWith(uci))) {
      setPromotion(move)
    } else {
      setError(illegalMove)
      toast(illegalMove)
    }
  }

  function selectSquare(square: string) {
    if (inputDisabled) return

    setError("")
    if (square === selectedSquare) {
      setSelectedSquare(null)
    } else if (selectedSquare && legalDestinations.has(square)) {
      chooseMove(selectedSquare, square)
    } else if (canMoveFrom(square)) {
      setSelectedSquare(square)
    } else if (selectedSquare) {
      setError(illegalMove)
      toast(illegalMove)
    }
  }

  function startPointer(
    event: PointerEvent<HTMLButtonElement>,
    square: string,
    piece: string | undefined
  ) {
    if (
      inputDisabled ||
      gesture.current ||
      !event.isPrimary ||
      event.button !== 0
    )
      return

    event.currentTarget.setPointerCapture(event.pointerId)
    gesture.current = {
      id: event.pointerId,
      square,
      piece: canMoveFrom(square) ? piece : undefined,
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
      chooseMove(active.square, destination)
    } else if (!active.dragging && destination === active.square) {
      selectSquare(active.square)
    }
  }

  return (
    <div className="w-full max-w-[min(480px,calc(100dvh-10rem))]">
      <div
        aria-label="Chessboard"
        aria-busy={busy || moving}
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
            const legalDestination = legalDestinations.has(square)
            const checkedKing =
              shownPosition?.in_check &&
              piece?.toLowerCase() === "k" &&
              pieceColor(piece) === turn

            return (
              <button
                key={square}
                type="button"
                data-square={square}
                data-legal-destination={legalDestination || undefined}
                aria-label={
                  piece
                    ? `${square}, ${pieceColor(piece)} ${pieceNames[piece.toLowerCase()]}`
                    : `${square}, empty`
                }
                aria-description={
                  legalDestination ? "Legal destination" : undefined
                }
                aria-pressed={selected}
                aria-disabled={inputDisabled}
                className="relative min-h-0 min-w-0 cursor-pointer focus-visible:z-10 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-blue-700 aria-pressed:bg-blue-500/30 data-[legal-destination=true]:bg-blue-500/40"
                style={
                  checkedKing
                    ? { backgroundColor: "rgb(248 113 113 / 55%)" }
                    : undefined
                }
                onPointerDown={(event) => startPointer(event, square, piece)}
                onClick={(event) => {
                  // Pointer clicks are handled on release. This also lets the buttons work from the keyboard.
                  if (event.detail === 0 && !gesture.current)
                    selectSquare(square)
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
      {!shownPosition && !error ? (
        <p role="status" className="mt-3 text-sm text-muted-foreground">
          Loading game…
        </p>
      ) : null}
      {promotion ? (
        <PromotionDialog
          white={sideToMove === "w"}
          onCancel={() => setPromotion(null)}
          onChoose={(piece) => {
            setPromotion(null)
            void movePiece(promotion, piece)
          }}
        />
      ) : null}
    </div>
  )
}

function PromotionDialog({
  white,
  onCancel,
  onChoose,
}: {
  white: boolean
  onCancel: () => void
  onChoose: (piece: PromotionPiece) => void
}) {
  const dialog = useRef<HTMLDialogElement>(null)

  useEffect(() => {
    const element = dialog.current
    element?.showModal()
    return () => element?.close()
  }, [])

  return (
    <dialog
      ref={dialog}
      aria-label="Promote pawn"
      className="fixed inset-0 m-auto w-80 max-w-[calc(100vw-2rem)] rounded-lg border bg-background p-4 text-foreground shadow-lg backdrop:bg-black/50"
      onCancel={(event) => {
        event.preventDefault()
        onCancel()
      }}
    >
      <h2 className="font-semibold">Promote pawn</h2>
      <div className="my-4 grid grid-cols-4 gap-1">
        {promotionPieces.map((piece) => (
          <Button
            key={piece}
            variant="outline"
            className="h-auto flex-col p-2 capitalize"
            onClick={() => onChoose(piece)}
          >
            <img
              src={`/api/pieces/${white ? piece.toUpperCase() : piece}.svg`}
              alt=""
              width={32}
              height={32}
            />
            {pieceNames[piece]}
          </Button>
        ))}
      </div>
      <Button variant="ghost" onClick={onCancel}>
        Cancel
      </Button>
    </dialog>
  )
}
