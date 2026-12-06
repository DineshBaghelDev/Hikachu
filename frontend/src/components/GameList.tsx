import { useEffect, useState } from "react"
import { ChevronLeft, ChevronRight, Copy, Search, SlidersHorizontal } from "lucide-react"

import { Button } from "@/components/ui/button"
import { useToast } from "@/components/ui/toast"
import { playerName } from "@/lib/players"

export type GameSummary = {
  id: string
  white: string
  black: string
  created_at: string
  result: string
  game_over: boolean
  outcome: string | null
  move_count: number
  event: string
}
type GamePage = { items: GameSummary[]; total: number; limit: number; offset: number }
type StatusFilter = "all" | "active" | "finished"
type DateFilter = "all" | "7" | "30"
type Sort = "newest" | "oldest" | "longest"

const PAGE_SIZE = 25
const SEARCH_DELAY_MS = 300

export function gameStatus(game: Pick<GameSummary, "white" | "black" | "result" | "game_over" | "outcome">) {
  if (!game.game_over) return { label: "In progress", tone: "text-[#c5e49c]" }
  const outcome = game.outcome?.replace(/[.]$/, "")
  const winner = game.result === "1-0"
    ? `${playerName(game.white, "Human")} (White) won`
    : game.result === "0-1"
      ? `${playerName(game.black, "Human")} (Black) won`
      : null
  if (winner) return { label: outcome?.startsWith("Checkmate") ? `Checkmate · ${winner}` : winner, tone: "text-[#e9e9e6]" }
  return { label: outcome ?? "Draw", tone: "text-[#bfc4bb]" }
}

