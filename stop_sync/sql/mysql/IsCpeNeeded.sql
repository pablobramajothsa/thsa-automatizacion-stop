-- Cantidad de CPE del CTG en un estado final. Si es 0, hay que consultarla en AFIP.
-- El sistema anterior tenía 'AN' 'RE' sin coma (MySQL lo concatenaba como 'ANRE'), por lo
-- que las CPE anuladas y rechazadas se volvían a consultar en cada ciclo.
SELECT
	COUNT( * ) AS cantidad
FROM
	logistica.cpe c
WHERE
	c.ctg = :ctg
	AND
	c.estado IN ( 'CN', 'AN', 'RE', 'DE' );
