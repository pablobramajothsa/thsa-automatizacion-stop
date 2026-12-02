INSERT INTO
	logistica.terminals ( id, cuit, name, code, description, county, state, zone, zoneDescription )
VALUES
	( :id, :cuit, :name, :code, :description, :county, :state, :zone, :zoneDescription )
ON DUPLICATE KEY UPDATE
	cuit = :cuit,
	name = :name,
	code = :code,
	description = :description,
	county = :county,
	state = :state,
	zone = :zone,
	zoneDescription = :zoneDescription;