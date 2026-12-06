import { useEffect, useState } from "react"
import { Play, Trophy } from "lucide-react"

import { Button } from "@/components/ui/button"
import { useToast } from "@/components/ui/toast"

type BotOption = { value: string; label: string }
type Standing = {
  rank: number
  bot: string
  points: number
  played: number
  wins: number
  draws: number
  losses: number
  white_points: number
  black_points: number
  tiebreak: number
}
type TournamentGame = { game_id: string; white: string; black: string; result: string; termination: string; moves: number }
type Tournament = {
  id: string
  created_at: string
  participants: string[]
  starting_fen: string
  total_games: number
  completed_games: number
  status: "running" | "finished" | "interrupted"
  standings: Standing[]
  games: TournamentGame[]
}

const POLL_MS = 2000

function formatPoints(points: number) {
  return Number.isInteger(points) ? String(points) : points.toFixed(1).replace(".5", "½").replace(/^0½/, "½")
}

function formatEnding(termination: string) {
  if (termination.startsWith("error")) return "Bot error"
  if (termination === "move_limit") return "Move limit"
  return termination.replaceAll("_", " ").replace(/^\w/, (letter) => letter.toUpperCase())
}

export function Tournaments({ bots, onOpenGame }: { bots: BotOption[]; onOpenGame: (gameId: string) => void }) {
  const [tournaments, setTournaments] = useState<Tournament[]>([])
  const [loading, setLoading] = useState(true)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [participants, setParticipants] = useState<string[]>(() => bots.map((bot) => bot.value))
  const [creating, setCreating] = useState(false)
  const [refresh, setRefresh] = useState(0)
  const toast = useToast()
  const label = (bot: string) => bots.find((option) => option.value === bot)?.label ?? bot
  const anyRunning = tournaments.some((tournament) => tournament.status === "running")
  const selected = tournaments.find((tournament) => tournament.id === selectedId) ?? tournaments[0] ?? null
  const [detail, setDetail] = useState<Tournament | null>(null)
  const selectedKey = selected?.id ?? ""
  const gameCount = participants.length * (participants.length - 1)

  useEffect(() => {
    const controller = new AbortController()
    fetch("/api/tournaments", { signal: controller.signal })
      .then(async (response) => {
        if (!response.ok) throw new Error("Could not load tournaments")
        setTournaments((await response.json()) as Tournament[])
      })
      .catch(() => {
        if (!controller.signal.aborted) toast("Could not load tournaments.")
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false)
      })
    return () => controller.abort()
  }, [refresh, toast])

  // The list carries standings only; the selected tournament's games come from its own endpoint.
  useEffect(() => {
    if (!selectedKey) return
    const controller = new AbortController()
    fetch(`/api/tournaments/${selectedKey}`, { signal: controller.signal })
      .then(async (response) => {
        if (!response.ok) throw new Error("Could not load tournament")
        setDetail((await response.json()) as Tournament)
      })
      .catch(() => {
        if (!controller.signal.aborted) toast("Could not load this tournament's games.")
      })
    return () => controller.abort()
  }, [selectedKey, refresh, toast])

  useEffect(() => {
    if (!anyRunning) return
    const timer = window.setTimeout(() => setRefresh((value) => value + 1), POLL_MS)
    return () => window.clearTimeout(timer)
  }, [anyRunning, tournaments])

  function toggle(bot: string) {
    setParticipants((current) => current.includes(bot) ? current.filter((entry) => entry !== bot) : [...current, bot])
  }

  async function startTournament() {
    setCreating(true)
    try {
      const response = await fetch("/api/tournaments", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ participants: bots.map((bot) => bot.value).filter((bot) => participants.includes(bot)) }),
      })
      if (!response.ok) throw new Error("Could not start tournament")
      const created = (await response.json()) as Tournament
      setTournaments((current) => [created, ...current])
      setSelectedId(created.id)
    } catch {
      toast("Could not start the tournament.")
    } finally {
      setCreating(false)
    }
  }

  return <section>
    <div className="mb-7"><h1 className="font-heading text-3xl font-semibold tracking-tight text-white">Tournaments</h1><p className="mt-1 text-sm text-[#999c94]">Every bot plays every other bot twice, once with each colour. Win = 1, draw = ½.</p></div>
    <div className="grid gap-6 lg:grid-cols-[300px_minmax(0,1fr)]">
      <aside className="space-y-6">
        <div className="rounded-xl border border-white/10 bg-[#181a17] p-4">
          <h2 className="text-sm font-medium text-white">New tournament</h2>
          <fieldset className="mt-3 space-y-1"><legend className="sr-only">Participants</legend>
            {bots.map((bot) => <label key={bot.value} className="flex cursor-pointer items-center gap-3 rounded-md px-2 py-2 text-sm text-[#d8d9d4] hover:bg-white/5"><input type="checkbox" checked={participants.includes(bot.value)} onChange={() => toggle(bot.value)} className="size-4 accent-[#a7c87b]" />{bot.label}</label>)}
          </fieldset>
          <p className="mt-3 text-xs text-[#858981]">{participants.length < 2 ? "Choose at least two bots." : `${gameCount} games, played in parallel.`}</p>
          <Button onClick={startTournament} disabled={creating || participants.length < 2} className="mt-3 h-10 w-full gap-2 rounded-lg bg-[#a7c87b] font-medium text-[#182015] hover:bg-[#b6d58b]"><Play size={15} /> {creating ? "Starting…" : "Start tournament"}</Button>
        </div>
        {tournaments.length > 0 && <nav aria-label="Tournaments" className="overflow-hidden rounded-xl border border-white/10 bg-[#181a17]">
          {tournaments.map((tournament) => <button key={tournament.id} onClick={() => setSelectedId(tournament.id)} aria-current={selected?.id === tournament.id ? "true" : undefined} className={`block w-full border-b border-white/5 px-4 py-3 text-left last:border-b-0 ${selected?.id === tournament.id ? "bg-white/[0.06]" : "hover:bg-white/[0.03]"}`}>
            <span className="block text-sm text-white">{new Date(tournament.created_at).toLocaleString()}</span>
            <span className="mt-0.5 block text-xs text-[#858981]">{tournament.participants.length} bots · {tournament.status === "running" ? `${tournament.completed_games}/${tournament.total_games} games` : tournament.status === "interrupted" ? "Interrupted" : `Won by ${label(tournament.standings[0]?.bot ?? "")}`}</span>
          </button>)}
        </nav>}
      </aside>

      <div>
        {loading ? <p role="status" className="py-8 text-sm text-[#999c94]">Loading tournaments…</p>
          : !selected ? <div className="flex min-h-[220px] flex-col items-start justify-center border-y border-white/10"><p className="text-sm text-[#999c94]">No tournaments yet. Pick some bots and start one.</p></div>
          : <TournamentDetail tournament={detail?.id === selected.id ? detail : selected} gamesLoading={detail?.id !== selected.id} label={label} onOpenGame={onOpenGame} />}
      </div>
    </div>
  </section>
}

