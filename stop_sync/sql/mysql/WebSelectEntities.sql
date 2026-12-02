SELECT DISTINCT
	CAST( e.codigo AS UNSIGNED ) AS codigo,
	e.nombre,
	e.cuit,
	e.inactive AS inactiva
FROM
	logistica.entities e
WHERE
	CAST( e.codigo AS UNSIGNED ) IN ( {codigos} );
