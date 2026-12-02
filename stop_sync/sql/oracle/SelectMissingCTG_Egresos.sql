-- Egresos de los últimos :dias días con CTG de CPE (11 dígitos o más).
-- Sin ";" al final: oracledb no lo acepta.
SELECT
	EP.EPL_PUNTO_EGRESO AS punto,
	EP.EPL_NUMERO_EGRESO AS numero,
	EP.EPL_FECHA_HORA_TARA AS fecha_tara,
	EP.EPL_CTG AS ctg
FROM
	SYSADMIN.EGRESOS_PLANTAS EP
WHERE
	LENGTH( EP.EPL_CTG ) >= 11
	AND
	EP.EPL_FECHA_HORA_TARA >= SYSDATE - :dias
