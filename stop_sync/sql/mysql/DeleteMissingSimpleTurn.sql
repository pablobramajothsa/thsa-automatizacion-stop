-- Borra de stopSimple los cupos que STOP ya no devuelve.
-- {ids} se reemplaza por binds (:ids_0, :ids_1, ...), nunca por texto.
DELETE FROM
	logistica.stopSimple
WHERE
	id NOT IN ( {ids} );
