-- Turnos sin CTG cargados a mano (QUERY_LOADPENDINGTURNS de StopClient).
SELECT
	sp.id AS turno,
	sp.`user` AS usuario,
	DATE( sp.`date` ) AS fecha,
	sp.contract AS contrato,
	s.short AS especie,
	sp.addresee AS destinatario,
	( SELECT e.nombre FROM logistica.entities e WHERE e.codigo = sp.addresee LIMIT 1 ) AS destinatarioNombre,
	sp.runnerV AS corredor,
	( SELECT e.nombre FROM logistica.entities e WHERE e.codigo = sp.runnerV LIMIT 1 ) AS corredorNombre,
	sp.commercialRepresentative AS entregador,
	( SELECT e.nombre FROM logistica.entities e WHERE e.codigo = sp.commercialRepresentative LIMIT 1 ) AS entregadorNombre,
	sp.commercialSender AS vendedor,
	( SELECT e.nombre FROM logistica.entities e WHERE e.codigo = sp.commercialSender LIMIT 1 ) AS vendedorNombre
FROM
	logistica.stopPending sp
	LEFT JOIN
	logistica.species s ON s.id = sp.species
ORDER BY
	fecha ASC,
	sp.id ASC;
