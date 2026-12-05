/**
 * Carrito local del presupuesto en construccion.
 * Las reglas viven en services/cart.js; aqui solo se guarda el estado.
 * Se limpia al guardar el presupuesto en el servidor.
 */
import { createContext, useContext, useState, useCallback, useMemo, useRef } from 'react'
import { addVariant, setQuantity, removeSku, cartTotal } from '../services/cart'

const CartContext = createContext(null)

export function CartProvider({ children }) {
  const [lines, setLines] = useState([])
  const [client, setClient] = useState(null) // { id, nombre, codigo_cliente }
  const beforeLastAdd = useRef(null)          // para "Deshacer" el ultimo agregado

  /** variante: { sku, talla, color, precio_venta }; producto: { nombre } */
  const addLine = useCallback((variante, producto, cantidad = 1) => {
    setLines(prev => {
      beforeLastAdd.current = prev
      return addVariant(prev, variante, producto?.nombre, cantidad)
    })
  }, [])

  /** Regresa el carrito a como estaba antes del ultimo addLine. */
  const undoLastAdd = useCallback(() => {
    if (beforeLastAdd.current) setLines(beforeLastAdd.current)
    beforeLastAdd.current = null
  }, [])

  const removeLine = useCallback((sku) => {
    setLines(prev => removeSku(prev, sku))
  }, [])

  const updateQty = useCallback((sku, cantidad) => {
    setLines(prev => setQuantity(prev, sku, cantidad))
  }, [])

  const clear = useCallback(() => {
    beforeLastAdd.current = null
    setLines([])
    setClient(null)
  }, [])

  const total = useMemo(() => cartTotal(lines), [lines])

  return (
    <CartContext.Provider value={{
      lines, client, total,
      setClient,
      addLine, undoLastAdd, removeLine, updateQty, clear,
    }}>
      {children}
    </CartContext.Provider>
  )
}

export function useCart() {
  return useContext(CartContext)
}
