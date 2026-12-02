-- Cupos para el visor (SelectLines.sql de CyTT). Si el cupo no tiene contrato, el comprador
-- y el corredor salen de los CUIT del cupo, y el origen/destino de las localidades.
-- Diferencia con CyTT: LEFT JOIN con users, para no ocultar cupos sin usuario asignado.
SELECT
	t.*,
	( SELECT e.nombre FROM logistica.entities e WHERE e.codigo = t.comprador LIMIT 1 ) AS compradorNombre,
	( SELECT e.nombre FROM logistica.entities e WHERE e.codigo = t.corredor LIMIT 1 ) AS corredorNombre,
	( SELECT e.nombre FROM logistica.entities e WHERE e.codigo = t.productor LIMIT 1 ) AS productorNombre
FROM
	(
	SELECT
		s.id,
		s.creationDate AS fecha,
		s.`date` AS fechaTurno,
		IFNULL( sa.contract, 0 ) AS contrato,
		CONCAT( sp.short, ' ', s.season ) AS grano,
		IFNULL( c.cnt_comprador, IFNULL( ( SELECT e.codigo FROM logistica.entities e WHERE e.processedCuit = s.addreseeCuit LIMIT 1 ), 0 ) ) AS comprador,
		IFNULL( c.cnt_corredor, IFNULL( ( SELECT e.codigo FROM logistica.entities e WHERE e.processedCuit = s.runnerVCuit LIMIT 1 ), 0 ) ) AS corredor,
		IFNULL( c.cnt_procedencia, 0 ) AS procedencia,
		IFNULL( c.cnt_prcNombre, IFNULL( ( SELECT co.name FROM logistica.counties co WHERE co.id = s.originCounty LIMIT 1 ), 'N/A' ) ) AS procedenciaNombre,
		IFNULL( c.cnt_destino, 0 ) AS destino,
		IFNULL( c.cnt_dstNombre, IFNULL( ( SELECT co.name FROM logistica.counties co WHERE co.id = s.destinationCounty LIMIT 1 ), 'N/A' ) ) AS destinoNombre,
		IF( sa.entity IS NULL, 0, 1 ) AS esProductor,
		IFNULL( sa.entity, 0 ) AS productor,
		IFNULL( sa.plant, 0 ) AS planta,
		st.id AS estado,
		st.`name` AS estadoNombre,
		s.ctg,
		s.cp,
		s.updated AS actualizado,
		s.`user` AS usuario,
		u.`name` AS usuarioNombre
	FROM
		logistica.stop s
		LEFT JOIN
		logistica.stop_addendum sa ON s.id = sa.stopId
		INNER JOIN
		logistica.species sp ON sp.id = s.species
		LEFT JOIN
		logistica.contracts c ON c.id = sa.contract
		INNER JOIN
		logistica.`status` st ON st.id = s.`status`
		LEFT JOIN
		logistica.users u ON u.id = s.`user`
	) t
ORDER BY
	t.fecha DESC,
	t.id ASC;
