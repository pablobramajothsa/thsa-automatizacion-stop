INSERT INTO
	logistica.states ( id, name )
VALUES
	( :id, :name )
ON DUPLICATE KEY UPDATE
	name = :name;