function TournamentDetail({ tournament, gamesLoading, label, onOpenGame }: { tournament: Tournament; gamesLoading: boolean; label: (bot: string) => string; onOpenGame: (gameId: string) => void }) {
  const progress = tournament.total_games ? Math.round(tournament.completed_games / tournament.total_games * 100) : 0
  const leader = tournament.standings[0]

  return <div className="space-y-6">
    <div className="rounded-xl border border-white/10 bg-[#181a17] p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3"><Trophy size={18} className="text-[#c5e49c]" /><div><p className="text-sm font-medium text-white">{tournament.status === "finished" && leader ? `${label(leader.bot)} wins` : tournament.status === "running" ? "In progress" : "Interrupted"}</p><p className="text-xs text-[#858981]">{tournament.status === "interrupted" ? "The server stopped before every game finished." : `${tournament.completed_games} of ${tournament.total_games} games played`}</p></div></div>
        <span className="text-sm tabular-nums text-[#d8d9d4]">{progress}%</span>
      </div>
      <div role="progressbar" aria-valuenow={progress} aria-valuemin={0} aria-valuemax={100} aria-label="Games played" className="mt-3 h-1.5 overflow-hidden rounded-full bg-white/10"><div className="h-full rounded-full bg-[#a7c87b] transition-[width]" style={{ width: `${progress}%` }} /></div>
    </div>

    <div className="overflow-hidden rounded-xl border border-white/10 bg-[#181a17]">
      <div className="border-b border-white/10 px-4 py-4"><h2 className="text-sm font-medium text-white">Leaderboard</h2><p className="mt-1 text-xs text-[#858981]">Ties are split by Sonneborn–Berger (the points of opponents beaten, plus half of those drawn), then by wins.</p></div>
      <div className="overflow-x-auto"><table className="w-full min-w-[640px] text-left text-sm">
        <thead className="text-xs text-[#858981]"><tr className="border-b border-white/5"><th className="px-4 py-3 font-medium">#</th><th className="px-3 py-3 font-medium">Bot</th><th className="px-3 py-3 text-right font-medium">Points</th><th className="px-3 py-3 text-right font-medium">Played</th><th className="px-3 py-3 text-right font-medium">W–D–L</th><th className="px-3 py-3 text-right font-medium">As White</th><th className="px-3 py-3 text-right font-medium">As Black</th><th className="px-4 py-3 text-right font-medium">Tiebreak</th></tr></thead>
        <tbody className="divide-y divide-white/5">{tournament.standings.map((row) => <tr key={row.bot}><td className="px-4 py-3 tabular-nums text-[#858981]">{row.rank}</td><td className="px-3 py-3 font-medium text-white">{label(row.bot)}</td><td className="px-3 py-3 text-right tabular-nums text-[#c5e49c]">{formatPoints(row.points)}</td><td className="px-3 py-3 text-right tabular-nums text-[#d8d9d4]">{row.played}</td><td className="px-3 py-3 text-right tabular-nums text-[#d8d9d4]">{row.wins}–{row.draws}–{row.losses}</td><td className="px-3 py-3 text-right tabular-nums text-[#d8d9d4]">{formatPoints(row.white_points)}</td><td className="px-3 py-3 text-right tabular-nums text-[#d8d9d4]">{formatPoints(row.black_points)}</td><td className="px-4 py-3 text-right tabular-nums text-[#d8d9d4]">{formatPoints(row.tiebreak)}</td></tr>)}</tbody>
      </table></div>
    </div>

    <div className="overflow-hidden rounded-xl border border-white/10 bg-[#181a17]">
      <div className="border-b border-white/10 px-4 py-4"><h2 className="text-sm font-medium text-white">Games</h2><p className="mt-1 text-xs text-[#858981]">Finished games appear as they complete. Open one to replay it.</p></div>
      {gamesLoading ? <p role="status" className="px-4 py-8 text-sm text-[#999c94]">Loading games…</p> : tournament.games.length === 0 ? <p className="px-4 py-8 text-sm text-[#999c94]">No games finished yet.</p> : <div className="overflow-x-auto"><table className="w-full min-w-[560px] text-left text-sm">
        <thead className="text-xs text-[#858981]"><tr className="border-b border-white/5"><th className="px-4 py-3 font-medium">White</th><th className="px-3 py-3 font-medium">Black</th><th className="px-3 py-3 font-medium">Result</th><th className="px-3 py-3 font-medium">Ending</th><th className="px-3 py-3 text-right font-medium">Moves</th><th className="px-4 py-3"><span className="sr-only">Open</span></th></tr></thead>
        <tbody className="divide-y divide-white/5">{tournament.games.map((game) => <tr key={game.game_id}><td className="px-4 py-3 text-white">{label(game.white)}</td><td className="px-3 py-3 text-white">{label(game.black)}</td><td className="px-3 py-3 tabular-nums text-[#d8d9d4]">{game.result.replace("1/2-1/2", "½–½").replace("-", "–")}</td><td className="px-3 py-3 text-[#999c94]">{formatEnding(game.termination)}</td><td className="px-3 py-3 text-right tabular-nums text-[#d8d9d4]">{Math.ceil(game.moves / 2)}</td><td className="px-4 py-3 text-right"><button onClick={() => onOpenGame(game.game_id)} className="text-sm text-[#c5e49c] hover:underline">Open</button></td></tr>)}</tbody>
      </table></div>}
    </div>
  </div>
}
