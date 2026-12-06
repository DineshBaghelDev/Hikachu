import { useEffect, useRef, useState } from "react"
import { ChartNoAxesColumnIncreasing, Copy, Plus, Search, SlidersHorizontal, Trophy, X } from "lucide-react"

import { Chessboard } from "@/components/Chessboard"
import { BoardEditor, initialFen } from "@/components/BoardEditor"
import { Tournaments } from "@/components/Tournaments"
import { Button } from "@/components/ui/button"
import { useToast } from "@/components/ui/toast"

type Player = "human" | "bot" | "random" | "greedy_dumbo" | "smart_greedy_dumbo" | "jumbo" | "gotham" | "grandpa_gotham" | "sir_castlot" | "auntie_horizon"
type BotName = "random" | "greedy_dumbo" | "smart_greedy_dumbo" | "jumbo" | "gotham" | "grandpa_gotham" | "sir_castlot" | "auntie_horizon"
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
type GameStatusFilter = "all" | "active" | "finished"
type GameDateFilter = "all" | "7" | "30"
type GameSort = "newest" | "oldest" | "longest"

function gameIdFromPath() {
  const path = window.location.pathname.replace(/^\/+|\/+$/g, "")
  if (path === "analytics" || path === "tournaments") return ""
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
  const [analyticsPage, setAnalyticsPage] = useState(window.location.pathname.replace(/^\/+|\/+$/g, "") === "analytics")
  const [tournamentsPage, setTournamentsPage] = useState(window.location.pathname.replace(/^\/+|\/+$/g, "") === "tournaments")
  const [dialogOpen, setDialogOpen] = useState(false)
  const [white, setWhite] = useState<Player>("human")
  const [black, setBlack] = useState<Player>("human")
  const [startingFen, setStartingFen] = useState(initialFen)
  const [reviewPly, setReviewPly] = useState<number | null>(null)
  const [gamesLoading, setGamesLoading] = useState(true)
  const [gamesLoadFailed, setGamesLoadFailed] = useState(false)
  const [creatingGame, setCreatingGame] = useState(false)
  const [reloadGames, setReloadGames] = useState(0)
  const [gameSearch, setGameSearch] = useState("")
  const [gameStatusFilter, setGameStatusFilter] = useState<GameStatusFilter>("all")
  const [gameDateFilter, setGameDateFilter] = useState<GameDateFilter>("all")
  const [gameSort, setGameSort] = useState<GameSort>("newest")
  const [gamePlayerFilter, setGamePlayerFilter] = useState("all")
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
      setAnalyticsPage(window.location.pathname.replace(/^\/+|\/+$/g, "") === "analytics")
      setTournamentsPage(window.location.pathname.replace(/^\/+|\/+$/g, "") === "tournaments")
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

  function openTournamentGame(gameId: string) {
    // Tournament games are saved on the server, so reload the list before opening one.
    setGamesLoading(true)
    setReloadGames((value) => value + 1)
    window.history.pushState(null, "", `/${encodeURIComponent(gameId)}`)
    setTournamentsPage(false)
    setRouteId(gameId)
  }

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
      setGames((current) => [game, ...current.filter((entry) => entry.id !== game.id)])
      window.history.pushState(null, "", `/${game.id}`)
      setRouteId(game.id)
      setDialogOpen(false)
    } catch (caught) {
      toast(caught instanceof Error ? caught.message : "Could not start the game. Check that the backend is running.")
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

  const filteredGames = filterGames(games, {
    search: gameSearch,
    status: gameStatusFilter,
    date: gameDateFilter,
    sort: gameSort,
    player: gamePlayerFilter,
  })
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
        <header className={`${activeGame ? "mb-3 shrink-0" : "mb-8"} flex items-center justify-between border-b border-white/10 pb-5`}>
          <a href="/" onClick={(event) => { event.preventDefault(); window.history.pushState(null, "", "/"); setRouteId(""); setAnalyticsPage(false); setTournamentsPage(false) }} className="font-heading text-lg font-semibold tracking-tight text-white">Hikachu</a>
          {!activeGame && <nav aria-label="Main navigation" className="flex items-center gap-1"><a href="/" onClick={(event) => { event.preventDefault(); window.history.pushState(null, "", "/"); setRouteId(""); setAnalyticsPage(false); setTournamentsPage(false) }} aria-current={!analyticsPage && !tournamentsPage ? "page" : undefined} className={`rounded-md px-3 py-2 text-sm ${!analyticsPage && !tournamentsPage ? "text-white" : "text-[#999c94] hover:text-white"}`}>Games</a><a href="/analytics" onClick={(event) => { event.preventDefault(); window.history.pushState(null, "", "/analytics"); setRouteId(""); setAnalyticsPage(true); setTournamentsPage(false) }} aria-current={analyticsPage ? "page" : undefined} className={`flex items-center gap-2 rounded-md px-3 py-2 text-sm ${analyticsPage ? "text-[#c5e49c]" : "text-[#999c94] hover:text-white"}`}><ChartNoAxesColumnIncreasing size={15} /> Bot analytics</a><a href="/tournaments" onClick={(event) => { event.preventDefault(); window.history.pushState(null, "", "/tournaments"); setRouteId(""); setAnalyticsPage(false); setTournamentsPage(true) }} aria-current={tournamentsPage ? "page" : undefined} className={`flex items-center gap-2 rounded-md px-3 py-2 text-sm ${tournamentsPage ? "text-[#c5e49c]" : "text-[#999c94] hover:text-white"}`}><Trophy size={15} /> Tournaments</a></nav>}
          {activeGame && <Button variant="outline" size="sm" onClick={() => setDialogOpen(true)} className="gap-2 border-white/15 bg-transparent text-[#d8d9d4] hover:bg-white/10 hover:text-white"><Plus size={15} /> New game</Button>}
        </header>

        {(routeId || analyticsPage) && (gamesLoading || gamesLoadFailed) ? (
          <div className="flex flex-wrap items-center gap-3 py-8">
            <p role={gamesLoading ? "status" : "alert"} className="text-sm text-[#999c94]">{gamesLoading ? "Loading games…" : analyticsPage ? "Could not load bot analytics." : "Could not load this game."}</p>
            {gamesLoadFailed && <Button variant="outline" onClick={() => { setGamesLoading(true); setReloadGames((value) => value + 1) }} className="border-white/15 bg-transparent text-[#e9e9e6] hover:bg-white/10">Retry</Button>}
          </div>
        ) : !activeGame && tournamentsPage ? (
          <Tournaments bots={BOT_NAMES.map((bot) => ({ value: bot, label: playerName(bot, "Human") }))} onOpenGame={openTournamentGame} />
        ) : !activeGame && analyticsPage ? (
          <BotAnalytics games={games} />
        ) : !activeGame ? (
          <section>
            <div className="mb-7 flex items-center justify-between gap-4">
              <div><h1 className="font-heading text-3xl font-semibold tracking-tight text-white">Games</h1><p className="mt-1 text-sm text-[#999c94]">Review your results and find a game.</p></div>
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
              <>
                <section aria-label="Filter games" className="mb-4 rounded-xl border border-white/10 bg-[#181a17] p-3 sm:p-4">
                  <div className="mb-3 flex items-center gap-2 text-xs font-medium text-[#b8bbb3]"><SlidersHorizontal size={14} /> Filters</div>
                  <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-[minmax(220px,1fr)_160px_170px_170px]">
                    <label className="relative"><span className="sr-only">Search games</span><Search size={15} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-[#858981]" /><input value={gameSearch} onChange={(event) => setGameSearch(event.target.value)} placeholder="Search player or game ID" className="h-10 w-full rounded-lg border border-white/10 bg-[#121311] pl-9 pr-3 text-sm text-[#e9e9e6] placeholder:text-[#6f726b] outline-none focus:border-[#a7c87b]/60" /></label>
                    <label><span className="sr-only">Game status</span><select value={gameStatusFilter} onChange={(event) => setGameStatusFilter(event.target.value as GameStatusFilter)} className="h-10 w-full rounded-lg border border-white/10 bg-[#121311] px-3 text-sm text-[#d8d9d4] outline-none focus:border-[#a7c87b]/60"><option value="all">All statuses</option><option value="active">In progress</option><option value="finished">Finished</option></select></label>
                    <label><span className="sr-only">Player type</span><select value={gamePlayerFilter} onChange={(event) => setGamePlayerFilter(event.target.value)} className="h-10 w-full rounded-lg border border-white/10 bg-[#121311] px-3 text-sm text-[#d8d9d4] outline-none focus:border-[#a7c87b]/60"><option value="all">All players</option><option value="human">Human games</option><option value="bot">Bot games</option></select></label>
                    <div className="grid grid-cols-2 gap-2"><label><span className="sr-only">Date range</span><select value={gameDateFilter} onChange={(event) => setGameDateFilter(event.target.value as GameDateFilter)} className="h-10 w-full rounded-lg border border-white/10 bg-[#121311] px-3 text-sm text-[#d8d9d4] outline-none focus:border-[#a7c87b]/60"><option value="all">Any date</option><option value="7">Last 7 days</option><option value="30">Last 30 days</option></select></label><label><span className="sr-only">Sort games</span><select value={gameSort} onChange={(event) => setGameSort(event.target.value as GameSort)} className="h-10 w-full rounded-lg border border-white/10 bg-[#121311] px-3 text-sm text-[#d8d9e4] outline-none focus:border-[#a7c87b]/60"><option value="newest">Newest</option><option value="oldest">Oldest</option><option value="longest">Most moves</option></select></label></div>
                  </div>
                </section>
                {filteredGames.length === 0 ? <div className="flex min-h-[120px] items-center justify-between gap-4 border-y border-white/10"><p className="text-sm text-[#999c94]">No games match these filters.</p><button onClick={() => { setGameSearch(""); setGameStatusFilter("all"); setGameDateFilter("all"); setGamePlayerFilter("all"); setGameSort("newest") }} className="text-sm text-[#c5e49c] hover:text-white">Clear filters</button></div> : <div className="divide-y divide-white/10 border-y border-white/10">
                {filteredGames.map((game) => (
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
                </div>}
              </>
            )}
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

function filterGames(games: Game[], filters: { search: string; status: GameStatusFilter; date: GameDateFilter; sort: GameSort; player: string }) {
  const query = filters.search.trim().toLowerCase()
  const cutoff = filters.date === "all" ? null : new Date(Date.now() - Number(filters.date) * 24 * 60 * 60 * 1000)
  return games.filter((game) => {
    const finished = game.position.game_over
    if (filters.status === "active" && finished) return false
    if (filters.status === "finished" && !finished) return false
    if (filters.player === "human" && game.white !== "human" && game.black !== "human") return false
    if (filters.player === "bot" && game.white === "human" && game.black === "human") return false
    if (cutoff && new Date(game.created_at) < cutoff) return false
    if (query && !`${game.id} ${playerName(game.white, "Human")} ${playerName(game.black, "Human")}`.toLowerCase().includes(query)) return false
    return true
  }).sort((a, b) => filters.sort === "longest"
    ? b.moves.length - a.moves.length || new Date(b.created_at).getTime() - new Date(a.created_at).getTime()
    : filters.sort === "oldest"
      ? new Date(a.created_at).getTime() - new Date(b.created_at).getTime()
      : new Date(b.created_at).getTime() - new Date(a.created_at).getTime())
}

const BOT_NAMES: BotName[] = ["random", "greedy_dumbo", "smart_greedy_dumbo", "jumbo", "gotham", "grandpa_gotham", "sir_castlot", "auntie_horizon"]

type BotRecord = { bot: BotName; games: number; wins: number; draws: number; losses: number; whiteScore: number | null; blackScore: number | null; averageMoves: number }

function botResult(game: Game, bot: BotName) {
  const isWhite = game.white === bot
  if (!isWhite && game.black !== bot) return null
  if (game.position.result === "1/2-1/2") return "draw" as const
  const won = (isWhite && game.position.result === "1-0") || (!isWhite && game.position.result === "0-1")
  return won ? "win" as const : "loss" as const
}

function botRecord(games: Game[], bot: BotName): BotRecord {
  const played = games.filter((game) => botResult(game, bot) !== null)
  const wins = played.filter((game) => botResult(game, bot) === "win").length
  const draws = played.filter((game) => botResult(game, bot) === "draw").length
  const losses = played.length - wins - draws
  const colorScore = (color: "white" | "black") => {
    const colorGames = played.filter((game) => game[color] === bot)
    return colorGames.length ? Math.round((colorGames.reduce((score, game) => score + (botResult(game, bot) === "win" ? 1 : botResult(game, bot) === "draw" ? 0.5 : 0), 0) / colorGames.length) * 100) : null
  }
  return { bot, games: played.length, wins, draws, losses, whiteScore: colorScore("white"), blackScore: colorScore("black"), averageMoves: played.length ? Math.round(played.reduce((sum, game) => sum + Math.ceil(game.moves.length / 2), 0) / played.length) : 0 }
}

function BotAnalytics({ games }: { games: Game[] }) {
  const [period, setPeriod] = useState<"all" | "30" | "90">("all")
  const [focusBot, setFocusBot] = useState<BotName>("random")
  const cutoff = period === "all" ? null : Date.now() - Number(period) * 24 * 60 * 60 * 1000
  const finishedBotGames = games.filter((game) => game.position.game_over && (game.white !== "human" || game.black !== "human") && (!cutoff || new Date(game.created_at).getTime() >= cutoff))
  const records = BOT_NAMES.map((bot) => botRecord(finishedBotGames, bot)).sort((a, b) => (b.games ? (b.wins + b.draws / 2) / b.games : -1) - (a.games ? (a.wins + a.draws / 2) / a.games : -1))
  const focusRecord = botRecord(finishedBotGames, focusBot)
  const matchups = new Map<string, { games: number; wins: number; draws: number; losses: number }>()
  for (const game of finishedBotGames) {
    if (game.white !== focusBot && game.black !== focusBot) continue
    const opponent = game.white === focusBot ? game.black : game.white
    const label = opponent === "human" ? "Human" : playerName(opponent, "Human")
    const result = botResult(game, focusBot)!
    const current = matchups.get(label) ?? { games: 0, wins: 0, draws: 0, losses: 0 }
    current.games += 1
    current[result === "win" ? "wins" : result === "draw" ? "draws" : "losses"] += 1
    matchups.set(label, current)
  }
  const matchupsSorted = [...matchups.entries()].sort((a, b) => a[0].localeCompare(b[0]))
  const totalFinished = finishedBotGames.length
  const totalBotWins = finishedBotGames.reduce((sum, game) => sum + Number(game.white !== "human" && game.position.result === "1-0") + Number(game.black !== "human" && game.position.result === "0-1"), 0)
  const drawCount = finishedBotGames.filter((game) => game.position.result === "1/2-1/2").length
  const avgLength = totalFinished ? Math.round(finishedBotGames.reduce((sum, game) => sum + Math.ceil(game.moves.length / 2), 0) / totalFinished) : 0
  const scoreRate = focusRecord.games ? Math.round((focusRecord.wins + focusRecord.draws / 2) / focusRecord.games * 100) : null

  return <section>
    <div className="mb-7 flex flex-wrap items-end justify-between gap-4"><div><h1 className="font-heading text-3xl font-semibold tracking-tight text-white">Bot performance</h1><p className="mt-1 text-sm text-[#999c94]">Results from completed games that include at least one bot.</p></div><div className="flex gap-2"><label><span className="sr-only">Date range</span><select value={period} onChange={(event) => setPeriod(event.target.value as "all" | "30" | "90")} className="h-10 rounded-lg border border-white/10 bg-[#181a17] px-3 text-sm text-[#d8d9d4] outline-none focus:border-[#a7c87b]/60"><option value="all">All time</option><option value="30">Last 30 days</option><option value="90">Last 90 days</option></select></label><label><span className="sr-only">Bot for matchup analysis</span><select value={focusBot} onChange={(event) => setFocusBot(event.target.value as BotName)} className="h-10 rounded-lg border border-white/10 bg-[#181a17] px-3 text-sm text-[#d8d9d4] outline-none focus:border-[#a7c87b]/60">{BOT_NAMES.map((bot) => <option key={bot} value={bot}>{playerName(bot, "Human")}</option>)}</select></label></div></div>
    <div className="mb-7 grid gap-3 sm:grid-cols-2 xl:grid-cols-4"><MetricCard label="Completed bot games" value={String(totalFinished)} note="Human and bot opponents" /><MetricCard label="Bot wins" value={String(totalBotWins)} note="Counts bot wins in each game" /><MetricCard label="Draws" value={String(drawCount)} note="Games ending level" /><MetricCard label="Average length" value={`${avgLength} moves`} note="Completed games only" /></div>
    <div className="mb-7 overflow-hidden rounded-xl border border-white/10 bg-[#181a17]"><div className="border-b border-white/10 px-4 py-4"><h2 className="text-sm font-medium text-white">Bot leaderboard</h2><p className="mt-1 text-xs text-[#858981]">Win rate = wins ÷ games. Score rate = (wins + half of draws) ÷ games. Each bot is measured from its own side.</p></div><div className="overflow-x-auto"><table className="w-full min-w-[880px] text-left text-sm"><thead className="text-xs text-[#858981]"><tr className="border-b border-white/5"><th className="px-4 py-3 font-medium">Bot</th><th className="px-3 py-3 text-right font-medium">Games</th><th className="px-3 py-3 text-right font-medium">W–D–L</th><th className="px-3 py-3 text-right font-medium">Win rate</th><th className="px-3 py-3 text-right font-medium">Score rate</th><th className="px-3 py-3 text-right font-medium">White score</th><th className="px-3 py-3 text-right font-medium">Black score</th><th className="px-4 py-3 text-right font-medium">Avg moves</th></tr></thead><tbody className="divide-y divide-white/5">{records.map((record) => <tr key={record.bot}><td className="px-4 py-3 font-medium text-white">{playerName(record.bot, "Human")}</td><td className="px-3 py-3 text-right tabular-nums text-[#d8d9d4]">{record.games}</td><td className="px-3 py-3 text-right tabular-nums text-[#d8d9d4]">{record.wins}–{record.draws}–{record.losses}</td><td className="px-3 py-3 text-right tabular-nums text-[#d8d9d4]">{record.games ? `${Math.round(record.wins / record.games * 100)}%` : "—"}</td><td className="px-3 py-3 text-right tabular-nums text-[#c5e49c]">{record.games ? `${Math.round((record.wins + record.draws / 2) / record.games * 100)}%` : "—"}</td><td className="px-3 py-3 text-right tabular-nums text-[#d8d9d4]">{record.whiteScore === null ? "—" : `${record.whiteScore}%`}</td><td className="px-3 py-3 text-right tabular-nums text-[#d8d9d4]">{record.blackScore === null ? "—" : `${record.blackScore}%`}</td><td className="px-4 py-3 text-right tabular-nums text-[#d8d9d4]">{record.games ? record.averageMoves : "—"}</td></tr>)}</tbody></table></div></div>
    <div className="overflow-hidden rounded-xl border border-white/10 bg-[#181a17]"><div className="border-b border-white/10 px-4 py-4"><h2 className="text-sm font-medium text-white">{playerName(focusBot, "Human")} by opponent</h2><p className="mt-1 text-xs text-[#858981]">Score rate and record from {playerName(focusBot, "Human")}’s perspective.</p></div>{matchupsSorted.length === 0 ? <p className="px-4 py-8 text-sm text-[#999c94]">No completed games for this bot in the selected period.</p> : <div className="overflow-x-auto"><table className="w-full min-w-[440px] text-left text-sm"><thead className="text-xs text-[#858981]"><tr className="border-b border-white/5"><th className="px-4 py-3 font-medium">Opponent</th><th className="px-3 py-3 text-right font-medium">Games</th><th className="px-3 py-3 text-right font-medium">W–D–L</th><th className="px-4 py-3 text-right font-medium">Score rate</th></tr></thead><tbody className="divide-y divide-white/5">{matchupsSorted.map(([opponent, record]) => <tr key={opponent}><td className="px-4 py-3 font-medium text-white">{opponent}</td><td className="px-3 py-3 text-right tabular-nums text-[#d8d9d4]">{record.games}</td><td className="px-3 py-3 text-right tabular-nums text-[#d8d9d4]">{record.wins}–{record.draws}–{record.losses}</td><td className="px-4 py-3 text-right tabular-nums text-[#c5e49c]">{Math.round((record.wins + record.draws / 2) / record.games * 100)}%</td></tr>)}</tbody></table></div>}</div>
    {scoreRate !== null && <p className="mt-4 text-xs text-[#858981]">{playerName(focusBot, "Human")} scored {scoreRate}% across {focusRecord.games} completed bot games, including bot-versus-bot games.</p>}
  </section>
}

function MetricCard({ label, value, note }: { label: string; value: string; note: string }) {
  return <div className="rounded-xl border border-white/10 bg-[#181a17] p-4"><p className="text-xs text-[#999c94]">{label}</p><p className="mt-2 font-heading text-2xl font-semibold tracking-tight tabular-nums text-white">{value}</p><p className="mt-1 text-xs text-[#858981]">{note}</p></div>
}

function playerName(player: Player, human: string) {
  if (player === "human") return human
  if (player === "random") return "Random"
  if (player === "greedy_dumbo") return "Greedy Dumbo"
  if (player === "smart_greedy_dumbo") return "Smart Greedy Dumbo"
  if (player === "jumbo") return "Jumbo"
  if (player === "gotham") return "Gotham"
  if (player === "grandpa_gotham") return "Grandpa Gotham"
  if (player === "sir_castlot") return "Sir Castlot"
  return player === "auntie_horizon" ? "Auntie Horizon" : "Bot"
}

function botName(player: Player): BotName | undefined {
  return player === "random" || player === "greedy_dumbo" || player === "smart_greedy_dumbo" || player === "jumbo" || player === "gotham" || player === "grandpa_gotham" || player === "sir_castlot" || player === "auntie_horizon"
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
  return <label className="block"><span className="mb-2 block text-sm text-[#b8bbb3]">{label}</span><select value={value} onChange={(event) => onChange(event.target.value as Player)} className="h-10 w-full rounded-lg border border-white/10 bg-[#121311] px-3 text-sm text-[#e9e9e6] outline-none focus:border-[#a7c87b]/60"><option value="human">Human</option><option value="random">Random</option><option value="greedy_dumbo">Greedy Dumbo</option><option value="smart_greedy_dumbo">Smart Greedy Dumbo</option><option value="jumbo">Jumbo</option><option value="gotham">Gotham</option><option value="grandpa_gotham">Grandpa Gotham</option><option value="sir_castlot">Sir Castlot</option><option value="auntie_horizon">Auntie Horizon</option></select></label>
}

export { App }
