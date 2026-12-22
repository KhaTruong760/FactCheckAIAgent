import { useEffect } from 'react'

import { Link } from './Link'
import { ExamplePage } from './pages/ExamplePage'
import { Landing } from './pages/Landing'
import { RunPage } from './pages/RunPage'
import { useRoute } from './router'

export default function App() {
  const route = useRoute()

  useEffect(() => {
    if (route.page === 'home') document.title = 'FactCheck'
  }, [route.page])

  return (
    <div className="shell" data-page={route.page}>
      <header className="site-header">
        <Link to={{ page: 'home' }} className="brand">
          FactCheck
        </Link>
      </header>
      <main>
        {route.page === 'home' && <Landing />}
        {/* keyed: a different run is a fresh page, not a re-render of the last one */}
        {route.page === 'run' && <RunPage key={route.id} id={route.id} />}
        {route.page === 'example' && <ExamplePage key={route.id} id={route.id} />}
      </main>
    </div>
  )
}
