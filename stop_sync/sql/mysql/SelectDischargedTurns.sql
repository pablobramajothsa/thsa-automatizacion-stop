-- Cupos descargados (status 3) que siguen en la base aunque STOP ya no los devuelva.
-- Reemplaza a LoadDischargedTurnsAndCtgs.sql, que usaba GROUP_CONCAT (se truncaba a 1024
-- caracteres con la configuración por defecto de MySQL).
SELECT
	s.id,
	s.ctg
FROM
	logistica.stop s
WHERE
	s.`status` = 3;
