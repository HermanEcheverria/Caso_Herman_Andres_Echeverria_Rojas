-- Última oferta de cada producto en cada tienda física.
-- Una tienda puede llegar por dos recolectores (p. ej. Super 24 por su enlace directo y dentro
-- de la categoría Supermercados): se identifica por su URL para no compararla consigo misma.
CREATE VIEW v_ultima_oferta AS
SELECT DISTINCT ON (o.producto_id, lower(COALESCE(t.url, t.nombre)))
       o.producto_id, o.tienda_id, t.nombre AS tienda, r.nombre AS fuente,
       p.nombre AS producto, p.marca, p.tamano, p.unidad, p.variante,
       o.nombre_original, o.precio, o.precio_regular, o.moneda,
       CASE WHEN p.tamano > 0 THEN round(o.precio / p.tamano, 4) END AS precio_por_unidad,
       o.capturado_en, o.url_origen
FROM oferta o
JOIN producto p   ON p.id = o.producto_id
JOIN tienda t     ON t.id = o.tienda_id
JOIN recolector r ON r.id = t.recolector_id
ORDER BY o.producto_id, lower(COALESCE(t.url, t.nombre)), o.capturado_en DESC;

-- Productos equivalentes presentes en 2 o más tiendas (comparativo)
CREATE VIEW v_comparativo AS
SELECT producto_id, producto, marca, tamano, unidad,
       COUNT(*)                  AS tiendas,
       MIN(precio)               AS precio_min,
       MAX(precio)               AS precio_max,
       MAX(precio) - MIN(precio) AS diferencia,
       (ARRAY_AGG(tienda ORDER BY precio))[1] AS tienda_mas_barata
FROM v_ultima_oferta
GROUP BY producto_id, producto, marca, tamano, unidad
HAVING COUNT(*) >= 2
ORDER BY diferencia DESC;

-- Evidencia: último escaneo por recolector
CREATE VIEW v_resumen_recolector AS
SELECT r.id, r.nombre, r.alcance, r.tipo, r.habilitado,
       e.id AS ultimo_escaneo, e.estado, e.inicio, e.fin, e.productos, e.error,
       (SELECT COUNT(*) FROM tienda t WHERE t.recolector_id = r.id) AS tiendas
FROM recolector r
LEFT JOIN LATERAL (
    SELECT * FROM escaneo e WHERE e.recolector_id = r.id
    ORDER BY e.solicitado_en DESC LIMIT 1
) e ON true
ORDER BY r.id;
