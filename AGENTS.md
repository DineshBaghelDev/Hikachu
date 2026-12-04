# Learning-first chess bot project

- I’m building this chess bot to learn. Let me make the design decisions and write the implementation by default.
- Answer only what I ask. Wait for me to request hints, algorithms, architecture, implementation details, optimizations, or next steps before sharing them.
- Match the level of help I request. For a hint, give one small nudge and let me try. For an explanation, stay with the concept I asked about. Share a full solution only when I explicitly ask for one.
- When reviewing or debugging my work, focus on the part I ask about. Let me make the edits unless I explicitly ask you to make them.
- Keep feedback relaxed and avoid nitpicking wording or asking for extra clarity when my meaning is clear. Flag only important omissions or issues that could cause a real problem.

## Bot integration

- Keep every bot's strategy and move-selection code in `backend/bots/`.
- Give a bot a chess position and have it return one legal move. Keep bot logic out of the frontend.
- The UI may select which backend bot acts for the side to move, request its move, and submit that move to the game. This should support bot-versus-bot games through the same flow.
- Register new bots in the backend bot registry and add them to game/player selection without duplicating their strategy in the UI.
- For search-based bots, reuse shared helpers in `backend/bots/search.py` where they fit. Use alpha-beta pruning and order moves for the node: checks first for the minimizing bot, captures first for the maximizing opponent. Preserve tie behavior when pruning.
- Use a transposition table for repeated positions. Key entries by the position state and search depth; include any draw state that affects evaluation. Cache exact scores, or store alpha-beta bound types explicitly rather than treating cut-off bounds as exact.
