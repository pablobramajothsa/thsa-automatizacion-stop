INSERT INTO
	logistica.contracts ( id, cnt_fecha, cnt_comprador, cnt_corredor, cnt_entregador, cnt_vendedor, cnt_especie, cnt_cosecha, cnt_procedencia, cnt_prcNombre, cnt_destino, cnt_dstNombre )
VALUES
	( :id, :cnt_fecha, :cnt_comprador, :cnt_corredor, :cnt_entregador, :cnt_vendedor, :cnt_especie, :cnt_cosecha, :cnt_procedencia, :cnt_prcNombre, :cnt_destino, :cnt_dstNombre )
ON DUPLICATE KEY UPDATE
	cnt_fecha = :cnt_fecha,
	cnt_comprador = :cnt_comprador,
	cnt_corredor = :cnt_corredor,
	cnt_entregador = :cnt_entregador,
	cnt_vendedor = :cnt_vendedor,
	cnt_especie = :cnt_especie,
	cnt_cosecha = :cnt_cosecha,
	cnt_procedencia = :cnt_procedencia,
	cnt_prcNombre = :cnt_prcNombre,
	cnt_destino = :cnt_destino,
	cnt_dstNombre = :cnt_dstNombre;