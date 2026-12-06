export type BotName = "random" | "greedy_dumbo" | "smart_greedy_dumbo" | "jumbo" | "gotham" | "grandpa_gotham" | "sir_castlot" | "auntie_horizon" | "uncle_opposition" | "cousin_hunch" | "granny_know_it_all" | "sister_sixth_sense" | "great_granny_grindstone" | "nephew_nitro" | "brother_switcheroo" | "baby_brainwave"
export type Player = "human" | "bot" | BotName

const BOT_LABELS: Record<BotName, string> = {
  random: "Random",
  greedy_dumbo: "Greedy Dumbo",
  smart_greedy_dumbo: "Smart Greedy Dumbo",
  jumbo: "Jumbo",
  gotham: "Gotham",
  grandpa_gotham: "Grandpa Gotham",
  sir_castlot: "Sir Castlot",
  auntie_horizon: "Auntie Horizon",
  uncle_opposition: "Uncle Opposition",
  cousin_hunch: "Cousin Hunch",
  granny_know_it_all: "Granny Know-It-All",
  sister_sixth_sense: "Sister Sixth-Sense",
  great_granny_grindstone: "Great-Granny Grindstone",
  nephew_nitro: "Nephew Nitro",
  brother_switcheroo: "Brother Switcheroo",
  baby_brainwave: "Baby Brainwave",
}

export const BOT_NAMES = Object.keys(BOT_LABELS) as BotName[]

export function botName(player: string): BotName | undefined {
  return player in BOT_LABELS ? (player as BotName) : undefined
}

export function playerName(player: string, human: string) {
  if (player === "human") return human
  const bot = botName(player)
  return bot ? BOT_LABELS[bot] : "Bot"
}
