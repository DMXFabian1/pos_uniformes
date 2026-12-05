/**
 * Raiz de la app: sin sesion muestra Login; con sesion, el layout fijo
 * (aviso de conexion, barra superior, contenido, carrito flotante y
 * navegacion inferior) y las rutas de cada pantalla.
 */
import { Routes, Route, Navigate, useLocation } from 'react-router-dom'
import { useSession } from './context/SessionContext'
import Banner from './components/Banner'
import BottomNav from './components/BottomNav'
import TopBar from './components/TopBar'
import FloatingCart from './components/FloatingCart'
import LoginScreen from './screens/LoginScreen'
import ScannerScreen from './screens/scanner/ScannerScreen'
import CatalogScreen from './screens/catalog/CatalogScreen'
import QuoteScreen from './screens/quote/QuoteScreen'
import SalesScreen from './screens/sales/SalesScreen'
import ConteosScreen from './screens/conteos/ConteosScreen'
import HojaScreen from './screens/conteos/HojaScreen'

export default function App() {
  const { session, logout } = useSession()
  const { pathname } = useLocation()
  // En la hoja de conteo cada renglón cuenta: el saludo de arriba se esconde.
  const enHojaDeConteo = pathname.startsWith('/contar/')

  if (!session) return <LoginScreen />

  return (
    <div className="flex flex-col h-[100dvh] overflow-hidden bg-surface-50">
      <Banner />
      {!enHojaDeConteo && <TopBar session={session} onLogout={logout} />}

      <main className="flex-1 overflow-hidden relative mb-[calc(70px+env(safe-area-inset-bottom,0px))]">
        <div className="absolute inset-0 overflow-y-auto overscroll-contain">
          <Routes>
            <Route path="/"        element={<Navigate to="/scanner" replace />} />
            <Route path="/scanner" element={<ScannerScreen />} />
            <Route path="/catalog" element={<CatalogScreen />} />
            <Route path="/quote"   element={<QuoteScreen />} />
            <Route path="/sales"   element={<SalesScreen />} />
            <Route path="/contar"  element={<ConteosScreen />} />
            <Route path="/contar/:id" element={<HojaScreen />} />
            {/* Rutas viejas (antes del rediseño) por si alguien las tiene guardadas */}
            <Route path="/quotes/*" element={<Navigate to="/quote" replace />} />
            <Route path="/tickets"  element={<Navigate to="/sales" replace />} />
            <Route path="*"         element={<Navigate to="/scanner" replace />} />
          </Routes>
        </div>
      </main>

      <FloatingCart />
      <BottomNav />
    </div>
  )
}
