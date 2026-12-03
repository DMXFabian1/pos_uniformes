/**
 * Raiz de la app: sin sesion muestra Login; con sesion, el layout fijo
 * (aviso de conexion, barra de empleada, contenido, carrito flotante y
 * navegacion inferior) y las rutas de cada pantalla.
 */
import { Routes, Route, Navigate } from 'react-router-dom'
import { useSession } from './context/SessionContext'
import Banner from './components/Banner'
import BottomNav from './components/BottomNav'
import EmployeeBar from './components/EmployeeBar'
import FloatingCart from './components/FloatingCart'
import LoginScreen from './screens/LoginScreen'
import ScannerScreen from './screens/scanner/ScannerScreen'
import CatalogScreen from './screens/catalog/CatalogScreen'
import QuotesScreen from './screens/QuotesScreen'
import QuoteCurrentScreen from './screens/QuoteCurrentScreen'
import SalesScreen from './screens/SalesScreen'
import TicketsScreen from './screens/TicketsScreen'

export default function App() {
  const { session, logout } = useSession()

  if (!session) return <LoginScreen />

  return (
    <div className="flex flex-col h-screen overflow-hidden bg-surface-50">
      <Banner />
      <EmployeeBar session={session} onLogout={logout} />

      <main className="flex-1 overflow-hidden relative">
        <div className="absolute inset-0 overflow-y-auto overscroll-contain pb-20">
          <Routes>
            <Route path="/"               element={<Navigate to="/scanner" replace />} />
            <Route path="/scanner"        element={<ScannerScreen />} />
            <Route path="/catalog"        element={<CatalogScreen />} />
            <Route path="/quotes"         element={<QuotesScreen />} />
            <Route path="/quotes/current" element={<QuoteCurrentScreen />} />
            <Route path="/sales"          element={<SalesScreen />} />
            <Route path="/tickets"        element={<TicketsScreen />} />
            <Route path="*"               element={<Navigate to="/scanner" replace />} />
          </Routes>
        </div>
      </main>

      <FloatingCart />
      <BottomNav />
    </div>
  )
}
