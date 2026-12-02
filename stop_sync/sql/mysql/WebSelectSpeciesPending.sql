-- Especies que se pueden elegir al cargar turnos sin CTG (como StopClient).
SELECT
	sp.id,
	sp.`name` AS nombre,
	sp.short AS corto
FROM
	logistica.speciesPending sp
ORDER BY
	sp.`name`;
