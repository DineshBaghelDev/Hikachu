import { useEffect, useRef, useState } from "react"
import { Copy, Plus, X } from "lucide-react"

import { Chessboard } from "@/components/Chessboard"
import { Button } from "@/components/ui/button"
import { useToast } from "@/components/ui/toast"

type Player = "human" | "bot" | "random" | "greedy_dumbo" | "smart_greedy_dumbo" | "jumbo"
type BotName = "random" | "greedy_dumbo" | "smart_greedy_dumbo" | "jumbo"
type PositionSummary = {
  game_over: boolean
  result: string
  outcome: string | null
}
type Game = {
  id: string
  white: Player
  black: Player
  created_at: string
  pgn: string
  moves: string[]
  san_moves: string[]
  captures: Array<string | null>
  position: PositionSummary
}

function gameIdFromPath() {
  const path = window.location.pathname.replace(/^\/+|\/+$/g, "")
  try {
    return path ? decodeURIComponent(path) : ""
  } catch {
    return ""
  }
}
const PIECE_VALUES: Record<string, number> = { p: 1, n: 3, b: 3, r: 5, q: 9 }
const PIECE_NAMES: Record<string, string> = {
  p: "pawn",
  n: "knight",
  b: "bishop",
  r: "rook",
  q: "queen",
}

