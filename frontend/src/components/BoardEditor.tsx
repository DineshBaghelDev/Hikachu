import { useState } from "react"

const files = "abcdefgh"
const ranks = "87654321"
const pieces = ["K", "Q", "R", "B", "N", "P", "k", "q", "r", "b", "n", "p"]
const initialFen = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"

function readPlacement(placement: string) {
  const rows = placement.split("/")
  if (rows.length !== 8) return null
  const board = rows.map((row) => {
    const squares: string[] = []
    for (const char of row) {
      if (/^[1-8]$/.test(char)) squares.push(...Array(Number(char)).fill(""))
      else if (/^[prnbqkPRNBQK]$/.test(char)) squares.push(char)
      else return null
    }
    return squares.length === 8 ? squares : null
  })
  return board.every(Boolean) ? board as string[][] : null
}

function writePlacement(board: string[][]) {
  return board.map((row) => {
    let result = ""
    let empty = 0
    for (const piece of row) {
      if (!piece) empty++
      else {
        if (empty) result += empty
        empty = 0
        result += piece
      }
    }
    if (empty) result += empty
    return result
  }).join("/")
}

export function BoardEditor({ fen, onChange }: { fen: string; onChange: (fen: string) => void }) {
  const [selected, setSelected] = useState("P")
  const [placement = "", turn = "w", rights = "-", ep = "-", halfmove = "0", fullmove = "1"] = fen.split(" ")
  const board = readPlacement(placement) ?? readPlacement(initialFen.split(" ")[0])!
  const pieceLabel: Record<string, string> = { p: "pawn", n: "knight", b: "bishop", r: "rook", q: "queen", k: "king" }

  function updateBoard(row: number, col: number, piece: string) {
    const updated = board.map((line) => [...line])
    updated[row][col] = piece
    onChange(`${writePlacement(updated)} ${turn} - - 0 1`)
  }

  return <div className="space-y-4">
    <div className="mx-auto grid aspect-square w-full max-w-[420px] grid-cols-8 overflow-hidden rounded-md border border-white/15">
      {board.flatMap((row, rowIndex) => row.map((piece, colIndex) => {
        const square = `${files[colIndex]}${ranks[rowIndex]}`
        const light = (rowIndex + colIndex) % 2 === 1
        return <button key={square} type="button" aria-label={`${square}${piece ? `, ${pieceLabel[piece.toLowerCase()]}` : ", empty"}; ${selected ? `place ${pieceLabel[selected.toLowerCase()]}` : "erase"}`} onContextMenu={(event) => { event.preventDefault(); updateBoard(rowIndex, colIndex, "") }} onClick={() => updateBoard(rowIndex, colIndex, selected)} className={`relative grid aspect-square place-items-center ${light ? "bg-[#c8c3a5]" : "bg-[#62775b]"} focus-visible:z-10 focus-visible:outline-2 focus-visible:outline-[#a7c87b]`}>
          {colIndex === 0 && <span className={`absolute left-1 top-0.5 text-[9px] ${light ? "text-[#62775b]" : "text-[#d6d0b5]"}`}>{ranks[rowIndex]}</span>}
          {rowIndex === 7 && <span className={`absolute bottom-0.5 right-1 text-[9px] ${light ? "text-[#62775b]" : "text-[#d6d0b5]"}`}>{files[colIndex]}</span>}
          {piece && <img draggable={false} src={`/api/pieces/${piece}.svg`} alt="" className="pointer-events-none size-[82%]" />}
        </button>
      }))}
    </div>
    <div className="grid grid-cols-6 gap-1.5">
      {pieces.map((piece) => <button key={piece} type="button" aria-label={`Select ${pieceLabel[piece.toLowerCase()]} ${piece === piece.toUpperCase() ? "for White" : "for Black"}`} aria-pressed={selected === piece} onClick={() => setSelected(piece)} className={`grid aspect-square place-items-center rounded-md border ${selected === piece ? "border-[#a7c87b] bg-[#a7c87b]/15" : "border-white/10 bg-[#121311] hover:bg-white/5"}`}><img src={`/api/pieces/${piece}.svg`} alt="" className="size-8" /></button>)}
      <button type="button" aria-label="Erase pieces" aria-pressed={selected === ""} onClick={() => setSelected("")} className={`rounded-md border text-xs ${selected === "" ? "border-[#a7c87b] bg-[#a7c87b]/15" : "border-white/10 bg-[#121311] hover:bg-white/5"}`}>Erase</button>
    </div>
    <div className="flex items-center justify-between gap-3"><span className="text-sm text-[#b8bbb3]">Side to move</span><select value={turn} onChange={(event) => onChange(`${placement} ${event.target.value} ${rights} ${ep} ${halfmove} ${fullmove}`)} className="h-9 rounded-lg border border-white/10 bg-[#121311] px-3 text-sm"><option value="w">White</option><option value="b">Black</option></select><button type="button" onClick={() => onChange(initialFen)} className="text-sm text-[#b8bbb3] underline-offset-4 hover:text-white hover:underline">Reset</button></div>
    <label className="block"><span className="mb-1.5 block text-xs text-[#858981]">FEN</span><input aria-label="Position FEN" value={fen} onChange={(event) => onChange(event.target.value)} className="h-9 w-full rounded-md border border-white/10 bg-[#121311] px-2 font-mono text-xs text-[#d8d9d4] outline-none focus:border-[#a7c87b]/60" /></label>
    <p className="text-xs text-[#858981]">Choose a piece, then click squares to place it. Right-click a square to erase it. Editing a square clears castling rights.</p>
  </div>
}

export { initialFen }
