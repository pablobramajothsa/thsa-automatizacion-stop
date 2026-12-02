-- Búsqueda de entidades por código exacto, nombre o CUIT (con o sin guiones).
SELECT DISTINCT
	CAST( e.codigo AS UNSIGNED ) AS codigo,
	e.nombre,
	e.cuit,
	e.inactive AS inactiva
FROM
	logistica.entities e
WHERE
	CAST( e.codigo AS UNSIGNED ) > 0
	AND
	(
		e.codigo = :texto
		OR
		e.nombre LIKE :patron
		OR
		e.nombre_fantasia LIKE :patron
		OR
		e.cuit LIKE :patron
		OR
		e.processedCuit LIKE :patronDigitos
	)
ORDER BY
	e.inactive ASC,
	e.nombre ASC
LIMIT 50;
