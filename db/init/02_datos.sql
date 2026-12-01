-- Los ocho enlaces obligatorios del enunciado (un recolector por enlace)
INSERT INTO recolector (clave, nombre, url, alcance, tipo, es_categoria) VALUES
 ('novex',            'Novex',                             'https://www.novex.com.gt',
  'CatÃ¡logo de ferreterÃ­a', 'http', false),
 ('pya_super',        'PedidosYa Supermercados',           'https://www.pedidosya.com.gt/restaurantes?bt=GROCERIES&origin=home&lat=14.64072&lng=-90.51327&areaId=40581&areaName=Zona%25201',
  'CategorÃ­a con varias tiendas', 'navegador', true),
 ('pya_fresh_naranjo','PedidosYa Mi Super Fresh Naranjo',  'https://www.pedidosya.com.gt/restaurantes/ciudad-de-guatemala/mi-super-fresh-naranjo-eb9c30ad-0255-436e-9a87-bef0f0f8c33f-menu',
  'Tienda especÃ­fica', 'navegador', false),
 ('pya_super24',      'PedidosYa Super 24 Plaza Flamingo', 'https://www.pedidosya.com.gt/restaurantes/ciudad-de-guatemala/super-24-plaza-flamingo-menu',
  'Tienda especÃ­fica', 'navegador', false),
 ('pya_farmacias',    'PedidosYa Farmacias',               'https://www.pedidosya.com.gt/restaurantes?bt=PHARMACY&origin=home&lat=14.64072&lng=-90.51327&areaId=40581&areaName=Zona%25201',
  'CategorÃ­a con varias tiendas', 'navegador', true),
 ('batres',           'Farmacias Batres',                  'https://farmaciasbatres.com/',
  'CatÃ¡logo de farmacia', 'http', false),
 ('farmacosto',       'Farmacosto',                        'https://farmacosto.com/grupos/descdeportivo',
  'Grupo de descuentos deportivos', 'navegador', false),
 ('gnc',              'GNC Guatemala',                     'https://gnc.com.gt/',
  'CatÃ¡logo de suplementos', 'navegador', false);
