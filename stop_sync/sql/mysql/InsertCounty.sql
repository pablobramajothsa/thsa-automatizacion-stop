INSERT INTO
	logistica.counties ( id, name, location, state )
VALUES
	( :id, :name, POINT( :longitude, :latitude ), :state )
ON DUPLICATE KEY UPDATE
	name = :name,
	location = POINT( :longitude, :latitude ),
	state = :state;