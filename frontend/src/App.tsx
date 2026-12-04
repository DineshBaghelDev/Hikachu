import { Button } from "@/components/ui/button"

export function App() {
  return (
    <main className="flex flex-col items-start gap-4 p-6">
      <h1 className="text-2xl font-semibold">Hikachu</h1>
      <img
        src="/api/board.svg"
        alt="Chess starting position with White at the bottom"
        width={480}
        height={480}
        className="h-auto max-w-full"
      />
      <Button asChild variant="outline">
        <a href="/api/health">Check API health</a>
      </Button>
    </main>
  )
}
