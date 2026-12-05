/**
 * Agregar al presupuesto con la misma respuesta en todas las pantallas:
 * vibracion corta + aviso "Agregado" con boton "Deshacer".
 */
import { useCallback } from 'react'
import { useCart } from '../context/CartContext'
import { useToast } from '../components/Toast'

export function useAddToCart() {
  const { addLine, undoLastAdd } = useCart()
  const { show: toast } = useToast()

  return useCallback((variante, nombre, cantidad = 1) => {
    addLine(
      { sku: variante.sku, talla: variante.talla, color: variante.color, precio_venta: Number(variante.precio_venta) },
      { nombre },
      cantidad,
    )
    navigator.vibrate?.(40)
    const qty = cantidad > 1 ? ` ×${cantidad}` : ''
    toast(`✓ ${nombre} · T${variante.talla}${qty}`, {
      action: { label: 'Deshacer', onClick: undoLastAdd },
    })
  }, [addLine, undoLastAdd, toast])
}