function App() {
  const [games, setGames] = useState<Game[]>([])
  const [activeGame, setActiveGame] = useState<Game | null>(null)
  const [routeId, setRouteId] = useState(gameIdFromPath)
  const [dialogOpen, setDialogOpen] = useState(false)
  const [white, setWhite] = useState<Player>("human")
  const [black, setBlack] = useState<Player>("human")
  const [reviewPly, setReviewPly] = useState<number | null>(null)
  const [gamesLoading, setGamesLoading] = useState(true)
  const [gamesLoadFailed, setGamesLoadFailed] = useState(false)
  const [creatingGame, setCreatingGame] = useState(false)
  const [reloadGames, setReloadGames] = useState(0)
  const dialog = useRef<HTMLDialogElement>(null)
  const toast = useToast()

  useEffect(() => {
    const controller = new AbortController()
    fetch("/api/games", { signal: controller.signal })
      .then(async (response) => {
        if (!response.ok) throw new Error("Could not load games")
        setGames((await response.json()) as Game[])
        setGamesLoadFailed(false)
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setGamesLoadFailed(true)
          toast("Could not connect to the game server.")
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setGamesLoading(false)
      })
    return () => controller.abort()
  }, [reloadGames, toast])

  useEffect(() => {
    function onPopState() {
      setRouteId(gameIdFromPath())
    }
    window.addEventListener("popstate", onPopState)
    return () => window.removeEventListener("popstate", onPopState)
  }, [])

  useEffect(() => {
    if (!routeId) {
      setActiveGame(null)
      setReviewPly(null)
      return
    }

    const game = games.find((entry) => entry.id === routeId)
    if (game) {
      setActiveGame(game)
      setReviewPly(game.moves.length)
    } else if (!gamesLoading && !gamesLoadFailed) {
      window.history.replaceState(null, "", "/")
      setRouteId("")
    }
  }, [games, routeId, gamesLoading, gamesLoadFailed])

  useEffect(() => {
    const element = dialog.current
    if (!element) return
    if (dialogOpen && !element.open) element.showModal()
    if (!dialogOpen && element.open) element.close()
  }, [dialogOpen])

  async function startGame() {
    setCreatingGame(true)
    try {
      const response = await fetch("/api/games", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ white, black }),
      })
      if (!response.ok) throw new Error("Could not start game")
      const game = (await response.json()) as Game
      setGames((current) => [game, ...current.filter((entry) => entry.id !== game.id)])
      window.history.pushState(null, "", `/${game.id}`)
      setRouteId(game.id)
      setDialogOpen(false)
    } catch {
      toast("Could not start the game. Check that the backend is running.")
    } finally {
      setCreatingGame(false)
    }
  }

  function saveMoves(moves: string[], sanMoves: string[], captures: Array<string | null>, position: PositionSummary, pgn: string) {
    if (!activeGame) return
    const updated = { ...activeGame, moves, san_moves: sanMoves, captures, position, pgn }
    setActiveGame(updated)
    setReviewPly(moves.length)
    setGames((current) => current.map((game) => game.id === updated.id ? updated : game))
  }

  async function copyPgn(game: Game) {
    try {
      await navigator.clipboard.writeText(game.pgn)
      toast("PGN copied.")
    } catch {
      toast("Could not copy PGN. Check clipboard permissions.")
    }
  }

  function openGame(game: Game) {
    window.history.pushState(null, "", `/${game.id}`)
    setRouteId(game.id)
  }

  const shownPly = reviewPly ?? activeGame?.moves.length ?? 0
  const captureEvents = activeGame?.captures.slice(0, shownPly) ?? []
  const whiteCaptured = captureEvents.filter((piece) => piece !== null && piece === piece.toLowerCase()).map((piece) => piece!.toLowerCase())
  const blackCaptured = captureEvents.filter((piece) => piece !== null && piece === piece.toUpperCase()).map((piece) => piece!.toLowerCase())
  const whiteAdvantage = pieceValue(whiteCaptured) - pieceValue(blackCaptured)
  const blackAdvantage = -whiteAdvantage

  useEffect(() => {
    if (!activeGame || dialogOpen) return
    const moveCount = activeGame.moves.length

    function handleKeyDown(event: KeyboardEvent) {
      if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return
      if (event.target instanceof HTMLElement && event.target.closest("input, textarea, select, [contenteditable='true']")) return
      event.preventDefault()
      const direction = event.key === "ArrowLeft" ? -1 : 1
      setReviewPly((ply) =>
        Math.max(0, Math.min(moveCount, (ply ?? moveCount) + direction))
      )
    }

    window.addEventListener("keydown", handleKeyDown)
    return () => window.removeEventListener("keydown", handleKeyDown)
  }, [activeGame, dialogOpen])

  return (
    <main className={`${activeGame ? "h-dvh overflow-hidden" : "min-h-screen"} px-5 py-6 text-[#e9e9e6] sm:px-8 lg:px-12`}>
      <div className={`mx-auto max-w-[1360px] ${activeGame ? "flex h-full flex-col" : ""}`}>
        <header className={`${activeGame ? "mb-3 shrink-0" : "mb-10"} flex items-center justify-between border-b border-white/10 pb-5`}>
          <a href="/" onClick={(event) => { event.preventDefault(); window.history.pushState(null, "", "/"); setRouteId("") }} className="font-heading text-lg font-semibold tracking-tight text-white">Hikachu</a>
          {activeGame && <Button variant="outline" size="sm" onClick={() => setDialogOpen(true)} className="gap-2 border-white/15 bg-transparent text-[#d8d9d4] hover:bg-white/10 hover:text-white"><Plus size={15} /> New game</Button>}
        </header>

        {routeId && (gamesLoading || gamesLoadFailed) ? (
          <div className="flex flex-wrap items-center gap-3 py-8">
            <p role={gamesLoading ? "status" : "alert"} className="text-sm text-[#999c94]">{gamesLoading ? "Loading game…" : "Could not load this game."}</p>
            {gamesLoadFailed && <Button variant="outline" onClick={() => { setGamesLoading(true); setReloadGames((value) => value + 1) }} className="border-white/15 bg-transparent text-[#e9e9e6] hover:bg-white/10">Retry</Button>}
          </div>
        ) : !activeGame ? (
          <section>
            <div className="mb-7 flex items-center justify-between gap-4">
              <h1 className="font-heading text-3xl font-semibold tracking-tight text-white">Games</h1>
              <Button onClick={() => setDialogOpen(true)} className="h-10 gap-2 rounded-lg bg-[#a7c87b] px-4 font-medium text-[#182015] hover:bg-[#b6d58b]"><Plus size={16} /> New game</Button>
            </div>
            {gamesLoading ? (
              <p role="status" className="py-8 text-sm text-[#999c94]">Loading games…</p>
            ) : gamesLoadFailed && games.length === 0 ? (
              <div className="flex flex-wrap items-center gap-3 py-8">
                <p className="text-sm text-[#999c94]">The game list is unavailable.</p>
                <Button variant="outline" onClick={() => { setGamesLoading(true); setReloadGames((value) => value + 1) }} className="border-white/15 bg-transparent text-[#e9e9e6] hover:bg-white/10">Retry</Button>
              </div>
            ) : games.length === 0 ? (
              <div className="flex min-h-[220px] flex-col items-start justify-center border-y border-white/10">
                <p className="text-sm text-[#999c94]">No games yet</p>
                <Button variant="outline" onClick={() => setDialogOpen(true)} className="mt-4 border-white/15 bg-transparent text-[#e9e9e6] hover:bg-white/10">Start a game</Button>
              </div>
            ) : (
              <div className="divide-y divide-white/10 border-y border-white/10">
                {games.map((game) => (
                  <div key={game.id} className="flex items-center gap-2">
                    <button onClick={() => openGame(game)} className="grid min-w-0 flex-1 grid-cols-[minmax(0,1fr)_auto] items-center gap-3 py-4 text-left transition hover:bg-white/[0.03] focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-[#a7c87b] sm:grid-cols-[minmax(0,1fr)_130px_100px_140px]">
                      <span className="min-w-0">
                        <span className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1 font-medium text-white">
                          <span>{playerName(game.white, "Human")} <span className="rounded bg-white/10 px-1.5 py-0.5 text-[10px] font-medium text-[#eeeee9]">White</span></span>
                          <span className="text-[#777a73]">vs</span>
                          <span>{playerName(game.black, "Human")} <span className="rounded bg-[#a7c87b]/15 px-1.5 py-0.5 text-[10px] font-medium text-[#c5e49c]">Black</span></span>
                        </span>
                        <span className="mt-1 block font-mono text-xs text-[#858981]">{game.id.slice(0, 8)}</span>
                      </span>
                      <span className={`text-right text-xs ${gameStatus(game).tone}`}>{gameStatus(game).label}</span>
                      <span className="hidden text-right text-xs text-[#999c94] sm:block">{Math.ceil(game.moves.length / 2)} moves</span>
                      <span className="hidden text-right text-xs text-[#858981] sm:block">{new Date(game.created_at).toLocaleDateString()}</span>
                    </button>
                    <Button variant="ghost" size="icon-sm" aria-label={`Copy PGN for ${game.id.slice(0, 8)}`} title="Copy PGN" onClick={() => void copyPgn(game)} className="text-[#999c94] hover:bg-white/10 hover:text-white">
                      <Copy size={15} />
                    </Button>
                  </div>
                ))}
              </div>
            )}
          </section>
        ) : (
          <section className="flex min-h-0 flex-1 flex-col">
            <div className="grid min-h-0 flex-1 grid-rows-[auto_minmax(0,1fr)] items-stretch gap-3 xl:grid-cols-[minmax(0,1fr)_280px] xl:grid-rows-1 xl:gap-8">
              <div className="min-h-0 min-w-0 py-1">
                <div className="mx-auto max-w-[660px]">
                  <div className="mb-3 flex min-h-6 items-center justify-between gap-3 text-sm"><div className="flex min-w-0 items-center gap-2"><span className="truncate">{playerName(activeGame.black, "Player 2")}</span><CapturedPieces pieces={blackCaptured} advantage={blackAdvantage} owner="Black" /></div><span className="shrink-0 text-xs text-[#858981]">Black</span></div>
                  <Chessboard key={activeGame.id} gameId={activeGame.id} initialHistory={activeGame.moves} viewPly={shownPly} whiteBot={botName(activeGame.white)} blackBot={botName(activeGame.black)} onHistoryChange={saveMoves} />
                  <div className="mt-3 flex min-h-6 items-center justify-between gap-3 text-sm"><div className="flex min-w-0 items-center gap-2"><span className="truncate">{playerName(activeGame.white, "Player 1")}</span><CapturedPieces pieces={whiteCaptured} advantage={whiteAdvantage} owner="White" /></div><span className="shrink-0 text-xs text-[#858981]">White</span></div>
                </div>
              </div>
              <aside className="flex min-h-0 flex-col overflow-hidden border-t border-white/10 pt-3 xl:border-l xl:border-t-0 xl:pl-6 xl:pt-2">
                <h2 className="mb-3 text-sm font-medium text-white">Moves</h2>
                {activeGame.moves.length > 0 && <div className="mb-1 grid grid-cols-[2rem_1fr_1fr] gap-1 px-1 text-xs text-[#777a73]"><span /><span>White</span><span>Black</span></div>}
                {activeGame.moves.length === 0 ? <p className="text-sm text-[#858981]">No moves yet</p> : <ol className="min-h-0 flex-1 space-y-1 overflow-y-auto overscroll-contain pr-1">{Array.from({ length: Math.ceil(activeGame.moves.length / 2) }, (_, moveIndex) => {
                  const whitePly = moveIndex * 2
                  const blackPly = whitePly + 1
                  return <li key={moveIndex} className="grid grid-cols-[2rem_1fr_1fr] items-center gap-1 rounded-md px-1">
                    <span className="text-xs text-[#777a73]">{moveIndex + 1}.</span>
                    {[whitePly, blackPly].map((ply) => {
                      const move = activeGame.moves[ply]
                      if (!move) return <span key={ply} />
                      return <button key={ply} onClick={() => setReviewPly(ply + 1)} aria-label={`${moveIndex + 1}${ply % 2 ? "..." : "."} ${activeGame.san_moves[ply] ?? `${move.slice(0, 2)} to ${move.slice(2, 4)}`}`} aria-current={shownPly === ply + 1 ? "step" : undefined} className={`min-h-11 rounded-md px-2 text-left text-sm ${shownPly === ply + 1 ? "bg-[#a7c87b]/15 text-[#c5e49c]" : "text-[#b8bbb3] hover:bg-white/5"}`}>
                        {activeGame.san_moves[ply] ?? `${move.slice(0, 2)} → ${move.slice(2, 4)}`}
                      </button>
                    })}
                  </li>
                })}</ol>}
              </aside>
            </div>
          </section>
        )}
      </div>

      <dialog ref={dialog} aria-labelledby="new-game-title" className="fixed inset-0 m-auto max-h-[calc(100dvh-2rem)] w-[min(400px,calc(100vw-2rem))] overflow-y-auto rounded-xl border border-white/10 bg-[#1b1d1a] p-0 text-[#e9e9e6] shadow-2xl backdrop:bg-black/70" onCancel={(event) => { event.preventDefault(); setDialogOpen(false) }}>
        <div className="p-6"><div className="mb-6 flex items-center justify-between"><h2 id="new-game-title" className="text-lg font-semibold text-white">New game</h2><button aria-label="Close" onClick={() => setDialogOpen(false)} className="text-[#92958d] hover:text-white"><X size={18} /></button></div><div className="space-y-4"><PlayerSelect label="White" value={white} onChange={setWhite} /><PlayerSelect label="Black" value={black} onChange={setBlack} /></div><Button onClick={startGame} disabled={creatingGame} className="mt-6 h-10 w-full rounded-lg bg-[#a7c87b] font-medium text-[#182015] hover:bg-[#b6d58b]">{creatingGame ? "Starting…" : "Start game"}</Button></div>
      </dialog>
    </main>
  )
}

