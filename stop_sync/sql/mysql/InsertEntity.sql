INSERT INTO
	logistica.entities ( codigo, nombre, cuit, nombre_fantasia, processedCuit, inactive )
VALUES
	( :codigo, :nombre, :cuit, :nombre_fantasia, :processedCuit, :inactive )
ON DUPLICATE KEY UPDATE
	nombre = :nombre,
	cuit = :cuit,
	nombre_fantasia = :nombre_fantasia,
	processedCuit = :processedCuit,
	inactive = :inactive;