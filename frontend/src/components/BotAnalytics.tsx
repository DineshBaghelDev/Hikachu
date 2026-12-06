import { useEffect, useState } from "react"

import { useToast } from "@/components/ui/toast"
import { BOT_NAMES, playerName, type BotName } from "@/lib/players"

type AnalyticsGame = { white: string; black: string; result: string; move_count: number; created_at: string }
type Period = "all" | "30" | "90"
type BotRecord = { bot: BotName; games: number; wins: number; draws: number; losses: number; whiteScore: number | null; blackScore: number | null; averageMoves: number }

function botResult(game: AnalyticsGame, bot: BotName) {
  const isWhite = game.white === bot
  if (!isWhite && game.black !== bot) return null
  if (game.result === "1/2-1/2") return "draw" as const
  const won = (isWhite && game.result === "1-0") || (!isWhite && game.result === "0-1")
  return won ? "win" as const : "loss" as const
}

function botRecord(games: AnalyticsGame[], bot: BotName): BotRecord {
  const played = games.filter((game) => botResult(game, bot) !== null)
  const wins = played.filter((game) => botResult(game, bot) === "win").length
  const draws = played.filter((game) => botResult(game, bot) === "draw").length
  const losses = played.length - wins - draws
  const colorScore = (color: "white" | "black") => {
    const colorGames = played.filter((game) => game[color] === bot)
    return colorGames.length ? Math.round((colorGames.reduce((score, game) => score + (botResult(game, bot) === "win" ? 1 : botResult(game, bot) === "draw" ? 0.5 : 0), 0) / colorGames.length) * 100) : null
  }
  return { bot, games: played.length, wins, draws, losses, whiteScore: colorScore("white"), blackScore: colorScore("black"), averageMoves: played.length ? Math.round(played.reduce((sum, game) => sum + Math.ceil(game.move_count / 2), 0) / played.length) : 0 }
}

function MetricCard({ label, value, note }: { label: string; value: string; note: string }) {
  return <div className="rounded-xl border border-white/10 bg-[#181a17] p-4"><p className="text-xs text-[#999c94]">{label}</p><p className="mt-2 font-heading text-2xl font-semibold tracking-tight tabular-nums text-white">{value}</p><p className="mt-1 text-xs text-[#858981]">{note}</p></div>
}

