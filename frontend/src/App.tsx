import { Chessboard } from "@/components/Chessboard"
import { Button } from "@/components/ui/button"

export function App() {
  return (
    <main className="flex flex-col items-start gap-4 p-6">
      <h1 className="text-2xl font-semibold">Hikachu</h1>
      <Chessboard />
      <Button asChild variant="outline">
        <a href="/api/health">Check API health</a>
      </Button>
    </main>
  )
}
