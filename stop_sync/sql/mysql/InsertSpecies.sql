INSERT INTO
	logistica.species ( id, name )
VALUES
	( :id, :name )
ON DUPLICATE KEY UPDATE
	name = :name;