export function GameList({ onOpen, onNew }: { onOpen: (gameId: string) => void; onNew: () => void }) {
  const [search, setSearch] = useState("")
  const [debouncedSearch, setDebouncedSearch] = useState("")
  const [status, setStatus] = useState<StatusFilter>("all")
  const [player, setPlayer] = useState("all")
  const [date, setDate] = useState<DateFilter>("all")
  const [sort, setSort] = useState<Sort>("newest")
  const [offset, setOffset] = useState(0)
  const [page, setPage] = useState<{ query: string; data: GamePage | null; failed: boolean } | null>(null)
  const [retry, setRetry] = useState(0)
  const toast = useToast()

  const params = new URLSearchParams({ limit: String(PAGE_SIZE), offset: String(offset), status, player, sort })
  if (date !== "all") params.set("days", date)
  if (debouncedSearch.trim()) params.set("search", debouncedSearch.trim())
  const query = params.toString()

  useEffect(() => {
    const timer = window.setTimeout(() => setDebouncedSearch(search), SEARCH_DELAY_MS)
    return () => window.clearTimeout(timer)
  }, [search])

  useEffect(() => {
    const controller = new AbortController()
    fetch(`/api/games?${query}`, { signal: controller.signal })
      .then(async (response) => {
        if (!response.ok) throw new Error("Could not load games")
        setPage({ query, data: (await response.json()) as GamePage, failed: false })
      })
      .catch(() => {
        if (controller.signal.aborted) return
        setPage((current) => ({ query, data: current?.data ?? null, failed: true }))
        toast("Could not connect to the game server.")
      })
    return () => controller.abort()
  }, [query, retry, toast])

  const loading = page?.query !== query && !page?.failed
  const data = page?.data
  const filtered = status !== "all" || player !== "all" || date !== "all" || debouncedSearch.trim() !== ""

  // Filters start again from the first page.
  function filter<T>(set: (value: T) => void) {
    return (value: T) => {
      set(value)
      setOffset(0)
    }
  }

  async function copyPgn(gameId: string) {
    try {
      const response = await fetch(`/api/games/${gameId}`)
      if (!response.ok) throw new Error("Could not load game")
      const game = (await response.json()) as { pgn: string }
      await navigator.clipboard.writeText(game.pgn)
      toast("PGN copied.")
    } catch {
      toast("Could not copy PGN.")
    }
  }

  const select = "h-10 w-full rounded-lg border border-white/10 bg-[#121311] px-3 text-sm text-[#d8d9d4] outline-none focus:border-[#a7c87b]/60"
  const first = data && data.total ? data.offset + 1 : 0
  const last = data ? data.offset + data.items.length : 0

  return <>
    <section aria-label="Filter games" className="mb-4 rounded-xl border border-white/10 bg-[#181a17] p-3 sm:p-4">
      <div className="mb-3 flex items-center gap-2 text-xs font-medium text-[#b8bbb3]"><SlidersHorizontal size={14} /> Filters</div>
      <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-[minmax(220px,1fr)_160px_170px_170px]">
        <label className="relative"><span className="sr-only">Search games</span><Search size={15} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-[#858981]" /><input value={search} onChange={(event) => { setSearch(event.target.value); setOffset(0) }} placeholder="Search player or game ID" className="h-10 w-full rounded-lg border border-white/10 bg-[#121311] pl-9 pr-3 text-sm text-[#e9e9e6] placeholder:text-[#6f726b] outline-none focus:border-[#a7c87b]/60" /></label>
        <label><span className="sr-only">Game status</span><select value={status} onChange={(event) => filter(setStatus)(event.target.value as StatusFilter)} className={select}><option value="all">All statuses</option><option value="active">In progress</option><option value="finished">Finished</option></select></label>
        <label><span className="sr-only">Player type</span><select value={player} onChange={(event) => filter(setPlayer)(event.target.value)} className={select}><option value="all">All players</option><option value="human">Human games</option><option value="bot">Bot games</option></select></label>
        <div className="grid grid-cols-2 gap-2"><label><span className="sr-only">Date range</span><select value={date} onChange={(event) => filter(setDate)(event.target.value as DateFilter)} className={select}><option value="all">Any date</option><option value="7">Last 7 days</option><option value="30">Last 30 days</option></select></label><label><span className="sr-only">Sort games</span><select value={sort} onChange={(event) => filter(setSort)(event.target.value as Sort)} className={select}><option value="newest">Newest</option><option value="oldest">Oldest</option><option value="longest">Most moves</option></select></label></div>
      </div>
    </section>

    {!data && loading ? <p role="status" className="py-8 text-sm text-[#999c94]">Loading games…</p>
      : !data ? <div className="flex flex-wrap items-center gap-3 py-8"><p className="text-sm text-[#999c94]">The game list is unavailable.</p><Button variant="outline" onClick={() => setRetry((value) => value + 1)} className="border-white/15 bg-transparent text-[#e9e9e6] hover:bg-white/10">Retry</Button></div>
      : data.total === 0 && !filtered ? <div className="flex min-h-[220px] flex-col items-start justify-center border-y border-white/10"><p className="text-sm text-[#999c94]">No games yet</p><Button variant="outline" onClick={onNew} className="mt-4 border-white/15 bg-transparent text-[#e9e9e6] hover:bg-white/10">Start a game</Button></div>
      : data.total === 0 ? <div className="flex min-h-[120px] items-center justify-between gap-4 border-y border-white/10"><p className="text-sm text-[#999c94]">No games match these filters.</p><button onClick={() => { setSearch(""); setDebouncedSearch(""); setStatus("all"); setDate("all"); setPlayer("all"); setSort("newest"); setOffset(0) }} className="text-sm text-[#c5e49c] hover:text-white">Clear filters</button></div>
      : <>
        <div aria-busy={loading} className={`divide-y divide-white/10 border-y border-white/10 transition-opacity ${loading ? "opacity-60" : ""}`}>
          {data.items.map((game) => {
            const state = gameStatus(game)
            return <div key={game.id} className="flex items-center gap-2">
              <button onClick={() => onOpen(game.id)} className="grid min-w-0 flex-1 grid-cols-[minmax(0,1fr)_auto] items-center gap-3 py-4 text-left transition hover:bg-white/[0.03] focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-[#a7c87b] sm:grid-cols-[minmax(0,1fr)_130px_100px_140px]">
                <span className="min-w-0">
                  <span className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1 font-medium text-white">
                    <span>{playerName(game.white, "Human")} <span className="rounded bg-white/10 px-1.5 py-0.5 text-[10px] font-medium text-[#eeeee9]">White</span></span>
                    <span className="text-[#777a73]">vs</span>
                    <span>{playerName(game.black, "Human")} <span className="rounded bg-[#a7c87b]/15 px-1.5 py-0.5 text-[10px] font-medium text-[#c5e49c]">Black</span></span>
                  </span>
                  <span className="mt-1 block font-mono text-xs text-[#858981]">{game.id.slice(0, 8)}{game.event.includes("tournament") ? <span className="ml-2 font-sans">· Tournament</span> : game.event.startsWith("Hikachu test") ? <span className="ml-2 font-sans">· Test</span> : null}</span>
                </span>
                <span className={`text-right text-xs ${state.tone}`}>{state.label}</span>
                <span className="hidden text-right text-xs text-[#999c94] sm:block">{Math.ceil(game.move_count / 2)} moves</span>
                <span className="hidden text-right text-xs text-[#858981] sm:block">{new Date(game.created_at).toLocaleDateString()}</span>
              </button>
              <Button variant="ghost" size="icon-sm" aria-label={`Copy PGN for ${game.id.slice(0, 8)}`} title="Copy PGN" onClick={() => void copyPgn(game.id)} className="text-[#999c94] hover:bg-white/10 hover:text-white"><Copy size={15} /></Button>
            </div>
          })}
        </div>
        <nav aria-label="Game pages" className="mt-4 flex items-center justify-between gap-3 text-sm">
          <p className="tabular-nums text-[#999c94]">{first}–{last} of {data.total}</p>
          <div className="flex gap-2">
            <Button variant="outline" size="sm" disabled={data.offset === 0 || loading} onClick={() => setOffset(Math.max(0, data.offset - PAGE_SIZE))} className="gap-1 border-white/15 bg-transparent text-[#d8d9d4] hover:bg-white/10"><ChevronLeft size={15} /> Previous</Button>
            <Button variant="outline" size="sm" disabled={last >= data.total || loading} onClick={() => setOffset(data.offset + PAGE_SIZE)} className="gap-1 border-white/15 bg-transparent text-[#d8d9d4] hover:bg-white/10">Next <ChevronRight size={15} /></Button>
          </div>
        </nav>
      </>}
  </>
}
