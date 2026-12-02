-- Entidades de Algoritmo (tipo 3). Sin ";" al final: oracledb no lo acepta.
SELECT
	TRIM( E.ENT_CODIGO ) AS codigo,
	TRIM( E.ENT_NOMBRE ) AS nombre,
	TRIM( E.ENT_CUIT ) AS cuit,
	TRIM( E.ENT_NOMBRE_FANTASIA ) AS nombre_fantasia,
	CASE WHEN UPPER( E.ENT_INACTIVA ) <> 'NO' THEN 1 ELSE 0 END AS inactiva
FROM
	SYSADMIN.ENTIDADES E
WHERE
	E.ENT_TIPO_ENTIDAD = '3'
ORDER BY
	E.ENT_CODIGO ASC
