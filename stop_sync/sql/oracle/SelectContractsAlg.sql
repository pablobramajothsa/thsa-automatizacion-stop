-- Contratos de venta de Algoritmo. Sin ";" al final: oracledb no lo acepta.
SELECT
	TRIM( C.CNT_NUMERO ) AS id,
	TO_CHAR( C.CNT_FECHA, 'YYYY-MM-DD' ) AS cnt_fecha,
	NVL( TRIM( C.CNT_COMPRADOR ), '0' ) AS cnt_comprador,
	NVL( TRIM( C.CNT_CORREDOR ), '0' ) AS cnt_corredor,
	NVL( TRIM( C.CNT_ENTREGADOR ), '0' ) AS cnt_entregador,
	NVL( TRIM( C.CNT_VENDEDOR ), '0' ) AS cnt_vendedor,
	NVL( TRIM( C.CNT_ESPECIE ), 'N/A' ) AS cnt_especie,
	NVL( TRIM( C.CNT_COSECHA ), 'N/A' ) AS cnt_cosecha,
	NVL( TRIM( C.CNT_PROCEDENCIA ), '0' ) AS cnt_procedencia,
	NVL( TRIM( PDP.PDE_DESCRIPCION ), 'N/A' ) AS cnt_prcnombre,
	NVL( TRIM( C.CNT_DESTINO ), '0' ) AS cnt_destino,
	NVL( TRIM( PDD.PDE_DESCRIPCION ), 'N/A' ) AS cnt_dstnombre
FROM
	SYSADMIN.CONTRATOS C
	INNER JOIN
	SYSADMIN.PROCEDENCIAS_DESTINOS PDP ON PDP.PDE_CODIGO = C.CNT_PROCEDENCIA
	INNER JOIN
	SYSADMIN.PROCEDENCIAS_DESTINOS PDD ON PDD.PDE_CODIGO = C.CNT_DESTINO
WHERE
	C.CNT_TIPO_CONTRATO = 'V'
ORDER BY
	C.CNT_NUMERO ASC
