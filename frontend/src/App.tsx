import { Users } from 'lucide-react'

function App() {
  return (
    <div className="min-h-screen flex flex-col bg-[#f8f7f4] text-slate-900">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-5xl items-center justify-between px-6 py-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-md bg-slate-900 text-amber-300">
              <Users className="h-4 w-4" aria-hidden="true" />
            </div>
            <h1 className="text-xl font-semibold tracking-tight text-slate-900">
              NepoLink
            </h1>
          </div>
          <span className="text-xs font-medium uppercase tracking-wider text-slate-500">
            Professional Network
          </span>
        </div>
      </header>

      <main className="mx-auto flex w-full max-w-5xl flex-1 items-center justify-center px-6 py-12">
        <div className="w-full max-w-lg rounded-xl border border-slate-200 bg-white p-8 shadow-sm">
          <h2 className="text-lg font-semibold text-slate-900">
            It&apos;s not what you know. It&apos;s who you know.
          </h2>
          <p className="mt-2 text-sm text-slate-600">
            No skills section. No endorsements. Just meaningful relationships.
          </p>
        </div>
      </main>

      <footer className="border-t border-slate-200 bg-white py-4 text-center text-xs text-slate-400">
        There are no scores here. We would never.
      </footer>
    </div>
  )
}

export default App
