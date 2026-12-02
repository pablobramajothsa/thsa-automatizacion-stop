-- Cartas de porte enviadas en los últimos :dias días, no rechazadas y sin descargar.
-- Sin ";" al final: oracledb no lo acepta.
SELECT
	CP.CPE_NUMERO_CARTA_PORTE AS ctg
FROM
	SYSADMIN.CARTAS_DE_PORTE CP
WHERE
	CP.CPE_FECHA_ENVIO >= SYSDATE - :dias
	AND
	NVL( CP.CPE_RECHAZADA, 'No' ) = 'No'
	AND
	CP.CPE_FECHA_DESCARGA IS NULL