function playerName(player: Player, human: string) {
  if (player === "human") return human
  if (player === "random") return "Random"
  if (player === "greedy_dumbo") return "Greedy Dumbo"
  if (player === "smart_greedy_dumbo") return "Smart Greedy Dumbo"
  return player === "jumbo" ? "Jumbo" : "Bot"
}

function botName(player: Player): BotName | undefined {
  return player === "random" || player === "greedy_dumbo" || player === "smart_greedy_dumbo" || player === "jumbo"
    ? player
    : undefined
}

function gameStatus(game: Game) {
  if (!game.position.game_over) return { label: "In progress", tone: "text-[#c5e49c]" }
  const outcome = game.position.outcome?.replace(/[.]$/, "")
  const winner = game.position.result === "1-0"
    ? `${playerName(game.white, "Human")} (White) won`
    : game.position.result === "0-1"
      ? `${playerName(game.black, "Human")} (Black) won`
      : null
  if (winner) return { label: outcome?.startsWith("Checkmate") ? `Checkmate · ${winner}` : winner, tone: "text-[#e9e9e6]" }
  return { label: outcome ?? "Draw", tone: "text-[#bfc4bb]" }
}

function pieceValue(pieces: string[]) {
  return pieces.reduce((total, piece) => total + (PIECE_VALUES[piece] ?? 0), 0)
}

