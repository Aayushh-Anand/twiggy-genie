
import { Utensils } from 'lucide-react'

function App() {
  return (
    <main className="min-h-screen bg-slate-50 flex items-center justify-center">
      <div className="text-center px-6">
        <div className="flex justify-center mb-6">
          <div className="bg-green-600 text-white p-4 rounded-2xl">
            <Utensils size={36} />
          </div>
        </div>

        <h1 className="text-5xl font-bold text-slate-900">
          Twiggy Genie
        </h1>

        <p className="mt-4 text-lg text-slate-500">
          Order food from any AI assistant, over MCP.
        </p>

        <div className="mt-6 text-green-700 font-medium">
          Frontend initialized successfully
        </div>
      </div>
    </main>
  )
}

export default App