/**
 * Carrito local del presupuesto en construccion.
 * Las reglas viven en services/cart.js; aqui solo se guarda el estado.
 * Se limpia al guardar el presupuesto en el servidor.
 */
import { createContext, useContext, useState, useCallback, useMemo } from 'react'
import { addVariant, setQuantity, removeSku, cartTotal } from '../services/cart'

const CartContext = createContext(null)

export function CartProvider({ children }) {
  const [lines, setLines] = useState([])
  const [client, setClient] = useState(null) // { id, nombre, codigo_cliente }

  /** variante: { sku, talla, color, precio_venta }; producto: { nombre } */
  const addLine = useCallback((variante, producto, cantidad = 1) => {
    setLines(prev => addVariant(prev, variante, producto?.nombre, cantidad))
  }, [])

  const removeLine = useCallback((sku) => {
    setLines(prev => removeSku(prev, sku))
  }, [])

  const updateQty = useCallback((sku, cantidad) => {
    setLines(prev => setQuantity(prev, sku, cantidad))
  }, [])

  const clear = useCallback(() => {
    setLines([])
    setClient(null)
  }, [])

  const total = useMemo(() => cartTotal(lines), [lines])

  return (
    <CartContext.Provider value={{
      lines, client, total,
      setClient,
      addLine, removeLine, updateQty, clear,
    }}>
      {children}
    </CartContext.Provider>
  )
}

export function useCart() {
  return useContext(CartContext)
}
