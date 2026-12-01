-- Datos semilla (REEMPLAZAR por los del caso)
INSERT INTO cliente (nombre, correo, telefono) VALUES
 ('Ana López',     'ana@example.com',    '5555-0001'),
 ('Carlos Pérez',  'carlos@example.com', '5555-0002'),
 ('María García',  'maria@example.com',  '5555-0003');

INSERT INTO producto (nombre, precio, existencia) VALUES
 ('Producto A', 25.00, 100),
 ('Producto B', 40.50,  50),
 ('Producto C', 99.99,  10);

INSERT INTO pedido (cliente_id, fecha, estado) VALUES
 (1, CURRENT_DATE - 2, 'PAGADO'),
 (2, CURRENT_DATE - 1, 'PENDIENTE'),
 (1, CURRENT_DATE,     'ENTREGADO');

INSERT INTO detalle_pedido (pedido_id, producto_id, cantidad, precio_unit) VALUES
 (1, 1, 2, 25.00), (1, 2, 1, 40.50),
 (2, 3, 1, 99.99),
 (3, 1, 4, 25.00);
