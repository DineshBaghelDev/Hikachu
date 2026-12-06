import { useEffect, useRef, useState } from "react"
import { ChartNoAxesColumnIncreasing, Plus, Trophy, X } from "lucide-react"

import { BotAnalytics } from "@/components/BotAnalytics"
import { Chessboard } from "@/components/Chessboard"
import { BoardEditor, initialFen } from "@/components/BoardEditor"
import { GameList } from "@/components/GameList"
import { Tournaments } from "@/components/Tournaments"
import { Button } from "@/components/ui/button"
import { useToast } from "@/components/ui/toast"
import { BOT_NAMES, botName, playerName, type Player } from "@/lib/players"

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
  starting_fen: string
  moves: string[]
  san_moves: string[]
  captures: Array<string | null>
  position: PositionSummary
}
type Page = "games" | "analytics" | "tournaments" | "game"

function currentPath() {
  return window.location.pathname.replace(/^\/+|\/+$/g, "")
}

function pageFromPath(): Page {
  const path = currentPath()
  if (path === "analytics" || path === "tournaments") return path
  return path ? "game" : "games"
}

function gameIdFromPath() {
  if (pageFromPath() !== "game") return ""
  try {
    return decodeURIComponent(currentPath())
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
  const [page, setPage] = useState<Page>(pageFromPath)
  const [routeId, setRouteId] = useState(gameIdFromPath)
  // Only the open game is loaded in full; the list pages fetch small summaries.
  const [loaded, setLoaded] = useState<{ id: string; game: Game | null } | null>(null)
  const [reloadGame, setReloadGame] = useState(0)
  const [dialogOpen, setDialogOpen] = useState(false)
  const [white, setWhite] = useState<Player>("human")
  const [black, setBlack] = useState<Player>("human")
  const [startingFen, setStartingFen] = useState(initialFen)
  const [reviewPly, setReviewPly] = useState<number | null>(null)
  const [creatingGame, setCreatingGame] = useState(false)
  const dialog = useRef<HTMLDialogElement>(null)
  const toast = useToast()
  const activeGame = routeId && loaded?.id === routeId ? loaded.game : null
  const gameFailed = Boolean(routeId) && loaded?.id === routeId && loaded.game === null

  function showRoute() {
    setPage(pageFromPath())
    setRouteId(gameIdFromPath())
    setLoaded(null)
    setReviewPly(null)
  }

  function navigate(path: string) {
    window.history.pushState(null, "", path)
    showRoute()
  }

  useEffect(() => {
    window.addEventListener("popstate", showRoute)
    return () => window.removeEventListener("popstate", showRoute)
  }, [])

  useEffect(() => {
    if (!routeId) return
    const controller = new AbortController()
    fetch(`/api/games/${encodeURIComponent(routeId)}`, { signal: controller.signal })
      .then(async (response) => {
        if (response.status === 404) {
          window.history.replaceState(null, "", "/")
          showRoute()
          toast("That game no longer exists.")
          return
        }
        if (!response.ok) throw new Error("Could not load game")
        const game = (await response.json()) as Game
        setLoaded({ id: routeId, game })
        setReviewPly(game.moves.length)
      })
      .catch(() => {
        if (controller.signal.aborted) return
        setLoaded({ id: routeId, game: null })
        toast("Could not connect to the game server.")
      })
    return () => controller.abort()
  }, [routeId, reloadGame, toast])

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
        body: JSON.stringify({ white, black, fen: startingFen }),
      })
      if (!response.ok) {
        const result = await response.json() as { detail?: unknown }
        throw new Error(typeof result.detail === "string" ? result.detail : "Could not start game")
      }
      const game = (await response.json()) as Game
      navigate(`/${game.id}`)
      setDialogOpen(false)
    } catch (caught) {
      toast(caught instanceof Error ? caught.message : "Could not start the game. Check that the backend is running.")
    } finally {
      setCreatingGame(false)
    }
  }

  function saveMoves(moves: string[], sanMoves: string[], captures: Array<string | null>, position: PositionSummary, pgn: string) {
    setLoaded((current) => current?.game ? { ...current, game: { ...current.game, moves, san_moves: sanMoves, captures, position, pgn } } : current)
    setReviewPly(moves.length)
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

  const navLink = (path: string, target: Page, label: React.ReactNode) => <a href={path} onClick={(event) => { event.preventDefault(); navigate(path) }} aria-current={page === target ? "page" : undefined} className={`flex items-center gap-2 rounded-md px-3 py-2 text-sm ${page === target ? (target === "games" ? "text-white" : "text-[#c5e49c]") : "text-[#999c94] hover:text-white"}`}>{label}</a>

  return (
    <main className={`${activeGame ? "h-dvh overflow-hidden" : "min-h-screen"} px-5 py-6 text-[#e9e9e6] sm:px-8 lg:px-12`}>
      <div className={`mx-auto max-w-[1360px] ${activeGame ? "flex h-full flex-col" : ""}`}>
        <header className={`${activeGame ? "mb-3 shrink-0" : "mb-8"} flex items-center justify-between border-b border-white/10 pb-5`}>
          <a href="/" onClick={(event) => { event.preventDefault(); navigate("/") }} className="font-heading text-lg font-semibold tracking-tight text-white">Hikachu</a>
          {!activeGame && <nav aria-label="Main navigation" className="flex items-center gap-1">{navLink("/", "games", "Games")}{navLink("/analytics", "analytics", <><ChartNoAxesColumnIncreasing size={15} /> Bot analytics</>)}{navLink("/tournaments", "tournaments", <><Trophy size={15} /> Tournaments</>)}</nav>}
          {activeGame && <Button variant="outline" size="sm" onClick={() => setDialogOpen(true)} className="gap-2 border-white/15 bg-transparent text-[#d8d9d4] hover:bg-white/10 hover:text-white"><Plus size={15} /> New game</Button>}
        </header>

        {page === "game" && !activeGame ? (
          <div className="flex flex-wrap items-center gap-3 py-8">
            <p role={gameFailed ? "alert" : "status"} className="text-sm text-[#999c94]">{gameFailed ? "Could not load this game." : "Loading game…"}</p>
            {gameFailed && <Button variant="outline" onClick={() => { setLoaded(null); setReloadGame((value) => value + 1) }} className="border-white/15 bg-transparent text-[#e9e9e6] hover:bg-white/10">Retry</Button>}
          </div>
        ) : page === "tournaments" ? (
          <Tournaments bots={BOT_NAMES.map((bot) => ({ value: bot, label: playerName(bot, "Human") }))} onOpenGame={(gameId) => navigate(`/${encodeURIComponent(gameId)}`)} />
        ) : page === "analytics" ? (
          <BotAnalytics />
        ) : !activeGame ? (
          <section>
            <div className="mb-7 flex items-center justify-between gap-4">
              <div><h1 className="font-heading text-3xl font-semibold tracking-tight text-white">Games</h1><p className="mt-1 text-sm text-[#999c94]">Review your results and find a game.</p></div>
              <Button onClick={() => setDialogOpen(true)} className="h-10 gap-2 rounded-lg bg-[#a7c87b] px-4 font-medium text-[#182015] hover:bg-[#b6d58b]"><Plus size={16} /> New game</Button>
            </div>
            <GameList onOpen={(gameId) => navigate(`/${encodeURIComponent(gameId)}`)} onNew={() => setDialogOpen(true)} />
          </section>
        ) : (
          <section className="flex min-h-0 flex-1 flex-col">
            <div className="grid min-h-0 flex-1 grid-rows-[auto_minmax(0,1fr)] items-stretch gap-3 xl:grid-cols-[minmax(0,1fr)_280px] xl:grid-rows-1 xl:gap-8">
              <div className="min-h-0 min-w-0 py-1">
                <div className="mx-auto max-w-[660px]">
                  <div className="mb-3 flex min-h-6 items-center justify-between gap-3 text-sm"><div className="flex min-w-0 items-center gap-2"><span className="truncate">{playerName(activeGame.black, "Player 2")}</span><CapturedPieces pieces={blackCaptured} advantage={blackAdvantage} owner="Black" /></div><span className="shrink-0 text-xs text-[#858981]">Black</span></div>
                  <Chessboard key={activeGame.id} gameId={activeGame.id} startingFen={activeGame.starting_fen} initialHistory={activeGame.moves} viewPly={shownPly} whiteBot={botName(activeGame.white)} blackBot={botName(activeGame.black)} onHistoryChange={saveMoves} />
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

      <dialog ref={dialog} aria-labelledby="new-game-title" className="fixed inset-0 m-auto max-h-[calc(100dvh-2rem)] w-[min(540px,calc(100vw-2rem))] overflow-y-auto rounded-xl border border-white/10 bg-[#1b1d1a] p-0 text-[#e9e9e6] shadow-2xl backdrop:bg-black/70" onCancel={(event) => { event.preventDefault(); setDialogOpen(false) }}>
        <div className="p-6"><div className="mb-6 flex items-center justify-between"><h2 id="new-game-title" className="text-lg font-semibold text-white">New game</h2><button aria-label="Close" onClick={() => setDialogOpen(false)} className="text-[#92958d] hover:text-white"><X size={18} /></button></div><div className="space-y-4"><PlayerSelect label="White" value={white} onChange={setWhite} /><PlayerSelect label="Black" value={black} onChange={setBlack} /></div><details className="mt-5 rounded-lg border border-white/10 bg-[#151613] p-3"><summary className="cursor-pointer text-sm font-medium text-white">Custom position</summary><div className="pt-4"><BoardEditor fen={startingFen} onChange={setStartingFen} /></div></details><Button onClick={startGame} disabled={creatingGame} className="mt-6 h-10 w-full rounded-lg bg-[#a7c87b] font-medium text-[#182015] hover:bg-[#b6d58b]">{creatingGame ? "Starting…" : "Start game"}</Button></div>
      </dialog>
    </main>
  )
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
  return <label className="block"><span className="mb-2 block text-sm text-[#b8bbb3]">{label}</span><select value={value} onChange={(event) => onChange(event.target.value as Player)} className="h-10 w-full rounded-lg border border-white/10 bg-[#121311] px-3 text-sm text-[#e9e9e6] outline-none focus:border-[#a7c87b]/60"><option value="human">Human</option>{BOT_NAMES.map((bot) => <option key={bot} value={bot}>{playerName(bot, "Human")}</option>)}</select></label>
}

export { App }