function CapturedPieces({ pieces, advantage, owner }: { pieces: string[]; advantage: number; owner: string }) {
  if (pieces.length === 0 && advantage <= 0) return null
  const order = ["q", "r", "b", "n", "p"]
  const sorted = [...pieces].sort((a, b) => order.indexOf(a) - order.indexOf(b))
  const label = `${owner} captured ${pieces.length ? pieces.map((piece) => PIECE_NAMES[piece] ?? "piece").join(", ") : "no pieces"}${advantage > 0 ? `, material advantage ${advantage}` : ""}`
  return <span role="img" aria-label={label} className="flex min-w-0 items-center gap-1">
    <span aria-hidden="true" className="flex min-w-0 items-center -space-x-0.5">
      {sorted.map((piece, index) => <img key={`${piece}-${index}`} src={`/api/pieces/${piece.toUpperCase()}.svg`} alt="" className="size-4 shrink-0 object-contain brightness-0 invert-[0.78]" />)}
    </span>
    {advantage > 0 && <span className="shrink-0 text-xs text-[#a7c87b]">+{advantage}</span>}
  </span>
}

function PlayerSelect({ label, value, onChange }: { label: string; value: Player; onChange: (player: Player) => void }) {
  return <label className="block"><span className="mb-2 block text-sm text-[#b8bbb3]">{label}</span><select value={value} onChange={(event) => onChange(event.target.value as Player)} className="h-10 w-full rounded-lg border border-white/10 bg-[#121311] px-3 text-sm text-[#e9e9e6] outline-none focus:border-[#a7c87b]/60"><option value="human">Human</option><option value="random">Random</option><option value="greedy_dumbo">Greedy Dumbo</option><option value="smart_greedy_dumbo">Smart Greedy Dumbo</option><option value="jumbo">Jumbo</option></select></label>
}

export { App }
