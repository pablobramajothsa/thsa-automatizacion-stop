-- Borra de stop los cupos que STOP ya no devuelve:
--   * descargados (status 3) solo si hace 7 días o más que no se actualizan;
--   * el resto, enseguida.
-- {ids} se reemplaza por binds (:ids_0, :ids_1, ...), nunca por texto.
DELETE FROM
	logistica.stop
WHERE
	id NOT IN ( {ids} )
	AND
	DATEDIFF( NOW(), updated ) >= 7
	AND
	status = 3;

DELETE FROM
	logistica.stop
WHERE
	id NOT IN ( {ids} )
	AND
	status <> 3;
