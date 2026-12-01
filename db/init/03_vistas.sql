-- Vistas = REPORTES. Toda vista aparece en el portal bajo "Reportes"
-- y se exporta con: python scripts/reporte.py --vista <nombre>
CREATE VIEW v_ventas_por_cliente AS
SELECT c.id, c.nombre,
       COUNT(DISTINCT p.id)                        AS pedidos,
       COALESCE(SUM(d.cantidad * d.precio_unit),0) AS total_q
FROM cliente c
LEFT JOIN pedido p          ON p.cliente_id = c.id AND p.estado <> 'ANULADO'
LEFT JOIN detalle_pedido d  ON d.pedido_id  = p.id
GROUP BY c.id, c.nombre
ORDER BY total_q DESC;