export function BotAnalytics() {
  const [period, setPeriod] = useState<Period>("all")
  const [focusBot, setFocusBot] = useState<BotName>("random")
  const [loaded, setLoaded] = useState<{ period: Period; games: AnalyticsGame[] | null } | null>(null)
  const toast = useToast()

  useEffect(() => {
    const controller = new AbortController()
    fetch(`/api/analytics/games${period === "all" ? "" : `?days=${period}`}`, { signal: controller.signal })
      .then(async (response) => {
        if (!response.ok) throw new Error("Could not load analytics")
        setLoaded({ period, games: (await response.json()) as AnalyticsGame[] })
      })
      .catch(() => {
        if (controller.signal.aborted) return
        setLoaded({ period, games: null })
        toast("Could not load bot analytics.")
      })
    return () => controller.abort()
  }, [period, toast])

  const heading = <div className="mb-7 flex flex-wrap items-end justify-between gap-4"><div><h1 className="font-heading text-3xl font-semibold tracking-tight text-white">Bot performance</h1><p className="mt-1 text-sm text-[#999c94]">Results from completed games that include at least one bot.</p></div><div className="flex gap-2"><label><span className="sr-only">Date range</span><select value={period} onChange={(event) => setPeriod(event.target.value as Period)} className="h-10 rounded-lg border border-white/10 bg-[#181a17] px-3 text-sm text-[#d8d9d4] outline-none focus:border-[#a7c87b]/60"><option value="all">All time</option><option value="30">Last 30 days</option><option value="90">Last 90 days</option></select></label><label><span className="sr-only">Bot for matchup analysis</span><select value={focusBot} onChange={(event) => setFocusBot(event.target.value as BotName)} className="h-10 rounded-lg border border-white/10 bg-[#181a17] px-3 text-sm text-[#d8d9d4] outline-none focus:border-[#a7c87b]/60">{BOT_NAMES.map((bot) => <option key={bot} value={bot}>{playerName(bot, "Human")}</option>)}</select></label></div></div>

  if (!loaded || (loaded.period !== period && loaded.games === null)) return <section>{heading}<p role="status" className="py-8 text-sm text-[#999c94]">Loading bot analytics…</p></section>
  if (loaded.games === null) return <section>{heading}<p role="alert" className="py-8 text-sm text-[#999c94]">Could not load bot analytics.</p></section>

  const games = loaded.games
  const records = BOT_NAMES.map((bot) => botRecord(games, bot)).sort((a, b) => (b.games ? (b.wins + b.draws / 2) / b.games : -1) - (a.games ? (a.wins + a.draws / 2) / a.games : -1))
  const focusRecord = botRecord(games, focusBot)
  const matchups = new Map<string, { games: number; wins: number; draws: number; losses: number }>()
  for (const game of games) {
    if (game.white !== focusBot && game.black !== focusBot) continue
    const opponent = game.white === focusBot ? game.black : game.white
    const label = playerName(opponent, "Human")
    const result = botResult(game, focusBot)!
    const current = matchups.get(label) ?? { games: 0, wins: 0, draws: 0, losses: 0 }
    current.games += 1
    current[result === "win" ? "wins" : result === "draw" ? "draws" : "losses"] += 1
    matchups.set(label, current)
  }
  const matchupsSorted = [...matchups.entries()].sort((a, b) => a[0].localeCompare(b[0]))
  const totalFinished = games.length
  const totalBotWins = games.reduce((sum, game) => sum + Number(game.white !== "human" && game.result === "1-0") + Number(game.black !== "human" && game.result === "0-1"), 0)
  const drawCount = games.filter((game) => game.result === "1/2-1/2").length
  const avgLength = totalFinished ? Math.round(games.reduce((sum, game) => sum + Math.ceil(game.move_count / 2), 0) / totalFinished) : 0
  const scoreRate = focusRecord.games ? Math.round((focusRecord.wins + focusRecord.draws / 2) / focusRecord.games * 100) : null

  return <section aria-busy={loaded.period !== period} className={loaded.period !== period ? "opacity-60 transition-opacity" : "transition-opacity"}>
    {heading}
    <div className="mb-7 grid gap-3 sm:grid-cols-2 xl:grid-cols-4"><MetricCard label="Completed bot games" value={String(totalFinished)} note="Human and bot opponents" /><MetricCard label="Bot wins" value={String(totalBotWins)} note="Counts bot wins in each game" /><MetricCard label="Draws" value={String(drawCount)} note="Games ending level" /><MetricCard label="Average length" value={`${avgLength} moves`} note="Completed games only" /></div>
    <div className="mb-7 overflow-hidden rounded-xl border border-white/10 bg-[#181a17]"><div className="border-b border-white/10 px-4 py-4"><h2 className="text-sm font-medium text-white">Bot leaderboard</h2><p className="mt-1 text-xs text-[#858981]">Win rate = wins ÷ games. Score rate = (wins + half of draws) ÷ games. Each bot is measured from its own side.</p></div><div className="overflow-x-auto"><table className="w-full min-w-[880px] text-left text-sm"><thead className="text-xs text-[#858981]"><tr className="border-b border-white/5"><th className="px-4 py-3 font-medium">Bot</th><th className="px-3 py-3 text-right font-medium">Games</th><th className="px-3 py-3 text-right font-medium">W–D–L</th><th className="px-3 py-3 text-right font-medium">Win rate</th><th className="px-3 py-3 text-right font-medium">Score rate</th><th className="px-3 py-3 text-right font-medium">White score</th><th className="px-3 py-3 text-right font-medium">Black score</th><th className="px-4 py-3 text-right font-medium">Avg moves</th></tr></thead><tbody className="divide-y divide-white/5">{records.map((record) => <tr key={record.bot}><td className="px-4 py-3 font-medium text-white">{playerName(record.bot, "Human")}</td><td className="px-3 py-3 text-right tabular-nums text-[#d8d9d4]">{record.games}</td><td className="px-3 py-3 text-right tabular-nums text-[#d8d9d4]">{record.wins}–{record.draws}–{record.losses}</td><td className="px-3 py-3 text-right tabular-nums text-[#d8d9d4]">{record.games ? `${Math.round(record.wins / record.games * 100)}%` : "—"}</td><td className="px-3 py-3 text-right tabular-nums text-[#c5e49c]">{record.games ? `${Math.round((record.wins + record.draws / 2) / record.games * 100)}%` : "—"}</td><td className="px-3 py-3 text-right tabular-nums text-[#d8d9d4]">{record.whiteScore === null ? "—" : `${record.whiteScore}%`}</td><td className="px-3 py-3 text-right tabular-nums text-[#d8d9d4]">{record.blackScore === null ? "—" : `${record.blackScore}%`}</td><td className="px-4 py-3 text-right tabular-nums text-[#d8d9d4]">{record.games ? record.averageMoves : "—"}</td></tr>)}</tbody></table></div></div>
    <div className="overflow-hidden rounded-xl border border-white/10 bg-[#181a17]"><div className="border-b border-white/10 px-4 py-4"><h2 className="text-sm font-medium text-white">{playerName(focusBot, "Human")} by opponent</h2><p className="mt-1 text-xs text-[#858981]">Score rate and record from {playerName(focusBot, "Human")}’s perspective.</p></div>{matchupsSorted.length === 0 ? <p className="px-4 py-8 text-sm text-[#999c94]">No completed games for this bot in the selected period.</p> : <div className="overflow-x-auto"><table className="w-full min-w-[440px] text-left text-sm"><thead className="text-xs text-[#858981]"><tr className="border-b border-white/5"><th className="px-4 py-3 font-medium">Opponent</th><th className="px-3 py-3 text-right font-medium">Games</th><th className="px-3 py-3 text-right font-medium">W–D–L</th><th className="px-4 py-3 text-right font-medium">Score rate</th></tr></thead><tbody className="divide-y divide-white/5">{matchupsSorted.map(([opponent, record]) => <tr key={opponent}><td className="px-4 py-3 font-medium text-white">{opponent}</td><td className="px-3 py-3 text-right tabular-nums text-[#d8d9d4]">{record.games}</td><td className="px-3 py-3 text-right tabular-nums text-[#d8d9d4]">{record.wins}–{record.draws}–{record.losses}</td><td className="px-4 py-3 text-right tabular-nums text-[#c5e49c]">{Math.round((record.wins + record.draws / 2) / record.games * 100)}%</td></tr>)}</tbody></table></div>}</div>
    {scoreRate !== null && <p className="mt-4 text-xs text-[#858981]">{playerName(focusBot, "Human")} scored {scoreRate}% across {focusRecord.games} completed bot games, including bot-versus-bot games.</p>}
  </section>
}
