# Bot development notes

Handover notes from the bot-building sessions (December 2026). Bot code is in
`backend/bots/`; each bot's docstring says what it knows.

## The bots, strongest first

| Bot | How it plays |
|---|---|
| **Baby Brainwave** | Nitro's search with a neural network evaluation (see below). Not tested yet. |
| **Nephew Nitro** | Uncle's judgement plus a stronger passed pawn bonus, with the fastest search: move hints, killers, null move, futility, lazy evaluation. Best tested bot. |
| **Brother Switcheroo** | Plays like Hunch until about a queen trade (phase < 0.75), then like Nitro. |
| **Uncle Opposition** | Full search every move with lots of hand-written chess knowledge. |
| **Granny Know-It-All** | Hunch's knowledge with Uncle's search. Her heavier evaluation means she searches less deep. |
| **Great-Granny Grindstone** | Sister's tuned weights with full search every move. Weak. |
| **Sister Sixth-Sense** | Hunch plus tuned weights and a second look at the reply before playing on instinct. |
| **Cousin Hunch** | Instinct (1-move search) in quiet positions; calculates only when the position is "messy". |
| Auntie Horizon, Sir Castlot, ... | Older, simpler bots. |

Latest results:
- Nitro beat Switcheroo 7–3 in a 10-game match.
- A 4-bot round robin finished Switcheroo 12, Nitro 10, Hunch 7, Uncle 7 (18 games each).
- New Nitro (with the passed pawn bonus) vs old Nitro: 8.5–7.5 over 16 games.

## What we learned

- **Search depth matters most.** Python bots reach only 2–4 plies. Uncle's
  evaluation costs about 2 ms per position, so most of the bots' blunders sit
  one ply beyond what they can see.
- **Tuning the hand-written weights didn't help.** The Texel-style fit on
  stored games made a bot that searches every move weaker. Retuning on only
  Uncle and Granny games overfit, because there were too few games.
- **Analysing losses: look before the forced moves.** The move a short search
  blames is often a forced reply. Follow the score through the game to find
  where it really turned.
- **Nitro's real weakness was enemy passed pawns.** The passed pawn bonus cut
  his losses to promotions from 7 of 8 to 4 of 7.

## Shared search (`backend/bots/search.py`)

- `timed_search` options, all off by default: `killers`, `null_move`,
  `move_hints`, `futility`, `lazy_eval`.
- With everything off, the old bots play identically. This was checked with a
  scratch script comparing old and new searches on the same positions: moves,
  scores and node counts must match.
- `score_after(board, move, evaluate, depth)` scores a single candidate move.

## Neural network (Baby Brainwave)

- `backend/bots/neural.py`: a 768 → 256 → 32 → 1 network with clipped ReLU.
  - The inputs are pieces on squares, seen from the side to move, so scores
    mirror exactly between the colours.
  - One evaluation takes about 73 µs.
- `backend/nn/make_data.py`: samples quiet positions from our games and from
  Lichess archives and labels each with Stockfish at depth 10. Output goes to
  `backend/nn_data/positions.tsv`. It can be stopped and restarted.
- `backend/nn/train.py`: numpy training (Adam, sigmoid-space MSE). Whenever the
  held-out loss improves it saves to `backend/bots/data/neural.npz`.
  `--resume` continues from the saved network.
- `backend/nn/overnight.py`: runs both. Progress is in `backend/nn_data/overnight.log`.
- Not committed (gitignored):
  - `backend/engines/`: Stockfish 19 (official release).
  - `backend/nn_data/`: Lichess archives (2013-02 to 2013-06) and the labelled
    positions.

**Status when these notes were written:**
- The overnight run was in progress: about 3 h of labelling (~105 positions/s,
  aiming for ~1M+) and then up to 5 h of training.
- `neural.npz` (not yet committed) was still the network from the 20k-position
  smoke test.

**Next steps:**
1. Read the end of `overnight.log`: final held-out loss, number of positions.
2. Commit `backend/bots/data/neural.npz`.
3. Play Baby Brainwave against Nitro over several openings, both colours, and
   save the games.
4. If it's weak:
   - Collect more data (more Lichess months, which need downloading).
   - Label at a higher Stockfish depth.
   - Train for longer with `--resume`.
   - Try a bigger hidden layer.

## Practical notes

- Always use `backend/.venv/Scripts/python.exe`; bare `python` hangs.
  Dependencies are managed with uv.
- Tournaments run 11 games in parallel on 12 CPU threads, so bots search a
  little shallower there than when tested alone.
- Save every test game to the real database with `save_bot_game`.
- To add a bot, register it in all of these places:
  - `backend/bots/__init__.py`
  - the bot name lists in `backend/main.py` (the `Literal` types and the
    `CHECK` constraints)
  - the migration trigger in `backend/main.py` (set it to the newest bot)
  - `frontend/src/lib/players.ts`
  - `frontend/src/components/Chessboard.tsx`
- The E: drive has disconnected during sessions before. Check it's mounted
  before long runs.
